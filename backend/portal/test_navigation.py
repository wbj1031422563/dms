"""门户导航的写入版本、顺序、引用和实时可见性回归。"""
from django.test import TestCase
from rest_framework.test import APIClient

from dvadmin.system.models import Menu, Role, RoleMenuPermission, Users
from portal.models import PortalAuditLog, PortalPage, PortalPageRelease
from sso_apps.models import SsoAppLink


class PortalNavigationTests(TestCase):
    settings_url = "/api/portal/navigation-settings/"
    runtime_url = "/api/portal/navigation/"

    def setUp(self):
        self.home = PortalPage.objects.create(name="门户首页", code="home")
        self.topic = PortalPage.objects.create(name="研发专题", code="research", scope_type=1)
        PortalPageRelease.objects.create(page=self.topic, version=1, snapshot={})
        self.admin = Users.objects.create(username="navigation-admin", is_superuser=True, is_staff=True)
        self.reader = Users.objects.create(username="navigation-reader")
        self.other = Users.objects.create(username="navigation-other")
        role = Role.objects.create(name="门户测试", key="navigation-role")
        self.reader.role.add(role)
        self.topic.target_role.add(role)
        self.menu = Menu.objects.create(name="产品图库", web_path="/gallery", component="/gallery/index")
        RoleMenuPermission.objects.create(role=role, menu=self.menu)
        self.app = SsoAppLink.objects.create(name="研发应用", url="https://example.test/app", scope_type=1)
        self.app.target_role.add(role)
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "portal-navigation-test"
        self.client.force_authenticate(self.admin)

    def data(self, response):
        self.assertEqual(response.data["code"], 2000, response.data)
        return response.data["data"]

    def groups(self):
        return [
            {"name": "研发工作", "placement": "menu", "items": [
                {"kind": "app", "id": self.app.pk}, {"kind": "topic", "id": self.topic.pk},
            ]},
            {"name": "常用", "placement": "shortcuts", "items": [{"kind": "menu", "id": self.menu.pk}]},
        ]

    def save(self, groups, version=None):
        version = version or self.data(self.client.get(self.settings_url))["version"]
        return self.client.put(self.settings_url, {"version": version, "groups": groups}, format="json")

    def render(self):
        return self.data(self.client.get(self.runtime_url))["groups"]

    def test_references_resolve_in_order_and_follow_source_permissions(self):
        self.data(self.save(self.groups()))
        self.client.force_authenticate(self.reader)
        rendered = self.render()
        self.assertEqual([group["placement"] for group in rendered], ["menu", "shortcuts"])
        self.assertEqual([row["kind"] for row in rendered[0]["items"]], ["app", "topic"])
        self.assertEqual(rendered[0]["items"][0]["app"]["url"], "https://example.test/app")
        self.assertEqual(rendered[1]["items"][0]["path"], "/gallery")
        self.client.force_authenticate(self.other)
        self.assertEqual(self.render(), [])
        self.assertEqual(self.client.get(self.settings_url).status_code, 403)
        self.assertEqual(self.client.put(self.settings_url, {}, format="json").status_code, 403)
        self.client.force_authenticate(self.reader)
        Menu.objects.filter(pk=self.menu.pk).update(status=False)
        SsoAppLink.objects.filter(pk=self.app.pk).update(is_enabled=False)
        PortalPage.objects.filter(pk=self.topic.pk).update(status=0)
        self.assertEqual(self.render(), [])
        routes = self.data(self.client.get("/api/system/menu/web_router/"))
        self.assertNotIn(self.menu.pk, [row["id"] for row in routes])

    def test_default_explicit_empty_and_restore_are_distinct(self):
        default_groups = self.render()
        self.assertEqual(default_groups[0]["items"][0]["code"], self.topic.code)
        self.assertEqual(default_groups[1]["name"], "功能导航")
        self.assertEqual(default_groups[1]["items"][0]["path"], self.menu.web_path)
        self.data(self.save([]))
        self.assertEqual(self.render(), [])
        self.data(self.save(None))
        self.assertEqual(self.render()[0]["name"], "专题门户")
        self.assertEqual(self.render()[1]["name"], "功能导航")
        self.assertEqual(PortalAuditLog.objects.filter(action="navigation_update").count(), 2)

    def test_stale_write_leaves_latest_configuration_in_place(self):
        initial = self.data(self.client.get(self.settings_url))["version"]
        saved = self.data(self.save(self.groups(), initial))
        self.assertNotEqual(initial, saved["version"])
        self.assertEqual(self.save([], initial).status_code, 409)
        self.assertEqual(self.data(self.client.get(self.settings_url))["groups"], self.groups())
        self.home.refresh_from_db()
        self.assertEqual(self.home.navigation_config, {"groups": self.groups()})

    def test_missing_duplicate_and_unsafe_targets_are_rejected_atomically(self):
        groups = self.groups()
        groups[0]["items"].append(groups[0]["items"][0])
        self.assertNotEqual(self.save(groups).data["code"], 2000)
        groups[0]["items"] = [{"kind": "topic", "id": self.topic.pk + 1000}]
        self.assertEqual(self.save(groups).status_code, 400)
        Menu.objects.filter(pk=self.menu.pk).update(web_path="//example.test")
        self.assertEqual(self.save(self.groups()).status_code, 400)
        self.home.refresh_from_db()
        self.assertEqual(self.home.navigation_config, {})
        self.assertFalse(PortalAuditLog.objects.filter(action="navigation_update").exists())
