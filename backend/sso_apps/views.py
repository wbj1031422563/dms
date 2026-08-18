import os
import time
import hashlib
import logging
import requests
from urllib.parse import urlencode

from django.core.files.storage import default_storage
from django.shortcuts import redirect
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from application import dispatch, settings
from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.minio_storage import minio_upload, minio_build_url
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from sso_apps.models import SsoAppLink

logger = logging.getLogger(__name__)
from sso_apps.serializers import SsoAppLinkSerializer, SsoAppLinkCreateUpdateSerializer
from rest_framework.renderers import JSONRenderer


class SsoAppLinkViewSet(SoftDeleteViewSet):
    """单点登录快捷入口 CRUD"""
    renderer_classes = [JSONRenderer]  # 避免 iam_redirect 302 被 DRF 渲染 HTML 模板报错
    queryset = SsoAppLink.objects.all()
    serializer_class = SsoAppLinkSerializer
    create_serializer_class = SsoAppLinkCreateUpdateSerializer
    update_serializer_class = SsoAppLinkCreateUpdateSerializer
    search_fields = ["name"]
    filterset_fields = ["is_enabled"]

    @action(detail=False, methods=["get"], url_path="public", permission_classes=[])
    def public_list(self, request):
        """首页调用：返回已启用的快捷入口，按排序排列"""
        from sso_apps.serializers import _icon_image_display_url
        qs = SsoAppLink.objects.filter(is_enabled=True).order_by("sort", "id")
        data = [
            {"id": obj.id, "name": obj.name, "url": obj.url, "icon": obj.icon, "color": obj.color,
             "icon_image": _icon_image_display_url(obj),
             "iam_target_system_id": obj.iam_target_system_id}
            for obj in qs
        ]
        return DetailResponse(data=data)

    @action(detail=False, methods=["post"], url_path="upload_icon")
    def upload_icon(self, request):
        """上传自定义图标，根据系统配置走 MinIO / OSS / 本地存储"""
        file_obj = request.FILES.get("file")
        if not file_obj:
            return DetailResponse(msg="请选择文件")
        ext = os.path.splitext(file_obj.name)[1] or ".png"
        name = hashlib.md5((file_obj.name + str(time.time())).encode()).hexdigest()[:12] + ext
        file_engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
        try:
            if file_engine == "oss":
                from dvadmin.utils.aliyunoss import ali_oss_upload
                file_url = ali_oss_upload(file_obj, file_name=name)
            elif file_engine == "cos":
                from dvadmin.utils.tencentcos import tencent_cos_upload
                file_url = tencent_cos_upload(file_obj, file_name=name)
            elif file_engine == "minio":
                file_url = minio_upload(file_obj, file_name=name)
            else:
                path = default_storage.save(f"sso_icons/{name}", file_obj)
                file_url = f"{settings.MEDIA_URL}{path}".replace("//", "/")
        except Exception:
            return DetailResponse(msg="图标上传失败")
        display_url = minio_build_url(file_url) if file_engine == "minio" else file_url
        return DetailResponse(data={"url": file_url, "display_url": display_url})

    @action(detail=True, methods=["get"], url_path="iam_redirect", permission_classes=[IsAuthenticated])
    def iam_redirect(self, request, pk=None):
        """获取IAM SSO安全码并跳转到目标系统。

        SSO 免密流程：
        1. 前端从登录响应中保存的 iamTokenId（Session）随请求传入
        2. 后端用 tokenId 向 IAM 换取用户 accountId
        3. 用 accountId + 目标系统ID 向 IAM 申请一次性 SSO 安全码
        4. 携带 ssoCode 跳转目标系统，目标系统凭安全码免密登录
        """
        link = self.get_object()
        if not link.iam_target_system_id:
            # 无IAM系统ID，直接跳转原地址
            return redirect(link.url)

        # 从查询参数获取前端保存的 IAM 票据（优先），其次尝试用户对象上的属性
        iam_token_id = (request.query_params.get("iamTokenId") or "").strip()
        if not iam_token_id:
            iam_token_id = str(getattr(request.user, "iam_token_id", "") or "").strip()

        if not iam_token_id:
            logger.warning(
                f"SSO跳转失败: 未找到 IAM 票据 (link={link.name}, user={request.user.username})，"
                f"将直接跳转目标系统登录页"
            )
            return redirect(link.url)

        remote_ip = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() \
            or request.META.get("REMOTE_ADDR", "127.0.0.1")

        # 1) 校验票据并拉取用户属性
        iam_account_id = ""
        try:
            from iam_integration.iam_client import (
                get_idp_user_attributes,
                is_idp_token_valid,
            )
            if not is_idp_token_valid(iam_token_id, remote_ip):
                logger.warning(f"SSO跳转失败: IAM 票据无效或已过期 (link={link.name})")
                return redirect(link.url)
            raw = get_idp_user_attributes(iam_token_id, remote_ip)
            attrs = raw.get("attributes") or {}
            # accountId 字段名可能有多种形态，逐一尝试
            iam_account_id = (
                str(attrs.get("accountId") or "")
                or str(attrs.get("account_id") or "")
                or str(attrs.get("uid") or "")
                or str(attrs.get("employeeNumber") or "")
            ).strip()
        except Exception as e:
            logger.warning(f"获取IAM accountId失败: {e}")

        if not iam_account_id:
            logger.warning(
                f"SSO跳转失败: IAM 属性中未找到 accountId (link={link.name}, user={request.user.username})"
            )
            return redirect(link.url)

        # 2) 向 IAM 申请一次性 SSO 安全码
        try:
            iam_host = getattr(settings, "IAM_BASE_URL", "https://iam.weichai.com")
            iam_app_id = getattr(settings, "IAM_APP_ID", "LovolDMS")
            code_url = f"{iam_host}/apphub/account/getSSOSecurityCode"
            resp = requests.post(code_url, data={
                "targetSystemId": link.iam_target_system_id,
                "accountId": iam_account_id,
                "appId": iam_app_id,
            }, timeout=10)
            if resp.status_code == 200:
                result = resp.json()
                # 响应字段名是 ssoSecurityCode（顶层），不是 data.securityCode
                sso_code = result.get("ssoSecurityCode", "") or ""
                if sso_code:
                    # 复现 IAM apphub 的跳转：302 到 IAM 内部 SSO 端点，IAM 再 302 到目标系统
                    sso_url = f"{iam_host}/apphub/account/sso/{sso_code}"
                    logger.info(
                        f"SSO免密跳转成功: link={link.name}, user={request.user.username}, "
                        f"targetSystem={link.iam_target_system_id}, sso_url={sso_url}"
                    )
                    return redirect(sso_url)
        except Exception as e:
            logger.warning(f"获取IAM SSO安全码失败: {e}")

        return redirect(link.url)

    @action(detail=False, methods=["put"], url_path="batch_sort")
    def batch_sort(self, request):
        """拖拽排序：批量更新 sort 值"""
        items = request.data.get("items", [])
        id_map = {it["id"]: it.get("sort", 0) for it in items if "id" in it}
        if not id_map:
            return DetailResponse(msg="empty items")
        updated = 0
        for obj in SsoAppLink.objects.filter(id__in=list(id_map.keys())):
            new_sort = id_map.get(obj.id)
            if new_sort is not None and obj.sort != new_sort:
                obj.sort = new_sort
                obj.save(update_fields=["sort", "update_datetime"])
                updated += 1
        return DetailResponse(data={"updated": updated}, msg="排序已更新")
