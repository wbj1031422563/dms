from __future__ import annotations

import json

from django.conf import settings
from django.db import connection
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.db.models import Count
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView, exception_handler

from dvadmin.utils.json_response import DetailResponse, ErrorResponse

from agent_registry.models import McpInvocation, McpServer, McpTool
from agent_registry.permissions import AgentRegistryAdminPermission
from sso_apps.models import SsoAppCapabilityInvocation

from .models import AgentActionExecution, AgentEvent, AgentRun, AgentRunStatus
from .action_executor import ActionExecutionError, execute_process_action, get_execution_mode, serialize_action_execution
from .assistant import ASSISTANT_PROVIDER, ASSISTANT_ROUTE, execute_portal_assistant
from .services import (
    RunTransitionError,
    cancel_run,
    create_run,
    heartbeat_run,
    serialize_event,
    serialize_run,
    run_is_stale,
    runtime_stale_seconds,
    start_run,
    transition_run,
)
from .probe import build_capability_probe
from .route_registry import build_assistant_route_catalog
from .ollama import OllamaError, probe_native_tool_call, probe_ollama
from .planner import plan_portal_intent, planner_status
from .recovery import execute_runtime_recovery, recent_maintenance_audits, runtime_recovery_preview, serialize_maintenance_audit


class AgentRunCreateSerializer(serializers.Serializer):
    scene = serializers.CharField(max_length=64)
    title = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    session_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    route_code = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")
    route_version = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    provider = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    request_id = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")
    trace_id = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")
    deadline_seconds = serializers.IntegerField(min_value=1, max_value=86400, default=120)


class AgentEventQuerySerializer(serializers.Serializer):
    after_seq = serializers.IntegerField(min_value=0, required=False, default=0)
    limit = serializers.IntegerField(min_value=1, max_value=1000, required=False, default=200)


class AgentRunMonitorQuerySerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[("", "全部")] + list(AgentRunStatus.choices), required=False, default="")
    scene = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")
    trace_id = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")
    limit = serializers.IntegerField(min_value=1, max_value=200, required=False, default=100)


class AgentAssistantChatSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=2000, min_length=1)
    session_id = serializers.UUIDField(required=False, allow_null=True, default=None)
    request_id = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")
    trace_id = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")
    deadline_seconds = serializers.IntegerField(min_value=1, max_value=600, default=120)
    background = serializers.BooleanField(required=False, default=False)
    knowledge_scope = serializers.JSONField(required=False, allow_null=True, default=None)
    page_context = serializers.JSONField(required=False, allow_null=True, default=None)

    def validate_knowledge_scope(self, value):
        if value in (None, {}):
            return None
        if not isinstance(value, dict):
            raise serializers.ValidationError("knowledge_scope 必须是 JSON 对象。")
        dataset_id = str(value.get("dataset_id") or "").strip()
        if dataset_id and (len(dataset_id) > 128 or not all(char.isalnum() or char in "_-" for char in dataset_id)):
            raise serializers.ValidationError("knowledge_scope.dataset_id 格式不正确。")
        chat_id = str(value.get("chat_id") or "").strip()
        if chat_id and (len(chat_id) > 128 or not all(char.isalnum() or char in "_-" for char in chat_id)):
            raise serializers.ValidationError("knowledge_scope.chat_id 格式不正确。")
        if not dataset_id and not chat_id:
            return None
        document_id = str(value.get("document_id") or "").strip()
        if document_id and (len(document_id) > 128 or not all(char.isalnum() or char in "_-" for char in document_id)):
            raise serializers.ValidationError("knowledge_scope.document_id 格式不正确。")
        return {
            "dataset_id": dataset_id,
            "dataset_name": str(value.get("dataset_name") or "").strip()[:160],
            "document_id": document_id,
            "document_name": str(value.get("document_name") or "").strip()[:160],
            "chat_id": chat_id,
            "chat_name": str(value.get("chat_name") or "").strip()[:160],
        }

    def validate_page_context(self, value):
        if value in (None, {}):
            return None
        if not isinstance(value, dict):
            raise serializers.ValidationError("page_context 必须是 JSON 对象。")
        path = str(value.get("path") or "").strip()
        if path and (len(path) > 240 or not path.startswith("/") or "//" in path or "://" in path):
            raise serializers.ValidationError("page_context.path 只能是内部页面路径。")
        interactive = value.get("interactive")
        if interactive is not None and not isinstance(interactive, list):
            raise serializers.ValidationError("page_context.interactive 必须是数组。")
        tables = value.get("tables")
        if tables is not None and not isinstance(tables, list):
            raise serializers.ValidationError("page_context.tables 必须是数组。")
        return {
            "path": path[:240],
            "title": str(value.get("title") or "").strip()[:160],
            "text": str(value.get("text") or "").strip()[:5000],
            "interactive": [
                {
                    "key": str(item.get("key") or "")[:48],
                    "index": max(0, min(int(item.get("index", 0)), 59)) if str(item.get("index", "0")).lstrip("-").isdigit() else 0,
                    "role": str(item.get("role") or "").strip()[:40],
                    "name": str(item.get("name") or "").strip()[:160],
                    "type": str(item.get("type") or "").strip()[:40],
                    "disabled": bool(item.get("disabled")),
                }
                for item in interactive[:60]
                if isinstance(item, dict) and (item.get("name") or item.get("role"))
            ],
            "tables": [
                {
                    "key": str(table.get("key") or "")[:48],
                    "headers": [str(cell or "").strip()[:120] for cell in (table.get("headers") or [])[:20]],
                    "rows": [
                        [str(cell or "").strip()[:160] for cell in row[:20]]
                        for row in (table.get("rows") or [])[:40]
                        if isinstance(row, list)
                    ],
                }
                for table in (tables or [])[:10]
                if isinstance(table, dict)
            ],
        }


class AgentCapabilityProbeSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=("dry_run",), required=False, default="dry_run")
    query = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class AgentRouteCatalogQuerySerializer(serializers.Serializer):
    query = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    limit = serializers.IntegerField(min_value=1, max_value=500, required=False, default=200)


class AgentActionExecuteSerializer(serializers.Serializer):
    action_code = serializers.CharField(max_length=96, min_length=3)
    input = serializers.JSONField(required=False, default=dict)
    confirmation_phrase = serializers.CharField(max_length=256, required=False, allow_blank=True, default="")
    confirmed = serializers.BooleanField(required=False, default=False)
    idempotency_key = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    trace_id = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")
    dry_run = serializers.BooleanField(required=False, default=False)

    def validate_input(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("input 必须是 JSON 对象。")
        return value


class AgentActionExecutionQuerySerializer(serializers.Serializer):
    status = serializers.CharField(max_length=16, required=False, allow_blank=True, default="")
    action_code = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")
    trace_id = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")
    limit = serializers.IntegerField(min_value=1, max_value=200, required=False, default=50)


class AgentActionExecutionRetrySerializer(serializers.Serializer):
    idempotency_key = serializers.CharField(max_length=128, min_length=3)
    confirmation_phrase = serializers.CharField(max_length=256, required=False, allow_blank=True, default="")
    confirmed = serializers.BooleanField(required=False, default=False)
    trace_id = serializers.CharField(max_length=96, required=False, allow_blank=True, default="")


def _owned_run(request, run_id):
    queryset = AgentRun.objects.select_related("session")
    if getattr(request.user, "is_superuser", False):
        return get_object_or_404(queryset, run_id=run_id)
    return get_object_or_404(queryset, run_id=run_id, owner=request.user)


class AgentRunCollectionView(APIView):
    permission_classes = [IsAuthenticated]

    def get_exception_handler(self):
        return exception_handler

    def post(self, request):
        serializer = AgentRunCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            values = dict(serializer.validated_data)
            values["trace_id"] = str(values.get("trace_id") or request.headers.get("X-Trace-ID") or "")[:96]
            run = create_run(owner=request.user, **values)
        except RunTransitionError as exc:
            return ErrorResponse(msg=str(exc), code=4000, status=400)
        return DetailResponse(data=serialize_run(run), msg="运行已创建")


class AgentRunMonitorView(APIView):
    """Admin-only overview of durable Agent Runtime runs."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request):
        query = AgentRunMonitorQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        values = query.validated_data
        queryset = AgentRun.objects.select_related("owner", "session").order_by("-create_datetime", "-id")
        if values["status"]:
            queryset = queryset.filter(status=values["status"])
        if values["scene"]:
            queryset = queryset.filter(scene=values["scene"])
        if values["trace_id"]:
            queryset = queryset.filter(trace_id=values["trace_id"])
        total = queryset.count()
        now = timezone.now()
        status_counts = {row["status"]: row["total"] for row in queryset.values("status").annotate(total=Count("id"))}
        active_count = sum(status_counts.get(status, 0) for status in (AgentRunStatus.QUEUED, AgentRunStatus.RUNNING))
        overdue_count = queryset.filter(
            status__in=(AgentRunStatus.QUEUED, AgentRunStatus.RUNNING),
            deadline_at__isnull=False,
            deadline_at__lte=now,
        ).count()
        stale_count = sum(1 for run in queryset.filter(status__in=(AgentRunStatus.QUEUED, AgentRunStatus.RUNNING)) if run_is_stale(run, now=now))
        items = []
        for run in queryset[: values["limit"]]:
            item = serialize_run(run)
            item["owner"] = {
                "id": run.owner_id,
                "name": str(getattr(run.owner, "name", "") or getattr(run.owner, "username", "") or run.owner_id),
                "username": str(getattr(run.owner, "username", "") or ""),
            }
            item["is_overdue"] = bool(
                run.status in {AgentRunStatus.QUEUED, AgentRunStatus.RUNNING}
                and run.deadline_at
                and run.deadline_at <= now
            )
            item["is_stale"] = run_is_stale(run, now=now)
            items.append(item)
        return DetailResponse(
            data={
                "total": total,
                "items": items,
                "summary": {
                    "total": total,
                    "active": active_count,
                    "failed": status_counts.get(AgentRunStatus.FAILED, 0),
                    "overdue": overdue_count,
                    "stale": stale_count,
                    "stale_seconds": runtime_stale_seconds(),
                    "by_status": status_counts,
                },
                "query": {"status": values["status"], "scene": values["scene"], "trace_id": values["trace_id"], "limit": values["limit"]},
            },
            msg="Agent 运行监控已读取",
        )


class AgentRunAdminCancelView(APIView):
    """Allow capability administrators to stop a stuck run with an audit reason."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def post(self, request, run_id):
        run = get_object_or_404(AgentRun.objects.select_related("session"), run_id=run_id)
        reason = str(request.data.get("reason") or "admin_cancelled")[:64]
        try:
            run = cancel_run(run, reason=reason)
        except RunTransitionError as exc:
            return ErrorResponse(msg=str(exc), code=4000, status=400)
        return DetailResponse(data=serialize_run(run), msg="运行已由管理员中断")


class AgentRunAdminEventsView(APIView):
    """Read an arbitrary run's event chain for capability administrators."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request, run_id):
        run = get_object_or_404(AgentRun.objects.select_related("session"), run_id=run_id)
        query = AgentEventQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        values = query.validated_data
        events = list(
            AgentEvent.objects.filter(run=run, seq__gt=values["after_seq"])
            .order_by("seq")[: values["limit"]]
        )
        return DetailResponse(
            data={
                "run": serialize_run(run),
                "run_id": str(run.run_id),
                "events": [serialize_event(event) for event in events],
                "next_seq": events[-1].seq if events else values["after_seq"],
                "terminal": run.status in {AgentRunStatus.COMPLETED, AgentRunStatus.INTERRUPTED, AgentRunStatus.FAILED},
            },
            msg="Agent 运行事件已读取",
        )


class AgentTraceAuditView(APIView):
    """Return one correlated timeline across Agent, action, MCP and SSO audits."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request, trace_id):
        trace_id = str(trace_id or "").strip()[:96]
        try:
            limit = min(max(int(request.query_params.get("limit", 200)), 1), 500)
        except (TypeError, ValueError):
            limit = 200

        timeline = []

        def add_item(kind, item_id, status, timestamp, label, *, run_id="", request_id="", detail=None):
            event_time = timestamp or timezone.now()
            timeline.append(
                (
                    event_time,
                    {
                        "kind": kind,
                        "id": str(item_id),
                        "status": status,
                        "timestamp": event_time.isoformat(),
                        "label": label,
                        "run_id": str(run_id or ""),
                        "request_id": str(request_id or ""),
                        "detail": detail or {},
                    },
                )
            )

        runs = list(AgentRun.objects.select_related("owner", "session").filter(trace_id=trace_id).order_by("create_datetime", "id"))
        executions = list(AgentActionExecution.objects.select_related("run").filter(trace_id=trace_id).order_by("create_datetime", "id"))
        mcp_invocations = list(McpInvocation.objects.select_related("server", "tool").filter(trace_id=trace_id).order_by("started_at", "id"))
        subsystem_invocations = list(
            SsoAppCapabilityInvocation.objects.select_related("capability", "capability__app")
            .filter(trace_id=trace_id)
            .order_by("started_at", "id")
        )

        for run in runs:
            add_item(
                "agent_run",
                run.run_id,
                run.status,
                run.create_datetime,
                run.title or run.scene,
                run_id=run.run_id,
                request_id=run.request_id,
                detail={"scene": run.scene, "route": run.route_code, "provider": run.provider},
            )
        for execution in executions:
            add_item(
                "action_execution",
                execution.execution_id,
                execution.status,
                execution.started_at or execution.create_datetime,
                execution.action_code,
                run_id=execution.run.run_id if execution.run_id and execution.run else "",
                detail={"executor_type": execution.executor_type, "risk_level": execution.risk_level, "error_code": execution.error_code},
            )
        for invocation in mcp_invocations:
            tool_code = invocation.tool.tool_code if invocation.tool_id and invocation.tool else ""
            server_code = invocation.server.server_code if invocation.server_id and invocation.server else ""
            add_item(
                "mcp_invocation",
                invocation.invocation_id,
                invocation.status,
                invocation.started_at or invocation.create_datetime,
                f"{server_code} / {tool_code}".strip(" /"),
                run_id=invocation.run_id,
                request_id=invocation.request_id,
                detail={"action_code": invocation.action_code, "error_code": invocation.error_code},
            )
        for invocation in subsystem_invocations:
            capability = invocation.capability
            capability_code = capability.code if invocation.capability_id and capability else ""
            system_code = capability.app.system_code if invocation.capability_id and capability and capability.app_id and capability.app else ""
            add_item(
                "subsystem_invocation",
                invocation.invocation_id,
                invocation.status,
                invocation.started_at or invocation.create_datetime,
                f"{system_code} / {capability_code}".strip(" /"),
                run_id=invocation.run_id,
                request_id=invocation.request_id,
                detail={"status_code": (invocation.result or {}).get("status_code"), "error_code": invocation.error_code},
            )

        timeline.sort(key=lambda entry: entry[0])
        items = [item for _, item in timeline[-limit:]]
        kind_counts = {}
        status_counts = {}
        for item in items:
            kind_counts[item["kind"]] = kind_counts.get(item["kind"], 0) + 1
            status_counts[item["status"]] = status_counts.get(item["status"], 0) + 1
        return DetailResponse(
            data={
                "trace_id": trace_id,
                "items": items,
                "summary": {"total": len(items), "by_kind": kind_counts, "by_status": status_counts},
                "sources": {"runs": len(runs), "actions": len(executions), "mcp": len(mcp_invocations), "subsystem": len(subsystem_invocations)},
                "limit": limit,
            },
            msg="链路审计已读取",
        )


class AgentAssistantChatView(APIView):
    """Portal-facing read-only assistant entry backed by Agent Runtime events."""

    permission_classes = [IsAuthenticated]

    def get_exception_handler(self):
        return exception_handler

    def post(self, request):
        serializer = AgentAssistantChatSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            run = create_run(
                owner=request.user,
                scene="portal.assistant",
                title=values["message"][:128],
                session_id=values.get("session_id"),
                route_code=ASSISTANT_ROUTE,
                route_version="1.0",
                provider=ASSISTANT_PROVIDER,
                request_id=values.get("request_id", ""),
                trace_id=str(values.get("trace_id") or request.headers.get("X-Trace-ID") or "")[:96],
                deadline_seconds=values.get("deadline_seconds", 120),
            )
            if run.session:
                session_context = dict(run.session.context or {})
                if "knowledge_scope" in request.data:
                    if values.get("knowledge_scope"):
                        session_context["knowledge_scope"] = values["knowledge_scope"]
                    else:
                        session_context.pop("knowledge_scope", None)
                if values.get("page_context"):
                    session_context["page_context"] = values["page_context"]
                else:
                    session_context.pop("page_context", None)
                run.session.context = session_context
                run.session.save(update_fields=["context", "last_activity_at", "update_datetime"])
            run = start_run(run)
            if values.get("background"):
                from .tasks import execute_assistant_run

                try:
                    execute_assistant_run.delay(str(run.run_id), request.user.id, values["message"])
                except Exception:
                    run.refresh_from_db()
                    if run.status not in {
                        AgentRunStatus.COMPLETED,
                        AgentRunStatus.INTERRUPTED,
                        AgentRunStatus.FAILED,
                    }:
                        run = transition_run(
                            run,
                            AgentRunStatus.FAILED,
                            reason="queue_submit_failed",
                            error_code="AGENT_QUEUE_UNAVAILABLE",
                            result={"answer": "后台助手队列暂时不可用，请稍后重试。"},
                        )
                    return ErrorResponse(
                        msg="后台助手队列暂时不可用，请稍后重试。",
                        code=5030,
                        status=503,
                        data=serialize_run(run),
                    )
                run.refresh_from_db()
                return DetailResponse(data=serialize_run(run), msg="助手运行已排队", status=202)
            run = execute_portal_assistant(run, request.user, values["message"])
        except RunTransitionError as exc:
            return ErrorResponse(msg=str(exc), code=4000, status=400)
        return DetailResponse(data=serialize_run(run), msg="助手运行已完成")


class AgentCapabilityProbeView(APIView):
    """Read-only capability inventory for UI, MCP adapters and diagnostics."""

    permission_classes = [IsAuthenticated]

    def get_exception_handler(self):
        return exception_handler

    def post(self, request):
        serializer = AgentCapabilityProbeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return DetailResponse(
            data=build_capability_probe(request.user, query=serializer.validated_data["query"]),
            msg="能力探测已完成",
        )


class AgentRouteCatalogView(APIView):
    """Return the current user's discoverable assistant routes."""

    permission_classes = [IsAuthenticated]

    def get_exception_handler(self):
        return exception_handler

    def get(self, request):
        serializer = AgentRouteCatalogQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        return DetailResponse(
            data=build_assistant_route_catalog(request.user, query=values["query"], limit=values["limit"]),
            msg="助手路由目录已读取",
        )


class AgentRuntimeRecoverySerializer(serializers.Serializer):
    confirmed = serializers.BooleanField(required=True)
    confirmation_phrase = serializers.CharField(max_length=32, required=True, allow_blank=False)

    def validate(self, attrs):
        if not attrs.get("confirmed") or attrs.get("confirmation_phrase", "").strip() != "确认回收":
            raise serializers.ValidationError("请明确确认并输入“确认回收”后再执行运行回收。")
        return attrs


class AgentRuntimeRecoveryView(APIView):
    """Read a recovery preview or execute it after explicit admin confirmation."""

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request):
        return DetailResponse(
            data={
                "preview": runtime_recovery_preview(),
                "audits": recent_maintenance_audits(),
                "policy": {"requires_confirmation": True, "confirmation_phrase": "确认回收", "remote_probe": False},
            },
            msg="运行回收预览已读取",
        )

    def post(self, request):
        serializer = AgentRuntimeRecoverySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            audit = execute_runtime_recovery(operator=request.user)
        except Exception:
            return ErrorResponse(msg="运行回收失败，请查看维护审计和后端日志。", code=5000, status=500)
        return DetailResponse(
            data={"audit": serialize_maintenance_audit(audit), "preview": runtime_recovery_preview()},
            msg="运行回收已完成",
        )


def _diagnostic_check(key, label, status, detail, metrics=None):
    return {
        "key": key,
        "label": label,
        "status": status,
        "detail": detail,
        "metrics": metrics or {},
    }


class AgentRuntimeDiagnosticsView(APIView):
    """Read-only local health summary for the Agent/MCP administration page.

    This endpoint intentionally does not probe remote MCP or model endpoints.
    Remote calls remain explicit user actions so opening the management page is
    predictable and cannot create an outbound side effect.
    """

    permission_classes = [IsAuthenticated, AgentRegistryAdminPermission]

    def get(self, request):
        checks = []

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
            checks.append(_diagnostic_check("database", "DMS 数据库", "healthy", "数据库连接和基础查询正常。"))
        except Exception:
            checks.append(_diagnostic_check("database", "DMS 数据库", "error", "数据库连接或基础查询失败，请检查后端日志。"))

        try:
            now = timezone.now()
            active_queryset = AgentRun.objects.filter(status__in=(AgentRunStatus.QUEUED, AgentRunStatus.RUNNING))
            active_runs = active_queryset.count()
            failed_runs = AgentRun.objects.filter(status=AgentRunStatus.FAILED).count()
            overdue_runs = AgentRun.objects.filter(
                status__in=(AgentRunStatus.QUEUED, AgentRunStatus.RUNNING),
                deadline_at__isnull=False,
                deadline_at__lte=now,
            ).count()
            stale_runs = sum(1 for run in active_queryset.only("status", "last_heartbeat_at", "lease_expires_at") if run_is_stale(run, now=now))
            run_status = "warning" if overdue_runs or stale_runs else "healthy"
            run_detail = "有运行中的 Agent 任务。" if active_runs else "当前没有悬挂中的 Agent 任务。"
            if overdue_runs:
                run_detail = f"有 {overdue_runs} 个运行已超过截止时间，等待回收或人工处理。"
            elif stale_runs:
                run_detail = f"有 {stale_runs} 个运行超过心跳/租约阈值，建议执行回收任务或人工检查。"
            checks.append(
                _diagnostic_check(
                    "runtime",
                    "Agent Runtime",
                    run_status,
                    run_detail,
                    {"active_runs": active_runs, "failed_runs": failed_runs, "overdue_runs": overdue_runs, "stale_runs": stale_runs, "stale_seconds": runtime_stale_seconds()},
                )
            )
        except Exception:
            checks.append(_diagnostic_check("runtime", "Agent Runtime", "error", "运行状态表不可读取，请检查迁移和后端日志。"))

        try:
            route_catalog = build_assistant_route_catalog(request.user, limit=500)
            route_summary = route_catalog.get("summary") or {}
            unavailable_routes = sum(
                count for status, count in (route_summary.get("health") or {}).items() if status == "unavailable"
            )
            route_status = "warning" if unavailable_routes else "healthy"
            route_detail = f"当前用户可发现 {route_catalog.get('total', 0)} 条助手路由。"
            if unavailable_routes:
                route_detail = f"当前有 {unavailable_routes} 条已登记路由不可用，通常需要先完成 MCP 健康探测。"
            checks.append(
                _diagnostic_check(
                    "routes",
                    "助手路由目录",
                    route_status,
                    route_detail,
                    {"total": route_catalog.get("total", 0), "unavailable": unavailable_routes},
                )
            )
        except Exception:
            checks.append(_diagnostic_check("routes", "助手路由目录", "error", "路由目录构建失败，请检查菜单、流程动作和 MCP 配置。"))

        try:
            servers = list(McpServer.objects.all())
            active_servers = [server for server in servers if server.status == "active"]
            unhealthy_servers = [server for server in active_servers if server.health_status == "unhealthy"]
            unknown_servers = [server for server in active_servers if server.health_status == "unknown"]
            enabled_tools = McpTool.objects.filter(status="enabled").count()
            running_invocations = McpInvocation.objects.filter(status="running").count()
            allowed_hosts_configured = bool(getattr(settings, "MCP_CLIENT_ALLOWED_HOSTS", ()))
            if not active_servers:
                mcp_status = "info"
                mcp_detail = "当前没有启用中的 MCP 服务。"
            elif not allowed_hosts_configured:
                mcp_status = "warning"
                mcp_detail = "MCP 出站主机白名单未配置，远程调用会被阻断。"
            elif unhealthy_servers:
                mcp_status = "warning"
                mcp_detail = f"有 {len(unhealthy_servers)} 个启用中的 MCP 健康检查异常。"
            elif unknown_servers:
                mcp_status = "warning"
                mcp_detail = f"有 {len(unknown_servers)} 个启用中的 MCP 尚未完成健康检查。"
            else:
                mcp_status = "healthy"
                mcp_detail = f"{len(active_servers)} 个启用中的 MCP 均已通过最近一次健康检查。"
            checks.append(
                _diagnostic_check(
                    "mcp",
                    "MCP 注册与策略",
                    mcp_status,
                    mcp_detail,
                    {
                        "servers": len(servers),
                        "active_servers": len(active_servers),
                        "unhealthy_servers": len(unhealthy_servers),
                        "unknown_servers": len(unknown_servers),
                        "enabled_tools": enabled_tools,
                        "running_invocations": running_invocations,
                        "allowed_hosts_configured": allowed_hosts_configured,
                    },
                )
            )
        except Exception:
            checks.append(_diagnostic_check("mcp", "MCP 注册与策略", "error", "MCP 注册表不可读取，请检查数据库迁移。"))

        execution_mode = get_execution_mode()
        auto_execute = execution_mode in {"experimental", "autonomous"}
        low_risk_auto_execute = execution_mode in {"assisted", "experimental", "autonomous"}
        checks.append(
            _diagnostic_check(
                "execution-policy",
                "Agent 执行权限模式",
                "warning" if auto_execute else "healthy",
                (
                    "已开启自主执行：仅对已发布、已授权且通过参数校验的 ProcessAction 自动继续；仍保留幂等、审计和领域服务校验。"
                    if execution_mode == "autonomous"
                    else "已开启实验执行：授权动作可自动继续，请仅用于本机或测试环境。"
                    if execution_mode == "experimental"
                    else "已开启辅助执行：只对已授权的低风险查询、草稿和流程准备动作自动继续；真实业务提交仍需明确确认。"
                    if execution_mode == "assisted"
                    else "当前为受控模式，非只读动作需要明确确认。"
                ),
                {
                    "mode": execution_mode,
                    "authorized_action_auto_execute": auto_execute,
                    "low_risk_action_auto_execute": low_risk_auto_execute,
                },
            )
        )

        ollama_enabled = bool(getattr(settings, "OLLAMA_ENABLED", False))
        checks.append(
            _diagnostic_check(
                "ollama",
                "Ollama / 模型配置",
                "info" if ollama_enabled else "disabled",
                "已启用模型配置；实际连通性请点击“探测 Ollama”。" if ollama_enabled else "当前未启用 Ollama，本地助手将使用规则或其他已配置 Provider。",
                {
                    "enabled": ollama_enabled,
                    "chat_model": str(getattr(settings, "OLLAMA_CHAT_MODEL", "") or ""),
                    "planner_model": str(getattr(settings, "AGENT_PLANNER_MODEL", "") or getattr(settings, "OLLAMA_PLANNER_MODEL", "") or ""),
                },
            )
        )

        status_counts = {"healthy": 0, "warning": 0, "error": 0, "info": 0, "disabled": 0}
        for check in checks:
            status_counts[check["status"]] = status_counts.get(check["status"], 0) + 1
        overall_status = "error" if status_counts["error"] else "warning" if status_counts["warning"] else "healthy"
        return DetailResponse(
            data={
                "status": overall_status,
                "checked_at": timezone.now().isoformat(),
                "checks": checks,
                "summary": status_counts,
                "policy": {"remote_probe_on_load": False, "write_actions_in_diagnostics": False},
            },
            msg="Agent Runtime 平台自检已完成",
        )


class AgentActionExecuteView(APIView):
    """Execute one authorized ProcessAction through the common adapter layer."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = AgentActionExecuteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        try:
            result = execute_process_action(
                request.user,
                values["action_code"],
                values.get("input") or {},
                confirmation_phrase=values.get("confirmation_phrase", ""),
                confirmed=values.get("confirmed", False),
                idempotency_key=values.get("idempotency_key", ""),
                trace_id=str(values.get("trace_id") or request.headers.get("X-Trace-ID") or "")[:96],
                dry_run=values.get("dry_run", False),
            )
        except ActionExecutionError as exc:
            data = {"error_code": exc.code, "action": exc.action}
            return ErrorResponse(msg=exc.message, code=4000, status=400, data=data)
        return DetailResponse(data=result, msg="动作试运行完成" if values.get("dry_run") else "动作执行完成")


class AgentActionExecutionDetailView(APIView):
    """Read one durable action execution for stream reconnects and audit UI."""

    permission_classes = [IsAuthenticated]

    def get(self, request, execution_id):
        queryset = AgentActionExecution.objects.filter(execution_id=execution_id)
        if not getattr(request.user, "is_superuser", False):
            queryset = queryset.filter(owner=request.user)
        execution = get_object_or_404(queryset)
        return DetailResponse(data=serialize_action_execution(execution))


class AgentActionExecutionCollectionView(APIView):
    """List action executions for the current user; superusers may audit all."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = AgentActionExecutionQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        values = query.validated_data
        queryset = AgentActionExecution.objects.select_related("owner").order_by("-create_datetime", "-id")
        if not getattr(request.user, "is_superuser", False):
            queryset = queryset.filter(owner=request.user)
        if values["status"]:
            queryset = queryset.filter(status=values["status"])
        if values["action_code"]:
            queryset = queryset.filter(action_code=values["action_code"])
        if values["trace_id"]:
            queryset = queryset.filter(trace_id=values["trace_id"])
        executions = list(queryset[: values["limit"]])
        return DetailResponse(
            data={
                "total": queryset.count(),
                "items": [serialize_action_execution(item) for item in executions],
                "query": {"status": values["status"], "action_code": values["action_code"], "trace_id": values["trace_id"], "limit": values["limit"]},
            }
        )


class AgentActionExecutionRetryView(APIView):
    """Retry only a failed execution with an explicit new idempotency key."""

    permission_classes = [IsAuthenticated]

    def post(self, request, execution_id):
        serializer = AgentActionExecutionRetrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        queryset = AgentActionExecution.objects.filter(execution_id=execution_id)
        if not getattr(request.user, "is_superuser", False):
            queryset = queryset.filter(owner=request.user)
        execution = get_object_or_404(queryset)
        if execution.status != "failed":
            return ErrorResponse(msg="只有失败的动作执行记录允许重试。", code=4000, status=400)
        values = serializer.validated_data
        try:
            result = execute_process_action(
                request.user,
                execution.action_code,
                execution.input_payload or {},
                confirmation_phrase=values.get("confirmation_phrase", ""),
                confirmed=values.get("confirmed", False),
                idempotency_key=values["idempotency_key"],
                trace_id=str(values.get("trace_id") or request.headers.get("X-Trace-ID") or "")[:96],
            )
        except ActionExecutionError as exc:
            data = {"error_code": exc.code, "action": exc.action}
            return ErrorResponse(msg=exc.message, code=4000, status=400, data=data)
        return DetailResponse(data=result, msg="动作重试已完成")


class AgentOllamaProbeView(APIView):
    """Inspect the local Ollama provider and optionally test tool-call shape."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return DetailResponse(data=probe_ollama(), msg="Ollama 能力探测已完成")

    def post(self, request):
        prompt = str(request.data.get("prompt") or "查询我的待办")[:500]
        try:
            return DetailResponse(data=probe_native_tool_call(prompt), msg="Ollama 工具调用测试已完成")
        except OllamaError as exc:
            return ErrorResponse(msg=exc.message, code=4000, status=503)


class AgentPlannerView(APIView):
    """Provider-neutral planner status and safe intent proposal probe."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return DetailResponse(data=planner_status(), msg="规划 Provider 状态已读取")

    def post(self, request):
        message = str(request.data.get("message") or request.data.get("prompt") or "查询我的待办")[:2000]
        return DetailResponse(data=plan_portal_intent(message, {}), msg="规划 Provider 意图探测已完成")


class AgentRunDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_exception_handler(self):
        return exception_handler

    def get(self, request, run_id):
        return DetailResponse(data=serialize_run(_owned_run(request, run_id)))


class AgentRunStartView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, run_id):
        run = _owned_run(request, run_id)
        try:
            run = start_run(run)
        except RunTransitionError as exc:
            return ErrorResponse(msg=str(exc), code=4000, status=400)
        return DetailResponse(data=serialize_run(run), msg="运行已开始")


class AgentRunCancelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, run_id):
        run = _owned_run(request, run_id)
        reason = str(request.data.get("reason") or "user_cancelled")[:64]
        try:
            run = cancel_run(run, reason=reason)
        except RunTransitionError as exc:
            return ErrorResponse(msg=str(exc), code=4000, status=400)
        return DetailResponse(data=serialize_run(run), msg="运行已中断")


class AgentRunHeartbeatView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, run_id):
        run = _owned_run(request, run_id)
        try:
            lease_seconds = min(max(int(request.data.get("lease_seconds") or 60), 10), 600)
            run = heartbeat_run(run, lease_seconds=lease_seconds)
        except (TypeError, ValueError):
            return ErrorResponse(msg="lease_seconds 格式不正确", code=4000, status=400)
        except RunTransitionError as exc:
            return ErrorResponse(msg=str(exc), code=4000, status=400)
        return DetailResponse(data=serialize_run(run), msg="心跳已记录")


class AgentRunEventsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, run_id):
        run = _owned_run(request, run_id)
        query = AgentEventQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        after_seq = query.validated_data["after_seq"]
        if after_seq == 0:
            try:
                after_seq = max(0, int(request.headers.get("Last-Event-ID") or 0))
            except (TypeError, ValueError):
                after_seq = 0
        limit = query.validated_data["limit"]
        events = list(
            AgentEvent.objects.filter(run=run, seq__gt=after_seq)
            .order_by("seq")[:limit]
        )
        payload = {
            "run_id": str(run.run_id),
            "events": [serialize_event(event) for event in events],
            "next_seq": events[-1].seq if events else after_seq,
            "terminal": run.status in {"completed", "interrupted", "failed"},
        }
        accept = str(request.headers.get("Accept") or "")
        wants_stream = request.query_params.get("stream") == "1" or "text/event-stream" in accept
        if not wants_stream:
            return DetailResponse(data=payload)

        def stream():
            yield "retry: 1000\n\n"
            for event in payload["events"]:
                yield f"id: {event['seq']}\nevent: {event['event_type']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            if payload["terminal"] and not payload["events"]:
                yield f"event: run.snapshot\ndata: {json.dumps({'run': serialize_run(run)}, ensure_ascii=False)}\n\n"

        response = StreamingHttpResponse(stream(), content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        response["X-Agent-Event-Schema"] = "1.0"
        response["X-Agent-Run-Status"] = str(run.status)
        return response
