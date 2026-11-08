"""门户个人定制的安全边界和模板版本保护测试。"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from dvadmin.system.models import Users

from .models import PortalPage, PortalUserLayout, PortalUserWidget, PortalWidgetInstance, PortalWidgetType


class PortalPersonalizationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "portal-test"
        self.user = Users.objects.create(username="portal-test", name="门户测试用户")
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
