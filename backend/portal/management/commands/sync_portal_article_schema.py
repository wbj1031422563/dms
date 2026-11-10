"""存量环境只补文章列表的缺失配置，不重建首页或覆盖管理员定义。"""
from copy import deepcopy

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from portal.models import PortalAuditLog, PortalWidgetType
from portal.widget_definitions import ARTICLE_LIST_SCHEMA


class Command(BaseCommand):
    help = "仅补充 article-list 缺失的 Schema 字段/说明，保留已有约束与默认值"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="只报告待补充字段，不写数据库")

    @transaction.atomic
    def handle(self, *args, **options):
        widget_type = PortalWidgetType.objects.select_for_update().filter(code="article-list").first()
        if widget_type is None:
            raise CommandError("未登记文章列表组件类型，请先完成门户初始化")
        schema = deepcopy(widget_type.config_schema)
        if not isinstance(schema, dict):
            raise CommandError("当前 Schema 不是对象，请先在管理中心修正")
        changed = []
        for field, definition in ARTICLE_LIST_SCHEMA.items():
            if field not in schema:
                schema[field] = deepcopy(definition)
                changed.append(field)
            elif isinstance(schema[field], dict):
                for key in ("label", "note"):
                    if key in definition and key not in schema[field]:
                        schema[field][key] = definition[key]
                        changed.append(f"{field}.{key}")
        if options["dry_run"]:
            self.stdout.write("待补充：" + (", ".join(changed) or "无"))
            return
        if changed:
            widget_type.config_schema = schema
            widget_type.save(update_fields=["config_schema", "update_datetime"])
            PortalAuditLog.objects.create(
                action="widget_type_update", target_type="widget_type", target_id=str(widget_type.pk),
                summary="管理命令补充文章列表配置字段与说明（保留原定义）",
                after_data={"added_fields": changed},
            )
        self.stdout.write(self.style.SUCCESS("文章列表配置已同步：" + (", ".join(changed) or "无需修改")))
