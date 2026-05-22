# -*- coding: utf-8 -*-

"""
@author: 猿小天
@contact: QQ:1638245306
@Created on: 2021/6/6 006 10:30
@Remark: 自定义权限
"""
import re

from django.contrib.auth.models import AnonymousUser
from django.db.models import F
from rest_framework.permissions import BasePermission

from dvadmin.system.models import ApiWhiteList, RoleMenuButtonPermission


def ValidationApi(reqApi, validApi):
    """
    验证当前用户是否有接口权限
    :param reqApi: 当前请求的接口
    :param validApi: 用于验证的接口
    :return: True或者False
    """
    if validApi is not None:
        valid_api = validApi.replace('{id}', '.*?')
        matchObj = re.match(valid_api, reqApi, re.M | re.I)
        if matchObj:
            return True
        else:
            return False
    else:
        return False


class AnonymousUserPermission(BasePermission):
    """
    匿名用户权限
    """

    def has_permission(self, request, view):
        if isinstance(request.user, AnonymousUser):
            return False
        return True


class SuperuserPermission(BasePermission):
    """
    超级管理员权限类
    """

    def has_permission(self, request, view):
        if isinstance(request.user, AnonymousUser):
            return False
        # 判断是否是超级管理员
        if request.user.is_superuser:
            return True


class AdminPermission(BasePermission):
    """
    普通管理员权限类
    """

    def has_permission(self, request, view):
        if isinstance(request.user, AnonymousUser):
            return False
        # 判断是否是超级管理员
        is_superuser = request.user.is_superuser
        # 判断是否是管理员角色
        is_admin = request.user.role.values_list('admin', flat=True)
        if is_superuser or True in is_admin:
            return True


def ReUUID(api):
    """
    将接口的uuid替换掉
    :param api:
    :return:
    """
    pattern = re.compile(r'[a-f\d]{4}(?:[a-f\d]{4}-){4}[a-f\d]{12}/$')
    m = pattern.search(api)
    if m:
        res = api.replace(m.group(0), ".*/")
        return res
    else:
        return None


def _normalize_method(method):
    method_str = (method or "").upper()
    method_map = {"GET": 0, "POST": 1, "PUT": 2, "PATCH": 2, "DELETE": 3}
    return method_map.get(method_str)


def _build_permission_patterns(queryset):
    return [
        str(item.get('permission__api').replace('{id}', '([a-zA-Z0-9-]+)')) + ":" + str(item.get('permission__method')) + '$'
        for item in queryset
        if item.get('permission__api')
    ]


def has_api_permission(user, api, method):
    if isinstance(user, AnonymousUser):
        return False
    if getattr(user, "is_superuser", False):
        return True

    method_index = _normalize_method(method)
    if method_index is None or not hasattr(user, "role"):
        return False

    api_white_list = ApiWhiteList.objects.values(permission__api=F('url'), permission__method=F('method'))
    role_id_list = user.role.values_list('id', flat=True)
    user_api_list = RoleMenuButtonPermission.objects.filter(role__in=role_id_list).values(
        permission__api=F('menu_button__api'),
        permission__method=F('menu_button__method'),
    )

    permission_patterns = _build_permission_patterns(api_white_list) + _build_permission_patterns(user_api_list)
    request_api = f"{api}:{method_index}"
    for item in permission_patterns:
        if re.match(item, request_api, re.M | re.I):
            return True
    return False


class CustomPermission(BasePermission):
    """自定义权限"""

    def has_permission(self, request, view):
        return has_api_permission(request.user, request.path, request.method)
