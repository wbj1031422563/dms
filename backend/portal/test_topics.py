"""专题页面从创建、隔离到发布、授权和回滚的接口回归。"""
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from dvadmin.system.models import Dept, Role, Users
from portal.models import PortalPage, PortalUserWidget, PortalWidgetInstance, PortalWidgetType


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class PortalTopicTests(TestCase):
    catalog = "/api/portal/pages/topics/"
    navigation = "/api/portal/topic-navigation/"
    renderer = "/api/portal/home/"

    def setUp(self):
        self.admin = Users.objects.create(username="topic-admin", is_staff=True, is_superuser=True)
        self.reader = Users.objects.create(username="topic-reader")
        self.other = Users.objects.create(username="topic-other", is_staff=True)
        self.role = Role.objects.create(name="专题组", key="topic-group")
        self.reader.role.add(self.role)
        self.home = PortalPage.objects.create(name="首页", code="home", layout_config={"slots": [{"flag": "center", "size": "100%"}]})
        self.widget_type = PortalWidgetType.objects.create(code="profile-card", name="个人资料", status=1)
        self.card = PortalWidgetInstance.objects.create(page=self.home, widget_type=self.widget_type, title="首页卡片", slot="center")
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "portal-topic-test"
        self.client.force_authenticate(self.admin)

    def assert_success(self, result):
        self.assertEqual(result.data["code"], 2000, result.data)
        return result.data["data"]

    def create(self, code="research", **values):
        return self.assert_success(self.client.post(self.catalog, {"name": "研发专题", "code": code, **values}, format="json"))

    def publish(self, code="research"):
        report = self.assert_success(self.client.post("/api/portal/pages/publish-review/", {"page_code": code}, format="json"))
        return self.assert_success(self.client.post("/api/portal/pages/publish-draft/", {
            "page_code": code, "review_token": report["review_token"], "draft_version": report["draft_version"],
        }, format="json"))

    def settings(self, page, **values):
        return self.client.put(f"/api/portal/pages/{page['id']}/topic-settings/", values, format="json")

    def test_copy_is_independent_and_requires_first_publish(self):
        topic = self.create(copy_from="home")
        draft = PortalPage.objects.get(code="research__draft")
        clone = PortalWidgetInstance.objects.get(page=draft)
        self.assertIsNone(clone.source_instance_id)
        self.assertFalse(topic["has_release"])
        self.assertEqual(self.client.get(self.renderer, {"code": "research"}).status_code, 403)
        preview = self.assert_success(self.client.get(self.renderer, {"code": draft.code, "preview": "draft"}))
        self.assertEqual(preview["widgets"][0]["title"], "首页卡片")
        clone.title = "专题卡片"
        clone.save()
        self.publish()
        self.card.refresh_from_db()
        self.assertEqual(self.card.title, "首页卡片")
        PortalUserWidget.objects.create(user=self.reader, widget_type=self.widget_type, title="私人卡片", slot="center")
        self.client.force_authenticate(self.reader)
        formal = self.assert_success(self.client.get(self.renderer, {"code": "research"}))
        self.assertEqual([widget["title"] for widget in formal["widgets"]], ["专题卡片"])
        self.assertEqual(formal["page"]["name"], "研发专题")
        self.assertEqual(self.assert_success(self.client.get(self.navigation)), [{"code": "research", "name": "研发专题"}])

    def test_role_scope_controls_navigation_direct_url_and_copy(self):
        self.create(scope_type=1, target_role=[self.role.pk])
        self.publish()
        copy = self.create("research-copy", copy_from="research")
        self.assertEqual((copy["scope_type"], copy["target_role"]), (1, [self.role.pk]))
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get(self.renderer, {"code": "research"}).status_code, 200)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.assert_success(self.client.get(self.navigation)), [])
        self.assertEqual(self.client.get(self.renderer, {"code": "research"}).status_code, 403)
        self.assertEqual(self.client.get(self.renderer, {"code": "research__draft", "preview": "draft"}).status_code, 403)
        self.assertNotEqual(self.client.post(self.catalog, {"name": "无权", "code": "no-access"}, format="json").data["code"], 2000)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.renderer, {"code": "research"}).status_code, 403)

    def test_department_descendant_visibility_and_settings_validation(self):
        topic = self.create()
        self.publish()
        dept = Dept.objects.create(name="研发")
        child = Dept.objects.create(name="试验", parent=dept)
        self.reader.section_dept = child
        self.reader.save(update_fields=["section_dept"])
        self.assertNotEqual(self.settings(topic, scope_type=2, target_dept=[]).data["code"], 2000)
        self.assert_success(self.settings(topic, scope_type=2, target_dept=[dept.pk], status=1))
        self.client.force_authenticate(self.reader)
        self.assertEqual(self.client.get(self.renderer, {"code": "research"}).status_code, 200)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.renderer, {"code": "research"}).status_code, 403)

    def test_paused_topic_keeps_draft_and_does_not_reopen_on_rollback(self):
        topic = self.create(copy_from="home")
        first = self.publish()
        draft = PortalPage.objects.get(code="research__draft")
        PortalWidgetInstance.objects.filter(page=draft).update(title="后续版本")
        self.publish()
        self.assert_success(self.settings(topic, scope_type=3, status=0))
        self.assert_success(self.client.post("/api/portal/pages/rollback-release/", {
            "page_code": "research", "release_id": first["release_id"],
        }, format="json"))
        self.assertEqual(self.client.get(self.renderer, {"code": "research"}).status_code, 403)
        preview = self.assert_success(self.client.get(self.renderer, {"code": draft.code, "preview": "draft"}))
        self.assertEqual(preview["widgets"][0]["title"], "首页卡片")
        self.assertEqual(preview["page"]["name"], "研发专题")
        self.assert_success(self.settings(topic, scope_type=3, status=1))
        self.assertEqual(self.client.get(self.renderer, {"code": "research"}).status_code, 200)

    def test_invalid_codes_and_cross_page_release_operations(self):
        for code in ("home", "research__draft", "../research"):
            self.assertNotEqual(self.client.post(self.catalog, {"name": "无效", "code": code}, format="json").data["code"], 2000)
        self.create()
        self.create("another-topic")
        review = self.assert_success(self.client.post("/api/portal/pages/publish-review/", {"page_code": "research"}, format="json"))
        wrong_page = self.client.post("/api/portal/pages/publish-draft/", {
            "page_code": "another-topic", "review_token": review["review_token"],
        }, format="json")
        self.assertEqual(wrong_page.status_code, 409)
        first = self.publish()
        response = self.client.post("/api/portal/pages/rollback-release/", {
            "page_code": "another-topic", "release_id": first["release_id"],
        }, format="json")
        self.assertEqual(response.status_code, 404)
