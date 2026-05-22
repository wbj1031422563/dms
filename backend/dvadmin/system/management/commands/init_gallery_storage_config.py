# -*- coding: utf-8 -*-
"""
初始化图库存储相关系统配置（本地 / MinIO 切换），并创建默认目录 backend/media/gallery。

用法：
  python manage.py init_gallery_storage_config
"""
from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = "初始化图库存储系统配置（gallery_storage），并创建 media/gallery 目录"

    def handle(self, *args, **options):
        from dvadmin.gallery.storage import DEFAULT_LOCAL_ROOT_REL, ensure_local_gallery_dirs, get_default_local_gallery_root
        from dvadmin.system.models import SystemConfig

        with transaction.atomic():
            parent, _ = SystemConfig.objects.get_or_create(
                key="gallery_storage",
                parent=None,
                defaults={
                    "title": "图库存储配置",
                    "value": None,
                    "sort": 50,
                    "status": False,
                    "form_item_type": 0,
                },
            )
            if parent.title != "图库存储配置":
                parent.title = "图库存储配置"
                parent.status = False
                parent.save(update_fields=["title", "status"])

            SystemConfig.objects.update_or_create(
                parent=parent,
                key="storage_engine",
                defaults={
                    "title": "图库存储引擎",
                    "value": "local",
                    "sort": 1,
                    "status": False,
                    "form_item_type": 4,
                    "placeholder": "local=本地 media/gallery，minio=MinIO",
                },
            )
            SystemConfig.objects.update_or_create(
                parent=parent,
                key="local_root_path",
                defaults={
                    "title": "本地图库目录",
                    "value": "",
                    "sort": 2,
                    "status": False,
                    "form_item_type": 0,
                    "placeholder": f"留空=默认 {DEFAULT_LOCAL_ROOT_REL}；或填 media/其它目录（相对 backend）",
                },
            )
            legacy = SystemConfig.objects.filter(parent=parent, key="local_media_subdir").first()
            if legacy:
                new_obj = SystemConfig.objects.filter(parent=parent, key="local_root_path").first()
                if new_obj and not (new_obj.value or "").strip() and (legacy.value or "").strip():
                    new_obj.value = legacy.value
                    new_obj.save(update_fields=["value"])
                legacy.delete()

        root = ensure_local_gallery_dirs()
        try:
            from application import dispatch

            dispatch.refresh_system_config()
        except Exception:
            pass

        self.stdout.write(self.style.SUCCESS(f"图库存储配置已初始化。默认目录：{get_default_local_gallery_root()}"))
        self.stdout.write(self.style.SUCCESS(f"已确保目录存在：{root}/original 与 {root}/thumb"))
