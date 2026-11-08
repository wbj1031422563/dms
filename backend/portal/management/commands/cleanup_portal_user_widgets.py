"""按门户个人组件保留策略清理已失效组件。

默认只报告，不修改数据；生产环境必须显式传 ``--apply`` 才会软删除。
"""

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from portal.models import PortalUserWidget


class Command(BaseCommand):
    help = "报告或清理超过保留期的已下架/已删除类型个人组件"

    def add_arguments(self, parser):
        parser.add_argument(
            "--older-than-days",
            type=int,
            default=90,
            help="仅处理最后更新时间早于指定天数的个人组件，默认 90 天",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="执行软删除；不传时只做 dry-run 报告",
        )

    def handle(self, *args, **options):
        older_than_days = options["older_than_days"]
        if older_than_days < 1:
            raise CommandError("--older-than-days 必须大于 0")

        cutoff = timezone.now() - timedelta(days=older_than_days)
        queryset = PortalUserWidget.objects.filter(
            Q(widget_type__status=0) | Q(widget_type__is_deleted=True),
            update_datetime__lt=cutoff,
        ).select_related("widget_type")
        count = queryset.count()

        if not options["apply"]:
            self.stdout.write(
                self.style.WARNING(
                    f"dry-run：发现 {count} 个超过 {older_than_days} 天的失效个人组件，未修改数据。"
                )
            )
            return

        updated = queryset.update(is_deleted=True, update_datetime=timezone.now())
        self.stdout.write(
            self.style.SUCCESS(
                f"已软删除 {updated} 个超过 {older_than_days} 天的失效个人组件。"
            )
        )
