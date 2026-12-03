"""内部 SSO 票据协议测试：目标绑定、一次性消费和并发消费保护。"""

import json
import time
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from django.core.cache import cache
from django.core.management import call_command, CommandError
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from dvadmin.system.auth_audit import record_auth_audit
from dvadmin.system.models import AuthAuditLog

from .client import InternalSsoClient
from .contract import build_contract_document
from .launch_context import normalize_launch_context
from .protocol import build_authorize_url, sign_target_bound
from .services import build_ticket_redirect, exchange_with_target, introspect, issue_ticket, sign, verify_signature
from sso_apps.models import SsoAppLink


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "internal-sso-tests",
        }
    },
    INTERNAL_SSO_SHARED_SECRET="legacy-shared-secret",
    INTERNAL_SSO_REQUIRE_TARGET_SECRET=True,
    INTERNAL_SSO_TARGETS={
        "sys_x": {
            "landing": "https://system-x.example/sso-ticket",
            "introspect": "https://system-x.example/api/sso-ticket/introspect/",
            "secret": "sys-x-secret",
        },
        "sys_y": {
            "landing": "https://system-y.example/sso-ticket",
            "introspect": "https://system-y.example/api/sso-ticket/introspect/",
            "secret": "sys-y-secret",
        },
    },
)
class InternalSsoServiceTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = SimpleNamespace(
            id=7,
            username="tester",
            name="测试用户",
            first_name="100001",
            email="tester@example.com",
            mobile="13800000000",
            dept=None,
        )

    def test_ticket_is_bound_to_target_and_consumed_once(self):
        ticket = issue_ticket(self.user, "sys_x")
        ts = int(time.time())
        signature = sign(ticket, ts, "sys_x")

        ok, payload = introspect(ticket, ts, signature, "sys_x")

        self.assertTrue(ok)
        self.assertEqual(payload["target"], "sys_x")
        self.assertEqual(payload["issuer"], "dms")

        replay_ok, replay_error = introspect(ticket, ts, signature, "sys_x")
        self.assertFalse(replay_ok)
        self.assertIn("无效", replay_error)

    def test_wrong_target_cannot_consume_ticket(self):
        ticket = issue_ticket(self.user, "sys_x")
        ts = int(time.time())
        signature = sign(ticket, ts, "sys_x")

        ok, error = introspect(ticket, ts, signature, "sys_y")

        self.assertFalse(ok)
        self.assertIn("目标系统", error)

    def test_wrong_secret_cannot_consume_ticket(self):
        ticket = issue_ticket(self.user, "sys_x")
        ts = int(time.time())
        signature = sign(ticket, ts, "sys_y")

        ok, error = introspect(ticket, ts, signature, "sys_x")

        self.assertFalse(ok)
        self.assertIn("签名", error)

    def test_timestamp_outside_skew_and_malformed_timestamp_are_rejected(self):
        ticket = issue_ticket(self.user, "sys_x")
        now = int(time.time())
        signature = sign(ticket, now - 301, "sys_x")

        self.assertFalse(verify_signature(ticket, now - 301, signature, "sys_x"))
        self.assertFalse(verify_signature(ticket, now + 301, sign(ticket, now + 301, "sys_x"), "sys_x"))
        self.assertFalse(verify_signature(ticket, "not-a-timestamp", signature, "sys_x"))

    @patch("internal_sso.client.requests.post")
    def test_exchange_contract_sends_target_bound_signature(self, post):
        response = Mock()
        response.json.return_value = {
            "code": 2000,
            "data": {
                "username": "peer-user",
                "name": "兄弟系统用户",
                "work_no": "100002",
            },
        }
        response.raise_for_status.return_value = None
        post.return_value = response

        ok, identity = exchange_with_target("sys_x", "peer-ticket")

        self.assertTrue(ok)
        self.assertEqual(identity["work_no"], "100002")
        request = post.call_args.kwargs
        self.assertEqual(
            post.call_args.args[0],
            "https://system-x.example/api/sso-ticket/introspect/",
        )
        self.assertEqual(request["json"]["target"], "sys_x")
        self.assertEqual(
            request["json"]["sig"],
            sign("peer-ticket", request["json"]["ts"], "sys_x"),
        )

    @patch("internal_sso.client.requests.post")
    def test_exchange_rejects_non_success_contract(self, post):
        response = Mock()
        response.json.return_value = {"code": 4001, "msg": "票据已使用"}
        response.raise_for_status.return_value = None
        post.return_value = response

        ok, error = exchange_with_target("sys_x", "peer-ticket")

        self.assertFalse(ok)
        self.assertEqual(error, "票据已使用")

    def test_target_check_command_passes_ready_target(self):
        output = StringIO()

        call_command("check_internal_sso_targets", target="sys_x", strict=True, stdout=output)

        self.assertIn("[OK] sys_x", output.getvalue())
        self.assertIn("检查通过", output.getvalue())

    @override_settings(
        INTERNAL_SSO_REQUIRE_TARGET_SECRET=True,
        INTERNAL_SSO_TARGETS={
            "sys_missing_secret": {
                "landing": "https://system.example/sso-ticket",
                "introspect": "https://system.example/api/sso-ticket/introspect/",
            }
        },
    )
    def test_target_check_command_fails_strict_without_secret(self):
        with self.assertRaises(CommandError):
            call_command("check_internal_sso_targets", strict=True, stdout=StringIO())

    def test_auth_audit_drops_sensitive_detail_keys(self):
        record_auth_audit(
            None,
            provider="internal",
            action="issue_ticket",
            result="failure",
            error_code="AUTH_TICKET_INVALID",
            target_system="sys_x",
            detail={"ticket": "must-not-be-stored", "sig": "must-not-be-stored", "reason": "replay"},
        )

        audit = AuthAuditLog.objects.get(action="issue_ticket")
        self.assertEqual(audit.error_code, "AUTH_TICKET_INVALID")
        self.assertEqual(audit.detail, {"reason": "replay"})
        self.assertNotIn("must-not-be-stored", str(audit.detail))

    def test_local_runtime_check_has_machine_readable_output(self):
        output = StringIO()

        call_command("check_local_runtime", json=True, stdout=output)

        report = json.loads(output.getvalue())
        self.assertEqual(report["database"]["status"], "ok")
        self.assertEqual(report["cache"]["status"], "ok")
        self.assertEqual(report["status"], "warning")

    def test_reusable_client_builds_target_bound_payload(self):
        client = InternalSsoClient(
            "https://dms.example/api/internal-sso/introspect/",
            "sys_x",
            "sys-x-secret",
        )

        payload = client.build_payload("ticket-value", timestamp=1700000000)

        self.assertEqual(payload["target"], "sys_x")
        self.assertEqual(payload["ticket"], "ticket-value")
        self.assertEqual(
            payload["sig"],
            sign_target_bound("ticket-value", "sys_x", 1700000000, "sys-x-secret"),
        )
        self.assertNotIn("sys-x-secret", str(payload))

    @patch("internal_sso.client.requests.post")
    def test_reusable_client_forwards_state_to_introspection(self, post):
        post.return_value.json.return_value = {"code": 2000, "data": {"username": "staff"}}
        state = "s" * 43
        client = InternalSsoClient("https://dms.example/api/internal-sso/introspect/", "sys_x", "sys-x-secret")
        ok, _ = client.exchange_ticket("ticket", state=state)
        self.assertTrue(ok)
        self.assertEqual(post.call_args.kwargs["json"]["state"], state)
        self.assertFalse(client.exchange_ticket("ticket", state="short")[0])
        self.assertEqual(post.call_count, 1)

    def test_standalone_url_builders_preserve_registered_query_and_hash_routes(self):
        state = "s" * 43
        url = build_authorize_url("https://dms.example/portal/", "sys_x", state)
        self.assertEqual(url, f"https://dms.example/portal/#/internal-authorize?target=sys_x&state={state}")
        with self.assertRaises(ValueError):
            build_authorize_url("https://dms.example/?extra=1", "sys_x", state)
        callback = build_ticket_redirect("https://sys.example/app?theme=blue#/sso-ticket?from=entry", "new-ticket", state)
        self.assertEqual(callback, f"https://sys.example/app?theme=blue#/sso-ticket?from=entry&ticket=new-ticket&state={state}")

    @patch("internal_sso.client.requests.post")
    def test_reusable_client_rejects_identity_without_account(self, post):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"code": 2000, "data": {"name": "没有账号字段"}}
        post.return_value = response

        ok, error = InternalSsoClient(
            "https://dms.example/api/internal-sso/introspect/",
            "sys_x",
            "sys-x-secret",
        ).exchange_ticket("ticket-value")

        self.assertFalse(ok)
        self.assertIn("工号或账号", error)

    def test_launch_context_is_non_sensitive_and_target_bound(self):
        context = normalize_launch_context(
            "sys_x",
            {
                "source": "dms-portal",
                "target": "sys_x",
                "scene": "todo-detail",
                "return_url": "/home?tab=todo",
                "correlation_id": "req-20261109-001",
                "ticket": "must-not-pass",
            },
        )

        self.assertEqual(context["target"], "sys_x")
        self.assertEqual(context["scene"], "todo-detail")
        self.assertNotIn("ticket", context)

        numeric_correlation = normalize_launch_context(
            "sys_x", {"correlation_id": "7f3a9c2e-001"}
        )
        self.assertEqual(numeric_correlation["correlation_id"], "7f3a9c2e-001")

    def test_launch_context_rejects_external_return_url_or_wrong_target(self):
        with self.assertRaises(ValueError):
            normalize_launch_context("sys_x", {"return_url": "https://evil.example"})
        with self.assertRaises(ValueError):
            normalize_launch_context("sys_x", {"target": "sys_y"})

    def test_cross_language_contract_fixture_is_stable(self):
        document = build_contract_document()
        fixture = document["fixture"]

        self.assertEqual(document["contract_version"], "internal-sso-v1")
        self.assertEqual(document["signature"]["message"], "target|ticket|ts")
        self.assertEqual(fixture["expected_payload"]["target"], "sys_x")
        self.assertEqual(
            fixture["expected_payload"]["sig"],
            "c336c5924f2519e433a4c7661cd0bda3aff1eded1b7d030aaedc308b0b8b87f7",
        )
        self.assertNotIn("INTERNAL_SSO_TARGETS", str(document))

    def test_contract_command_outputs_machine_readable_fixture(self):
        output = StringIO()

        call_command("export_internal_sso_contract", stdout=output)

        document = json.loads(output.getvalue())
        self.assertEqual(document["contract_version"], "internal-sso-v1")
        self.assertTrue(document["lifetime"]["single_use"])


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "internal-sso-launch-tests",
        }
    },
    INTERNAL_SSO_SHARED_SECRET="legacy-shared-secret",
    INTERNAL_SSO_REQUIRE_TARGET_SECRET=True,
    INTERNAL_SSO_TARGETS={
        "sys_x": {
            "landing": "https://system-x.example/sso-ticket",
            "introspect": "https://system-x.example/api/sso-ticket/introspect/",
            "secret": "sys-x-secret",
            "standalone_enabled": True,
        },
    },
)
class InternalSsoLaunchApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model()(
            username="internal-launch-user",
            name="内部跳转用户",
            is_superuser=True,
            is_staff=True,
            is_active=True,
        )
        self.user.set_password("test-password")
        self.user.save()
        self.client.force_authenticate(self.user)

    def post_issue_ticket(self, target="sys_x"):
        return self.client.post(
            "/api/internal-sso/issue-ticket/",
            {
                "target": target,
                "launch_context": {
                    "source": "dms-portal",
                    "target": target,
                    "scene": "portal-app",
                    "return_url": "/home",
                },
            },
            format="json",
            HTTP_USER_AGENT="sso-tests",
        )

    def redeem(self, issue_response, **extra):
        ticket = parse_qs(urlsplit(issue_response.data["data"]["url"]).query)["ticket"][0]
        timestamp = int(time.time())
        return APIClient().post(
            "/api/internal-sso/introspect/",
            {"ticket": ticket, "target": "sys_x", "ts": timestamp, "sig": sign(ticket, timestamp, "sys_x"), **extra},
            format="json",
        )

    def test_issue_ticket_requires_registered_visible_app(self):
        response = self.post_issue_ticket()

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error_code"], "AUTH_INTERNAL_TARGET_NOT_REGISTERED")

    def test_issue_ticket_follows_registered_app_release_gate(self):
        app = SsoAppLink.objects.create(
            name="内部试验系统",
            system_code="sys-x",
            url="https://system-x.example/",
            access_mode="internal",
            iam_target_system_id="internal:sys_x",
            release_state="sso",
            verification_status="unverified",
        )
        blocked = self.post_issue_ticket()
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(blocked.data["error_code"], "AUTH_INTERNAL_TARGET_NOT_READY")

        app.verification_status = "verified"
        app.save(update_fields=["verification_status"])
        allowed = self.post_issue_ticket()
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.data["code"], 2000)
        accepted = self.redeem(allowed)
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.data["data"]["user_id"], self.user.pk)
        self.assertEqual(self.redeem(allowed).status_code, 401)

    def test_downgrade_and_disable_revoke_previously_issued_tickets(self):
        app = SsoAppLink.objects.create(
            name="内部试验系统",
            system_code="sys-x",
            url="https://system-x.example/",
            access_mode="internal",
            iam_target_system_id="internal:sys_x",
            release_state="sso",
            verification_status="verified",
        )
        for change in ({"release_state": "link", "verification_status": "expired"}, {"is_enabled": False}):
            with self.subTest(change=change):
                SsoAppLink.objects.filter(pk=app.pk).update(
                    is_enabled=True, release_state="sso", verification_status="verified"
                )
                issued = self.post_issue_ticket()
                self.assertEqual(issued.status_code, 200)
                SsoAppLink.objects.filter(pk=app.pk).update(**change)
                blocked = self.post_issue_ticket()
                self.assertEqual(blocked.status_code, 400)
                self.assertEqual(
                    blocked.data["error_code"],
                    "AUTH_INTERNAL_TARGET_NOT_READY" if "release_state" in change else "AUTH_INTERNAL_TARGET_NOT_REGISTERED",
                )
                rejected = self.redeem(issued)
                self.assertEqual(rejected.status_code, 401)
                self.assertEqual(rejected.data["error_code"], "AUTH_INTERNAL_TARGET_NOT_READY")

    def create_standalone_app(self):
        return SsoAppLink.objects.create(
            name="独立入口系统", system_code="standalone-x", url="https://system-x.example/",
            access_mode="internal", iam_target_system_id="internal:sys_x",
            release_state="sso", verification_status="verified",
        )

    def authorize(self, state, **extra):
        return self.client.post(
            "/api/internal-sso/authorize/",
            {"target": "sys_x", "state": state, **extra},
            format="json",
        )

    def test_independent_entry_binds_state_and_uses_registered_callback(self):
        self.create_standalone_app()
        self.user.is_superuser = False
        self.user.save(update_fields=["is_superuser"])
        state = "s" * 43
        response = self.authorize(state, redirect_uri="https://unregistered.example/callback")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        callback = urlsplit(response.data["data"]["url"])
        self.assertEqual((callback.netloc, callback.path), ("system-x.example", "/sso-ticket"))
        self.assertEqual(parse_qs(callback.query)["state"], [state])
        audit = AuthAuditLog.objects.get(action="issue_ticket", result="success")
        self.assertEqual(audit.detail["scene"], "standalone-entry")
        self.assertNotIn(state, str(audit.detail))
        for wrong in ({}, {"state": "x" * 43}, {"state": ["s" * 43]}):
            self.assertEqual(self.redeem(response, **wrong).status_code, 401)
        redeemed = self.redeem(response, state=state)
        self.assertEqual(redeemed.status_code, 200)
        self.assertNotIn("state", redeemed.data["data"])
        self.assertEqual(self.redeem(response, state=state).status_code, 401)

    def test_independent_entry_requires_login_state_and_visible_release(self):
        app = self.create_standalone_app()
        state = "s" * 43
        anonymous = APIClient().post("/api/internal-sso/authorize/", {"target": "sys_x", "state": state}, format="json")
        self.assertNotEqual(anonymous.data["code"], 2000)
        self.assertIsNone(anonymous.data["data"])
        self.assertEqual(self.authorize("short").data["error_code"], "AUTH_INTERNAL_STATE_INVALID")
        app.scope_type = 1
        app.save(update_fields=["scope_type"])
        self.user.is_superuser = False
        self.user.save(update_fields=["is_superuser"])
        self.assertEqual(self.authorize(state).data["error_code"], "AUTH_INTERNAL_TARGET_NOT_REGISTERED")
        app.scope_type = 3
        app.release_state = "link"
        app.save(update_fields=["scope_type", "release_state"])
        self.assertEqual(self.authorize(state).data["error_code"], "AUTH_INTERNAL_TARGET_NOT_READY")

    def test_independent_entry_requires_opt_in_and_own_secret(self):
        self.create_standalone_app()
        landing = "https://system-x.example/sso-ticket"
        for entry in (
            {"landing": landing, "secret": "sys-x-secret"},
            {"landing": landing, "standalone_enabled": True},
        ):
            with self.settings(INTERNAL_SSO_TARGETS={"sys_x": entry}, INTERNAL_SSO_REQUIRE_TARGET_SECRET=False):
                denied = self.authorize("s" * 43)
                self.assertEqual(denied.data["error_code"], "AUTH_INTERNAL_STANDALONE_DISABLED")
                self.assertEqual(self.post_issue_ticket().status_code, 200)


class InternalSsoMalformedInputTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model()(
            username="internal-malformed-input-user",
            name="内部输入测试用户",
            is_superuser=True,
            is_staff=True,
            is_active=True,
        )
        self.user.set_password("test-password")
        self.user.save()
        self.client.force_authenticate(self.user)

    def test_issue_ticket_rejects_non_string_target_without_server_error(self):
        response = self.client.post(
            "/api/internal-sso/issue-ticket/",
            {"target": {"unexpected": "object"}},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error_code"], "AUTH_INTERNAL_TARGET_REQUIRED")

    def test_introspect_rejects_non_string_protocol_fields_without_server_error(self):
        response = self.client.post(
            "/api/internal-sso/introspect/",
            {"ticket": ["ticket"], "target": {"name": "sys_x"}, "sig": 123, "ts": int(time.time())},
            format="json",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["error_code"], "AUTH_TICKET_INVALID")

    def test_ticket_exchange_rejects_non_string_ticket_without_server_error(self):
        response = self.client.post(
            "/api/internal-sso/sso-ticket-exchange/",
            {"ticket": ["ticket"], "target": "sys_x"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error_code"], "AUTH_TICKET_REQUIRED")
