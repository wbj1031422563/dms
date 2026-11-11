"""发布检查与类型修改影响评估；只生成方案，写入仍在发布事务内执行。"""
from copy import deepcopy
import hashlib

from rest_framework.exceptions import ValidationError

from portal.contracts import build_contract, checked_contract, fingerprint, type_revision, validate_contract_config
from portal.models import PortalUserWidget, PortalWidgetInstance, PortalWidgetType
from portal.validation import MAX_LAYOUT_ITEMS, validate_data_adapter, validate_layout_values


def error_text(error):
    detail = getattr(error, "detail", error)
    def flatten(value, prefix=""):
        if isinstance(value, dict):
            return [message for key, item in value.items() for message in flatten(item, f"{prefix}{key}: ")]
        if isinstance(value, list):
            return [message for item in value for message in flatten(item, prefix)]
        return [prefix + str(value)]
    return "；".join(flatten(detail)[:8])[:400]


def prepare_publish(page, draft, *, lock_types=False):
    sources = list(PortalWidgetInstance.all_objects.filter(page=draft).order_by("id"))
    type_ids = {item.widget_type_id for item in sources}
    types = PortalWidgetType.all_objects.filter(pk__in=type_ids).order_by("pk")
    if lock_types:
        types = types.select_for_update()
    types = {item.pk: item for item in types}
    current = {item.pk: item for item in PortalWidgetInstance.all_objects.filter(page=page).select_related("widget_type").order_by("pk")}
    prepared, items, errors, warnings = [], [], [], []
    if len(sources) > MAX_LAYOUT_ITEMS:
        errors.append(f"页面组件数量超过 {MAX_LAYOUT_ITEMS}，请先整理草稿")
    for source in sources:
        wt = types.get(source.widget_type_id)
        row = {"id": source.id, "title": source.title, "type": getattr(wt, "code", ""),
               "component_version": 1, "revision": "", "errors": [], "placeholder": source.status == 2,
               "deleted": source.is_deleted, "enabled": source.status == 1}
        row["runnable"] = bool(wt and wt.status == 1 and not wt.is_deleted and source.status == 1 and not source.is_deleted)
        contract, config = {}, deepcopy(source.config)
        if not source.is_deleted:
            try:
                if wt is None:
                    raise ValidationError("组件类型不存在")
                contract = build_contract(wt)
                row["revision"] = contract["revision"]
                if source.status == 1 and wt.status == 1 and not wt.is_deleted:
                    if not isinstance(source.chrome, dict):
                        raise ValidationError("实例外壳配置必须是对象")
                    config = validate_contract_config(contract, source.config)
                    validate_data_adapter(source.data_adapter)
                    validate_layout_values({key: getattr(source, key) for key in ("slot", "sort", "x", "y", "w", "h")}, page=draft)
                elif wt.status != 1 or wt.is_deleted:
                    warnings.append(f"{source.title}：组件类型已下架，发布后不展示")
            except ValidationError as error:
                row["errors"].append(error_text(error))
                errors.append(f"{source.title}：{error_text(error)}")
        old = current.get(source.source_instance_id)
        row["contract_changed"] = bool(not source.is_deleted and (old is None or old.bound_contract != contract))
        items.append(row)
        prepared.append({"source": source, "contract": contract, "config": config,
                         "dept_ids": list(source.target_dept.values_list("id", flat=True)),
                         "role_ids": list(source.target_role.values_list("id", flat=True))})
    linked_ids = {source.source_instance_id for source in sources}
    removed_ids = []
    for pk, instance in current.items():
        if not instance.is_deleted and pk not in linked_ids:
            removed_ids.append(pk)
            items.append({"id": pk, "title": instance.title, "type": instance.widget_type.code,
                          "component_version": 1, "revision": "", "errors": [], "placeholder": False,
                          "deleted": True, "enabled": False, "runnable": False, "contract_changed": False})
    token_data = {
        "page_id": page.pk,
        "draft_id": draft.pk,
        "page": {field: getattr(draft, field) for field in ("name", "layout_mode", "layout_config", "bgcolor", "styleid", "is_remember_tab", "sort")},
        "type_states": [(pk, wt.status, wt.is_deleted) for pk, wt in types.items()],
        "published": [(pk, item.is_deleted, str(item.update_datetime), item.bound_contract) for pk, item in current.items()],
        "sources": [{"id": p["source"].id, "source": p["source"].source_instance_id,
                     "values": {field: getattr(p["source"], field) for field in ("widget_type_id", "title", "chrome", "config", "data_adapter", "scope_type", "slot", "sort", "x", "y", "w", "h", "status", "is_deleted")},
                     "contract": p["contract"], "dept_ids": sorted(p["dept_ids"]), "role_ids": sorted(p["role_ids"])} for p in prepared],
    }
    report = {"review_token": fingerprint(token_data), "items": items, "errors": errors, "warnings": warnings,
              "summary": {"instances": len(items), "binding_changes": sum(row["contract_changed"] for row in items),
                          "deleted": sum(row["deleted"] for row in items)}}
    return report, prepared, removed_ids


def type_impact(widget_type, patch):
    contract = build_contract(widget_type, patch)
    counts = {"bound_templates": 0, "legacy_templates": 0, "drafts": 0, "bound_personal": 0, "legacy_personal": 0}
    samples, blocking = [], []
    blocking_count = 0
    references = hashlib.sha256()
    instances = PortalWidgetInstance.objects.filter(widget_type=widget_type).select_related("page").order_by("pk")
    for instance in instances.iterator(chunk_size=500):
        draft = instance.page.code.endswith("__draft")
        key = "drafts" if draft else "bound_templates" if instance.bound_contract else "legacy_templates"
        counts[key] += 1
        references.update(fingerprint(("template", instance.pk, instance.page_id, instance.bound_contract, instance.config, instance.status)).encode())
        try:
            validate_contract_config(contract, instance.config)
        except ValidationError as error:
            if len(samples) < 20:
                samples.append({"id": instance.pk, "title": instance.title, "page": instance.page.name, "scope": key, "message": error_text(error)})
            if key == "legacy_templates" and instance.status == 1:
                blocking_count += 1
                if len(blocking) < 20:
                    blocking.append(f"未绑定模板 {instance.pk} 配置不兼容，请先冻结旧契约或修正配置")
    for instance in PortalUserWidget.objects.filter(widget_type=widget_type).order_by("pk").iterator(chunk_size=500):
        key = "bound_personal" if instance.bound_contract else "legacy_personal"
        counts[key] += 1
        references.update(fingerprint(("personal", instance.pk, instance.bound_contract, instance.config)).encode())
        if not instance.bound_contract:
            try:
                validate_contract_config(contract, instance.config)
            except ValidationError:
                blocking_count += 1
                if len(blocking) < 20:
                    blocking.append(f"未绑定个人组件 {instance.pk} 配置不兼容，请先冻结旧契约")
    return {"counts": counts, "samples": samples, "blocking": blocking, "blocking_count": blocking_count,
            "contract_revision": contract["revision"], "base_revision": type_revision(widget_type),
            "base_definition_version": widget_type.update_datetime.isoformat() if widget_type.update_datetime else "",
            "impact_token": fingerprint({"contract": contract, "references": references.hexdigest()})}


def validate_release_bindings(snapshot):
    for item in snapshot.get("instances", []):
        binding = item.get("bound_contract")
        if binding is not None and binding != {}:
            contract = checked_contract(binding)
            if not item.get("is_deleted") and item.get("status") == 1:
                validate_contract_config(contract, item.get("config", {}))


def release_contract_state(snapshot):
    active = [item for item in snapshot.get("instances", []) if not item.get("is_deleted")]
    return "bound" if snapshot.get("snapshot_format") == 2 and all(item.get("bound_contract") for item in active) else "legacy"
