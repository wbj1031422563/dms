from django.urls import path

from .views import (
    AgentDefinitionCollectionView,
    AgentDefinitionDetailView,
    AgentRegistryCatalogView,
    McpServerCollectionView,
    McpServerDetailView,
    McpToolCollectionView,
)


urlpatterns = [
    path("api/agent-registry/catalog/", AgentRegistryCatalogView.as_view(), name="agent-registry-catalog"),
    path("api/agent-registry/agents/", AgentDefinitionCollectionView.as_view(), name="agent-registry-agents"),
    path("api/agent-registry/agents/<int:pk>/", AgentDefinitionDetailView.as_view(), name="agent-registry-agent-detail"),
    path("api/agent-registry/mcp-servers/", McpServerCollectionView.as_view(), name="agent-registry-mcp-servers"),
    path("api/agent-registry/mcp-servers/<int:pk>/", McpServerDetailView.as_view(), name="agent-registry-mcp-server-detail"),
    path("api/agent-registry/mcp-servers/<int:server_id>/tools/", McpToolCollectionView.as_view(), name="agent-registry-mcp-tools"),
]
