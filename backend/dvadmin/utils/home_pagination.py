"""首页列表的可选分页；未传 page 的旧客户端继续使用原 Top N 返回。"""
from rest_framework.pagination import PageNumberPagination

from dvadmin.utils.json_response import SuccessResponse


class HomePageNumberPagination(PageNumberPagination):
    # 单批上限由各业务首页动作先行限制，不接受 DRF 的二次放大。
    page_size_query_param = None

    def get_paginated_response(self, data):
        response = SuccessResponse(
            data=data,
            page=self.page.number,
            limit=self.page.paginator.per_page,
            total=self.page.paginator.count,
        )
        response.data.update(
            is_next=self.page.has_next(),
            is_previous=self.page.has_previous(),
        )
        return response
