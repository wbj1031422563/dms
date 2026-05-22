# -*- coding: utf-8 -*-
"""
将数据库中 MinIO file_url 字段由完整 URL 转为对象键（object key）。

用法:
  python manage.py migrate_minio_urls           # 预览（dry-run）
  python manage.py migrate_minio_urls --apply   # 实际执行更新

支持的表:
  - dvadmin_system_file_list  (FileList.file_url)
  - download_center           (DownloadCenter.file_url)
  - notice_attachment         (NoticeAttachment.file_url)
  - tool_software_file        (ToolSoftwareFile.file_url)

Notice.content 中的富文本内嵌图片 URL 不在此处处理，
由 NoticeDetailSerializer 在读取时动态重写为当前 MINIO_URL。
"""
from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "将数据库中 MinIO file_url 完整 URL 转为对象键（相对路径）"

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            default=False,
            help="实际执行更新；缺省为 dry-run 预览",
        )

    def _strip_prefix(self, full_url: str) -> str:
        """从完整 URL 提取对象键"""
        if not full_url or not full_url.startswith(("http://", "https://")):
            return full_url
        bucket = settings.MINIO_BUCKET
        minio_url = settings.MINIO_URL
        prefix = f"{minio_url}/{bucket}/"
        if full_url.startswith(prefix):
            return full_url[len(prefix):]
        marker = f"/{bucket}/"
        if marker in full_url:
            return full_url.split(marker, 1)[1]
        return full_url

    def _migrate_model(self, model_class, field_name, apply):
        """迁移指定模型的 file_url 字段"""
        qs = model_class.objects.filter(**{f"{field_name}__startswith": "http"})
        total = qs.count()
        if total == 0:
            self.stdout.write(f"  {model_class.__name__}.{field_name}: 无需迁移")
            return 0

        updated = 0
        for obj in qs.iterator():
            old_val = getattr(obj, field_name)
            new_val = self._strip_prefix(old_val)
            if old_val != new_val:
                if apply:
                    setattr(obj, field_name, new_val)
                    obj.save(update_fields=[field_name])
                updated += 1
                if updated <= 3:
                    self.stdout.write(f"    {old_val}")
                    self.stdout.write(f"    -> {new_val}")

        action = "已更新" if apply else "待更新"
        self.stdout.write(f"  {model_class.__name__}.{field_name}: {action} {updated}/{total} 条")
        return updated

    def handle(self, *args, **options):
        apply = options["apply"]
        mode = "执行模式" if apply else "预览模式（加 --apply 实际执行）"
        self.stdout.write(f"\n=== MinIO URL 迁移 [{mode}] ===\n")

        if not hasattr(settings, "MINIO_URL"):
            self.stdout.write(self.style.ERROR("未配置 MINIO_URL，无法迁移"))
            return

        self.stdout.write(f"当前 MINIO_URL: {settings.MINIO_URL}")
        self.stdout.write(f"当前 MINIO_BUCKET: {settings.MINIO_BUCKET}\n")

        total = 0

        from dvadmin.system.models import FileList, DownloadCenter
        total += self._migrate_model(FileList, "file_url", apply)
        total += self._migrate_model(DownloadCenter, "file_url", apply)

        try:
            from inform_notic.models import NoticeAttachment
            total += self._migrate_model(NoticeAttachment, "file_url", apply)
        except Exception:
            self.stdout.write("  NoticeAttachment: 模型不存在，跳过")

        try:
            from tool_software.models import ToolSoftwareFile
            total += self._migrate_model(ToolSoftwareFile, "file_url", apply)
        except Exception:
            self.stdout.write("  ToolSoftwareFile: 模型不存在，跳过")

        self.stdout.write(
            f"\n共 {total} 条记录{'已更新' if apply else '待更新'}"
        )
        self.stdout.write(
            "  (Notice.content 不处理，由序列化器在读取时动态重写)\n"
        )
