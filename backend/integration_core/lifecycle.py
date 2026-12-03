"""跨系统应用生命周期的无框架状态规则。"""

from dataclasses import dataclass


STAGE_LABELS = {
    "building": "建设中",
    "registered": "已登记",
    "verification": "待验证",
    "health": "健康待确认",
    "link_ready": "链接可用",
    "ready": "可接入门户",
    "disabled": "已停用",
}


@dataclass(frozen=True)
class LifecycleSnapshot:
    """从任意应用登记模型映射出的最小状态快照。"""

    is_enabled: bool = True
    access_mode: str = "link"
    release_state: str = "link"
    verification_status: str = "unverified"
    health_status: str = "unknown"
    has_target: bool = False
    has_health_check: bool = False
    owner_name: str = ""


def derive_stage(snapshot: LifecycleSnapshot) -> str:
    if not snapshot.is_enabled:
        return "disabled"
    if snapshot.release_state == "building":
        return "building"
    if snapshot.access_mode != "link" and snapshot.verification_status in {"unverified", "testing"}:
        return "verification"
    if snapshot.access_mode != "link" and snapshot.has_health_check and snapshot.health_status != "healthy":
        return "health"
    if (
        snapshot.release_state == "sso"
        and snapshot.access_mode in {"iam", "internal"}
        and snapshot.verification_status == "verified"
    ):
        return "ready"
    if snapshot.release_state == "link":
        return "link_ready"
    return "registered"


def next_actions(snapshot: LifecycleSnapshot) -> tuple[str, ...]:
    actions = []
    if not snapshot.owner_name:
        actions.append("登记负责人")
    if snapshot.access_mode in {"iam", "internal"} and not snapshot.has_target:
        actions.append("补充认证目标标识")
    if snapshot.access_mode != "link" and not snapshot.has_health_check:
        actions.append("登记健康检查地址")
    if snapshot.access_mode != "link" and snapshot.verification_status in {"unverified", "testing"}:
        actions.append("完成 L0/L1 检查并登记 L2 验收")
    if snapshot.has_health_check and snapshot.health_status != "healthy":
        actions.append("执行健康检查")
    if snapshot.release_state == "building":
        actions.append("完成开发后调整发布状态")
    if not snapshot.is_enabled:
        actions.append("确认是否重新启用")
    return tuple(actions or ("可进入门户试投或登记数据适配需求",))


def capabilities(snapshot: LifecycleSnapshot) -> dict[str, bool]:
    return {
        "portal_entry": bool(snapshot.is_enabled and snapshot.release_state != "building"),
        "health_check": bool(snapshot.has_health_check),
        "verification": snapshot.access_mode != "link",
        "sso": bool(
            snapshot.is_enabled
            and snapshot.release_state == "sso"
            and snapshot.access_mode in {"iam", "internal"}
            and snapshot.verification_status == "verified"
        ),
        "data_adapter": False,
    }
