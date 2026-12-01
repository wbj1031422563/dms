"""门户个人定制的安全边界和模板版本保护测试。"""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from dvadmin.system.models import Users

from .models import (
    PortalAuditLog,
    PortalPage,
    PortalPageLayoutRevision,
    PortalPageRelease,
    PortalUserLayout,
    PortalUserWidget,
    PortalWidgetInstance,
    PortalWidgetType,
)


class PortalPersonalizationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "portal-test"
        self.user = Users.objects.create(
            username="portal-test",
            name="门户测试用户",
            is_staff=True,
            is_superuser=True,
            is_active=True,
        )
        self.client.force_authenticate(user=self.user)
        self.page = PortalPage.objects.create(
            name="测试首页",
            code="home",
            layout_mode="slot",
            layout_config={"slots": [{"flag": "left", "size": "50%"}, {"flag": "right", "size": "50%"}]},
            status=1,
        )
        self.widget_type = PortalWidgetType.objects.create(
            code="article-list",
            name="文章列表",
            category="info",
            config_schema={
                "count": {"type": "int", "default": 8},
                "dataSource": {"type": "enum", "items": ["notice", "tips"]},
            },
            default_slot="left",
            allow_user_add=True,
            status=1,
        )
        self.instance = PortalWidgetInstance.objects.create(
            page=self.page,
            widget_type=self.widget_type,
            title="通知公告",
            scope_type=3,
            status=1,
            slot="left",
            sort=1,
        )

    def _page_version(self):
        response = self.client.get("/api/portal/home/")
        self.assertEqual(response.status_code, 200)
        return response.data["data"]["page"]["version"]

    def test_home_returns_template_version(self):
        version = self._page_version()
        self.assertTrue(version)

    def test_rollout_policy_can_disable_engine_and_records_audit(self):
        response = self.client.put(
            "/api/portal/home-rollout/",
            {
                "enabled": False,
                "environments": [],
                "department_ids": [],
                "fallback_enabled": True,
                "failure_threshold": 2,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(response.data["data"]["enabled"])
        home = self.client.get("/api/portal/home/")
        self.assertEqual(home.status_code, 200, home.data)
        self.assertFalse(home.data["data"]["rollout"]["use_engine"])
        self.assertIsNone(home.data["data"]["page"])
        self.assertTrue(PortalAuditLog.objects.filter(action="home_rollout_update").exists())

    def test_rollout_department_scope_falls_back_for_user_outside_scope(self):
        response = self.client.put(
            "/api/portal/home-rollout/",
            {"enabled": True, "department_ids": [999999], "fallback_enabled": True, "failure_threshold": 1},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

        normal_user = Users.objects.create(
            username="portal-rollout-user",
            name="灰度测试用户",
            is_active=True,
        )
        normal_client = APIClient()
        normal_client.force_authenticate(user=normal_user)
        home = normal_client.get("/api/portal/home/")
        self.assertEqual(home.status_code, 200, home.data)
        self.assertFalse(home.data["data"]["rollout"]["use_engine"])
        self.assertEqual(home.data["data"]["rollout"]["reason"], "department_not_in_rollout")

    def test_rollout_policy_rejects_unknown_fields(self):
        response = self.client.put(
            "/api/portal/home-rollout/",
            {"enabled": True, "secret": "must not be stored"},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.data)

    def test_template_cache_does_not_cache_personal_layout_result(self):
        from .template_cache import get_portal_template

        # 先建立模板缓存，随后只修改个人覆盖层。
        template = get_portal_template(self.page)
        self.assertEqual(template["instances"][0]["id"], self.instance.id)

        user = Users.objects.create(
            username="portal-cache-user",
            name="缓存边界测试用户",
            is_active=True,
        )
        user_client = APIClient()
        user_client.force_authenticate(user=user)
        first = user_client.get("/api/portal/home/")
        self.assertIn(self.instance.id, [item["id"] for item in first.data["data"]["widgets"]])

        PortalUserLayout.objects.create(user=user, instance=self.instance, hidden=True)
        second = user_client.get("/api/portal/home/")
        self.assertNotIn(self.instance.id, [item["id"] for item in second.data["data"]["widgets"]])

    def test_template_cache_revision_invalidates_after_instance_save(self):
        from .template_cache import get_portal_template

        get_portal_template(self.page)
        self.instance.title = "缓存失效后的标题"
        with self.captureOnCommitCallbacks(execute=True):
            self.instance.save(update_fields=["title", "update_datetime"])

        template = get_portal_template(self.page)
        self.assertEqual(template["instances"][0]["title"], "缓存失效后的标题")

    def test_telemetry_accepts_low_risk_home_event_without_authentication(self):
        response = APIClient().post(
            "/api/portal/telemetry/",
            {
                "event": "home_request",
                "page_code": "home",
                "duration_ms": 42,
                "preview": False,
                "status": "success",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"], {"accepted": True})

    def test_telemetry_rejects_unapproved_fields_and_widget_error_details(self):
        response = APIClient().post(
            "/api/portal/telemetry/",
            {
                "event": "widget_error",
                "page_code": "home",
                "widget_id": self.instance.id,
                "widget_type": self.widget_type.code,
                "duration_ms": 20,
                "failure_type": "runtime",
                "status": "failure",
                "message": "this must never be collected",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400, response.data)

    def test_personal_layout_rejects_unknown_slot(self):
        response = self.client.post(
            "/api/portal/user-layout/",
            {
                "page_version": self._page_version(),
                "overrides": [{"instance": self.instance.id, "slot": "unknown"}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(PortalUserLayout.objects.filter(user=self.user).exists())

    def test_personal_layout_rejects_stale_template_version(self):
        old_version = self._page_version()
        PortalPage.objects.filter(id=self.page.id).update(
            update_datetime=timezone.now() + timedelta(minutes=1)
        )

        response = self.client.post(
            "/api/portal/user-layout/",
            {
                "page_version": old_version,
                "overrides": [{"instance": self.instance.id, "slot": "right", "sort": 1}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 409)
        self.assertFalse(PortalUserLayout.objects.filter(user=self.user).exists())

    def test_personal_layout_saves_template_and_user_widget_positions_together(self):
        personal = PortalUserWidget.objects.create(
            user=self.user,
            widget_type=self.widget_type,
            title="个人列表",
            slot="left",
            sort=9,
        )

        response = self.client.post(
            "/api/portal/user-layout/",
            {
                "page_version": self._page_version(),
                "overrides": [{"instance": self.instance.id, "slot": "right", "sort": 2}],
                "user_widgets": [{"id": personal.id, "slot": "right", "sort": 1}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["saved"], 1)
        self.assertEqual(response.data["data"]["user_widgets_updated"], 1)
        self.assertEqual(
            PortalUserLayout.objects.get(user=self.user, instance=self.instance).slot,
            "right",
        )
        personal.refresh_from_db()
        self.assertEqual(personal.slot, "right")
        self.assertEqual(personal.sort, 1)

    def test_personal_layout_rejects_invalid_user_widget_without_partial_write(self):
        personal = PortalUserWidget.objects.create(
            user=self.user,
            widget_type=self.widget_type,
            title="个人列表",
            slot="left",
            sort=9,
        )

        response = self.client.post(
            "/api/portal/user-layout/",
            {
                "page_version": self._page_version(),
                "overrides": [{"instance": self.instance.id, "slot": "right", "sort": 2}],
                "user_widgets": [{"id": personal.id, "slot": "unknown", "sort": 1}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(PortalUserLayout.objects.filter(user=self.user).exists())
        personal.refresh_from_db()
        self.assertEqual(personal.slot, "left")
        self.assertEqual(personal.sort, 9)

    def test_personal_layout_stages_add_remove_and_hide_in_one_commit(self):
        personal = PortalUserWidget.objects.create(
            user=self.user, widget_type=self.widget_type, title="旧组件", slot="left", sort=2,
        )
        response = self.client.post("/api/portal/user-layout/", {
            "page_version": self._page_version(),
            "overrides": [{"instance": self.instance.id, "hidden": True}],
            "remove_widgets": [personal.id],
            "add_widgets": [{"widget_type": self.widget_type.id, "title": "新组件", "slot": "right", "sort": 2}],
        }, format="json")

        self.assertEqual(response.status_code, 200, response.data)
        data = self.client.get("/api/portal/home/").data["data"]
        self.assertEqual([item["title"] for item in data["widgets"]], ["新组件"])
        self.assertEqual([item["id"] for item in data["hiddenWidgets"]], [self.instance.id])
        restore = self.client.post("/api/portal/user-layout/", {
            "overrides": [{"instance": self.instance.id, "slot": "left", "sort": 1, "hidden": False}],
        }, format="json")
        self.assertEqual(restore.status_code, 200, restore.data)
        self.assertEqual(self.client.get("/api/portal/home/").data["data"]["hiddenWidgets"], [])

    def test_personal_layout_rolls_back_a_failed_batch(self):
        personal = PortalUserWidget.objects.create(
            user=self.user, widget_type=self.widget_type, title="已有组件", slot="left", sort=2,
        )
        response = self.client.post("/api/portal/user-layout/", {
            "remove_widgets": [personal.id],
            "overrides": [{"instance": self.instance.id, "hidden": True}],
            "add_widgets": [
                {"widget_type": self.widget_type.id, "title": "有效组件", "slot": "right", "sort": 1},
                {"widget_type": self.widget_type.id, "title": "无效组件", "slot": "unknown", "sort": 2},
            ],
        }, format="json")

        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(list(PortalUserWidget.objects.filter(user=self.user).values_list("title", flat=True)), ["已有组件"])
        self.assertFalse(PortalUserLayout.objects.filter(user=self.user).exists())

    def test_required_template_card_ignores_old_hidden_preference_and_rejects_new_one(self):
        PortalUserLayout.objects.create(user=self.user, instance=self.instance, hidden=True)
        self.instance.chrome = {"personalizationRequired": True}
        self.instance.save(update_fields=["chrome"])

        data = self.client.get("/api/portal/home/").data["data"]
        self.assertEqual(data["hiddenWidgets"], [])
        self.assertTrue(data["widgets"][0]["required"])
        response = self.client.post("/api/portal/user-layout/", {
            "overrides": [{"instance": self.instance.id, "hidden": True}],
        }, format="json")
        self.assertEqual(response.status_code, 400, response.data)

    def test_admin_batch_layout_validates_versions_and_creates_revision(self):
        old_version = self._page_version()
        response = self.client.put(
            "/api/portal/widget-instances/batch_layout/",
            {
                "page_id": self.page.id,
                "page_version": old_version,
                "note": "测试排版",
                "items": [{"id": self.instance.id, "slot": "right", "sort": 1}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"]["updated"], 1)
        self.instance.refresh_from_db()
        self.assertEqual(self.instance.slot, "right")
        self.assertEqual(PortalPageLayoutRevision.objects.filter(page=self.page).count(), 1)
        self.assertTrue(PortalAuditLog.objects.filter(action="layout_save", page=self.page).exists())

        stale_response = self.client.put(
            "/api/portal/widget-instances/batch_layout/",
            {
                "page_id": self.page.id,
                "page_version": old_version,
                "items": [{"id": self.instance.id, "slot": "left", "sort": 1}],
            },
            format="json",
        )
        self.assertEqual(stale_response.status_code, 409)
        self.instance.refresh_from_db()
        self.assertEqual(self.instance.slot, "right")

    def test_admin_batch_layout_rejects_unknown_slot_without_write(self):
        response = self.client.put(
            "/api/portal/widget-instances/batch_layout/",
            {
                "page_id": self.page.id,
                "items": [{"id": self.instance.id, "slot": "unknown", "sort": 1}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400, response.data)
        self.instance.refresh_from_db()
        self.assertEqual(self.instance.slot, "left")
        self.assertFalse(PortalPageLayoutRevision.objects.filter(page=self.page).exists())

    def test_admin_can_rollback_layout_revision(self):
        response = self.client.put(
            "/api/portal/widget-instances/batch_layout/",
            {
                "page_id": self.page.id,
                "items": [{"id": self.instance.id, "slot": "right", "sort": 1}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        revision = PortalPageLayoutRevision.objects.get(page=self.page)
        current_version = self._page_version()

        rollback_response = self.client.post(
            f"/api/portal/pages/{self.page.id}/rollback-layout/",
            {"revision_id": revision.id, "page_version": current_version},
            format="json",
        )

        self.assertEqual(rollback_response.status_code, 200, rollback_response.data)
        self.instance.refresh_from_db()
        self.assertEqual(self.instance.slot, "left")
        self.assertEqual(PortalPageLayoutRevision.objects.filter(page=self.page).count(), 2)
        self.assertTrue(PortalAuditLog.objects.filter(action="layout_rollback", page=self.page).exists())

        audit_response = self.client.get("/api/portal/audit-logs/", {"page_id": self.page.id})
        self.assertEqual(audit_response.status_code, 200, audit_response.data)
        self.assertEqual(audit_response.data["code"], 2000)
        self.assertGreaterEqual(len(audit_response.data["data"]), 2)

    def test_draft_is_isolated_until_publish_and_release_can_rollback(self):
        ensure_response = self.client.post(
            "/api/portal/pages/ensure-draft/",
            {"page_code": "home"},
            format="json",
        )

        self.assertEqual(ensure_response.status_code, 200, ensure_response.data)
        self.assertEqual(ensure_response.data["code"], 2000)
        draft = PortalPage.objects.get(code="home__draft")
        draft_instance = PortalWidgetInstance.objects.get(page=draft, source_instance=self.instance)
        draft_instance.title = "草稿标题"
        draft_instance.save()

        live_response = self.client.get("/api/portal/home/")
        self.assertFalse(any(widget["title"] == "草稿标题" for widget in live_response.data["data"]["widgets"]))

        preview_response = self.client.get(
            "/api/portal/home/",
            {"code": "home__draft", "preview": "draft"},
        )
        self.assertEqual(preview_response.status_code, 200, preview_response.data)
        self.assertTrue(any(widget["title"] == "草稿标题" for widget in preview_response.data["data"]["widgets"]))

        ensure_again = self.client.post(
            "/api/portal/pages/ensure-draft/",
            {"page_code": "home"},
            format="json",
        )
        first_publish = self.client.post(
            "/api/portal/pages/publish-draft/",
            {
                "page_code": "home",
                "draft_version": ensure_again.data["data"]["draft_version"],
                "note": "第一版门户",
            },
            format="json",
        )

        self.assertEqual(first_publish.status_code, 200, first_publish.data)
        first_release_id = first_publish.data["data"]["release_id"]
        self.instance.refresh_from_db()
        self.assertEqual(self.instance.title, "草稿标题")
        self.assertEqual(self.instance.id, draft_instance.source_instance_id)

        draft_instance.refresh_from_db()
        draft_instance.title = "第二版标题"
        draft_instance.save()
        ensure_third = self.client.post(
            "/api/portal/pages/ensure-draft/",
            {"page_code": "home"},
            format="json",
        )
        second_publish = self.client.post(
            "/api/portal/pages/publish-draft/",
            {
                "page_code": "home",
                "draft_version": ensure_third.data["data"]["draft_version"],
                "note": "第二版门户",
            },
            format="json",
        )
        self.assertEqual(second_publish.status_code, 200, second_publish.data)
        self.instance.refresh_from_db()
        self.assertEqual(self.instance.title, "第二版标题")

        current_version = self._page_version()
        rollback_response = self.client.post(
            "/api/portal/pages/rollback-release/",
            {
                "page_code": "home",
                "release_id": first_release_id,
                "page_version": current_version,
            },
            format="json",
        )
        self.assertEqual(rollback_response.status_code, 200, rollback_response.data)
        self.instance.refresh_from_db()
        self.assertEqual(self.instance.title, "草稿标题")
        self.assertEqual(PortalPageRelease.objects.filter(page=self.page).count(), 3)

        denied_preview = APIClient().get(
            "/api/portal/home/",
            {"code": "home__draft", "preview": "draft"},
        )
        self.assertEqual(denied_preview.status_code, 403, denied_preview.data)

    def test_admin_widget_instance_rejects_config_outside_schema(self):
        response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "异常组件",
                "slot": "left",
                "sort": 2,
                "scope_type": 3,
                "status": 1,
                "config": {"notInSchema": True},
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["code"], 4000)
        self.assertFalse(PortalWidgetInstance.objects.filter(title="异常组件").exists())

    def test_admin_widget_instance_supports_low_code_schema_contract(self):
        PortalWidgetType.objects.filter(id=self.widget_type.id).update(
            config_schema={
                "summary": {"type": "textarea", "required": True},
                "targetUrl": {"type": "url"},
                "count": {"type": "int", "min": 2, "max": 4},
            }
        )

        valid_response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "低代码配置卡片",
                "slot": "left",
                "sort": 2,
                "scope_type": 3,
                "status": 1,
                "config": {"summary": "可配置内容", "targetUrl": "/home", "count": 3},
            },
            format="json",
        )

        self.assertEqual(valid_response.status_code, 200, valid_response.data)
        self.assertEqual(valid_response.data["code"], 2000)
        self.assertTrue(PortalWidgetInstance.objects.filter(title="低代码配置卡片").exists())

        invalid_response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "越界配置卡片",
                "slot": "left",
                "sort": 3,
                "scope_type": 3,
                "status": 1,
                "config": {"targetUrl": "javascript:alert(1)", "count": 5},
            },
            format="json",
        )

        self.assertEqual(invalid_response.status_code, 200, invalid_response.data)
        self.assertEqual(invalid_response.data["code"], 4000)
        self.assertFalse(PortalWidgetInstance.objects.filter(title="越界配置卡片").exists())

    def test_low_code_schema_supports_labeled_options_and_typed_arrays(self):
        PortalWidgetType.objects.filter(id=self.widget_type.id).update(
            config_schema={
                "mode": {
                    "type": "enum",
                    "items": [{"value": "compact", "label": "紧凑模式"}],
                    "default": "compact",
                },
                "ids": {"type": "array", "items": "int", "minItems": 1},
            }
        )

        valid_response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "带选项组件",
                "slot": "left",
                "sort": 2,
                "scope_type": 3,
                "status": 1,
                "config": {"mode": "compact", "ids": [1, 2]},
            },
            format="json",
        )

        self.assertEqual(valid_response.status_code, 200, valid_response.data)
        self.assertEqual(valid_response.data["code"], 2000)

        invalid_response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "错误选项组件",
                "slot": "left",
                "sort": 3,
                "scope_type": 3,
                "status": 1,
                "config": {"mode": "full", "ids": ["not-int"]},
            },
            format="json",
        )

        self.assertEqual(invalid_response.status_code, 200, invalid_response.data)
        self.assertEqual(invalid_response.data["code"], 4000)
        self.assertFalse(PortalWidgetInstance.objects.filter(title="错误选项组件").exists())

    def test_low_code_applies_defaults_and_rejects_empty_required_values(self):
        PortalWidgetType.objects.filter(id=self.widget_type.id).update(
            config_schema={
                "summary": {"type": "textarea", "required": True},
                "count": {"type": "int", "default": 8, "min": 1, "max": 20},
            }
        )

        valid_response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "默认值组件",
                "slot": "left",
                "sort": 2,
                "scope_type": 3,
                "status": 1,
                "config": {"summary": "有默认值"},
            },
            format="json",
        )

        self.assertEqual(valid_response.data["code"], 2000, valid_response.data)
        self.assertEqual(valid_response.data["data"]["config"]["count"], 8)

        invalid_response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "空必填组件",
                "slot": "left",
                "sort": 3,
                "scope_type": 3,
                "status": 1,
                "config": {"summary": ""},
            },
            format="json",
        )

        self.assertEqual(invalid_response.data["code"], 4000, invalid_response.data)
        self.assertFalse(PortalWidgetInstance.objects.filter(title="空必填组件").exists())

    def test_low_code_visible_when_keeps_hidden_required_field_optional(self):
        PortalWidgetType.objects.filter(id=self.widget_type.id).update(
            config_schema={
                "advanced": {"type": "bool", "default": False},
                "advancedText": {
                    "type": "string",
                    "required": True,
                    "visibleWhen": {"field": "advanced", "equals": True},
                },
            }
        )

        hidden_response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "隐藏高级配置",
                "slot": "left",
                "sort": 2,
                "scope_type": 3,
                "status": 1,
                "config": {"advanced": False},
            },
            format="json",
        )
        self.assertEqual(hidden_response.data["code"], 2000, hidden_response.data)

        visible_response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "缺少高级配置",
                "slot": "left",
                "sort": 3,
                "scope_type": 3,
                "status": 1,
                "config": {"advanced": True},
            },
            format="json",
        )
        self.assertEqual(visible_response.data["code"], 4000, visible_response.data)

    def test_personal_widget_only_accepts_user_editable_schema_fields(self):
        PortalWidgetType.objects.filter(id=self.widget_type.id).update(
            config_schema={
                "count": {"type": "int", "default": 8, "userEditable": True},
                "lockedSource": {"type": "string", "default": "server", "userEditable": False},
            }
        )

        valid_response = self.client.post(
            "/api/portal/user-widgets/",
            {
                "widget_type": self.widget_type.id,
                "title": "个人可配置列表",
                "slot": "left",
                "sort": 1,
                "config": {"count": 4},
            },
            format="json",
        )

        self.assertEqual(valid_response.data["code"], 2000, valid_response.data)
        self.assertEqual(valid_response.data["data"]["config"]["lockedSource"], "server")

        invalid_response = self.client.post(
            "/api/portal/user-widgets/",
            {
                "widget_type": self.widget_type.id,
                "title": "个人越权配置",
                "slot": "left",
                "sort": 2,
                "config": {"lockedSource": "client"},
            },
            format="json",
        )

        self.assertEqual(invalid_response.data["code"], 4000, invalid_response.data)
        self.assertFalse(PortalUserWidget.objects.filter(title="个人越权配置").exists())

    def test_component_market_exposes_only_user_config_schema(self):
        PortalWidgetType.objects.filter(id=self.widget_type.id).update(
            config_schema={
                "count": {"type": "int", "default": 8, "userEditable": True},
                "internalSource": {"type": "string", "default": "server", "userEditable": False},
            }
        )

        response = self.client.get("/api/portal/widget-types/market/")

        self.assertEqual(response.status_code, 200, response.data)
        market_item = next(item for item in response.data["data"] if item["id"] == self.widget_type.id)
        self.assertEqual(set(market_item["config_schema"]), {"count"})
        self.assertEqual(set(market_item["user_config_schema"]), {"count"})

    def test_low_code_rejects_unregistered_data_adapter(self):
        response = self.client.post(
            "/api/portal/widget-instances/",
            {
                "page": self.page.id,
                "widget_type": self.widget_type.id,
                "title": "未登记适配器",
                "slot": "left",
                "sort": 2,
                "scope_type": 3,
                "status": 1,
                "data_adapter": "runtime:arbitrary",
            },
            format="json",
        )

        self.assertEqual(response.data["code"], 4000, response.data)
        self.assertFalse(PortalWidgetInstance.objects.filter(title="未登记适配器").exists())

    def test_widget_type_rejects_unsafe_low_code_schema_definition(self):
        payload = {
            "code": self.widget_type.code,
            "name": self.widget_type.name,
            "category": self.widget_type.category,
            "description": self.widget_type.description,
            "config_schema": {"run": {"type": "script"}},
            "default_chrome": self.widget_type.default_chrome,
            "default_slot": self.widget_type.default_slot,
            "default_w": self.widget_type.default_w,
            "default_h": self.widget_type.default_h,
            "is_builtin": self.widget_type.is_builtin,
            "allow_user_add": self.widget_type.allow_user_add,
            "status": self.widget_type.status,
            "sort": self.widget_type.sort,
        }

        response = self.client.put(
            f"/api/portal/widget-types/{self.widget_type.id}/",
            payload,
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["code"], 4000)
        self.widget_type.refresh_from_db()
        self.assertEqual(self.widget_type.config_schema["count"]["type"], "int")

    def test_personal_widget_rejects_unknown_config_field(self):
        response = self.client.post(
            "/api/portal/user-widgets/",
            {
                "widget_type": self.widget_type.id,
                "title": "个人列表",
                "slot": "left",
                "sort": 1,
                "config": {"notInSchema": True},
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["code"], 4000)
        self.assertFalse(PortalUserWidget.objects.filter(user=self.user).exists())

    def test_disabled_personal_widget_is_hidden_and_recovers_after_republish(self):
        personal = PortalUserWidget.objects.create(
            user=self.user,
            widget_type=self.widget_type,
            title="个人列表",
            slot="left",
            sort=1,
            config={"count": 8},
        )
        PortalWidgetType.objects.filter(id=self.widget_type.id).update(status=0)

        unavailable_response = self.client.get("/api/portal/home/")
        unavailable_data = unavailable_response.data["data"]
        self.assertFalse(any(widget["id"] == f"u{personal.id}" for widget in unavailable_data["widgets"]))
        self.assertEqual(unavailable_data["degraded"]["userWidgetCount"], 1)

        PortalWidgetType.objects.filter(id=self.widget_type.id).update(status=1)
        restored_response = self.client.get("/api/portal/home/")
        restored_widgets = restored_response.data["data"]["widgets"]
        self.assertTrue(any(widget["id"] == f"u{personal.id}" for widget in restored_widgets))
        self.assertEqual(restored_response.data["data"]["degraded"]["userWidgetCount"], 0)

    def test_cleanup_command_is_dry_run_by_default_and_soft_deletes_on_apply(self):
        personal = PortalUserWidget.objects.create(
            user=self.user,
            widget_type=self.widget_type,
            title="待清理列表",
            slot="left",
            sort=1,
        )
        PortalWidgetType.objects.filter(id=self.widget_type.id).update(status=0)
        PortalUserWidget.objects.filter(id=personal.id).update(
            update_datetime=timezone.now() - timedelta(days=120)
        )

        output = StringIO()
        call_command("cleanup_portal_user_widgets", "--older-than-days", "30", stdout=output)
        self.assertIn("dry-run", output.getvalue())
        self.assertTrue(PortalUserWidget.objects.filter(id=personal.id).exists())

        call_command("cleanup_portal_user_widgets", "--older-than-days", "30", "--apply", stdout=StringIO())
        self.assertFalse(PortalUserWidget.objects.filter(id=personal.id).exists())
