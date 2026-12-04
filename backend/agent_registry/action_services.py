from __future__ import annotations

from typing import Any

from django.db.models import Q
from django.utils import timezone

from sso_apps.visibility import user_org_ids

from .models import ProcessAction, ProcessActionGrant


def get_process_action(action_code: str) -> ProcessAction | None:
    """Resolve only an enabled, published action that may be called by an Agent."""
    return (
        ProcessAction.objects.filter(
            action_code=action_code,
            status="published",
            is_enabled=True,
            allow_agent=True,
        )
        .select_related("agent", "mcp_tool")
        .prefetch_related("grants")
        .first()
    )


def _user_role_keys(user) -> set[str]:
    try:
        keys = set(user.role.filter(status=True).values_list("key", flat=True))
    except (AttributeError, TypeError):
        keys = set()
    current_role = getattr(user, "current_role", None)
    if current_role and getattr(current_role, "status", True):
        keys.add(str(current_role.key))
    return {str(key) for key in keys if key}


def _grant_matches_user(grant: ProcessActionGrant, user, role_keys: set[str]) -> bool:
    subject_type = grant.subject_type
    subject_key = str(grant.subject_key or "")
    if subject_type == "all":
        return subject_key in {"", "*"}
    if subject_type == "user":
        return subject_key == str(getattr(user, "id", ""))
    if subject_type == "dept":
        # Match the same organization ancestry used by SSO app and capability
        # visibility. A grant on a parent department therefore covers its
        # child departments, while a grant on an unrelated branch does not.
        return subject_key in {str(item) for item in user_org_ids(user)}
    if subject_type == "role":
        return subject_key in role_keys
    return False


def authorize_process_action(user, action_code: str) -> dict[str, Any]:
    """Evaluate the database-managed grant policy for one action.

    Deny rules win over allow rules. No matching grant is fail-closed. The
    returned descriptor is safe for Agent Runtime policy and audit events.
    """
    action = get_process_action(action_code)
    if action is None:
        return {
            "allowed": False,
            "action_code": action_code,
            "reason": "动作未登记、未发布、已停用或未允许 Agent 调用",
        }

    now = timezone.now()
    role_keys = _user_role_keys(user)
    matching = [
        grant
        for grant in action.grants.all()
        if grant.status == "enabled"
        and (grant.expires_at is None or grant.expires_at > now)
        and _grant_matches_user(grant, user, role_keys)
    ]
    deny = next((grant for grant in matching if grant.effect == "deny"), None)
    allow = next((grant for grant in matching if grant.effect == "allow"), None)
    if deny is not None:
        allowed = False
        reason = "命中禁止授权规则"
    elif allow is not None:
        allowed = True
        reason = "命中允许授权规则"
    else:
        allowed = False
        reason = "没有命中允许授权规则"

    return {
        "allowed": allowed,
        "action_code": action.action_code,
        "name": action.name,
        "action_kind": action.action_kind,
        "risk_level": action.risk_level,
        "executor_type": action.executor_type,
        "executor_ref": action.executor_ref,
        "route_code": action.route_code,
        "route_version": action.route_version,
        "confirmation_policy": action.confirmation_policy or {},
        "authorization_policy": action.authorization_policy or {},
        "agent": {
            "id": action.agent_id,
            "code": action.agent.code,
            "name": action.agent.name,
        } if action.agent_id and action.agent else None,
        "mcp_tool": {
            "id": action.mcp_tool_id,
            "code": action.mcp_tool.tool_code,
            "name": action.mcp_tool.name,
        } if action.mcp_tool_id and action.mcp_tool else None,
        "idempotent": bool(action.idempotent),
        "reason": reason,
        "matched_grant_ids": [grant.id for grant in matching],
    }


def build_agent_action_catalog(user, query: str = "") -> dict[str, Any]:
    """Return the published ProcessActions this user may ask the Agent to use."""
    queryset = ProcessAction.objects.filter(status="published", is_enabled=True, allow_agent=True).select_related(
        "agent", "mcp_tool"
    )
    keyword = str(query or "").strip()
    if keyword:
        queryset = queryset.filter(Q(name__icontains=keyword) | Q(action_code__icontains=keyword))
    actions = []
    for action in queryset.order_by("system_code", "flow_code", "name", "id")[:100]:
        authorization = authorize_process_action(user, action.action_code)
        if not authorization.get("allowed"):
            continue
        actions.append(
            {
                "action_code": action.action_code,
                "name": action.name,
                "scene": action.scene,
                "system_code": action.system_code,
                "flow_code": action.flow_code,
                "action_kind": action.action_kind,
                "risk_level": action.risk_level,
                "executor_type": action.executor_type,
                "executor_ref": action.executor_ref,
                "route_code": action.route_code,
                "route_version": action.route_version,
                "input_schema": action.input_schema or {},
                "output_schema": action.output_schema or {},
                "confirmation_policy": action.confirmation_policy or {},
                "authorization_policy": action.authorization_policy or {},
                "idempotent": bool(action.idempotent),
                "description": action.description or "",
                "mcp_tool": {
                    "code": action.mcp_tool.tool_code,
                    "name": action.mcp_tool.name,
                } if action.mcp_tool_id and action.mcp_tool else None,
            }
        )
    return {"query": keyword, "total": len(actions), "actions": actions}
