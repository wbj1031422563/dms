from dataclasses import dataclass
from unittest.mock import patch

from django.test import SimpleTestCase
from django.test import TestCase
from django.test import override_settings
from rest_framework.test import APIClient

from .coordinator import AuthCoordinator
from .configuration import build_auth_config
from .errors import (
    AUTH_BAD_CREDENTIALS,
    AUTH_FEATURE_DISABLED,
    AUTH_LOGOUT_FAILED,
    AUTH_PARAM_MISSING,
    AUTH_PROVIDER_DISABLED,
    AUTH_PROVIDER_NOT_ALLOWED,
    AUTH_PROVIDER_NOT_FOUND,
    AUTH_SESSION_LEGACY_REQUIRED,
    AUTH_USER_NOT_FOUND,
)
from .providers.base import AuthContext, AuthResult, Identity
from .providers.iam import IamRestProvider
from .providers.local import LocalProvider
from .providers.oa import OaBrokerProvider
from .registry import ProviderRegistry
from .runtime import build_default_registry
from dvadmin.system.models import AuthAuditLog, Users


@dataclass
class FakeProvider:
    name: str = "fake"
    enabled: bool = True
    capabilities: tuple[str, ...] = ("password", "logout")

    def authenticate(self, credentials, context):
        if credentials.get("username") != "alice":
            return AuthResult.failure(
                AUTH_BAD_CREDENTIALS,
                provider=self.name,
                raw_error="upstream detail must not leak",
                correlation_id=context.correlation_id,
            )
        return AuthResult.success(
            Identity(
                source=self.name,
                subject="subject-1",
                username="alice",
                display_name="Alice",
                attrs={"upstream_token": "never-public"},
            ),
            provider=self.name,
            correlation_id=context.correlation_id,
        )

    def logout(self, context):
        return {"ok": True, "redirect": "/login"}


class ProviderRegistryTests(SimpleTestCase):
    def test_registry_rejects_duplicate_and_describes_capabilities(self):
        registry = ProviderRegistry()
        registry.register(FakeProvider())
        with self.assertRaises(ValueError):
            registry.register(FakeProvider())
        self.assertEqual(registry.names(), ("fake",))
        self.assertEqual(registry.describe()[0]["capabilities"], ["password", "logout"])

    def test_registry_rejects_invalid_provider_name(self):
        registry = ProviderRegistry()
        with self.assertRaises(ValueError):
            registry.register(FakeProvider(name="IAM Provider"))


class AuthCoordinatorTests(SimpleTestCase):
    def setUp(self):
        self.registry = ProviderRegistry([FakeProvider()])
        self.audit_results = []
        self.synced = []
        self.coordinator = AuthCoordinator(
            self.registry,
            identity_sync=lambda identity, context: self.synced.append(identity) or type("User", (), {"id": 7})(),
            audit_sink=lambda result, context: self.audit_results.append(result),
        )

    def test_success_normalizes_identity_and_hides_attrs(self):
        result = self.coordinator.authenticate(
            "fake", {"username": "alice"}, AuthContext(correlation_id="corr-1")
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.metadata["local_user_id"], 7)
        self.assertEqual(result.public_dict()["identity"]["username"], "alice")
        self.assertNotIn("upstream_token", result.public_dict()["identity"])
        self.assertEqual(len(self.synced), 1)
        self.assertEqual(len(self.audit_results), 1)

    def test_failure_hides_raw_error(self):
        result = self.coordinator.authenticate(
            "fake", {"username": "bob"}, AuthContext(correlation_id="corr-2")
        )
        self.assertFalse(result.ok)
        self.assertEqual(result.error_code, AUTH_BAD_CREDENTIALS)
        self.assertNotIn("upstream detail", str(result.public_dict()))

    def test_missing_and_disabled_provider_are_stable(self):
        missing = self.coordinator.authenticate("missing", {}, AuthContext(correlation_id="corr-3"))
        self.assertEqual(missing.error_code, AUTH_PROVIDER_NOT_FOUND)
        self.registry.register(FakeProvider(name="disabled", enabled=False))
        disabled = self.coordinator.authenticate("disabled", {}, AuthContext(correlation_id="corr-4"))
        self.assertEqual(disabled.error_code, AUTH_PROVIDER_DISABLED)

    def test_logout_is_provider_owned(self):
        result = self.coordinator.logout("fake", AuthContext(correlation_id="corr-5"))
        self.assertEqual(result["provider"], "fake")
        self.assertEqual(result["correlation_id"], "corr-5")


class LocalProviderTests(TestCase):
    def setUp(self):
        self.user = Users.objects.create(
            username="local-provider-user",
            name="本地测试用户",
            email="local-provider@example.com",
            mobile="13800000001",
            is_active=True,
        )
        self.user.set_password("local-pass")
        self.user.save(update_fields=["password"])
        self.provider = LocalProvider()

    def test_authenticates_by_username_and_returns_minimal_identity(self):
        result = self.provider.authenticate(
            {"username": "local-provider-user", "password": "local-pass"},
            AuthContext(correlation_id="local-1"),
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.identity.username, "local-provider-user")
        self.assertEqual(result.identity.source, "local")
        self.assertEqual(result.correlation_id, "local-1")

    def test_authenticates_by_email_or_mobile(self):
        by_email = self.provider.authenticate(
            {"identifier": "local-provider@example.com", "password": "local-pass"},
            AuthContext(),
        )
        by_mobile = self.provider.authenticate(
            {"identifier": "13800000001", "password": "local-pass"},
            AuthContext(),
        )
        self.assertTrue(by_email.ok)
        self.assertTrue(by_mobile.ok)

    def test_missing_bad_and_disabled_credentials_are_normalized(self):
        missing = self.provider.authenticate({}, AuthContext())
        bad = self.provider.authenticate(
            {"username": "local-provider-user", "password": "bad"}, AuthContext()
        )
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        disabled = self.provider.authenticate(
            {"username": "local-provider-user", "password": "local-pass"}, AuthContext()
        )
        self.assertEqual(missing.error_code, "AUTH_PARAM_MISSING")
        self.assertEqual(bad.error_code, AUTH_BAD_CREDENTIALS)
        self.assertEqual(disabled.error_code, "AUTH_USER_DISABLED")


class FakeIamService:
    def __init__(self, mode="success"):
        self.mode = mode

    def full_authenticate(self, username, password, remote_ip):
        if self.mode == "network":
            raise RuntimeError("connection refused: fake IAM")
        if self.mode == "bad":
            return False, {"message": {"content": "001", "name": "bad credentials"}}
        return True, {
            "tokenId": "iam-ticket-1",
            "attributes": {
                "loginName": username,
                "employeeNumber": "600001",
                "displayName": "IAM 用户",
                "mail": "iam@example.com",
                "mobile": "13800000002",
                "bm": "DMS",
                "spRoleList": [{"key": "user"}, {"name": "auditor"}],
            },
        }

    def get_idp_token(self, remote_ip):
        return True, {"data": {"isValid": True, "tokenId": "iam-ticket-2"}}

    def is_token_valid(self, token_id, remote_ip):
        return token_id == "iam-ticket-2", {}

    def get_user_attributes(self, token_id, remote_ip):
        return True, {
            "data": {
                "attributes": {
                    "loginName": "silent-user",
                    "displayName": "免密用户",
                    "employeeNumber": "600002",
                }
            }
        }

    def get_set_cookie_url(self, token_id, remote_ip):
        return f"https://iam.example/set-cookie?token={token_id}"

    def get_logout_url(self, redirect_url, redirect_to_login=True):
        return f"https://iam.example/logout?redirect={redirect_url}"


class IamRestProviderTests(SimpleTestCase):
    def test_authenticate_normalizes_identity_and_keeps_token_private(self):
        provider = IamRestProvider(FakeIamService())
        result = provider.authenticate(
            {"username": "iam-user", "password": "secret"},
            AuthContext(client_ip="10.0.0.1", correlation_id="iam-1"),
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.identity.subject, "600001")
        self.assertEqual(result.identity.roles, ("user", "auditor"))
        self.assertEqual(result.metadata["iam_token_id"], "iam-ticket-1")
        self.assertNotIn("iam-ticket-1", str(result.public_dict()))

    def test_silent_login_validates_and_exchanges_token(self):
        provider = IamRestProvider(FakeIamService())
        result = provider.silent_login(AuthContext(client_ip="10.0.0.1"))
        self.assertTrue(result.ok)
        self.assertEqual(result.identity.username, "silent-user")
        self.assertEqual(result.metadata["iam_token_id"], "iam-ticket-2")

    def test_silent_login_rejects_invalid_idp_state(self):
        class InvalidStateService(FakeIamService):
            def get_idp_token(self, remote_ip):
                return True, {"data": {"isValid": False, "tokenId": "stale"}}

        result = IamRestProvider(InvalidStateService()).silent_login(
            AuthContext(client_ip="10.0.0.1")
        )
        self.assertEqual(result.error_code, "AUTH_TICKET_INVALID")

    def test_errors_are_stable_and_raw_details_do_not_leak(self):
        bad = IamRestProvider(FakeIamService("bad")).authenticate(
            {"username": "iam-user", "password": "bad"},
            AuthContext(client_ip="10.0.0.1"),
        )
        network = IamRestProvider(FakeIamService("network")).authenticate(
            {"username": "iam-user", "password": "secret"},
            AuthContext(client_ip="10.0.0.1"),
        )
        self.assertEqual(bad.error_code, AUTH_BAD_CREDENTIALS)
        self.assertEqual(network.error_code, "AUTH_PROVIDER_UNAVAILABLE")
        self.assertNotIn("connection refused", str(network.public_dict()))

    def test_entry_and_logout_are_provider_owned(self):
        provider = IamRestProvider(FakeIamService())
        context = AuthContext(
            client_ip="10.0.0.1",
            correlation_id="iam-2",
            metadata={"redirect_url": "https://dms.example/login/"},
        )
        entry = provider.sso_entry("iam-ticket-3", context)
        logout = provider.logout(context)
        self.assertTrue(entry["ok"])
        self.assertIn("iam-ticket-3", str(entry["url"]))
        self.assertTrue(logout["ok"])


class OaBrokerProviderTests(SimpleTestCase):
    def test_ticket_exchange_normalizes_work_no_and_user_fields(self):
        calls = []

        def exchange(ticket):
            calls.append(ticket)
            return {
                "userName": "oa-user",
                "realName": "OA 用户",
                "workNo": "600003",
                "avatar": "https://oa.example/avatar.png",
            }

        provider = OaBrokerProvider(exchange)
        result = provider.authenticate(
            {"ticket": "oa-ticket-1"}, AuthContext(correlation_id="oa-1")
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.identity.subject, "600003")
        self.assertEqual(result.identity.username, "oa-user")
        self.assertEqual(result.identity.display_name, "OA 用户")
        self.assertEqual(result.metadata["oa_work_no"], "600003")
        self.assertEqual(calls, ["oa-ticket-1"])

    def test_work_no_can_be_used_when_oa_does_not_return_login_name(self):
        provider = OaBrokerProvider(lambda ticket: {"workNo": "600004", "realName": "工号用户"})
        result = provider.exchange_ticket("oa-ticket-2", AuthContext())
        self.assertTrue(result.ok)
        self.assertEqual(result.identity.username, "600004")

    def test_invalid_ticket_and_missing_identity_are_rejected(self):
        called = []

        def exchange(ticket):
            called.append(ticket)
            return {}

        provider = OaBrokerProvider(exchange)
        missing = provider.authenticate({}, AuthContext())
        invalid = provider.exchange_ticket("bad\n-ticket", AuthContext())
        identity_missing = provider.exchange_ticket("oa-ticket-3", AuthContext())
        self.assertEqual(missing.error_code, "AUTH_PARAM_MISSING")
        self.assertEqual(invalid.error_code, "AUTH_TICKET_INVALID")
        self.assertEqual(identity_missing.error_code, "AUTH_IDENTITY_MISSING")
        self.assertEqual(called, ["oa-ticket-3"])

    def test_upstream_errors_are_classified_without_raw_leak(self):
        unavailable = OaBrokerProvider(
            lambda ticket: (_ for _ in ()).throw(RuntimeError("getAccessToken 请求失败：secret"))
        ).exchange_ticket("oa-ticket-4", AuthContext())
        invalid = OaBrokerProvider(
            lambda ticket: (_ for _ in ()).throw(RuntimeError("getTicketInfo 返回 401"))
        ).exchange_ticket("oa-ticket-5", AuthContext())
        self.assertEqual(unavailable.error_code, "AUTH_PROVIDER_UNAVAILABLE")
        self.assertEqual(invalid.error_code, "AUTH_TICKET_INVALID")
        self.assertNotIn("secret", str(unavailable.public_dict()))

    def test_oa_logout_is_explicitly_local_only(self):
        result = OaBrokerProvider(lambda ticket: {}).logout(AuthContext())
        self.assertTrue(result["ok"])
        self.assertTrue(result["local_only"])
        self.assertFalse(result["global_logout_supported"])


class AuthConfigApiTests(SimpleTestCase):
    def test_config_is_public_stable_and_low_sensitivity(self):
        response = APIClient().get("/api/auth/config/", HTTP_ACCEPT="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        payload = response.data["data"]
        self.assertEqual(payload["contract_version"], "auth-config-v1")
        self.assertEqual(payload["default_provider"], "local")
        self.assertFalse(payload["session"]["enabled"])
        self.assertEqual(payload["session"]["endpoint"], "/api/auth/session/")
        self.assertEqual(payload["session"]["providers"], ["local", "iam"])
        self.assertEqual(
            {item["name"] for item in payload["providers"]},
            {"local", "iam", "oa", "internal"},
        )
        self.assertFalse(payload["security"]["network_probe_performed"])
        self.assertFalse(payload["security"]["sensitive_values_included"])
        serialised = str(payload).lower()
        for sensitive in ("appsecret", "access_token", "tokenid", "iamhost"):
            self.assertNotIn(sensitive, serialised)

    @patch("unified_auth.configuration.get_iam_config", return_value="")
    def test_config_reports_external_provider_configuration_without_failing(self, _mock_iam):
        with self.settings(
            OA_BASE_URL="https://oa.example",
            OA_APP_ID="oa-app",
            OA_APP_SECRET="oa-secret",
            INTERNAL_SSO_TARGETS={"sys_x": {"landing": "https://system.example/sso"}},
        ):
            payload = build_auth_config()
        providers = {item["name"]: item for item in payload["providers"]}
        self.assertEqual(providers["iam"]["state"], "configuration_required")
        self.assertTrue(providers["oa"]["enabled"])
        self.assertTrue(providers["internal"]["enabled"])
        self.assertNotIn("oa-secret", str(payload))

    def test_config_builder_does_not_make_network_calls(self):
        with patch("unified_auth.configuration.get_iam_config", return_value="iam") as iam:
            payload = build_auth_config()
        iam.assert_any_call("IAM_HOST", "")
        iam.assert_any_call("APP_ID", "")
        self.assertEqual(payload["contract_version"], "auth-config-v1")

    def test_config_is_read_only(self):
        response = APIClient().post(
            "/api/auth/config/", {}, format="json", HTTP_ACCEPT="application/json"
        )
        # The project-wide exception handler keeps HTTP transport responses at
        # 200 and exposes business failures through ``code``.
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 4000)
        self.assertIsNone(response.data["data"])
        self.assertIn("POST", response.data["msg"])


class AuthAuthenticateApiTests(SimpleTestCase):
    def test_default_registry_contains_adapters_without_external_calls(self):
        registry = build_default_registry()
        self.assertEqual(registry.names(), ("iam", "local", "oa"))

    def test_authenticate_returns_normalized_identity_without_session_token(self):
        calls = []

        class FakeCoordinator:
            def authenticate(self, provider, credentials, context):
                calls.append((provider, credentials, context))
                return AuthResult.success(
                    Identity(
                        source=provider,
                        subject="subject-1",
                        username="alice",
                        display_name="Alice",
                        attrs={"upstream_token": "secret-token"},
                    ),
                    provider=provider,
                    correlation_id=context.correlation_id,
                    metadata={"access": "secret-token"},
                )

        with patch(
            "unified_auth.views.get_default_coordinator",
            return_value=FakeCoordinator(),
        ):
            response = APIClient().post(
                "/api/auth/authenticate/",
                {
                    "provider": "local",
                    "credentials": {"username": "alice", "password": "secret"},
                },
                format="json",
                HTTP_X_CORRELATION_ID="login-20261109-001",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        payload = response.data["data"]
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["identity"]["username"], "alice")
        self.assertEqual(payload["correlation_id"], "login-20261109-001")
        self.assertNotIn("secret-token", str(response.data))
        self.assertEqual(calls[0][0], "local")
        self.assertEqual(calls[0][1]["password"], "secret")
        self.assertEqual(calls[0][2].channel, "web")

    def test_missing_credentials_returns_stable_error(self):
        response = APIClient().post(
            "/api/auth/authenticate/",
            {"provider": "local"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_PARAM_MISSING)

    def test_non_object_request_body_returns_stable_error(self):
        response = APIClient().post(
            "/api/auth/authenticate/",
            ["local", {"username": "alice"}],
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_PARAM_MISSING)

    def test_oa_ticket_is_rejected_by_generic_entrypoint(self):
        with patch("unified_auth.views.get_default_coordinator") as coordinator:
            response = APIClient().post(
                "/api/auth/authenticate/",
                {"provider": "oa", "credentials": {"ticket": "oa-ticket"}},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(
            response.data["data"]["error_code"], AUTH_PROVIDER_NOT_ALLOWED
        )
        coordinator.assert_not_called()

    def test_provider_failure_does_not_leak_raw_error(self):
        class FailingCoordinator:
            def authenticate(self, provider, credentials, context):
                return AuthResult.failure(
                    AUTH_BAD_CREDENTIALS,
                    provider=provider,
                    raw_error="upstream secret must not leak",
                    correlation_id=context.correlation_id,
                )

        with patch(
            "unified_auth.views.get_default_coordinator",
            return_value=FailingCoordinator(),
        ):
            response = APIClient().post(
                "/api/auth/authenticate/",
                {
                    "provider": "iam",
                    "credentials": {"username": "alice", "password": "secret"},
                },
                format="json",
            )
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_BAD_CREDENTIALS)
        self.assertNotIn("upstream secret", str(response.data))


class AuthLogoutApiTests(SimpleTestCase):
    def test_logout_returns_provider_owned_result_and_correlation_id(self):
        calls = []

        class FakeCoordinator:
            def logout(self, provider, context):
                calls.append((provider, context))
                return {
                    "ok": True,
                    "local_only": True,
                    "provider": provider,
                    "correlation_id": context.correlation_id,
                }

        with patch(
            "unified_auth.views.get_default_coordinator",
            return_value=FakeCoordinator(),
        ):
            response = APIClient().post(
                "/api/auth/logout/",
                {"provider": "oa"},
                format="json",
                HTTP_X_CORRELATION_ID="logout-20261109-001",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        self.assertTrue(response.data["data"]["local_only"])
        self.assertEqual(response.data["data"]["correlation_id"], "logout-20261109-001")
        self.assertEqual(calls[0][0], "oa")
        self.assertEqual(calls[0][1].channel, "web")

    def test_missing_provider_returns_stable_error(self):
        response = APIClient().post("/api/auth/logout/", {}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_PARAM_MISSING)

    def test_authenticate_only_provider_cannot_be_used_for_logout(self):
        with patch("unified_auth.views.get_default_coordinator") as coordinator:
            response = APIClient().post(
                "/api/auth/logout/",
                {"provider": "internal"},
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_PROVIDER_NOT_ALLOWED)
        coordinator.assert_not_called()

    def test_provider_failure_is_normalized(self):
        class FailingCoordinator:
            def logout(self, provider, context):
                return {"ok": False, "provider": provider, "correlation_id": context.correlation_id}

        with patch(
            "unified_auth.views.get_default_coordinator",
            return_value=FailingCoordinator(),
        ):
            response = APIClient().post(
                "/api/auth/logout/",
                {"provider": "iam"},
                format="json",
            )
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_LOGOUT_FAILED)


class AuthSessionApiTests(TestCase):
    def setUp(self):
        self.user = Users.objects.create(
            username="unified-session-user",
            name="统一会话用户",
            email="unified-session@example.com",
            first_name="600099",
            is_active=True,
        )

    def test_session_is_disabled_by_default_and_does_not_call_provider(self):
        with patch("unified_auth.views.get_default_coordinator") as coordinator:
            response = APIClient().post(
                "/api/auth/session/",
                {
                    "provider": "local",
                    "credentials": {"username": "unified-session-user", "password": "secret"},
                },
                format="json",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_FEATURE_DISABLED)
        coordinator.assert_not_called()

    def test_enabled_local_provider_issues_existing_jwt_shape(self):
        class FakeCoordinator:
            def authenticate(self, provider, credentials, context):
                return AuthResult.success(
                    Identity(
                        source=provider,
                        subject=str(self.user.pk),
                        username=self.user.username,
                        display_name=self.user.name,
                        email=self.user.email,
                    ),
                    provider=provider,
                    correlation_id=context.correlation_id,
                )

        fake = FakeCoordinator()
        fake.user = self.user
        with self.settings(UNIFIED_AUTH_SESSION_ENABLED=True), patch(
            "unified_auth.views.get_default_coordinator", return_value=fake
        ):
            response = APIClient().post(
                "/api/auth/session/",
                {"provider": "local", "credentials": {"username": "unified-session-user"}},
                format="json",
                HTTP_X_CORRELATION_ID="session-20261109-001",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        payload = response.data["data"]
        self.assertEqual(payload["provider"], "local")
        self.assertEqual(payload["correlation_id"], "session-20261109-001")
        self.assertEqual(payload["session"]["session_type"], "dms-jwt")
        self.assertTrue(payload["session"]["access"])
        self.assertTrue(payload["session"]["refresh"])
        self.assertEqual(payload["session"]["user"]["id"], self.user.id)
        audit = AuthAuditLog.objects.filter(
            provider="local", action="session_login", result="success"
        ).latest("id")
        self.assertEqual(audit.subject_user_id, self.user.id)
        self.assertEqual(audit.detail["session_mode"], "dms-jwt")

    def test_enabled_iam_identity_can_match_by_employee_number(self):
        class FakeCoordinator:
            def authenticate(self, provider, credentials, context):
                return AuthResult.success(
                    Identity(
                        source=provider,
                        subject="600099",
                        username="iam-session-user",
                        display_name="IAM 用户",
                    ),
                    provider=provider,
                    correlation_id=context.correlation_id,
                )

        with self.settings(UNIFIED_AUTH_SESSION_ENABLED=True), patch(
            "unified_auth.views.get_default_coordinator", return_value=FakeCoordinator()
        ):
            response = APIClient().post(
                "/api/auth/session/",
                {"provider": "iam", "credentials": {"username": "iam-session-user"}},
                format="json",
            )
        self.assertEqual(response.data["code"], 2000)
        self.assertEqual(response.data["data"]["session"]["user"]["id"], self.user.id)

    def test_unmapped_identity_is_rejected_without_auto_provisioning(self):
        class FakeCoordinator:
            def authenticate(self, provider, credentials, context):
                return AuthResult.success(
                    Identity(
                        source=provider,
                        subject="unknown-600000",
                        username="unknown-session-user",
                    ),
                    provider=provider,
                    correlation_id=context.correlation_id,
                )

        with self.settings(UNIFIED_AUTH_SESSION_ENABLED=True), patch(
            "unified_auth.views.get_default_coordinator", return_value=FakeCoordinator()
        ):
            response = APIClient().post(
                "/api/auth/session/",
                {"provider": "iam", "credentials": {"username": "unknown-session-user"}},
                format="json",
            )
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_USER_NOT_FOUND)
        self.assertEqual(Users.objects.filter(username="unknown-session-user").count(), 0)

    def test_oa_session_is_not_opened_by_generic_session_facade(self):
        with self.settings(UNIFIED_AUTH_SESSION_ENABLED=True), patch(
            "unified_auth.views.get_default_coordinator"
        ) as coordinator:
            response = APIClient().post(
                "/api/auth/session/",
                {"provider": "oa", "credentials": {"ticket": "oa-ticket"}},
                format="json",
            )
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_PROVIDER_NOT_ALLOWED)
        coordinator.assert_not_called()

    def test_local_session_falls_back_when_captcha_is_enabled(self):
        with self.settings(UNIFIED_AUTH_SESSION_ENABLED=True), patch(
            "unified_auth.views.dispatch.get_system_config_values", return_value=True
        ), patch("unified_auth.views.get_default_coordinator") as coordinator:
            response = APIClient().post(
                "/api/auth/session/",
                {"provider": "local", "credentials": {"username": "unified-session-user"}},
                format="json",
            )
        self.assertEqual(response.data["code"], 4000)
        self.assertEqual(response.data["data"]["error_code"], AUTH_SESSION_LEGACY_REQUIRED)
        coordinator.assert_not_called()
