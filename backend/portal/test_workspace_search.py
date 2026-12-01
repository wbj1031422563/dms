from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from dvadmin.system.models import Dept, Users
from inform_bulletin.models import BulletinItem
from sso_apps.models import SsoAppLink

from .workspace_search import RESULTS_PER_KIND


SEARCH_URL = "/api/portal/workspace/search/"


class WorkspaceSearchTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "portal-search-test"
        self.research = Dept.objects.create(name="研发部")
        self.quality = Dept.objects.create(name="质量部")
        self.engineer = Users.objects.create(username="portal-engineer", dept=self.research, is_active=True)
        self.reviewer = Users.objects.create(username="portal-reviewer", dept=self.quality, is_active=True)

    def test_search_uses_each_sources_existing_visibility_rules(self):
        open_app = SsoAppLink.objects.create(name="研发资料库", system_code="PLM", url="https://example.test/plm")
        private_app = SsoAppLink.objects.create(name="研发评审", url="https://example.test/review", scope_type=2)
        private_app.target_dept.add(self.quality)
        SsoAppLink.objects.create(name="研发停用入口", url="https://example.test/offline", is_enabled=False)
        public = BulletinItem.objects.create(title="研发公告", status="published", scope_type=2, content="正文不进入搜索结果")
        private = BulletinItem.objects.create(title="研发评审通知", status="published", scope_type=0)
        private.target_user.add(self.reviewer)
        BulletinItem.objects.create(title="研发草稿", status="draft", scope_type=2)
        BulletinItem.objects.create(
            title="研发过期资讯", status="published", scope_type=2, expire_at=timezone.now() - timedelta(days=1),
        )

        self.client.force_authenticate(user=self.engineer)
        response = self.client.get(SEARCH_URL, {"q": "研发"})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        data = response.data["data"]
        self.assertEqual([app["id"] for app in data["apps"]], [open_app.id])
        self.assertEqual(data["bulletins"], [{"id": public.id, "title": public.title, "publish_at": None}])

        self.client.force_authenticate(user=self.reviewer)
        data = self.client.get(SEARCH_URL, {"q": "研发"}).data["data"]
        self.assertEqual({app["id"] for app in data["apps"]}, {open_app.id, private_app.id})
        self.assertEqual({item["id"] for item in data["bulletins"]}, {public.id, private.id})

    def test_matches_system_code_and_limits_results(self):
        self.client.force_authenticate(user=self.engineer)
        for index in range(RESULTS_PER_KIND + 1):
            SsoAppLink.objects.create(name=f"资料入口 {index}", system_code=f"PLM-{index}", url="https://example.test/app")
            BulletinItem.objects.create(title=f"资料库更新 {index}", status="published", scope_type=2)
        result = self.client.get(SEARCH_URL, {"q": "plm 资料"}).data["data"]
        self.assertEqual(len(result["apps"]), RESULTS_PER_KIND)
        self.assertEqual(result["bulletins"], [])
        result = self.client.get(SEARCH_URL, {"q": "资料库"}).data["data"]
        self.assertEqual(len(result["bulletins"]), RESULTS_PER_KIND)

    def test_requires_login_and_a_bounded_keyword(self):
        self.assertIn(self.client.get(SEARCH_URL, {"q": "研发"}).status_code, (401, 403))
        self.client.force_authenticate(user=self.engineer)
        self.assertEqual(self.client.get(SEARCH_URL, {"q": "  "}).status_code, 400)
        self.assertEqual(self.client.get(SEARCH_URL, {"q": "研" * 81}).status_code, 400)
