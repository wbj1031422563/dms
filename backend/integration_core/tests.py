from dataclasses import dataclass

from django.test import SimpleTestCase

from .contracts import AdapterResult, ApplicationContext, ApplicationRef
from .lifecycle import LifecycleSnapshot, capabilities, derive_stage, next_actions
from .registry import AdapterRegistry


@dataclass
class FakeSummaryAdapter:
    name: str = "demo-summary"
    version: str = "v1"
    enabled: bool = True

    def supports(self, context):
        return context.application.system_code == "demo-system"

    def fetch(self, context):
        return AdapterResult.success([{"label": "待办", "value": 2}])


class IntegrationCoreContractTests(SimpleTestCase):
    def setUp(self):
        self.context = ApplicationContext(
            application=ApplicationRef(
                system_code="demo-system",
                display_name="演示系统",
                access_mode="internal",
                target="demo-system",
                release_state="sso",
            ),
            subject="subject-001",
            username="tester",
            scopes=("department:rd",),
            roles=("engineer",),
            correlation_id="corr-001",
            metadata={"secret": "must-not-leak"},
        )

    def test_context_public_dict_does_not_include_private_metadata(self):
        payload = self.context.public_dict()

        self.assertEqual(payload["system_code"], "demo-system")
        self.assertNotIn("secret", str(payload))

    def test_adapter_registry_selects_by_context_and_describes_low_sensitivity(self):
        registry = AdapterRegistry([FakeSummaryAdapter()])

        self.assertEqual(registry.names(), ("demo-summary",))
        self.assertEqual(len(registry.for_context(self.context)), 1)
        description = registry.describe()[0]
        self.assertEqual(description["kind"], "read-only-summary")
        self.assertNotIn("secret", str(description))

    def test_adapter_registry_rejects_duplicate_or_invalid_registration(self):
        registry = AdapterRegistry([FakeSummaryAdapter()])

        with self.assertRaises(ValueError):
            registry.register(FakeSummaryAdapter())
        with self.assertRaises(ValueError):
            registry.register(FakeSummaryAdapter(name="Bad Name"))
        with self.assertRaises(ValueError):
            registry.register(FakeSummaryAdapter(version=""))

    def test_adapter_result_has_stable_success_and_failure_shapes(self):
        success = AdapterResult.success(
            [{"label": "待办", "value": 1, "secret": "must-not-leak"}],
            generated_at="2026-01-01T00:00:00Z",
        )
        failure = AdapterResult.failure("UPSTREAM_TIMEOUT", "目标系统暂不可用", retryable=True)

        self.assertEqual(success.public_dict()["total"], 1)
        self.assertEqual(success.public_dict()["generated_at"], "2026-01-01T00:00:00Z")
        self.assertNotIn("secret", str(success.public_dict()))
        self.assertEqual(failure.public_dict()["error_code"], "UPSTREAM_TIMEOUT")
        self.assertTrue(failure.public_dict()["retryable"])

    def test_lifecycle_is_reusable_for_ready_and_pending_systems(self):
        ready = LifecycleSnapshot(
            access_mode="internal",
            release_state="sso",
            verification_status="verified",
            health_status="healthy",
            has_target=True,
            has_health_check=True,
            owner_name="负责人",
        )
        pending = LifecycleSnapshot(
            access_mode="internal",
            release_state="building",
            verification_status="unverified",
        )

        self.assertEqual(derive_stage(ready), "ready")
        self.assertTrue(capabilities(ready)["sso"])
        self.assertEqual(derive_stage(pending), "building")
        self.assertIn("登记负责人", next_actions(pending))
