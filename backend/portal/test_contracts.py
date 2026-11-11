"""发布契约冻结、个人版本、影响检查及历史升级的真实 API 回归。"""
from copy import deepcopy
from io import StringIO
import json

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from dvadmin.system.models import Users
from portal.contracts import build_contract, fingerprint, type_revision
from portal.models import PortalPage, PortalPageRelease, PortalUserWidget, PortalWidgetInstance, PortalWidgetType
from portal.template_cache import invalidate_portal_template


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class PortalContractTests(TestCase):
    def setUp(self):
        self.admin = Users.objects.create(username="contract-admin", is_staff=True, is_superuser=True)
        self.reader = Users.objects.create(username="contract-reader")
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "contract-test"
        self.client.force_authenticate(self.admin)
        self.page = PortalPage.objects.create(name="契约首页", code="home", layout_config={"slots": [{"flag": "center", "size": "100%"}]})
        self.wt = PortalWidgetType.objects.create(code="article-list", name="文章", status=1, allow_user_add=True,
            config_schema={"count": {"type": "int", "default": 8, "min": 1, "max": 20, "userEditable": True}},
            default_chrome={"marker": "original"})
        self.instance = PortalWidgetInstance.objects.create(page=self.page, widget_type=self.wt, title="消息", slot="center", scope_type=3, config={"count": 5})

    def home(self, **params):
        page = PortalPage.objects.get(code=params.get("code", "home"))
        invalidate_portal_template(page.pk)  # 冷读也须隔离，避免缓存让断言虚假通过。
        result = self.client.get("/api/portal/home/", params)
        self.assertEqual(result.status_code, 200, result.data)
        return result.data["data"]

    def draft(self):
        self.client.force_authenticate(self.admin)
        result = self.client.post("/api/portal/pages/ensure-draft/", {"page_code": "home"}, format="json")
        return PortalPage.objects.get(pk=result.data["data"]["draft"]["id"])

    def review(self):
        self.draft()
        result = self.client.post("/api/portal/pages/publish-review/", {"page_code": "home"}, format="json")
        self.assertEqual(result.data["code"], 2000, result.data)
        return result.data["data"]

    def publish(self):
        report = self.review()
        self.assertFalse(report["errors"], report)
        result = self.client.post("/api/portal/pages/publish-draft/", {"page_code": "home", "draft_version": report["draft_version"], "review_token": report["review_token"]}, format="json")
        self.assertEqual(result.data["code"], 2000, result.data)
        return PortalPageRelease.objects.get(pk=result.data["data"]["release_id"])

    def update_type(self, **patch):
        self.client.force_authenticate(self.admin)
        return self.client.put(f"/api/portal/widget-types/{self.wt.pk}/", patch, format="json")

    def personal(self, count=7):
        self.client.force_authenticate(self.reader)
        result = self.client.post("/api/portal/user-widgets/", {"widget_type": self.wt.pk, "title": "个人消息", "slot": "center", "config": {"count": count}, "bound_contract": {"forged": True}}, format="json")
        self.assertEqual(result.data["code"], 2000, result.data)
        self.assertNotIn("bound_contract", result.data["data"])
        return PortalUserWidget.objects.get(pk=result.data["data"]["id"])

    def test_review_is_read_only_and_publish_freezes_contract(self):
        report = self.review()
        self.instance.refresh_from_db()
        self.assertEqual(self.instance.bound_contract, {})
        self.assertEqual(PortalPageRelease.objects.count(), 0)
        self.assertEqual(report["summary"]["binding_changes"], 1)
        release = self.publish()
        self.instance.refresh_from_db()
        self.assertEqual(self.instance.bound_contract["revision"], type_revision(self.wt))
        self.assertEqual(release.snapshot["instances"][0]["bound_contract"], self.instance.bound_contract)
        self.assertEqual(self.home()["widgets"][0]["runtime"]["state"], "bound")

    def test_published_defaults_and_chrome_are_isolated_from_type_changes(self):
        self.instance.config = {}; self.instance.save()
        first = self.publish()
        before = self.home()
        schema = deepcopy(self.wt.config_schema); schema["count"]["default"] = 12
        result = self.update_type(config_schema=schema, default_chrome={"marker": "new"})
        self.assertEqual(result.data["code"], 2000, result.data)
        after = self.home()
        self.assertEqual(after["widgets"][0]["config"]["count"], 8)
        self.assertEqual(after["widgets"][0]["chrome"]["marker"], "original")
        self.assertEqual(after["page"]["version"], before["page"]["version"])
        preview = self.home(code="home__draft", preview="draft")
        self.assertEqual(preview["widgets"][0]["config"]["count"], 12)
        self.assertEqual(preview["widgets"][0]["runtime"]["state"], "preview")
        self.publish()
        self.assertEqual(self.home()["widgets"][0]["config"]["count"], 12)
        result = self.client.post("/api/portal/pages/rollback-release/", {"page_code": "home", "release_id": first.pk}, format="json")
        self.assertEqual(result.data["code"], 2000, result.data)
        self.assertEqual(self.home()["widgets"][0]["config"]["count"], 8)
        self.assertEqual(self.home()["widgets"][0]["chrome"]["marker"], "original")
        self.wt.refresh_from_db(); self.assertEqual(self.wt.config_schema["count"]["default"], 12)

    def test_bound_type_code_remains_stable(self):
        self.publish()
        self.assertEqual(self.update_type(code="renamed-article").data["code"], 2000)
        self.assertEqual(self.home()["widgets"][0]["type"], "article-list")

    def test_published_type_down_switch_is_immediate(self):
        self.publish()
        before = self.home()["page"]["version"]
        self.update_type(status=0)
        self.assertEqual(self.home()["widgets"], [])
        self.assertNotEqual(self.home()["page"]["version"], before)
        self.update_type(status=1)
        self.assertEqual(self.home()["widgets"][0]["runtime"]["state"], "bound")

    def test_stale_review_token_rejects_changed_type(self):
        report = self.review()
        schema = deepcopy(self.wt.config_schema); schema["count"]["default"] = 9
        self.update_type(config_schema=schema)
        result = self.client.post("/api/portal/pages/publish-draft/", {"review_token": report["review_token"]}, format="json")
        self.assertEqual(result.status_code, 409)
        self.assertEqual(PortalPageRelease.objects.count(), 0)
        self.instance.refresh_from_db(); self.assertEqual(self.instance.bound_contract, {})

    def test_stale_review_token_rejects_changed_instance(self):
        report = self.review()
        draft = PortalPage.objects.get(code="home__draft")
        PortalWidgetInstance.objects.filter(page=draft).update(title="后续修改")
        result = self.client.post("/api/portal/pages/publish-draft/", {"review_token": report["review_token"]}, format="json")
        self.assertEqual(result.status_code, 409)

    def test_publish_review_lists_formal_only_removals_and_rechecks(self):
        first = self.review()
        extra = PortalWidgetInstance.objects.create(
            page=self.page, widget_type=self.wt, title="正式页独有", slot="center", config={"count": 5},
        )
        endpoint = "/api/portal/pages/publish-draft/"
        self.assertEqual(self.client.post(endpoint, {"review_token": first["review_token"]}, format="json").status_code, 409)
        report = self.review()
        self.assertEqual([item["id"] for item in report["items"] if item["deleted"]], [extra.pk])
        self.assertEqual(self.client.post(endpoint, {"review_token": report["review_token"]}, format="json").status_code, 200)
        extra.refresh_from_db()
        self.assertTrue(extra.is_deleted)

    def test_invalid_draft_has_no_partial_publish(self):
        draft = self.draft()
        PortalWidgetInstance.objects.create(page=draft, widget_type=self.wt, title="坏配置", slot="center", config={"count": 999})
        report = self.review()
        self.assertTrue(report["errors"])
        result = self.client.post("/api/portal/pages/publish-draft/", {"review_token": report["review_token"]}, format="json")
        self.assertEqual(result.status_code, 400)
        self.assertEqual(PortalPageRelease.objects.count(), 0)
        self.assertEqual(PortalWidgetInstance.objects.filter(page=self.page).count(), 1)
        self.instance.refresh_from_db(); self.assertEqual(self.instance.bound_contract, {})

    def test_type_impact_blocks_incompatible_unbound_instances(self):
        schema = {"other": {"type": "string"}}
        result = self.client.post(f"/api/portal/widget-types/{self.wt.pk}/impact/", {"config_schema": schema}, format="json")
        self.assertEqual(result.data["data"]["counts"]["legacy_templates"], 1)
        self.assertEqual(result.data["data"]["blocking_count"], 1)
        denied = self.update_type(config_schema=schema)
        self.assertEqual(denied.status_code, 409)
        self.wt.refresh_from_db(); self.assertIn("count", self.wt.config_schema)

    def test_bound_instances_allow_definition_change_but_invalid_draft_diagnoses(self):
        self.publish()
        result = self.update_type(config_schema={"other": {"type": "string"}})
        self.assertEqual(result.data["code"], 2000)
        self.assertEqual(self.home()["widgets"][0]["config"]["count"], 5)
        self.assertTrue(self.review()["errors"])
        preview = self.home(code="home__draft", preview="draft")
        self.assertEqual(preview["widgets"][0]["runtime"]["state"], "invalid")

    def test_type_update_has_revision_and_reference_conflict_protection(self):
        base = type_revision(self.wt)
        response = self.update_type(base_contract_revision="0" * 64, name="不能覆盖")
        self.assertEqual(response.status_code, 409)
        response = self.update_type(base_definition_version="old", name="不能覆盖")
        self.assertEqual(response.status_code, 409)
        schema = deepcopy(self.wt.config_schema); schema["count"]["default"] = 9
        report = self.client.post(f"/api/portal/widget-types/{self.wt.pk}/impact/", {"config_schema": schema}, format="json").data["data"]
        PortalWidgetInstance.objects.create(page=self.page, widget_type=self.wt, title="新增引用", slot="center", config={"count": 2})
        response = self.update_type(config_schema=schema, base_contract_revision=base, impact_token=report["impact_token"])
        self.assertEqual(response.status_code, 409)

    def test_personal_binding_uses_old_schema_and_hides_admin_contract(self):
        self.wt.config_schema["adminFlag"] = {"type": "string", "default": "server"}; self.wt.save()
        self.publish()
        personal = self.personal()
        old = deepcopy(personal.bound_contract)
        schema = deepcopy(self.wt.config_schema); schema["count"].update(default=2, max=3); schema["adminFlag"]["default"] = "new"
        self.assertEqual(self.update_type(config_schema=schema).data["code"], 2000)
        self.client.force_authenticate(self.reader)
        result = self.client.post(f"/api/portal/user-widgets/{personal.pk}/config/", {"config": {"count": 10}}, format="json")
        self.assertEqual(result.data["code"], 2000, result.data)
        personal.refresh_from_db(); self.assertEqual(personal.bound_contract, old)
        self.assertEqual(personal.config, {"count": 10, "adminFlag": "server"})
        listing = self.client.get("/api/portal/user-widgets/").data["data"]
        self.assertNotIn("bound_contract", listing[0])
        result = self.client.post(f"/api/portal/user-widgets/{personal.pk}/config/", {"config": {"adminFlag": "client"}}, format="json")
        self.assertEqual(result.status_code, 400)
        widgets = self.home()["widgets"]
        self.assertEqual(next(item for item in widgets if item["source"] == "user")["config"]["adminFlag"], "server")

    def test_ordinary_users_cannot_inspect_management_reports(self):
        self.draft(); self.client.force_authenticate(self.reader)
        for url in ("/api/portal/pages/publish-review/", f"/api/portal/widget-types/{self.wt.pk}/impact/"):
            result = self.client.post(url, {}, format="json")
            self.assertNotEqual(result.data["code"], 2000)
        self.assertEqual(PortalPageRelease.objects.count(), 0)

    def test_runtime_does_not_fall_back_on_corrupt_or_unknown_contract(self):
        self.publish()
        binding = build_contract(self.wt)
        for malformed in ([1], {**binding, "revision": "0" * 64}, {**binding, "component_version": [99]}):
            self.instance.bound_contract = malformed; self.instance.save()
            data = self.home()
            self.assertEqual(data["widgets"][0]["runtime"]["state"], "invalid")
            self.assertEqual(data["widgets"][0]["config"], {})
        personal = self.personal()
        personal.bound_contract = []; personal.save()
        result = self.client.post(f"/api/portal/user-widgets/{personal.pk}/config/", {"config": {}}, format="json")
        self.assertEqual(result.status_code, 400)

    def test_legacy_snapshot_is_labeled_and_does_not_claim_contract_restore(self):
        first = self.publish()
        snapshot = deepcopy(first.snapshot); snapshot.pop("snapshot_format")
        for item in snapshot["instances"]: item.pop("bound_contract", None)
        legacy = PortalPageRelease.objects.create(page=self.page, version=2, snapshot=snapshot)
        result = self.client.post("/api/portal/pages/rollback-release/", {"release_id": legacy.pk}, format="json")
        self.assertEqual(result.data["data"]["contract_state"], "legacy")
        self.assertEqual(self.home()["widgets"][0]["runtime"]["state"], "legacy")

    def test_corrupt_release_rolls_back_nothing(self):
        first = self.publish()
        snapshot = deepcopy(first.snapshot)
        snapshot["page"]["name"] = "不能写入"
        snapshot["instances"][0]["bound_contract"]["config_schema"] = {}
        first.snapshot = snapshot; first.save()
        result = self.client.post("/api/portal/pages/rollback-release/", {"release_id": first.pk}, format="json")
        self.assertNotEqual(result.data["code"], 2000)
        self.page.refresh_from_db(); self.assertNotEqual(self.page.name, "不能写入")
        self.assertEqual(PortalPageRelease.objects.count(), 1)

    def test_freeze_command_is_dry_by_default_and_apply_is_idempotent(self):
        output = StringIO(); call_command("freeze_portal_contracts", stdout=output)
        self.assertEqual(json.loads(output.getvalue())["counts"]["templates"], 1)
        self.instance.refresh_from_db(); self.assertEqual(self.instance.bound_contract, {})
        output = StringIO(); call_command("freeze_portal_contracts", apply=True, stdout=output)
        self.instance.refresh_from_db(); self.assertTrue(self.instance.bound_contract)
        output = StringIO(); call_command("freeze_portal_contracts", apply=True, stdout=output)
        self.assertEqual(json.loads(output.getvalue())["counts"]["templates"], 0)

    def test_freeze_command_invalid_record_leaves_all_bindings_unchanged(self):
        PortalUserWidget.objects.create(user=self.reader, widget_type=self.wt, title="历史个人", slot="center", config={"count": 999})
        with self.assertRaises(CommandError):
            call_command("freeze_portal_contracts", apply=True, include_personal=True, stdout=StringIO())
        self.instance.refresh_from_db(); self.assertEqual(self.instance.bound_contract, {})

    def test_management_malformed_requests_do_not_raise_server_errors(self):
        self.draft()
        for url in ("/api/portal/pages/publish-review/", "/api/portal/pages/publish-draft/", f"/api/portal/widget-types/{self.wt.pk}/impact/"):
            result = self.client.post(url, [1], format="json")
            self.assertEqual(result.status_code, 400)
        self.assertEqual(self.client.post("/api/portal/pages/publish-draft/", {"note": 123}, format="json").status_code, 400)
        self.assertNotEqual(self.client.post(f"/api/portal/widget-types/{self.wt.pk}/impact/", {"config_schema": {"run": {"type": "script"}}}, format="json").data["code"], 2000)

    def test_contract_fingerprint_ignores_mapping_order(self):
        first = build_contract(self.wt)
        definition = {key: first[key] for key in reversed(["format", "component_version", "type_code", "config_schema", "default_chrome"])}
        self.assertEqual(fingerprint(definition), first["revision"])
