from datetime import timedelta
from unittest.mock import Mock, patch

import requests
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from dvadmin.system.models import AuthAuditLog, Role
from portal.models import PortalPage

from .management_summary import build_sso_management_summary
from .organization_governance import build_organization_governance_summary
from .models import SsoAppCapability, SsoAppCapabilityInvocation, SsoAppLink, SsoVerificationRecord
from .runtime_status import build_sso_runtime_status
from .serializers import SsoAppCapabilityCreateUpdateSerializer, SsoAppLinkCreateUpdateSerializer
from .health import normalize_health_url, probe_api_url, probe_health_url
from .integration_summary import build_sso_integration_summary
from .adapter_contract import build_data_adapter_contract
from .target_alignment import build_internal_sso_alignment
from .capability_executor import SubsystemApiError, call_readonly_capability, cleanup_stale_subsystem_api_invocations
from .visibility import visible_sso_capabilities
from agent_runtime.route_registry import build_assistant_route_catalog, find_readonly_subsystem_api_route, validate_assistant_route_request


class SsoAppRegistrySerializerTests(TestCase):
    def payload(self, **overrides):
        data = {
            "name": "内部试验系统",
            "system_code": "test-system",
            "url": "https://system.example/",
            "access_mode": "internal",
            "iam_target_system_id": "internal:test-system",
            "release_state": "link",
            "verification_status": "unverified",
            "getticket_url": "https://system.example/api/ticket",
            "health_check_url": "https://system.example/healthz",
        }
        data.update(overrides)
        return data

    def test_registry_accepts_valid_internal_entry(self):
        serializer = SsoAppLinkCreateUpdateSerializer(data=self.payload())

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_registry_rejects_duplicate_or_invalid_system_code(self):
        SsoAppLink.objects.create(
            name="已存在系统",
            system_code="test-system",
            url="https://old.example/",
        )

        duplicate = SsoAppLinkCreateUpdateSerializer(data=self.payload())
        invalid = SsoAppLinkCreateUpdateSerializer(data=self.payload(system_code="bad code"))

        self.assertFalse(duplicate.is_valid())
        self.assertTrue(duplicate.errors)
        self.assertFalse(invalid.is_valid())
        self.assertTrue(invalid.errors)

    def test_registry_rejects_untrusted_metadata_urls(self):
        serializer = SsoAppLinkCreateUpdateSerializer(
            data=self.payload(health_check_url="javascript:alert(1)")
        )

        self.assertFalse(serializer.is_valid())
        self.assertTrue(serializer.errors)

    def test_registry_does_not_allow_oa_or_plain_link_to_claim_sso(self):
        serializer = SsoAppLinkCreateUpdateSerializer(
            data=self.payload(access_mode="oa", iam_target_system_id="", release_state="sso", verification_status="verified")
        )

        self.assertFalse(serializer.is_valid())
        self.assertTrue(serializer.errors)

    def test_registry_cannot_directly_set_verification_status(self):
        link = SsoAppLink.objects.create(
            name="只能通过验证动作变更的系统",
            system_code="verification-guard",
            url="https://system.example/",
            verification_status="unverified",
        )

        serializer = SsoAppLinkCreateUpdateSerializer(
            instance=link,
            data={"verification_status": "verified"},
            partial=True,
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("verification_status", serializer.validated_data)
        serializer.save()
        link.refresh_from_db()
        self.assertEqual(link.verification_status, "unverified")

    def test_protocol_entry_requires_stable_system_code(self):
        serializer = SsoAppLinkCreateUpdateSerializer(
            data=self.payload(system_code="", access_mode="internal")
        )

        self.assertFalse(serializer.is_valid())
        self.assertTrue(serializer.errors)


class SsoAppHealthProbeTests(SimpleTestCase):
    def response(self, status_code):
        response = Mock()
        response.status_code = status_code
        return response

    def test_probe_uses_head_and_only_returns_low_sensitivity_summary(self):
        http = Mock()
        http.head.return_value = self.response(200)

        result = probe_health_url("https://system.example/healthz", http=http)

        self.assertEqual(result, {"status": "healthy", "message": "HTTP 200"})
        http.head.assert_called_once_with(
            "https://system.example/healthz",
            allow_redirects=False,
            timeout=(3, 5),
        )
        self.assertNotIn("response", result)

    def test_probe_falls_back_to_streaming_get_for_head_not_allowed(self):
        http = Mock()
        http.head.return_value = self.response(405)
        http.get.return_value = self.response(204)

        result = probe_health_url("https://system.example/healthz", http=http)

        self.assertEqual(result["status"], "healthy")
        http.get.assert_called_once_with(
            "https://system.example/healthz",
            headers={"Range": "bytes=0-0"},
            allow_redirects=False,
            stream=True,
            timeout=(3, 5),
        )

    def test_probe_hides_network_error_details(self):
        http = Mock()
        http.head.side_effect = requests.Timeout("secret host detail")

        result = probe_health_url("https://system.example/healthz", http=http)

        self.assertEqual(result, {"status": "unhealthy", "message": "请求失败或目标系统不可达"})
        self.assertNotIn("secret host detail", str(result))

    def test_probe_rejects_credentials_and_fragments(self):
        with self.assertRaises(ValueError):
            normalize_health_url("https://admin:secret@system.example/healthz")
        with self.assertRaises(ValueError):
            normalize_health_url("https://system.example/healthz#private")

    def test_probe_api_distinguishes_authorization_from_unavailable(self):
        http = Mock()
        http.head.return_value = self.response(401)

        result = probe_api_url("https://system.example/api", http=http)

        self.assertEqual(result, {"status": "unauthorized", "message": "HTTP 401"})


class SsoManagementSummaryTests(TestCase):
    def test_summary_aggregates_apps_and_redacts_audit_context(self):
        SsoAppLink.objects.create(
            name="已验证系统",
            system_code="verified-system",
            url="https://verified.example/",
            access_mode="internal",
            iam_target_system_id="internal:verified-system",
            release_state="sso",
            verification_status="verified",
            health_status="healthy",
            owner_name="负责人",
        )
        SsoAppLink.objects.create(
            name="建设中系统",
            system_code="building-system",
            url="https://building.example/",
            access_mode="link",
            release_state="building",
            verification_status="unverified",
            health_status="unhealthy",
        )
        AuthAuditLog.objects.create(
            provider="internal",
            action="issue_ticket",
            result="failure",
            error_code="AUTH_TICKET_INVALID",
            username="tester",
            target_system="verified-system",
            ip="10.0.0.1",
            detail={"ticket": "must-not-be-returned", "reason": "replay"},
        )

        summary = build_sso_management_summary()

        self.assertEqual(summary["overview"]["total"], 2)
        self.assertEqual(summary["overview"]["ready_for_sso"], 1)
        self.assertEqual(summary["overview"]["health_unhealthy"], 1)
        self.assertEqual(summary["audit_24h"]["failure"], 1)
        self.assertEqual(summary["recent_audits"][0]["target_system"], "verified-system")
        self.assertNotIn("ip", summary["recent_audits"][0])
        self.assertNotIn("detail", summary["recent_audits"][0])
        self.assertNotIn("must-not-be-returned", str(summary))

    def test_summary_includes_low_sensitivity_organization_governance(self):
        from iam_role_integration.models import IAMDeptMapping, IAMRoleMapping
        from dvadmin.system.models import Dept, Role

        role = Role.objects.create(name="门户测试角色", key="portal_test_role")
        dept = Dept.objects.create(name="门户测试部门")
        IAMRoleMapping.objects.create(
            iam_role_code="PORTAL_TEST_ROLE",
            iam_role_name="门户测试角色",
            local_role=role,
            auto_sync=True,
        )
        IAMDeptMapping.objects.create(
            iam_dept_code="PORTAL_TEST_DEPT",
            iam_dept_name="门户测试部门",
            local_dept=dept,
            auto_sync=True,
        )

        governance = build_organization_governance_summary()
        self.assertEqual(governance["status"], "ready")
        self.assertEqual(governance["role_mappings"]["active"], 1)
        self.assertEqual(governance["dept_mappings"]["active"], 1)
        self.assertNotIn("PORTAL_TEST_ROLE", str(governance))
        self.assertNotIn("门户测试部门", str(governance))


class SsoIntegrationSummaryTests(TestCase):
    def test_integration_summary_reuses_registry_and_explains_next_actions(self):
        ready_app = SsoAppLink.objects.create(
            name="已就绪内部系统",
            system_code="ready-internal",
            url="https://ready.example/",
            access_mode="internal",
            iam_target_system_id="internal:ready-internal",
            release_state="sso",
            verification_status="verified",
            health_check_url="https://ready.example/healthz",
            health_status="healthy",
            owner_name="系统负责人",
        )
        SsoAppCapability.objects.create(
            app=ready_app,
            code="ready.internal.query",
            name="查询已就绪系统",
            path="/api/ready/query",
            review_status="approved",
            is_enabled=True,
        )
        SsoAppLink.objects.create(
            name="待治理系统",
            system_code="pending-system",
            url="https://pending.example/",
            access_mode="internal",
            release_state="building",
            verification_status="unverified",
            health_check_url="",
        )

        payload = build_sso_integration_summary()

        self.assertEqual(payload["overview"]["total"], 2)
        ready = next(item for item in payload["items"] if item["system_code"] == "ready-internal")
        pending = next(item for item in payload["items"] if item["system_code"] == "pending-system")
        self.assertEqual(ready["stage"], "ready")
        self.assertTrue(ready["capabilities"]["sso"])
        self.assertEqual(ready["api_capabilities"]["registered"], 1)
        self.assertEqual(ready["api_capabilities"]["runtime_ready"], 1)
        self.assertEqual(ready["data_adapter_status"], "planned")
        self.assertEqual(pending["stage"], "building")
        self.assertIn("登记负责人", pending["next_actions"])
        self.assertIn("补充认证目标标识", pending["next_actions"])
        self.assertNotIn("ready.example", str(payload))
        self.assertNotIn("pending.example", str(payload))

    def test_integration_summary_endpoint_is_low_sensitivity(self):
        user = get_user_model().objects.create(username="integration-summary-admin", is_superuser=True, is_staff=True)
        client = APIClient()
        client.force_authenticate(user)
        response = client.get("/api/sso_app_links/integration-summary/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        self.assertIn("items", response.data["data"])
        self.assertNotIn("password", str(response.data).lower())

    @override_settings(
        INTERNAL_SSO_REQUIRE_TARGET_SECRET=True,
        INTERNAL_SSO_TARGETS={
            "aligned-system": {
                "landing": "https://aligned.example/sso-ticket",
                "introspect": "https://aligned.example/api/internal-sso/introspect/",
                "secret": "server-only-secret",
            },
            "unused-system": {
                "landing": "https://unused.example/sso-ticket",
                "introspect": "https://unused.example/api/internal-sso/introspect/",
                "secret": "unused-secret",
            },
        },
    )
    def test_target_alignment_reports_missing_and_unused_without_secrets(self):
        SsoAppLink.objects.create(
            name="对齐系统",
            system_code="aligned-app",
            url="https://aligned.example/",
            access_mode="internal",
            iam_target_system_id="internal:aligned-system",
        )
        SsoAppLink.objects.create(
            name="缺失配置系统",
            system_code="missing-app",
            url="https://missing.example/",
            access_mode="internal",
            iam_target_system_id="internal:missing-system",
        )

        payload = build_internal_sso_alignment()

        self.assertEqual(payload["status"], "mismatch")
        self.assertEqual(payload["matched_apps"], 1)
        self.assertEqual(payload["missing_apps"], 1)
        self.assertEqual(payload["unused_targets"], ["unused-system"])
        self.assertFalse(payload["sensitive_values_included"])
        self.assertNotIn("server-only-secret", str(payload))
        self.assertNotIn("aligned.example", str(payload))

    @override_settings(
        INTERNAL_SSO_REQUIRE_TARGET_SECRET=True,
        INTERNAL_SSO_TARGETS={
            "aligned-system": {
                "landing": "https://aligned.example/sso-ticket",
                "introspect": "https://aligned.example/api/internal-sso/introspect/",
                "secret": "server-only-secret",
            },
        },
    )
    def test_config_consistency_endpoint_returns_low_sensitivity_report(self):
        user = get_user_model().objects.create(username="consistency-admin", is_superuser=True, is_staff=True)
        client = APIClient()
        client.force_authenticate(user)
        SsoAppLink.objects.create(
            name="对齐系统",
            system_code="aligned-app",
            url="https://aligned.example/",
            access_mode="internal",
            iam_target_system_id="internal:aligned-system",
        )

        response = client.get("/api/sso_app_links/config-consistency/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        self.assertEqual(response.data["data"]["status"], "aligned")
        self.assertNotIn("server-only-secret", str(response.data))


class SsoRuntimeStatusTests(TestCase):
    @override_settings(
        CACHES={
            "default": {
                "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                "LOCATION": "sso-runtime-status-tests",
            }
        },
        INTERNAL_SSO_TARGETS={},
    )
    def test_runtime_status_is_low_sensitivity_and_waits_for_target(self):
        PortalPage.objects.create(name="测试首页", code="home", status=1)
        payload = build_sso_runtime_status()

        self.assertEqual(payload["overall"], "waiting_target")
        self.assertEqual(payload["checks"]["database"]["status"], "ok")
        self.assertEqual(payload["checks"]["cache"]["status"], "ok")
        self.assertEqual(payload["checks"]["migrations"]["status"], "ok")
        self.assertEqual(payload["checks"]["portal"]["status"], "ok")
        self.assertEqual(payload["checks"]["internal_sso"]["status"], "not_configured")
        self.assertFalse(payload["sensitive_values_included"])
        self.assertNotIn("REDIS_URL", str(payload))
        self.assertNotIn("password", str(payload).lower())

    @override_settings(
        CACHES={
            "default": {
                "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                "LOCATION": "sso-runtime-mismatch-tests",
            }
        },
        INTERNAL_SSO_TARGETS={"sys_registered": {"landing": "https://system.example/sso"}},
    )
    def test_runtime_status_detects_registry_and_target_mismatch(self):
        PortalPage.objects.create(name="测试首页", code="home", status=1)
        SsoAppLink.objects.create(
            name="未对齐系统",
            system_code="unmatched-system",
            url="https://system.example/",
            access_mode="internal",
            iam_target_system_id="internal:sys_missing",
        )

        payload = build_sso_runtime_status()
        internal = payload["checks"]["internal_sso"]

        self.assertEqual(payload["overall"], "blocked")
        self.assertEqual(internal["status"], "mismatch")
        self.assertEqual(internal["targets"], 1)
        self.assertEqual(internal["registered_apps"], 1)
        self.assertEqual(internal["missing_apps"], 1)
        self.assertEqual(internal["matched_apps"], 0)
        self.assertEqual(internal["unused_targets"], 1)
        self.assertNotIn("system.example", str(payload))


class SsoRuntimeStatusApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "sso-tests"
        self.user = get_user_model()(
            username="sso-runtime-admin",
            is_superuser=True,
            is_staff=True,
            is_active=True,
        )
        self.user.set_password("test-password")
        self.user.save()
        self.client.force_authenticate(self.user)
        PortalPage.objects.create(name="测试首页", code="home", status=1)

    @override_settings(
        CACHES={
            "default": {
                "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                "LOCATION": "sso-runtime-api-tests",
            }
        },
        INTERNAL_SSO_TARGETS={},
    )
    def test_runtime_status_endpoint_returns_low_sensitivity_payload(self):
        response = self.client.get("/api/sso_app_links/runtime-status/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        self.assertEqual(response.data["data"]["overall"], "waiting_target")
        self.assertFalse(response.data["data"]["sensitive_values_included"])


class SsoHealthCheckApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model()(
            username="sso-health-admin",
            is_superuser=True,
            is_staff=True,
            is_active=True,
        )
        self.user.set_password("test-password")
        self.user.save()
        self.client.force_authenticate(self.user)

    def test_missing_health_url_is_a_governance_result_not_an_api_error(self):
        link = SsoAppLink.objects.create(
            name="未登记健康地址的系统",
            url="https://system.example/",
            health_check_url="",
        )

        response = self.client.post(
            f"/api/sso_app_links/{link.id}/check-health/",
            HTTP_USER_AGENT="sso-tests",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        self.assertEqual(response.data["data"]["health_status"], "unknown")
        self.assertEqual(response.data["msg"], "未登记健康检查地址")

    @patch("sso_apps.views.probe_api_url")
    def test_api_check_only_uses_registered_api_url(self, probe):
        probe.return_value = {"status": "available", "message": "HTTP 200"}
        link = SsoAppLink.objects.create(
            name="API 检查系统",
            system_code="api-check",
            url="https://system.example/",
            api_base_url="https://system.example/api",
        )

        response = self.client.post(
            f"/api/sso_app_links/{link.id}/check-api/",
            {},
            format="json",
            HTTP_USER_AGENT="sso-tests",
        )

        link.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["api_status"], "available")
        self.assertEqual(link.last_api_message, "HTTP 200")
        probe.assert_called_once_with("https://system.example/api")

    def test_l0_validation_creates_low_sensitivity_record(self):
        link = SsoAppLink.objects.create(
            name="配置检查系统",
            system_code="config-check",
            url="https://system.example/",
            owner_name="负责人",
            owner_department="研发中心",
            health_check_url="https://system.example/healthz",
        )

        response = self.client.post(
            f"/api/sso_app_links/{link.id}/validate-registration/",
            {"level": "l0", "environment": "test"},
            format="json",
            HTTP_USER_AGENT="sso-tests",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        self.assertEqual(response.data["data"]["record"]["result"], "passed")
        self.assertEqual(SsoVerificationRecord.objects.filter(app=link).count(), 1)
        self.assertNotIn("secret", str(response.data).lower())

    def test_l2_passed_record_promotes_app_to_verified(self):
        link = SsoAppLink.objects.create(
            name="真实验收系统",
            system_code="real-check",
            url="https://system.example/",
        )

        response = self.client.post(
            f"/api/sso_app_links/{link.id}/record-verification/",
            {
                "level": "l2",
                "result": "passed",
                "environment": "production",
                "summary": "测试账号已完成真实用户登录验收",
            },
            format="json",
            HTTP_USER_AGENT="sso-tests",
        )

        link.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        self.assertEqual(link.verification_status, "verified")
        self.assertEqual(response.data["data"]["record"]["level"], "l2")

    def test_l2_test_pass_only_marks_app_as_testing(self):
        link = SsoAppLink.objects.create(
            name="测试环境验收系统",
            system_code="test-only-check",
            url="https://system.example/",
        )

        response = self.client.post(
            f"/api/sso_app_links/{link.id}/record-verification/",
            {
                "level": "l2",
                "result": "passed",
                "environment": "test",
                "summary": "测试环境账号完成登录验收",
            },
            format="json",
            HTTP_USER_AGENT="sso-tests",
        )

        link.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["data"]["promoted"], False)
        self.assertEqual(link.verification_status, "testing")

    def test_production_l2_failure_expires_and_downgrades_sso_release(self):
        link = SsoAppLink.objects.create(
            name="生产验收失败系统",
            system_code="production-failed",
            url="https://system.example/",
            access_mode="internal",
            iam_target_system_id="internal:production-failed",
            release_state="sso",
            verification_status="verified",
        )

        response = self.client.post(
            f"/api/sso_app_links/{link.id}/record-verification/",
            {
                "level": "l2",
                "result": "failed",
                "environment": "production",
                "summary": "生产测试账号无法完成目标系统换票",
            },
            format="json",
            HTTP_USER_AGENT="sso-tests",
        )

        link.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(link.verification_status, "expired")
        self.assertEqual(link.release_state, "link")
        self.assertTrue(response.data["data"]["release_downgraded"])

    def test_invalidate_verification_downgrades_sso_release(self):
        link = SsoAppLink.objects.create(
            name="主动撤销系统",
            system_code="invalidate-release",
            url="https://system.example/",
            access_mode="internal",
            iam_target_system_id="internal:invalidate-release",
            release_state="sso",
            verification_status="verified",
        )

        response = self.client.post(
            f"/api/sso_app_links/{link.id}/invalidate-verification/",
            {},
            format="json",
            HTTP_USER_AGENT="sso-tests",
        )

        link.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(link.verification_status, "expired")
        self.assertEqual(link.release_state, "link")
        self.assertTrue(response.data["data"]["release_downgraded"])

    def test_verification_records_can_filter_by_environment(self):
        link = SsoAppLink.objects.create(
            name="环境筛选系统",
            system_code="environment-filter",
            url="https://system.example/",
        )
        for environment in ("test", "production"):
            response = self.client.post(
                f"/api/sso_app_links/{link.id}/record-verification/",
                {
                    "level": "l3",
                    "result": "passed",
                    "environment": environment,
                    "summary": f"{environment} 运行治理记录",
                },
                format="json",
                HTTP_USER_AGENT="sso-tests",
            )
            self.assertEqual(response.status_code, 200)

        response = self.client.get(
            f"/api/sso_app_links/verification-records/?app_id={link.id}&environment=production",
            HTTP_USER_AGENT="sso-tests",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        self.assertEqual(len(response.data["data"]), 1)
        self.assertEqual(response.data["data"][0]["environment"], "production")

    def test_onboarding_pack_is_reusable_and_low_sensitivity(self):
        link = SsoAppLink.objects.create(
            name="契约包系统",
            system_code="onboarding-pack",
            url="https://system.example/",
            access_mode="internal",
            iam_target_system_id="internal:sys_pack",
            owner_name="负责人",
            owner_department="研发中心",
            health_check_url="https://system.example/healthz",
        )

        response = self.client.get(
            f"/api/sso_app_links/{link.id}/onboarding-pack/",
            HTTP_USER_AGENT="sso-tests",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        pack = response.data["data"]
        self.assertEqual(pack["contract_version"], "sso-onboarding-v1")
        self.assertEqual(pack["system"]["target"], "sys_pack")
        self.assertEqual(pack["route"]["portal_launch"], "internal-jump")
        self.assertFalse(pack["security"]["sensitive_values_included"])
        self.assertFalse(pack["internal_target"]["secret_configured"])
        self.assertEqual(pack["data_adapter"]["contract_version"], "sso-data-adapter-v1")
        self.assertFalse(pack["data_adapter"]["enabled"])
        self.assertTrue(pack["data_adapter"]["security"]["server_side_only"])
        self.assertNotIn("system.example", str(pack["data_adapter"]))
        self.assertNotIn("sys_pack-secret", str(pack))
        self.assertEqual(pack["configuration"]["required_env_vars"], ["DMS_SSO_ONBOARDING_PACK_SECRET"])
        self.assertEqual(pack["configuration_alignment"]["status"], "missing")

    def test_data_adapter_contract_endpoint_is_planned_and_low_sensitivity(self):
        link = SsoAppLink.objects.create(
            name="数据摘要契约系统",
            system_code="data-adapter-contract",
            url="https://adapter.example/",
        )

        response = self.client.get(
            f"/api/sso_app_links/{link.id}/data-adapter-contract/",
            HTTP_USER_AGENT="sso-tests",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        contract = response.data["data"]
        self.assertEqual(contract["status"], "planned")
        self.assertFalse(contract["enabled"])
        self.assertFalse(contract["security"]["sensitive_values_included"])
        self.assertNotIn("adapter.example", str(contract))
        self.assertEqual(contract, build_data_adapter_contract(link))


class SsoCapabilityRegistryTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "sso-tests"
        self.user = get_user_model()(
            username="capability-admin",
            is_superuser=True,
            is_staff=True,
            is_active=True,
        )
        self.user.set_password("test-password")
        self.user.save()
        self.client.force_authenticate(self.user)
        self.app = SsoAppLink.objects.create(
            name="耗材系统",
            system_code="material-system",
            url="https://material.example/",
            api_base_url="https://material.example/api",
        )

    def capability_payload(self, **overrides):
        payload = {
            "app": self.app.id,
            "code": "material.inventory.search",
            "name": "查询耗材库存",
            "description": "按名称和规格查询可用库存",
            "method": "GET",
            "path": "/api/materials/inventory",
            "operation": "read",
            "risk_level": "low",
            "requires_confirmation": False,
            "permission_code": "material.inventory.read",
            "timeout_seconds": 10,
            "idempotency_required": False,
            "audit_required": True,
            "input_schema": {"keyword": {"type": "string"}},
            "output_schema": {"items": {"type": "array"}},
            "version": "v1",
        }
        payload.update(overrides)
        return payload

    def test_serializer_rejects_absolute_path_and_sensitive_schema(self):
        absolute = SsoAppCapabilityCreateUpdateSerializer(data=self.capability_payload(path="https://evil.example/api"))
        sensitive = SsoAppCapabilityCreateUpdateSerializer(
            data=self.capability_payload(input_schema={"authorization": {"type": "string"}})
        )

        self.assertFalse(absolute.is_valid())
        self.assertFalse(sensitive.is_valid())
        self.assertTrue(absolute.errors)
        self.assertTrue(sensitive.errors)

    def test_action_requires_confirmation_and_audit(self):
        serializer = SsoAppCapabilityCreateUpdateSerializer(
            data=self.capability_payload(
                code="material.request.create",
                name="创建耗材申请",
                method="POST",
                path="/api/materials/requests",
                operation="action",
                risk_level="confirm",
                requires_confirmation=False,
            )
        )

        self.assertFalse(serializer.is_valid())
        self.assertTrue(serializer.errors)

    def test_capability_scope_limits_catalog_to_role(self):
        allowed_role = Role.objects.create(name="耗材查询角色", key="material_query_role")
        allowed_user = get_user_model().objects.create(
            username="material-query-user",
            name="耗材查询用户",
            is_active=True,
        )
        allowed_user.role.add(allowed_role)
        denied_user = get_user_model().objects.create(
            username="material-denied-user",
            name="无权限用户",
            is_active=True,
        )
        capability = SsoAppCapability.objects.create(
            app=self.app,
            code="material.inventory.role-scoped",
            name="按角色查询耗材库存",
            path="/api/materials/inventory",
            access_scope="role",
            review_status="approved",
            is_enabled=True,
        )
        capability.target_role.add(allowed_role)

        self.assertTrue(visible_sso_capabilities(SsoAppCapability.objects.all(), allowed_user).filter(id=capability.id).exists())
        self.assertFalse(visible_sso_capabilities(SsoAppCapability.objects.all(), denied_user).filter(id=capability.id).exists())
        allowed_routes = build_assistant_route_catalog(allowed_user, limit=500)
        denied_routes = build_assistant_route_catalog(denied_user, limit=500)
        self.assertTrue(any(item["code"] == "subsystem.api.material.inventory.role-scoped" for item in allowed_routes["routes"]))
        self.assertFalse(any(item["code"] == "subsystem.api.material.inventory.role-scoped" for item in denied_routes["routes"]))

    def test_review_flow_and_runtime_catalog_only_exposes_enabled_approved(self):
        response = self.client.post(
            "/api/sso_capabilities/",
            self.capability_payload(),
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        capability_id = response.data["data"]["id"]

        self.assertEqual(
            self.client.post(f"/api/sso_capabilities/{capability_id}/submit-review/").status_code,
            200,
        )
        self.assertEqual(
            self.client.post(f"/api/sso_capabilities/{capability_id}/approve/", {"review_note": "通过"}, format="json").status_code,
            200,
        )
        catalog_before_enable = self.client.get("/api/sso_capabilities/catalog/")
        self.assertEqual(catalog_before_enable.status_code, 200)
        self.assertEqual(catalog_before_enable.data["data"]["items"], [])

        self.assertEqual(
            self.client.post(f"/api/sso_capabilities/{capability_id}/enable/").status_code,
            200,
        )
        catalog = self.client.get("/api/sso_capabilities/catalog/")
        self.assertEqual(catalog.status_code, 200)
        self.assertTrue(catalog.data["data"]["execution_enabled"] is False)
        self.assertEqual(catalog.data["data"]["items"][0]["code"], "material.inventory.search")
        self.assertNotIn("material.example", str(catalog.data))

    def test_editing_runtime_capability_returns_it_to_draft_and_disables_it(self):
        payload = self.capability_payload()
        payload["app"] = self.app
        capability = SsoAppCapability.objects.create(
            **payload,
            review_status="approved",
            is_enabled=True,
        )

        response = self.client.put(
            f"/api/sso_capabilities/{capability.id}/",
            self.capability_payload(name="查询当前耗材库存"),
            format="json",
        )

        capability.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(capability.review_status, "draft")
        self.assertFalse(capability.is_enabled)

    @override_settings(
        SUBSYSTEM_API_ALLOWED_HOSTS=("material.example",),
        SUBSYSTEM_API_TOKENS={"material-system": "server-only-token"},
        SUBSYSTEM_API_REQUIRE_HTTPS=True,
        SUBSYSTEM_API_TIMEOUT_SECONDS=15,
    )
    @patch("sso_apps.capability_executor.requests.get")
    def test_approved_readonly_capability_is_executable_and_redacts_response(self, request_get):
        self.app.api_base_url = "https://material.example/api"
        self.app.api_status = "available"
        self.app.save(update_fields=["api_base_url", "api_status", "update_datetime"])
        capability = SsoAppCapability.objects.create(
            app=self.app,
            code="material.inventory.search",
            name="查询耗材库存",
            path="/api/materials/inventory",
            input_schema={"keyword": {"type": "string"}},
            output_schema={"items": {"type": "array"}},
            review_status="approved",
            is_enabled=True,
        )
        response = Mock(status_code=200, content=b"{}", text="")
        response.json.return_value = {
            "items": [{"name": "桌面台笔", "quantity": 10}],
            "access_token": "must-not-leak",
        }
        request_get.return_value = response

        result = call_readonly_capability(
            self.user,
            capability.code,
            {"keyword": "桌面台笔"},
            request_id="request-subsystem-1",
            trace_id="trace-subsystem-1",
        )

        self.assertEqual(result["status_code"], 200)
        self.assertEqual(result["data"]["items"][0]["quantity"], 10)
        self.assertEqual(result["data"]["access_token"], "[redacted]")
        request_get.assert_called_once()
        call = request_get.call_args
        self.assertEqual(call.args[0], "https://material.example/api/materials/inventory")
        self.assertEqual(call.kwargs["params"], {"keyword": "桌面台笔"})
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer server-only-token")
        self.assertEqual(call.kwargs["headers"]["X-Request-ID"], "request-subsystem-1")
        self.assertEqual(call.kwargs["headers"]["X-Trace-ID"], "trace-subsystem-1")
        self.assertFalse(call.kwargs["allow_redirects"])
        invocation = SsoAppCapabilityInvocation.objects.get(invocation_id=result["invocation_id"])
        self.assertEqual(invocation.status, "completed")
        self.assertEqual(invocation.request_id, "request-subsystem-1")
        self.assertEqual(invocation.trace_id, "trace-subsystem-1")
        self.assertEqual(invocation.result["items_count"], 1)
        self.assertNotIn("must-not-leak", str(invocation.result))

        history = self.client.get("/api/sso_capabilities/invocations/?status=completed")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.data["data"]["count"], 1)
        self.assertEqual(history.data["data"]["items"][0]["capability_code"], capability.code)

    @override_settings(SUBSYSTEM_API_ALLOWED_HOSTS=("material.example",))
    @patch("sso_apps.capability_executor.requests.get")
    def test_admin_probe_endpoint_executes_and_marks_admin_source(self, request_get):
        self.app.api_base_url = "https://material.example/api"
        self.app.api_status = "available"
        self.app.save(update_fields=["api_base_url", "api_status", "update_datetime"])
        capability = SsoAppCapability.objects.create(
            app=self.app,
            code="material.inventory.search",
            name="查询耗材库存",
            path="/api/materials/inventory",
            input_schema={"keyword": {"type": "string"}},
            review_status="approved",
            is_enabled=True,
        )
        response = Mock(status_code=200, content=b"{}", text="")
        response.json.return_value = {"items": [{"name": "桌面台笔", "quantity": 10}]}
        request_get.return_value = response

        result = self.client.post(
            f"/api/sso_capabilities/{capability.id}/probe/",
            {"arguments": {"keyword": "桌面台笔"}},
            format="json",
            HTTP_X_REQUEST_ID="admin-probe-1",
        )

        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data["data"]["result"]["data"]["items"][0]["quantity"], 10)
        invocation = SsoAppCapabilityInvocation.objects.get(invocation_id=result.data["data"]["result"]["invocation_id"])
        self.assertEqual(invocation.source, "admin_probe")
        self.assertEqual(invocation.request_id, "admin-probe-1")

    def test_admin_probe_endpoint_rejects_write_capability(self):
        capability = SsoAppCapability.objects.create(
            app=self.app,
            code="material.request.create",
            name="创建耗材申请",
            method="POST",
            operation="action",
            path="/api/materials/requests",
            review_status="approved",
            is_enabled=True,
        )

        response = self.client.post(
            f"/api/sso_capabilities/{capability.id}/probe/",
            {"arguments": {}},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("GET 只读", response.data["msg"])

    @override_settings(SUBSYSTEM_API_ALLOWED_HOSTS=("other.example",))
    def test_readonly_capability_rejects_host_outside_server_allowlist(self):
        self.app.api_base_url = "https://material.example"
        self.app.api_status = "available"
        self.app.save(update_fields=["api_base_url", "api_status", "update_datetime"])
        SsoAppCapability.objects.create(
            app=self.app,
            code="material.inventory.search",
            name="查询耗材库存",
            path="/api/materials/inventory",
            review_status="approved",
            is_enabled=True,
        )

        with self.assertRaises(SubsystemApiError) as captured:
            call_readonly_capability(self.user, "material.inventory.search", {})

        self.assertEqual(captured.exception.code, "SUBSYSTEM_API_HOST_DENIED")
        invocation = SsoAppCapabilityInvocation.objects.get(capability__code="material.inventory.search")
        self.assertEqual(invocation.status, "failed")

    @override_settings(SUBSYSTEM_API_ALLOWED_HOSTS=("material.example",))
    def test_readonly_capability_rejects_unregistered_query_parameters(self):
        self.app.api_base_url = "https://material.example"
        self.app.api_status = "available"
        self.app.save(update_fields=["api_base_url", "api_status", "update_datetime"])
        SsoAppCapability.objects.create(
            app=self.app,
            code="material.inventory.search",
            name="查询耗材库存",
            path="/api/materials/inventory",
            input_schema={"keyword": {"type": "string"}},
            review_status="approved",
            is_enabled=True,
        )

        with self.assertRaises(SubsystemApiError) as captured:
            call_readonly_capability(self.user, "material.inventory.search", {"keyword": "桌面台笔", "page": 1})

        self.assertEqual(captured.exception.code, "SUBSYSTEM_API_INPUT_INVALID")

    def test_stale_subsystem_api_invocation_is_reclaimed(self):
        capability = SsoAppCapability.objects.create(
            app=self.app,
            code="material.inventory.search",
            name="查询耗材库存",
            path="/api/materials/inventory",
            review_status="approved",
            is_enabled=True,
        )
        invocation = SsoAppCapabilityInvocation.objects.create(
            capability=capability,
            actor=self.user,
            creator=self.user,
            status="running",
            started_at=timezone.now() - timedelta(minutes=30),
        )

        cleaned = cleanup_stale_subsystem_api_invocations(stale_seconds=60)

        invocation.refresh_from_db()
        self.assertEqual(cleaned, 1)
        self.assertEqual(invocation.status, "timeout")
        self.assertEqual(invocation.error_code, "SUBSYSTEM_API_AUDIT_STALE")

    def test_approved_capability_is_discoverable_as_a_user_scoped_assistant_route(self):
        self.app.api_status = "available"
        self.app.save(update_fields=["api_status", "update_datetime"])
        capability = SsoAppCapability.objects.create(
            app=self.app,
            code="material.inventory.search",
            name="查询耗材库存",
            description="按名称查询耗材库存",
            path="/api/materials/inventory",
            input_schema={"keyword": {"type": "string"}},
            review_status="approved",
            is_enabled=True,
        )

        catalog = build_assistant_route_catalog(self.user, limit=500)
        route = next(item for item in catalog["routes"] if item.get("code") == f"subsystem.api.{capability.code}")
        validation = validate_assistant_route_request(self.user, route["code"], policy={"decision": "allow"})

        self.assertEqual(catalog["summary"]["subsystem_api"], 1)
        self.assertEqual(route["intent"], "subsystem_api_query")
        self.assertEqual(route["executor_type"], "subsystem_api")
        self.assertTrue(validation["accepted"])
        self.assertEqual(find_readonly_subsystem_api_route(self.user, route["code"])[1].id, capability.id)
