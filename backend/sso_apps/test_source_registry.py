from django.test import TestCase
from rest_framework.test import APIClient

from dvadmin.system.models import Users
from integration_core.adapters import AdapterTaskPage, register_task_adapter, unregister_task_adapter
from integration_core.source_registry import build_source_registry

from .models import SsoAppCapability, SsoAppLink


class DemoTaskAdapter:
    source_code = "demo-readonly"

    def fetch_tasks(self, *, user, cursor=None, limit=50):
        return AdapterTaskPage(items=({"id": "demo-1", "title": "演示待办"},), synced_at=None)


class SourceRegistryTests(TestCase):
    def setUp(self):
        self.user = Users.objects.create_user(username="source-registry-user", password="test-pass")
        self.client = APIClient()

    def tearDown(self):
        unregister_task_adapter(DemoTaskAdapter.source_code)

    def test_projection_exposes_capabilities_without_external_url(self):
        app = SsoAppLink.objects.create(
            name="演示系统",
            system_code=DemoTaskAdapter.source_code,
            url="https://public.example/should-not-leak",
            access_mode="internal",
            verification_status="verified",
            health_status="healthy",
        )
        register_task_adapter(DemoTaskAdapter())

        payload = build_source_registry(self.user)

        self.assertEqual(len(payload["sources"]), 1)
        source = payload["sources"][0]
        self.assertEqual(source["source_code"], app.system_code)
        self.assertEqual(source["sync"]["status"], "ready")
        capability_map = {item["code"]: item for item in source["capabilities"]}
        self.assertEqual(capability_map["sso"]["status"], "ready")
        self.assertEqual(capability_map["task_read"]["status"], "ready")
        self.assertEqual(capability_map["task_write"]["status"], "unavailable")
        self.assertNotIn("url", source)
        self.assertNotIn("public.example", str(payload))

    def test_endpoint_requires_auth_and_returns_low_sensitivity_registry(self):
        url = "/api/sso_app_links/source-registry/"
        anonymous_response = self.client.get(url)
        self.assertEqual(anonymous_response.data["code"], 4000)
        self.assertIn("认证", str(anonymous_response.data["msg"]))
        self.client.force_authenticate(user=self.user)
        SsoAppLink.objects.create(
            name="仅入口系统",
            system_code="link-only",
            url="https://public.example/hidden",
            access_mode="link",
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200, response.data)
        source = response.data["data"]["sources"][0]
        self.assertEqual(source["name"], "仅入口系统")
        self.assertNotIn("url", source)
        self.assertNotIn("public.example", str(response.data))

    def test_projection_reports_approved_subsystem_api_capabilities(self):
        app = SsoAppLink.objects.create(
            name="耗材 API 系统",
            system_code="material-api",
            url="https://material.example/",
        )
        SsoAppCapability.objects.create(
            app=app,
            code="material.inventory.search",
            name="查询耗材库存",
            method="GET",
            path="/api/materials/inventory",
            operation="read",
            risk_level="low",
            review_status="approved",
            is_enabled=True,
        )

        source = build_source_registry(self.user)["sources"][0]
        capability_map = {item["code"]: item for item in source["capabilities"]}
        self.assertEqual(capability_map["api_read"]["status"], "ready")
        self.assertEqual(source["api_capabilities"]["runtime_ready"], 1)
        self.assertNotIn("material.example", str(source))
