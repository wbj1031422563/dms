from django.urls import path

from .views import (
    AgentAssistantChatView,
    AgentActionExecuteView,
    AgentActionExecutionCollectionView,
    AgentActionExecutionDetailView,
    AgentActionExecutionRetryView,
    AgentCapabilityProbeView,
    AgentRouteCatalogView,
    AgentOllamaProbeView,
    AgentPlannerView,
    AgentRunCancelView,
    AgentRunCollectionView,
    AgentRunDetailView,
    AgentRunEventsView,
    AgentRunHeartbeatView,
    AgentRunAdminCancelView,
    AgentRunAdminEventsView,
    AgentRunMonitorView,
    AgentRunStartView,
)


urlpatterns = [
    path("api/agent-runtime/assistant/", AgentAssistantChatView.as_view(), name="agent-assistant-chat"),
    path("api/agent-runtime/actions/execute/", AgentActionExecuteView.as_view(), name="agent-action-execute"),
    path("api/agent-runtime/action-executions/", AgentActionExecutionCollectionView.as_view(), name="agent-action-execution-collection"),
    path("api/agent-runtime/action-executions/<uuid:execution_id>/", AgentActionExecutionDetailView.as_view(), name="agent-action-execution-detail"),
    path("api/agent-runtime/action-executions/<uuid:execution_id>/retry/", AgentActionExecutionRetryView.as_view(), name="agent-action-execution-retry"),
    path("api/agent-runtime/capability-probe/", AgentCapabilityProbeView.as_view(), name="agent-capability-probe"),
    path("api/agent-runtime/routes/", AgentRouteCatalogView.as_view(), name="agent-route-catalog"),
    path("api/agent-runtime/ollama/", AgentOllamaProbeView.as_view(), name="agent-ollama-probe"),
    path("api/agent-runtime/planner/", AgentPlannerView.as_view(), name="agent-planner"),
    path("api/agent-runtime/runs/", AgentRunCollectionView.as_view(), name="agent-run-collection"),
    path("api/agent-runtime/runs/monitor/", AgentRunMonitorView.as_view(), name="agent-run-monitor"),
    path("api/agent-runtime/runs/<uuid:run_id>/", AgentRunDetailView.as_view(), name="agent-run-detail"),
    path("api/agent-runtime/runs/<uuid:run_id>/start/", AgentRunStartView.as_view(), name="agent-run-start"),
    path("api/agent-runtime/runs/<uuid:run_id>/cancel/", AgentRunCancelView.as_view(), name="agent-run-cancel"),
    path("api/agent-runtime/runs/<uuid:run_id>/admin-cancel/", AgentRunAdminCancelView.as_view(), name="agent-run-admin-cancel"),
    path("api/agent-runtime/runs/<uuid:run_id>/admin-events/", AgentRunAdminEventsView.as_view(), name="agent-run-admin-events"),
    path("api/agent-runtime/runs/<uuid:run_id>/heartbeat/", AgentRunHeartbeatView.as_view(), name="agent-run-heartbeat"),
    path("api/agent-runtime/runs/<uuid:run_id>/events/", AgentRunEventsView.as_view(), name="agent-run-events"),
]
