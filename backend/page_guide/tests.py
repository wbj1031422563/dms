"""引导写入权限、原子保存、发布边界与用户播放记录。"""
import hashlib
import json

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from dvadmin.system.models import Users
from page_guide.contracts import guide_revision
from page_guide.models import PageGuideStep, PageGuideTour, PageGuideUserRecord


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class PageGuideTests(TestCase):
    def setUp(self):
        self.admin = Users.objects.create(username="guide-admin", is_superuser=True, is_active=True)
        self.reader = Users.objects.create(username="guide-reader", is_active=True)
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "guide-tests"
        self.client.force_authenticate(self.admin)
        self.tour = PageGuideTour.objects.create(name="测试引导", code="test-guide", route="/home")
        self.step = PageGuideStep.objects.create(tour=self.tour, target="#guide-test", title="原步骤")
        self.root = "/api/page_guide/tours/"

    def post_steps(self, steps, revision=None):
        payload = {"steps": steps}
        if revision is not None:
            payload["base_revision"] = revision
        return self.client.post(f"{self.root}{self.tour.pk}/save_steps/", payload, format="json")

    def publish(self):
        response = self.client.put(f"{self.root}{self.tour.pk}/", {"is_enabled": True}, format="json")
        self.assertEqual(response.data["code"], 2000)
        self.tour.refresh_from_db()

    def test_reader_cannot_write_steps_or_reset_records(self):
        PageGuideUserRecord.objects.create(tour=self.tour, user=self.reader)
        self.client.force_authenticate(self.reader)
        self.assertNotEqual(self.post_steps([{ "target": "#new" }]).data.get("code"), 2000)
        response = self.client.post(f"{self.root}{self.tour.pk}/reset/")
        self.assertNotEqual(response.data.get("code"), 2000)
        self.assertEqual(self.tour.steps.get().title, "原步骤")
        self.assertEqual(PageGuideUserRecord.objects.count(), 1)
        self.assertFalse(self.client.get(self.root + "capabilities/").data["data"]["edit"])

    def test_malformed_steps_never_remove_old_content(self):
        for invalid in (None, "not-array", [{"target": "#valid"}, {"target": ""}], [{"target": "body"}], [{"target": "#x", "route": "//outside.test"}], [{"target": "#x", "description": "a" * 2001}], [{"target": "#x"}] * 41):
            with self.subTest(invalid=str(invalid)[:40]):
                response = self.post_steps(invalid)
                self.assertNotEqual(response.data.get("code"), 2000)
                self.assertLess(response.status_code, 500)
                self.assertEqual(self.tour.steps.get().pk, self.step.pk)

    def test_steps_save_returns_version_and_detects_conflict(self):
        base = guide_revision(self.tour)
        response = self.post_steps([{"target": "#new", "title": "新步骤"}], base)
        self.assertEqual(response.data["code"], 2000)
        self.assertNotEqual(response.data["data"]["revision"], base)
        self.assertEqual(response.data["data"]["steps"][0]["order"], 1)
        conflict = self.post_steps([{"target": "#overwrite"}], base)
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(self.tour.steps.get().target, "#new")

    def test_follow_target_round_trips_and_participates_in_revision(self):
        steps = [
            {"target": "#before", "route": "/home"},
            {"target": "#navigate"},
            {"target": "#arrived", "route": "/portal_admin"},
        ]
        baseline = self.post_steps(steps).data["data"]
        steps[1]["follow_target"] = True
        updated = self.post_steps(steps, baseline["revision"]).data["data"]
        self.assertNotEqual(updated["revision"], baseline["revision"])
        self.assertEqual([s["follow_target"] for s in updated["steps"]], [False, True, False])
        self.publish()
        self.client.force_authenticate(self.reader)
        active = self.client.get(self.root + "active/", {"path": "/home"}).data["data"]
        self.assertEqual(active["revision"], updated["revision"])
        self.assertTrue(active["steps"][1]["follow_target"])

    def test_follow_target_requires_a_distinct_next_page_and_keeps_existing_steps_on_error(self):
        action = {"target": "#navigate", "route": "/home", "follow_target": True}
        for steps in (
            [action],
            [action, {"target": "#arrived"}],
            [action, {"target": "#arrived", "route": "/home/"}],
            [{**action, "route": ""}, {"target": "#arrived", "route": "/portal_admin"}],
        ):
            with self.subTest(steps=steps):
                self.assertNotEqual(self.post_steps(steps).data["code"], 2000)
                self.assertEqual(self.tour.steps.get().pk, self.step.pk)

    def test_default_step_mode_keeps_existing_revision(self):
        old_data = {
            "name": self.tour.name, "code": self.tour.code, "route": self.tour.route, "sort": self.tour.sort,
            "steps": [{"order": 1, "route": "", "target": "#guide-test", "title": "原步骤",
                       "description": "", "anchor_text": "", "anchor_src": ""}],
        }
        old_revision = hashlib.sha256(json.dumps(old_data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        self.assertEqual(guide_revision(self.tour), old_revision)

    def test_published_steps_are_read_only_until_taken_offline(self):
        self.publish()
        self.assertEqual(self.post_steps([{"target": "#new"}]).status_code, 409)
        rename = self.client.put(f"{self.root}{self.tour.pk}/", {"name": "覆盖正式引导"}, format="json")
        self.assertNotEqual(rename.data.get("code"), 2000)
        self.client.put(f"{self.root}{self.tour.pk}/", {"is_enabled": False}, format="json")
        self.assertEqual(self.post_steps([{"target": "#new"}]).data["code"], 2000)

    def test_cannot_publish_empty_tour(self):
        self.post_steps([])
        response = self.client.put(f"{self.root}{self.tour.pk}/", {"is_enabled": True}, format="json")
        self.assertNotEqual(response.data.get("code"), 2000)
        self.tour.refresh_from_db()
        self.assertFalse(self.tour.is_enabled)

    def test_route_matching_respects_segment_boundary(self):
        self.publish()
        self.client.force_authenticate(self.reader)
        for path, expected in [("/home", True), ("/home/details", True), ("/home-other", False)]:
            self.assertEqual(bool(self.client.get(self.root + "active/", {"path": path}).data["data"]), expected)

    def test_global_tour_does_not_force_another_first_page(self):
        self.tour.route = "*"
        self.tour.is_enabled = True
        self.tour.save()
        self.step.route = "/elsewhere"
        self.step.save()
        self.client.force_authenticate(self.reader)
        self.assertIsNone(self.client.get(self.root + "active/", {"path": "/home"}).data["data"])

    def test_completion_is_validated_and_idempotent(self):
        self.publish()
        self.client.force_authenticate(self.reader)
        revision = guide_revision(self.tour)
        payload = {"tour_id": self.tour.pk, "revision": revision, "outcome": "dismissed"}
        for _ in range(2):
            self.assertEqual(self.client.post(self.root + "complete/", payload, format="json").data["code"], 2000)
        record = PageGuideUserRecord.objects.get()
        self.assertEqual(record.user_id, self.reader.pk)
        self.assertEqual(record.outcome, "dismissed")
        self.assertEqual(record.revision, revision)
        self.assertIsNone(self.client.get(self.root + "active/", {"path": "/home"}).data["data"])

    def test_invalid_completion_cannot_create_orphan_records(self):
        self.publish()
        for payload in ([1], {}, {"tour_id": "bad"}, {"tour_id": 999999}, {"tour_id": self.tour.pk, "outcome": "unknown"}):
            response = self.client.post(self.root + "complete/", payload, format="json")
            self.assertNotEqual(response.data.get("code"), 2000)
            self.assertLess(response.status_code, 500)
        self.assertEqual(PageGuideUserRecord.objects.count(), 0)

    def test_old_playback_does_not_complete_new_configuration(self):
        old = guide_revision(self.tour)
        self.post_steps([{"target": "#updated"}])
        self.publish()
        response = self.client.post(self.root + "complete/", {"tour_id": self.tour.pk, "revision": old}, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(PageGuideUserRecord.objects.count(), 0)

    def test_new_published_configuration_can_be_shown_again(self):
        old = guide_revision(self.tour)
        PageGuideUserRecord.objects.create(tour=self.tour, user=self.reader, revision=old, outcome="completed")
        self.post_steps([{"target": "#updated"}])
        self.publish()
        self.client.force_authenticate(self.reader)
        self.assertIsNotNone(self.client.get(self.root + "active/", {"path": "/home"}).data["data"])

    def test_legacy_records_remain_respected_and_reset_removes_them(self):
        self.publish()
        PageGuideUserRecord.objects.create(tour=self.tour, user=self.reader)
        self.client.force_authenticate(self.reader)
        self.assertIsNone(self.client.get(self.root + "active/", {"path": "/home"}).data["data"])
        self.client.force_authenticate(self.admin)
        self.client.post(f"{self.root}{self.tour.pk}/reset/")
        self.assertEqual(PageGuideUserRecord.objects.count(), 0)

    def test_preview_requires_management_or_read_permission_and_writes_no_record(self):
        response = self.client.get(f"{self.root}{self.tour.pk}/preview/")
        self.assertEqual(response.data["code"], 2000)
        self.assertEqual(PageGuideUserRecord.objects.count(), 0)
        self.client.force_authenticate(self.reader)
        self.assertNotEqual(self.client.get(f"{self.root}{self.tour.pk}/preview/").data.get("code"), 2000)

    def test_updates_reject_stale_or_malformed_payloads(self):
        response = self.client.put(f"{self.root}{self.tour.pk}/", {"name": "覆盖", "base_revision": "0" * 64}, format="json")
        self.assertEqual(response.status_code, 409)
        response = self.client.put(f"{self.root}{self.tour.pk}/", [1], format="json")
        self.assertNotEqual(response.data.get("code"), 2000)

    def test_list_pagination_preserves_total_and_rejects_bad_page(self):
        response = self.client.get(self.root, {"page": 2, "limit": 10})
        self.assertEqual(response.data["total"], 1)
        self.assertEqual(response.data["data"], [])
        for page in ("invalid", "-1", "0"):
            response = self.client.get(self.root, {"page": page})
            self.assertNotEqual(response.data["code"], 2000)
            self.assertLess(response.status_code, 500)
            self.assertIn("页码必须", response.data["msg"])

    def test_create_and_route_validation(self):
        response = self.client.post(self.root, {"name": "新引导", "code": "new-guide", "route": "/portal_admin"}, format="json")
        self.assertEqual(response.data["code"], 2000)
        self.assertIn("revision", response.data["data"])
        for route in ("https://outside.test", "//outside", "/home?token=1", "/../home"):
            response = self.client.put(f"{self.root}{self.tour.pk}/", {"route": route}, format="json")
            self.assertNotEqual(response.data.get("code"), 2000)

    def test_deleted_code_and_invalid_sort_are_rejected_cleanly(self):
        self.tour.delete()
        response = self.client.post(self.root, {"name": "不能重用", "code": self.tour.code}, format="json")
        self.assertNotEqual(response.data.get("code"), 2000)
        self.assertLess(response.status_code, 500)
        other = PageGuideTour.objects.create(name="排序", code="sort-test")
        for value in (0, -1, 10000, "bad"):
            response = self.client.put(f"{self.root}{other.pk}/", {"sort": value}, format="json")
            self.assertNotEqual(response.data.get("code"), 2000)
