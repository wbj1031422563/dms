from dataclasses import dataclass

from django.test import SimpleTestCase

from .coordinator import AuthCoordinator
from .errors import AUTH_BAD_CREDENTIALS, AUTH_PROVIDER_DISABLED, AUTH_PROVIDER_NOT_FOUND
from .providers.base import AuthContext, AuthResult, Identity
from .registry import ProviderRegistry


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
