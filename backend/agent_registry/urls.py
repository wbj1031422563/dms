from django.urls import path

from .views import (
    AgentDefinitionCollectionView,
    AgentDefinitionDetailView,
    AgentRegistryCatalogView,
    AgentRegistryControlPlaneView,
    McpServerCollectionView,
    McpServerDetailView,
    McpServerBulkProbeView,
    McpServerProbeView,
    McpToolCollectionView,
    McpToolDetailView,
    McpToolInvokeView,
    McpInvocationCollectionView,
    ProcessActionCollectionView,
    ProcessActionDetailView,
    ProcessActionGrantCollectionView,
    ProcessActionGrantDetailView,
    ProcessActionGrantAuditCollectionView,
)


urlpatterns = [
    path("api/agent-registry/catalog/", AgentRegistryCatalogView.as_view(), name="agent-registry-catalog"),
    path("api/agent-registry/control-plane/", AgentRegistryControlPlaneView.as_view(), name="agent-registry-control-plane"),
    path("api/agent-registry/agents/", AgentDefinitionCollectionView.as_view(), name="agent-registry-agents"),
    path("api/agent-registry/agents/<int:pk>/", AgentDefinitionDetailView.as_view(), name="agent-registry-agent-detail"),
    path("api/agent-registry/mcp-servers/", McpServerCollectionView.as_view(), name="agent-registry-mcp-servers"),
    path("api/agent-registry/mcp-servers/probe-all/", McpServerBulkProbeView.as_view(), name="agent-registry-mcp-servers-probe-all"),
    path("api/agent-registry/mcp-servers/<int:pk>/", McpServerDetailView.as_view(), name="agent-registry-mcp-server-detail"),
    path("api/agent-registry/mcp-servers/<int:pk>/probe/", McpServerProbeView.as_view(), name="agent-registry-mcp-server-probe"),
    path("api/agent-registry/mcp-servers/<int:server_id>/tools/", McpToolCollectionView.as_view(), name="agent-registry-mcp-tools"),
    path("api/agent-registry/mcp-tools/<int:pk>/", McpToolDetailView.as_view(), name="agent-registry-mcp-tool-detail"),
    path("api/agent-registry/mcp-tools/<int:pk>/invoke/", McpToolInvokeView.as_view(), name="agent-registry-mcp-tool-invoke"),
    path("api/agent-registry/mcp-invocations/", McpInvocationCollectionView.as_view(), name="agent-registry-mcp-invocations"),
    path("api/agent-registry/process-actions/", ProcessActionCollectionView.as_view(), name="agent-registry-process-actions"),
    path("api/agent-registry/process-actions/<int:pk>/", ProcessActionDetailView.as_view(), name="agent-registry-process-action-detail"),
    path("api/agent-registry/process-actions/<int:action_id>/grants/", ProcessActionGrantCollectionView.as_view(), name="agent-registry-process-action-grants"),
    path("api/agent-registry/process-action-grants/<int:pk>/", ProcessActionGrantDetailView.as_view(), name="agent-registry-process-action-grant-detail"),
    path("api/agent-registry/process-action-grant-audits/", ProcessActionGrantAuditCollectionView.as_view(), name="agent-registry-process-action-grant-audits"),
]
