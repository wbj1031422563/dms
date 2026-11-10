# -*- coding: utf-8 -*-

"""
@author: 猿小天

@contact: QQ:1638245306

@Created on: 2020/4/16 23:35
"""
from collections import OrderedDict

from django.core.paginator import Paginator as DjangoPaginator, InvalidPage
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class CustomPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "limit"
    max_page_size = 999
    django_paginator_class = DjangoPaginator

    def paginate_queryset(self, queryset, request, view=None):
        """
        Paginate a queryset if required, either returning a
        page object, or `None` if pagination is not configured for this view.
        """
        page_size = self.get_page_size(request)
        if not page_size:
            return None

        paginator = self.django_paginator_class(queryset, page_size)
        self.paginator = paginator
        page_number = request.query_params.get(self.page_query_param) or 1
        if page_number in self.last_page_strings:
            page_number = paginator.num_pages
        try:
            page_number = int(page_number)
            if page_number < 1:
                raise ValueError
        except (TypeError, ValueError):
            raise ValidationError({self.page_query_param: ["页码必须是大于 0 的整数"]})
        self.requested_page_number = page_number

        try:
            self.page = paginator.page(page_number)
        except InvalidPage:
            # 保留真实总数供客户端回退，不能把越界页误报为整个列表为空。
            self.page = None

        # 越界页没有 Page 对象，浏览 API 时不能再渲染依赖 Page 的页码模板。
        self.display_page_controls = self.page is not None and paginator.num_pages > 1 and self.template is not None

        self.request = request

        return list(self.page) if self.page is not None else []

    def get_paginated_response(self, data):
        code = 2000
        msg = 'success'
        page = self.requested_page_number
        total = self.paginator.count
        limit = int(self.get_page_size(self.request)) or 10
        is_next = page < self.paginator.num_pages
        is_previous = page > 1 and total > 0

        if not data:
            code = 2000
            msg = "暂无数据"
            data = []

        return Response(OrderedDict([
            ('code', code),
            ('msg', msg),
            ('page', page),
            ('limit', limit),
            ('total', total),
            ('is_next', is_next),
            ('is_previous', is_previous),
            ('data', data)
        ]))
