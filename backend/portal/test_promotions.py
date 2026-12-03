"""图文投放发布、可见性和图片授权。"""
from datetime import timedelta
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from dvadmin.gallery.models import GalleryAlbum, GalleryImage, MEDIA_TYPE_IMAGE
from dvadmin.system.models import Role, Users
from inform_notic.models import Notice, NoticeRecipient
from portal.models import PortalPage, PortalPageRelease, PortalPromotion, PortalPromotionReceipt


@override_settings(
    CACHES={
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "portal-promotion-tests",
        }
    }
)
class PortalPromotionTests(TestCase):
    root = "/api/portal/promotions/"

    def setUp(self):
        PortalPage.objects.create(code="home", name="门户")
        self.admin = Users.objects.create(username="promotion-admin", is_superuser=True, is_staff=True)
        self.reader = Users.objects.create(username="promotion-reader")
        self.other = Users.objects.create(username="promotion-other")
        self.role = Role.objects.create(name="投放范围", key="promotion-view")
        self.reader.role.add(self.role)
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "promotion-test"
        self.client.force_authenticate(self.admin)

    def success(self, result):
        self.assertEqual(result.data["code"], 2000, result.data)
        return result.data["data"]

    def create(self, **config):
        return self.success(self.client.post(self.root + "manage/", {"title": "门户通知", **config}, format="json"))

    def update(self, item, **changes):
        return self.client.put(self.root + f"manage/{item['id']}/", {"version": item["version"], "draft": {**item["draft"], **changes}}, format="json")

    def state(self, item, op="publish"):
        return self.client.post(self.root + f"{item['id']}/{op}/", {"version": item["version"]}, format="json")

    def upload(self, item):
        output = BytesIO()
        Image.new("RGBA", (20, 30), (21, 48, 93, 255)).save(output, "PNG")
        return self.success(self.client.post(self.root + f"{item['id']}/images/", {
            "file": SimpleUploadedFile("portal.png", output.getvalue(), content_type="image/png"),
        }, format="multipart"))["id"]

    def create_gallery_image(self):
        output = BytesIO()
        Image.new("RGB", (24, 18), (31, 78, 121)).save(output, "JPEG")
        album = GalleryAlbum.objects.create(name="门户共享素材", slug="portal-shared-assets", is_public=True, status=True)
        return GalleryImage.objects.create(
            album=album,
            title="共享培训海报",
            alt_text="共享培训海报",
            media_type=MEDIA_TYPE_IMAGE,
            mime_type="image/jpeg",
            image=SimpleUploadedFile("shared.jpg", output.getvalue(), content_type="image/jpeg"),
        )

    def test_private_image_and_formatted_snapshot_follow_audience_and_version(self):
        item = self.create(scope_type=1, target_ids=[self.role.pk])
        image_id = self.upload(item)
        blocks = [
            {"kind": "text", "ops": [{"insert": "研发动态", "attributes": {"size": "huge", "color": "#245599", "bold": True}}]},
            {"kind": "image", "image_id": image_id, "alt": "培训海报"},
        ]
        image_url = self.root + f"{item['id']}/images/{image_id}/"
        self.assertEqual(self.client.get(image_url, {"preview": 1}).status_code, 200)
        self.assertIsNone(self.success(self.client.get(self.root + "active/")))
        item = self.success(self.update(item, blocks=blocks, position={"preset": "custom", "x": 80, "y": 25, "width": 620}))
        item = self.success(self.state(item))
        self.success(self.update(item, title="未发布修改"))
        self.client.force_authenticate(self.reader)
        active = self.success(self.client.get(self.root + "active/"))
        self.assertEqual(active["title"], "门户通知")
        self.assertEqual(active["blocks"], blocks)
        self.assertEqual(active["position"]["x"], 80)
        image = self.client.get(image_url, {"version": 1, "page": "home"})
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image["Content-Type"], "image/png")
        self.assertEqual(image["Cache-Control"], "private, no-store")
        self.client.force_authenticate(self.other)
        self.assertIsNone(self.success(self.client.get(self.root + "active/")))
        self.assertEqual(self.client.get(image_url, {"version": 1, "page": "home"}).status_code, 404)
        self.assertEqual(self.client.get(image_url, {"preview": 1}).status_code, 404)
        self.assertEqual(self.client.get(self.root + "manage/").status_code, 403)
        self.assertFalse(PortalPromotionReceipt.objects.exists())

    def test_once_receipt_is_idempotent_and_disable_stops_delivery(self):
        item = self.create(blocks=[{"kind": "text", "ops": [{"insert": "测试内容"}]}])
        item = self.success(self.state(item))
        url = self.root + f"{item['id']}/events/"
        self.client.force_authenticate(self.reader)
        payload = {"page": "home", "version": 1, "event": "displayed"}
        self.assertTrue(self.success(self.client.post(url, payload, format="json"))["accepted"])
        self.assertFalse(self.success(self.client.post(url, payload, format="json"))["accepted"])
        self.assertTrue(self.success(self.client.post(url, {**payload, "event": "dismissed"}, format="json"))["accepted"])
        self.assertIsNone(self.success(self.client.get(self.root + "active/")))
        receipt = PortalPromotionReceipt.objects.get()
        self.assertIsNotNone(receipt.dismissed_at)
        self.client.force_authenticate(self.admin)
        summary = self.success(self.client.get(self.root + "manage/"))
        summary_item = next(row for row in summary["items"] if row["id"] == item["id"])
        self.assertEqual(summary_item["metrics"]["displayed"], 1)
        self.assertEqual(summary_item["metrics"]["dismissed"], 1)
        self.assertEqual(summary_item["runtime_status"]["code"], "active")
        detail = self.success(self.client.get(self.root + f"manage/{item['id']}/"))
        self.assertEqual(detail["metrics"]["dismissed"], 1)
        self.success(self.state(item, "disable"))
        detail = self.success(self.client.get(self.root + f"manage/{item['id']}/"))
        self.assertEqual(detail["runtime_status"]["code"], "disabled")
        self.client.force_authenticate(self.other)
        self.assertIsNone(self.success(self.client.get(self.root + "active/")))

    def test_rejects_invalid_position_image_and_stale_save(self):
        first = self.create()
        second = self.create(title="另一条")
        image_id = self.upload(second)
        self.assertNotEqual(self.update(first, blocks=[{"kind": "image", "image_id": image_id}]).data["code"], 2000)
        self.assertNotEqual(self.update(first, position={"preset": "custom", "x": 105, "y": 50}).data["code"], 2000)
        self.assertNotEqual(self.update(first, blocks=[{"kind": "text", "ops": [{"insert": {"image": "https://example.test"}}]}]).data["code"], 2000)
        response = self.client.post(self.root + f"{first['id']}/images/", {
            "file": SimpleUploadedFile("fake.png", b"invalid png", content_type="image/png"),
        }, format="multipart")
        self.assertNotEqual(response.data["code"], 2000)
        self.success(self.update(first, title="并发修改"))
        self.assertEqual(self.update(first, title="过期写入").status_code, 409)

    def test_schedule_and_priority_select_one_promotion(self):
        message = [{"kind": "text", "ops": [{"insert": "消息"}]}]
        future = self.create(blocks=message, priority=100, starts_at=(timezone.now() + timedelta(days=1)).isoformat())
        low = self.create(blocks=message, priority=5)
        high = self.create(blocks=message, priority=80)
        for item in (future, low, high):
            self.success(self.state(item))
        self.assertEqual(self.success(self.client.get(self.root + "active/"))["id"], high["id"])

    def test_controlled_topic_action_resolves_per_current_user(self):
        topic = PortalPage.objects.create(code="promotion-topic", name="投放专题", status=1, scope_type=3)
        PortalPageRelease.objects.create(page=topic, version=1, snapshot={})
        restricted = PortalPage.objects.create(code="restricted-topic", name="受限专题", status=1, scope_type=1)
        restricted.target_role.add(self.role)
        PortalPageRelease.objects.create(page=restricted, version=1, snapshot={})
        item = self.create(
            action={"kind": "topic", "id": restricted.pk, "label": "打开培训专题"},
            blocks=[{"kind": "text", "ops": [{"insert": "培训内容"}]}],
        )
        action_options = self.success(self.client.get(self.root + "manage/"))["action_options"]
        restricted_option = next(option for option in action_options if option["id"] == restricted.pk)
        self.assertEqual(restricted_option["code"], "restricted-topic")
        item = self.success(self.state(item))

        self.client.force_authenticate(self.reader)
        active = self.success(self.client.get(self.root + "active/"))
        self.assertEqual(active["action"], {
            "kind": "topic", "id": restricted.pk, "name": "受限专题", "label": "打开培训专题", "code": "restricted-topic",
        })

        self.client.force_authenticate(self.other)
        active = self.success(self.client.get(self.root + "active/"))
        self.assertIsNone(active["action"])

    def test_rejects_action_outside_authorized_catalog(self):
        item = self.create(blocks=[{"kind": "text", "ops": [{"insert": "测试内容"}]}])
        response = self.update(item, action={"kind": "menu", "id": 999999})
        self.assertNotEqual(response.data["code"], 2000)

    def test_controlled_notice_action_rechecks_recipient_at_runtime(self):
        notice = Notice.objects.create(
            title="门户培训公告",
            content="<p>培训安排</p>",
            notice_type="normal",
            status="published",
            publish_at=timezone.now(),
            scope_type=0,
            creator=self.admin,
            modifier=str(self.admin.id),
        )
        NoticeRecipient.objects.create(
            notice=notice,
            recipient=self.reader,
            push_status="pushed",
            creator=self.admin,
            modifier=str(self.admin.id),
        )
        item = self.create(
            action={"kind": "notice", "id": notice.pk, "label": "查看培训公告"},
            blocks=[{"kind": "text", "ops": [{"insert": "培训入口"}]}],
        )
        options = self.success(self.client.get(self.root + "manage/"))["action_options"]
        self.assertEqual(
            next(
                option
                for option in options
                if option["kind"] == "notice" and option["id"] == notice.pk
            )["kind"],
            "notice",
        )
        item = self.success(self.state(item))

        self.client.force_authenticate(self.reader)
        active = self.success(self.client.get(self.root + "active/"))
        self.assertEqual(active["action"], {
            "kind": "notice",
            "id": notice.pk,
            "name": "门户培训公告",
            "label": "查看培训公告",
            "notice_type": "normal",
        })
        self.client.force_authenticate(self.other)
        active = self.success(self.client.get(self.root + "active/"))
        self.assertIsNone(active["action"])

        self.client.force_authenticate(self.reader)
        detail = self.client.get("/api/notice/inbox/find_by_notice/", {"notice_id": notice.pk})
        self.assertEqual(detail.data["code"], 2000, detail.data)
        self.assertEqual(detail.data["data"]["title"], "门户培训公告")

    def test_rejects_unpublished_notice_action(self):
        notice = Notice.objects.create(
            title="草稿公告",
            content="<p>未发布</p>",
            status="draft",
            creator=self.admin,
            modifier=str(self.admin.id),
        )
        item = self.create(blocks=[{"kind": "text", "ops": [{"insert": "测试内容"}]}])
        response = self.update(item, action={"kind": "notice", "id": notice.pk})
        self.assertNotEqual(response.data["code"], 2000)

    def test_gallery_asset_can_be_linked_and_served_with_promotion_permissions(self):
        gallery_image = self.create_gallery_image()
        assets = self.success(self.client.get(self.root + "assets/?q=培训"))
        self.assertEqual(assets["items"][0]["id"], gallery_image.pk)
        item = self.create(scope_type=1, target_ids=[self.role.pk], blocks=[{"kind": "image", "image_id": None, "alt": ""}])
        linked = self.success(self.client.post(
            self.root + f"{item['id']}/images/link/",
            {"gallery_image_id": gallery_image.pk},
            format="json",
        ))
        self.assertEqual(linked["source"], "gallery")
        self.assertEqual(linked["gallery_image_id"], gallery_image.pk)
        item = self.success(self.update(item, blocks=[{"kind": "image", "image_id": linked["id"], "alt": "培训海报"}]))
        item = self.success(self.state(item))
        self.client.force_authenticate(self.reader)
        active = self.success(self.client.get(self.root + "active/"))
        self.assertEqual(active["blocks"][0]["image_id"], linked["id"])
        image = self.client.get(self.root + f"{item['id']}/images/{linked['id']}/", {"version": 1, "page": "home"})
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image["Content-Type"], "image/jpeg")
        published = PortalPromotion.objects.get(pk=item["id"]).published
        self.assertIn(str(linked["id"]), published["asset_snapshots"])
        GalleryImage.objects.filter(pk=gallery_image.pk).update(title="共享培训海报-新版本", update_datetime=timezone.now())
        self.assertIsNone(self.success(self.client.get(self.root + "active/")))
        self.client.force_authenticate(self.admin)
        detail = self.success(self.client.get(self.root + f"manage/{item['id']}/"))
        self.assertEqual(detail["runtime_status"]["code"], "asset_unavailable")
        self.assertIn("版本已变化", detail["runtime_status"]["reason"])
        self.client.force_authenticate(self.other)
        self.assertIsNone(self.success(self.client.get(self.root + "active/")))
        self.assertEqual(self.client.get(self.root + f"{item['id']}/images/{linked['id']}/", {"version": 1, "page": "home"}).status_code, 404)
