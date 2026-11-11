"""另一台开发设备的 MySQL 门户初始化回归。"""
from io import StringIO
from pathlib import Path
from unittest import skipUnless

from django.core.management import call_command
from django.db import connection
from django.test import TestCase
from rest_framework.test import APIClient

from dvadmin.system.models import Menu, MenuButton, Role, RoleMenuButtonPermission, RoleMenuPermission, Users
from portal.management.commands.bootstrap_portal import BUTTONS, bootstrap_sql
from portal.models import PortalPage, PortalWidgetInstance, PortalWidgetType


@skipUnless(connection.vendor == "mysql", "MySQL 初始化 SQL")
class PortalBootstrapTests(TestCase):
    def test_initializer_repairs_missing_menu_and_home_and_preserves_edits(self):
        role = Role.objects.create(key="portal-test-admin", name="门户开发管理员")
        user = Users.objects.create(username="portal-bootstrap-user", is_staff=True)
        user.role.add(role)
        call_command("bootstrap_portal", apply=True, stdout=StringIO())
        menu = Menu.objects.get(web_path="/portal_admin")
        self.assertFalse(RoleMenuPermission.objects.filter(menu=menu).exists())
        page = PortalPage.objects.get(code="home")
        self.assertEqual(PortalWidgetInstance.objects.filter(page=page).count(), 9)
        self.assertEqual(PortalWidgetType.objects.count(), 10)
        self.assertEqual(MenuButton.objects.filter(menu=menu).count(), len(BUTTONS))
        page.name = "已配置的门户"
        page.save()
        widget = PortalWidgetInstance.objects.filter(page=page).first()
        widget.is_deleted = True
        widget.save()
        for _ in range(2):
            call_command("bootstrap_portal", apply=True, role_key=role.key, stdout=StringIO())
        page.refresh_from_db()
        self.assertEqual(page.name, "已配置的门户")
        self.assertEqual(PortalWidgetInstance.all_objects.filter(page=page).count(), 9)
        self.assertEqual(RoleMenuPermission.objects.filter(menu=menu, role=role).count(), 1)
        self.assertEqual(RoleMenuButtonPermission.objects.filter(role=role).count(), len(BUTTONS))
        client = APIClient()
        client.defaults["HTTP_USER_AGENT"] = "portal-bootstrap-test"
        client.force_authenticate(user)
        self.assertIn(menu.pk, [row["id"] for row in client.get("/api/system/menu/web_router/").data["data"]])
        self.assertEqual(client.post("/api/portal/pages/ensure-draft/", {"page_code": "home"}, format="json").data["code"], 2000)
        self.assertEqual(client.get("/api/portal/navigation-settings/").data["code"], 2000)

    def test_committed_sql_matches_defaults_for_standard_prefix(self):
        if PortalPage._meta.db_table != "dvadmin_portal_page":
            self.skipTest("源码 SQL 使用默认 dvadmin_ 前缀")
        sql = Path(__file__).with_name("sql").joinpath("portal_bootstrap.mysql.sql").read_text(encoding="utf-8")
        self.assertEqual(sql, bootstrap_sql())
