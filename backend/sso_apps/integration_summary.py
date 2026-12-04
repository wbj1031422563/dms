"""集成中心首版的低敏接入阶段汇总。

这里复用 SSO 应用登记册，不创建第二套应用主数据。集成中心只负责回答：
当前应用处于接入哪一步、还缺什么治理动作、哪些能力已经具备。
真实 IAM/OA 网络探测和外部数据适配仍由各自验证流程负责。
"""

from collections import Counter

from django.utils import timezone

from integration_core.lifecycle import (
    STAGE_LABELS,
    LifecycleSnapshot,
    capabilities,
    derive_stage,
    next_actions,
)

from sso_apps.models import SsoAppLink
from sso_apps.target_alignment import build_internal_sso_alignment


def _snapshot(link):
    return LifecycleSnapshot(
        is_enabled=bool(link.is_enabled),
        access_mode=link.access_mode,
        release_state=link.release_state,
        verification_status=link.verification_status,
        health_status=link.health_status,
        has_target=bool(str(link.iam_target_system_id or "").strip()),
        has_health_check=bool(str(link.health_check_url or "").strip()),
        owner_name=link.owner_name,
    )


def _data_adapter_status(link):
    """数据适配尚未启用；普通链接先不把它列为当前治理动作。"""
    return "planned" if link.access_mode != "link" else "not_applicable"


def _app_item(link, alignment=None):
    snapshot = _snapshot(link)
    stage = derive_stage(snapshot)
    alignment = alignment or {}
    alignment_by_id = {item["id"]: item for item in alignment.get("apps", [])}
    return {
        "id": link.pk,
        "name": link.name,
        "system_code": link.system_code,
        "scene_group": link.scene_group,
        "access_mode": link.access_mode,
        "release_state": link.release_state,
        "verification_status": link.verification_status,
        "health_status": link.health_status,
        "owner_name": link.owner_name,
        "owner_department": link.owner_department,
        "deployment_topology": link.deployment_topology,
        "api_ready": bool(str(link.api_base_url or "").strip()),
        "api_status": link.api_status,
        "api_message": link.last_api_message,
        "api_capabilities": {
            "registered": link.capabilities.count(),
            "approved": link.capabilities.filter(review_status="approved").count(),
            "runtime_ready": link.capabilities.filter(
                review_status="approved", is_enabled=True
            ).count(),
        },
        "user_master_source": link.user_master_source,
        "version": link.version,
        "stage": stage,
        "stage_label": STAGE_LABELS[stage],
        "next_actions": list(next_actions(snapshot)),
        "capabilities": capabilities(snapshot),
        "data_adapter_status": _data_adapter_status(link),
        "target_alignment": (
            alignment_by_id.get(link.pk)
            if link.access_mode == "internal"
            else {"status": "not_applicable", "issues": [], "next_actions": []}
        ),
    }


def build_sso_integration_summary():
    apps = list(SsoAppLink.objects.all())
    alignment = build_internal_sso_alignment()
    items = [_app_item(link, alignment) for link in apps]
    stage_counts = Counter(item["stage"] for item in items)
    return {
        "generated_at": timezone.now().isoformat(),
        "scope": "复用 SSO 应用登记册的本地接入治理视图，不代表 IAM/OA 或外部系统已真实可达",
        "configuration_alignment": alignment,
        "overview": {
            "total": len(items),
            "enabled": sum(1 for item in items if item["capabilities"]["portal_entry"]),
            "ready_for_sso": sum(1 for item in items if item["capabilities"]["sso"]),
            "ready_for_portal": sum(1 for item in items if item["stage"] in {"link_ready", "ready"}),
            "pending_actions": sum(len(item["next_actions"]) for item in items),
        },
        "stages": [
            {"code": code, "label": STAGE_LABELS[code], "count": stage_counts.get(code, 0)}
            for code in STAGE_LABELS
        ],
        "items": items,
    }
