"""历史组件契约升级：默认仅预检，显式 --apply 才写入。"""
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.exceptions import ValidationError

from portal.contracts import build_contract, checked_contract, validate_contract_config
from portal.models import PortalPage, PortalUserWidget, PortalWidgetInstance, PortalWidgetType
from portal.publishing import error_text


class Command(BaseCommand):
    help = "预检历史未绑定组件；--apply 事务冻结当前契约，不覆盖已有有效绑定"

    def add_arguments(self, parser):
        parser.add_argument("--page", default="home")
        parser.add_argument("--include-personal", action="store_true")
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["page"].endswith("__draft"):
            raise CommandError("草稿在发布时绑定，请选择正式页面")
        pages = PortalPage.objects.filter(code=options["page"])
        if options["apply"]:
            pages = pages.select_for_update()
        page = pages.first()
        if page is None:
            raise CommandError("正式页面不存在")
        templates = PortalWidgetInstance.objects.filter(page=page).order_by("pk")
        personal = PortalUserWidget.objects.order_by("pk") if options["include_personal"] else PortalUserWidget.objects.none()
        type_ids = set(templates.values_list("widget_type_id", flat=True)) | set(personal.values_list("widget_type_id", flat=True))
        types = PortalWidgetType.all_objects.filter(pk__in=type_ids).order_by("pk")
        if options["apply"]:
            types = types.select_for_update()
            templates = templates.select_for_update()
            personal = personal.select_for_update()
        types = {item.pk: item for item in types}
        errors, contracts = [], {}
        counts = {"templates": 0, "personal": 0, "already_bound": 0, "errors": 0}
        for scope, rows in (("templates", templates), ("personal", personal)):
            for item in rows.iterator(chunk_size=500):
                try:
                    if item.bound_contract != {} and item.bound_contract is not None:
                        checked_contract(item.bound_contract)
                        validate_contract_config(item.bound_contract, item.config)
                        counts["already_bound"] += 1
                        continue
                    if item.widget_type_id not in contracts:
                        contracts[item.widget_type_id] = build_contract(types[item.widget_type_id])
                    contract = contracts[item.widget_type_id]
                    # 历史存储可能含管理员默认值；这里不接收用户输入。
                    validate_contract_config(contract, item.config)
                    counts[scope] += 1
                except (ValidationError, KeyError) as error:
                    counts["errors"] += 1
                    if len(errors) < 20:
                        errors.append({"scope": scope, "id": item.pk, "message": error_text(error)})
        report = {"mode": "apply" if options["apply"] else "dry_run", "counts": counts, "errors": errors, "applied": False}
        if counts["errors"]:
            self.stdout.write(json.dumps(report, ensure_ascii=False))
            raise CommandError("预检失败，未写入任何绑定；请先修正错误项")
        if options["apply"]:
            # 预检已锁定记录；第二次流式读取写入，避免把全部个人组件留在内存。
            for rows in (templates, personal):
                for item in rows.iterator(chunk_size=500):
                    if item.bound_contract is None or item.bound_contract == {}:
                        contract = contracts[item.widget_type_id]
                        item.bound_contract = contract
                        item.config = validate_contract_config(contract, item.config)
                        item.save(update_fields=["bound_contract", "config", "update_datetime"])
            report["applied"] = True
        self.stdout.write(json.dumps(report, ensure_ascii=False))
