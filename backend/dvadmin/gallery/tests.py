from io import BytesIO
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image
from rest_framework.test import APIClient

from dvadmin.gallery.models import (
    GalleryAlbum,
    GalleryEnterprise,
    GalleryImage,
    GalleryMachineType,
    GalleryPlatform,
    GalleryTheme,
    MEDIA_TYPE_IMAGE,
    MEDIA_TYPE_VIDEO,
)
from dvadmin.gallery.serializers import GalleryAlbumSerializer, GalleryImageSerializer
from dvadmin.gallery.storage import is_safe_gallery_serve_path
from dvadmin.gallery.views import _dictionary_delete_block
from dvadmin.product.models import Product, ProductAsset, ProductVersion
from dvadmin.product.serializers import ProductAssetSerializer
from dvadmin.gallery.video_utils import normalize_video_title
from dvadmin.system.models import Users


class GalleryTiffTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp(prefix="dms-gallery-tiff-")
        self.settings_override = override_settings(MEDIA_ROOT=self.media_root)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        self.album = GalleryAlbum.objects.create(name="TIFF 测试相册", slug="tiff-test-album")
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "gallery-tiff-test"
        self.client.force_authenticate(Users.objects.create(username="gallery-tiff-admin", is_superuser=True))

    def tiff_upload(self):
        output = BytesIO()
        Image.new("RGB", (32, 24), (28, 92, 136)).save(output, format="TIFF")
        return SimpleUploadedFile("demo.tif", output.getvalue(), content_type="image/tiff")

    def test_tif_upload_is_converted_to_browser_safe_png(self):
        image = GalleryImage(
            album=self.album,
            title="测试 TIFF",
            media_type=MEDIA_TYPE_IMAGE,
            image=self.tiff_upload(),
        )

        image.save()
        image.refresh_from_db()

        self.assertTrue(image.image.name.lower().endswith(".png"))
        self.assertEqual(image.mime_type, "image/png")
        self.assertEqual(image.processing_info["converted_from"], "TIFF")
        self.assertTrue(image.thumbnail.name.lower().endswith(".jpg"))

    def test_bulk_upload_accepts_tif(self):
        response = self.client.post(
            "/api/gallery/images/bulk-upload/",
            {"album": self.album.pk, "images": [self.tiff_upload()]},
            format="multipart",
        )

        self.assertEqual(response.data["code"], 2000, response.data)
        self.assertEqual(response.data["data"]["created"], 1)
        self.assertEqual(response.data["data"]["failed"], 0)

    def test_video_title_removes_repeated_extensions_and_paths(self):
        self.assertEqual(normalize_video_title(r"C:\\uploads\\演示视频.mp4.mp4"), "演示视频")
        image = GalleryImage.objects.create(
            album=self.album,
            title="会议记录.webm.webm",
            media_type=MEDIA_TYPE_VIDEO,
        )

        image.refresh_from_db()
        self.assertEqual(image.title, "会议记录")

    def test_bulk_video_upload_keeps_one_display_name_without_extension(self):
        response = self.client.post(
            "/api/gallery/images/bulk-upload/",
            {
                "album": self.album.pk,
                "images": [SimpleUploadedFile("会议记录.mp4.mp4", b"not-a-real-video", content_type="video/mp4")],
            },
            format="multipart",
        )

        self.assertEqual(response.data["data"]["created"], 1, response.data)
        image = GalleryImage.objects.get(pk=response.data["data"]["created_items"][0]["id"])
        self.assertEqual(image.title, "会议记录")

    def test_custom_gallery_serve_allows_video_paths(self):
        self.assertTrue(is_safe_gallery_serve_path("gallery/video/demo.mp4"))
        self.assertFalse(is_safe_gallery_serve_path("gallery/video/../secret.mp4"))

    def test_bulk_upload_rejects_unknown_taxonomy(self):
        response = self.client.post(
            "/api/gallery/images/bulk-upload/",
            {
                "album": self.album.pk,
                "machine_type": "不存在的业务类型",
                "images": [self.tiff_upload()],
            },
            format="multipart",
        )

        self.assertNotEqual(response.data.get("code"), 2000, response.data)
        self.assertEqual(GalleryImage.objects.filter(album=self.album).count(), 0)


class GalleryRelationshipTests(TestCase):
    def setUp(self):
        self.album = GalleryAlbum.objects.create(name="关系测试相册", slug="relationship-test-album")
        self.other_album = GalleryAlbum.objects.create(name="关系测试相册2", slug="relationship-test-album-2")

    def test_album_cover_must_belong_to_album(self):
        image = GalleryImage.objects.create(album=self.other_album, title="另一相册图片")
        serializer = GalleryAlbumSerializer(
            instance=self.album,
            data={"cover_image": image.pk},
            partial=True,
        )
        self.assertFalse(serializer.is_valid())
        self.assertTrue(serializer.errors)
        self.assertIn("封面图片", serializer.errors)

    def test_bulk_move_repairs_source_and_target_covers(self):
        source_cover = GalleryImage.objects.create(album=self.album, title="源封面", is_cover=True)
        source_other = GalleryImage.objects.create(album=self.album, title="源备选")
        target_cover = GalleryImage.objects.create(album=self.other_album, title="目标封面", is_cover=True)
        self.album.cover_image_id = source_cover.pk
        self.album.save(update_fields=["cover_image"])
        self.other_album.cover_image_id = target_cover.pk
        self.other_album.save(update_fields=["cover_image"])

        client = APIClient()
        client.defaults["HTTP_USER_AGENT"] = "gallery-relationship-test"
        client.force_authenticate(Users.objects.create(username="gallery-relation-admin", is_superuser=True))
        response = client.post(
            "/api/gallery/images/bulk-move/",
            {"ids": [source_cover.pk], "album": self.other_album.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.album.refresh_from_db()
        self.other_album.refresh_from_db()
        source_cover.refresh_from_db()
        source_other.refresh_from_db()
        target_cover.refresh_from_db()
        self.assertEqual(source_cover.album_id, self.other_album.pk)
        self.assertEqual(self.album.cover_image_id, source_other.pk)
        self.assertTrue(source_other.is_cover)
        self.assertEqual(self.other_album.cover_image_id, source_cover.pk)
        self.assertTrue(source_cover.is_cover)
        self.assertFalse(target_cover.is_cover)

    def test_image_taxonomy_rejects_cross_branch_values(self):
        enterprise = GalleryEnterprise.objects.create(name="关系测试企业")
        machine = GalleryMachineType.objects.create(name="轮式关系测试", enterprise=enterprise)
        other_machine = GalleryMachineType.objects.create(name="履带关系测试", enterprise=enterprise)
        platform = GalleryPlatform.objects.create(name="轮式平台关系测试", business=machine)
        theme = GalleryTheme.objects.create(name="轮式机型关系测试", parent_platform=platform)
        image = GalleryImage.objects.create(
            album=self.album,
            title="关系图片",
            machine_type=machine.name,
            platform=platform.name,
            scene=theme.name,
        )
        serializer = GalleryImageSerializer(
            instance=image,
            data={"machine_type": other_machine.name, "platform": platform.name, "scene": theme.name},
            partial=True,
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("平台/渠道", serializer.errors)

    def test_dictionary_delete_is_blocked_when_images_use_it(self):
        machine = GalleryMachineType.objects.create(name="正在使用的业务")
        GalleryImage.objects.create(album=self.album, title="使用中字典图片", machine_type=machine.name)

        message = _dictionary_delete_block("machine_type", [machine.pk])

        self.assertIsNotNone(message)
        self.assertIn("图片", message)


class ProductAssetRelationshipTests(TestCase):
    def setUp(self):
        album = GalleryAlbum.objects.create(name="产品关系相册", slug="product-relationship-album")
        self.image = GalleryImage.objects.create(album=album, title="产品关系图片")
        self.product = Product.objects.create(name="产品A", code="REL-A")
        self.other_product = Product.objects.create(name="产品B", code="REL-B")
        self.version = ProductVersion.objects.create(product=self.other_product, version="v2")

    def test_version_must_belong_to_product(self):
        serializer = ProductAssetSerializer(
            data={
                "product": self.product.pk,
                "gallery_image": self.image.pk,
                "version": self.version.pk,
            }
        )
        self.assertFalse(serializer.is_valid())
        self.assertTrue(any("版本" in key for key in serializer.errors))

    def test_main_asset_is_unique_for_product_scope(self):
        first = ProductAsset.objects.create(product=self.product, gallery_image=self.image, is_main=True)
        second_image = GalleryImage.objects.create(
            album=self.image.album,
            title="产品关系图片2",
        )
        serializer = ProductAssetSerializer(
            data={
                "product": self.product.pk,
                "gallery_image": second_image.pk,
                "is_main": True,
            }
        )
        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()
        first.refresh_from_db()
        self.assertFalse(first.is_main)


class GalleryDataQualityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.client.defaults["HTTP_USER_AGENT"] = "gallery-quality-test"
        self.client.force_authenticate(Users.objects.create(username="gallery-quality-admin", is_superuser=True))
        self.album = GalleryAlbum.objects.create(name="质量检查相册", slug="quality-check-album")

    def test_data_quality_endpoint_is_read_only_report(self):
        GalleryImage.objects.create(
            album=self.album,
            title="历史分类图片",
            machine_type="未登记业务",
        )

        response = self.client.get("/api/gallery/data-quality/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["code"], 2000)
        self.assertIn("summary", response.data["data"])
        self.assertIn("issues", response.data["data"])
        self.assertTrue(any(item["code"] == "image_unknown_machine_type" for item in response.data["data"]["issues"]))

    def test_cover_repair_requires_preview_confirmation(self):
        first = GalleryImage.objects.create(album=self.album, title="第一张封面", is_cover=True)
        second = GalleryImage.objects.create(album=self.album, title="第二张封面", is_cover=True)

        preview = self.client.post(
            "/api/gallery/data-quality/repair/",
            {"action": "repair_album_covers", "album_ids": [self.album.pk]},
            format="json",
        )

        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data["data"]["mode"], "preview")
        self.assertTrue(preview.data["data"]["requires_confirmation"])
        self.assertEqual(GalleryImage.objects.filter(album=self.album, is_cover=True).count(), 2)

        executed = self.client.post(
            "/api/gallery/data-quality/repair/",
            {"action": "repair_album_covers", "album_ids": [self.album.pk], "confirm": True},
            format="json",
        )

        self.assertEqual(executed.status_code, 200)
        self.assertEqual(executed.data["data"]["mode"], "executed")
        self.assertEqual(GalleryImage.objects.filter(album=self.album, is_cover=True).count(), 1)
        self.album.refresh_from_db()
        self.assertEqual(self.album.cover_image_id, second.pk)
        first.refresh_from_db()
        self.assertFalse(first.is_cover)
