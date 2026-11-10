"""门户文章接入的真实 API 契约、可见范围与存量配置升级回归。"""
from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from daily_tips.models import DailyTip, DailyTipCategory
from dvadmin.system.models import Users
from inform_bulletin.models import BulletinItem
from inform_notic.models import Notice, NoticeRecipient
from portal.models import PortalAuditLog, PortalPage, PortalWidgetInstance, PortalWidgetType


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class PortalArticleFeedTests(TestCase):
    def setUp(self):
        self.user = Users.objects.create(username="article-reader", name="测试读者", is_active=True)
        self.other = Users.objects.create(username="other-reader", is_active=True)
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "portal-feed-test"
        self.client.force_authenticate(self.user)
        self.category = DailyTipCategory.objects.create(name="测试分类", code="feed-test")
        for index in range(3):
            BulletinItem.objects.create(title=f"资讯{index}", status="published", weight=index, publish_at=timezone.now())
            DailyTip.objects.create(title=f"贴士{index}", category=self.category, status="published", scope_type=3, weight=index)

    def test_home_pagination_keeps_order_and_visibility(self):
        for model, url, kwargs in [
            (BulletinItem, "/api/bulletin/public/home/", {}),
            (DailyTip, "/api/daily_tips/home/", {"category": self.category}),
        ]:
            with self.subTest(url=url):
                model.objects.create(title="草稿", status="draft", **kwargs)
                model.objects.create(title="不在首页", status="published", show_on_home=False, **kwargs)
                hidden = model.objects.create(title="其他人的内容", status="published", scope_type=0, **kwargs)
                hidden.target_user.add(self.other)
                first = self.client.get(url, {"page": 1, "limit": 2}).data
                second = self.client.get(url, {"page": 2, "limit": 2}).data
                self.assertEqual(first["code"], 2000)
                self.assertEqual(first["total"], 3)
                self.assertEqual(first["page"], 1)
                self.assertTrue(first["is_next"])
                self.assertEqual(second["page"], 2)
                self.assertFalse(second["is_next"])
                self.assertEqual(len(first["data"]), 2)
                self.assertEqual(len(second["data"]), 1)
                self.assertFalse(set(row["id"] for row in first["data"]) & set(row["id"] for row in second["data"]))
                prefix = "资讯" if model is BulletinItem else "贴士"
                self.assertEqual([row["title"] for row in first["data"] + second["data"]], [f"{prefix}2", f"{prefix}1", f"{prefix}0"])

    def test_legacy_home_shape_is_unchanged(self):
        for url in ("/api/bulletin/public/home/", "/api/daily_tips/home/"):
            body = self.client.get(url, {"limit": 2}).data
            self.assertEqual(body["code"], 2000)
            self.assertEqual(len(body["data"]), 2)
            self.assertNotIn("page", body)
            self.assertNotIn("total", body)

    def test_limits_and_invalid_pages_do_not_expand_or_crash(self):
        for model, url, cap, kwargs in [
            (BulletinItem, "/api/bulletin/public/home/", 50, {}),
            (DailyTip, "/api/daily_tips/home/", 20, {"category": self.category, "scope_type": 3}),
        ]:
            with self.subTest(url=url):
                model.objects.bulk_create([model(title=f"批量{i}", status="published", **kwargs) for i in range(cap)])
                body = self.client.get(url, {"page": 1, "limit": 99999}).data
                self.assertEqual(len(body["data"]), cap)
                self.assertEqual(body["limit"], cap)
                for value in ("abc", "0", "-1", "9999"):
                    response = self.client.get(url, {"page": value, "limit": 2})
                    self.assertLess(response.status_code, 500)
                    self.assertNotEqual(response.data.get("code"), 2000)

    def test_home_pagination_excludes_expired_and_deleted(self):
        BulletinItem.objects.create(title="过期", status="published", expire_at=timezone.now() - timedelta(days=1))
        BulletinItem.objects.create(title="已删除", status="published", is_deleted=True)
        DailyTip.objects.create(title="已到期", category=self.category, status="published", scope_type=3, publish_end=timezone.now().date() - timedelta(days=1))
        DailyTip.objects.create(title="已删除", category=self.category, status="published", scope_type=3, is_deleted=True)
        for url in ("/api/bulletin/public/home/", "/api/daily_tips/home/"):
            self.assertEqual(self.client.get(url, {"page": 1, "limit": 2}).data["total"], 3)

    def test_notice_categories_and_reading_boundary(self):
        for kind, read_status in [("urgent", "unread"), ("normal", "unread"), ("urgent", "read"), ("normal", "read")]:
            notice = Notice.objects.create(title=f"{kind}-{read_status}", content="正文", status="published", notice_type=kind)
            NoticeRecipient.objects.create(notice=notice, recipient=self.user, read_status=read_status)
            NoticeRecipient.objects.create(notice=notice, recipient=self.other, read_status=read_status)
        for query, expected in [({"notice_type": "urgent", "read_status": "unread"}, 1), ({"notice_type": "normal", "read_status": "unread"}, 1), ({"read_status": "read"}, 2)]:
            body = self.client.get("/api/notice/inbox/", {"page": 1, "limit": 1, **query}).data
            self.assertEqual(body["total"], expected)
        self.assertEqual(NoticeRecipient.objects.filter(recipient=self.user, read_status="unread").count(), 2)
        recipient = NoticeRecipient.objects.filter(recipient=self.user, read_status="unread").first()
        detail = self.client.get("/api/notice/inbox/find_by_notice/", {"notice_id": recipient.notice_id})
        self.assertEqual(detail.data["code"], 2000)
        recipient.refresh_from_db()
        self.assertEqual(recipient.read_status, "read")
        self.assertEqual(NoticeRecipient.objects.get(recipient=self.other, notice_id=recipient.notice_id).read_status, "unread")

    def test_home_requires_authentication(self):
        self.client.force_authenticate(user=None)
        for url in ("/api/bulletin/public/home/", "/api/daily_tips/home/"):
            response = self.client.get(url, {"page": 1})
            self.assertNotEqual(response.data.get("code"), 2000)

    def test_schema_upgrade_preserves_existing_definitions_and_instances(self):
        wt = PortalWidgetType.objects.create(code="article-list", name="文章", category="info", config_schema={"count": {"type": "int", "default": 12, "max": 50, "label": "自定义数量"}})
        page = PortalPage.objects.create(code="home", name="原首页", status=1)
        instance = PortalWidgetInstance.objects.create(page=page, widget_type=wt, title="原卡片", slot="left", config={"count": 12})
        call_command("sync_portal_article_schema", dry_run=True, stdout=StringIO())
        wt.refresh_from_db()
        self.assertNotIn("maxHeight", wt.config_schema)
        for _ in range(2):
            call_command("sync_portal_article_schema", stdout=StringIO())
        wt.refresh_from_db()
        instance.refresh_from_db()
        for key, value in {"type": "int", "default": 12, "max": 50, "label": "自定义数量"}.items():
            self.assertEqual(wt.config_schema["count"][key], value)
        self.assertEqual(wt.config_schema["maxHeight"]["default"], 240)
        self.assertEqual(instance.config, {"count": 12})
        self.assertEqual(PortalPage.objects.get(pk=page.pk).name, "原首页")
        self.assertEqual(PortalAuditLog.objects.filter(action="widget_type_update").count(), 1)
