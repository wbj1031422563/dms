from __future__ import annotations

from platform import node
from typing import Dict, List, Set

from django.db import models
from rest_framework.decorators import action

from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from task_input.modules.productBasic.models import ProductBasic
from task_input.modules.productBasic.serializers import ProductBasicCreateUpdateSerializer, ProductBasicSerializer


def _build_tree(nodes: List[Dict]) -> List[Dict]:
    """
    将扁平列表组装成树（按 parent_id）
    """
    by_id: Dict[int, Dict] = {int(n["id"]): n for n in nodes}
    roots: List[Dict] = []
    for n in nodes:
        n.setdefault("children", [])
    for n in nodes:
        pid = n.get("parent_id")
        if pid and int(pid) in by_id:
            by_id[int(pid)].setdefault("children", []).append(n)
        else:
            roots.append(n)

    # children 按 sort_order/id 排序
    def _sort(node: Dict):
        node["children"] = sorted(node.get("children", []), key=lambda x: (x.get("sort_order", 0), x.get("id", 0)))
        for c in node["children"]:
            _sort(c)

    roots = sorted(roots, key=lambda x: (x.get("sort_order", 0), x.get("id", 0)))
    for r in roots:
        _sort(r)
    return roots


class ProductBasicViewSet(SoftDeleteViewSet):
    """
    产品基础数据（平台划分）树节点维护

    list: 查询（扁平）
    create: 新增
    update: 修改
    retrieve: 单例
    destroy: 删除
    tree: 树查询（支持关键字过滤并保留祖先路径）
    """

    queryset = ProductBasic.objects.all()
    serializer_class = ProductBasicSerializer
    create_serializer_class = ProductBasicCreateUpdateSerializer
    update_serializer_class = ProductBasicCreateUpdateSerializer
    search_fields = ["node_code", "node_name"]
    ordering_fields = ["sort_order", "id", "node_level", "status", "create_datetime"]

    def get_queryset(self):
        qs = super().get_queryset().all()
        status_param = self.request.query_params.get("status")
        if status_param is not None and status_param != "":
            qs = qs.filter(status=int(status_param))
        parent_id = self.request.query_params.get("parent_id")
        if parent_id is not None and parent_id != "":
            qs = qs.filter(parent_id=int(parent_id))
        return qs.order_by("sort_order", "id")

    def destroy(self, request, *args, **kwargs):
        instance: ProductBasic = self.get_object()
        if ProductBasic.objects.filter(parent_id=instance.id).exists():
            return ErrorResponse(msg="该节点存在子节点，禁止删除", code=400)
        return super().destroy(request, *args, **kwargs)

    @action(methods=["get"], detail=False, url_path="tree")
    def tree(self, request):
        keyword = (request.query_params.get("keyword") or "").strip()
        status_param = request.query_params.get("status")

        base_qs = ProductBasic.objects.all()
        if status_param is not None and status_param != "":
            base_qs = base_qs.filter(status=int(status_param))

        # 关键字过滤：命中 node_code / node_name，并把其祖先节点一并拉进来，保证树可展示
        include_ids: Set[int]
        if keyword:
            matched = list(
                base_qs.filter(models.Q(node_code__icontains=keyword) | models.Q(node_name__icontains=keyword)).only(
                    "id", "path"
                )
            )
            include_ids = {int(m.id) for m in matched}
            if matched:
                # 收集祖先
                for m in matched:
                    for seg in (m.path or "").strip("/").split("/"):
                        if seg:
                            include_ids.add(int(seg))
            qs = base_qs.filter(id__in=include_ids)
        else:
            qs = base_qs


        nodes = list(
            qs.values(
                "id",
                "node_code",
                "node_name",
                "description",
                "parent_id",
                "sort_order",
                "status",
                "node_level",
                "path",
            ).order_by("sort_order", "id")
        )
        return DetailResponse(data=_build_tree(nodes), msg="success")
