import os
import time
import hashlib
import logging
import uuid

from django.core.files.storage import default_storage
from django.shortcuts import redirect
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from application import dispatch, settings
from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.minio_storage import minio_upload, minio_build_url
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from sso_apps.models import SsoAppLink, SsoVerificationRecord
from sso_apps.visibility import visible_sso_apps
from sso_apps.health import probe_api_url, probe_health_url
from sso_apps.management_summary import build_sso_management_summary
from sso_apps.onboarding import build_onboarding_pack
from sso_apps.runtime_status import build_sso_runtime_status
from sso_apps.target_alignment import build_internal_sso_alignment
from sso_apps.integration_summary import build_sso_integration_summary
from sso_apps.adapter_contract import build_data_adapter_contract
from integration_core.source_registry import build_source_registry

logger = logging.getLogger(__name__)
from sso_apps.serializers import (
    SsoAppLinkSerializer,
    SsoAppLinkCreateUpdateSerializer,
    SsoVerificationRecordSerializer,
)
from sso_apps.verification import run_registration_checks
from rest_framework.renderers import JSONRenderer


class SsoAppLinkViewSet(SoftDeleteViewSet):
    """单点登录快捷入口 CRUD。

    应用目录是全院入口，不按创建人部门过滤，否则普通管理员看不到别人建的卡片。
    首页谁能看见，由 scope_type 决定，见 visibility.py。
    """
    renderer_classes = [JSONRenderer]  # 避免 iam_redirect 302 被 DRF 渲染 HTML 模板报错
    extra_filter_class = []
    queryset = SsoAppLink.objects.all()
    serializer_class = SsoAppLinkSerializer
    create_serializer_class = SsoAppLinkCreateUpdateSerializer
    update_serializer_class = SsoAppLinkCreateUpdateSerializer
    search_fields = ["name"]
    filterset_fields = [
        "is_enabled",
        "access_mode",
        "release_state",
        "verification_status",
        "health_status",
        "scope_type",
    ]

    @action(detail=False, methods=["get"], url_path="public", permission_classes=[])
    def public_list(self, request):
        """首页调用：按当前用户的部门、角色返回已启用入口。未登录只返回全员可见。"""
        from sso_apps.serializers import _icon_image_display_url
        group_labels = dict(SsoAppLink.SCENE_GROUP_CHOICES)
        data = [
            {
                "id": obj.id,
                "name": obj.name,
                "url": obj.url,
                "icon": obj.icon,
                "color": obj.color,
                "icon_image": _icon_image_display_url(obj),
                "iam_target_system_id": obj.iam_target_system_id,
                "scene_group": obj.scene_group,
                "scene_group_label": group_labels.get(obj.scene_group, "未分类"),
                "access_mode": obj.access_mode,
                "release_state": obj.release_state,
                "system_code": obj.system_code,
                "verification_status": obj.verification_status,
                "last_verified_at": obj.last_verified_at,
                "owner_name": obj.owner_name,
                "owner_department": obj.owner_department,
            }
            for obj in visible_sso_apps(request.user)
        ]
        return DetailResponse(data=data)

    @action(detail=False, methods=["get"], url_path="management-summary")
    def management_summary(self, request):
        """SSO 管理中心概览；沿用应用目录的管理权限，不返回敏感审计字段。"""
        return DetailResponse(data=build_sso_management_summary())

    @action(detail=False, methods=["get"], url_path="runtime-status")
    def runtime_status(self, request):
        """返回数据库、缓存、迁移、门户和内部 SSO 登记的低敏运行状态。"""
        return DetailResponse(data=build_sso_runtime_status())

    @action(detail=False, methods=["get"], url_path="integration-summary")
    def integration_summary(self, request):
        """返回集成中心首版接入阶段，不探测外部系统且不返回敏感配置。"""
        return DetailResponse(data=build_sso_integration_summary())

    @action(detail=False, methods=["get"], url_path="config-consistency")
    def config_consistency(self, request):
        """检查应用登记册和部署环境内部 SSO 目标是否对齐，不探测外部网络。"""
        return DetailResponse(data=build_internal_sso_alignment())

    @action(detail=False, methods=["get"], url_path="source-registry", permission_classes=[IsAuthenticated])
    def source_registry(self, request):
        """返回当前用户可见的来源系统能力目录，不返回外部地址或凭据。"""
        return DetailResponse(data=build_source_registry(request.user))

    @action(detail=True, methods=["get"], url_path="onboarding-pack")
    def onboarding_pack(self, request, pk=None):
        """返回当前系统的新系统接入契约包，不返回任何 secret 或票据。"""
        return DetailResponse(data=build_onboarding_pack(self.get_object()))

    @action(detail=True, methods=["get"], url_path="data-adapter-contract")
    def data_adapter_contract(self, request, pk=None):
        """返回只读数据摘要适配器契约，不调用目标系统。"""
        return DetailResponse(data=build_data_adapter_contract(self.get_object()))

    @action(detail=False, methods=["get"], url_path="verification-records")
    def verification_records(self, request):
        """返回低敏验证历史；secret、ticket、token 和完整异常不进入记录。"""
        queryset = SsoVerificationRecord.objects.select_related("app").filter(app__is_deleted=False)
        app_id = str(request.query_params.get("app_id") or "").strip()
        environment = str(request.query_params.get("environment") or "").strip().lower()
        if app_id:
            try:
                queryset = queryset.filter(app_id=int(app_id))
            except ValueError:
                return ErrorResponse(msg="app_id 格式不正确", code=4000)
        if environment:
            valid_environments = {item[0] for item in SsoVerificationRecord.ENVIRONMENT_CHOICES}
            if environment not in valid_environments:
                return ErrorResponse(msg="environment 格式不正确", code=4000)
            queryset = queryset.filter(environment=environment)
        try:
            limit = min(max(int(request.query_params.get("limit") or 100), 1), 200)
        except (TypeError, ValueError):
            limit = 100
        return DetailResponse(data=SsoVerificationRecordSerializer(queryset[:limit], many=True).data)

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
        """跳转到目标系统（出站单点登录入口）。

        ⚠️ 出站 SSO 的正确机制

        依据竹云 6-2 文档与官方示例
        （docs/统一身份认证restful集成文档/设置单据接口示例文件/index.jsp「场景C」）：

            各系统共用 IDP 域 Cookie。用户在本系统登录时，前端通过 JSONP 调
            setIDPCookie，在浏览器 IAM 域（iam.weichai.com）下种下 SSO Cookie。
            跳转到目标系统后，由【目标系统自己】调 getIDPToken 读取该 Cookie
            换取 tokenId，从而免密建立自己的会话。

        因此本系统在跳转时【无需、也无法】替目标系统完成换票，只负责把用户送到
        目标系统。免密能否成立取决于两个前提，且都在本系统之外：

            前提1（浏览器侧）：IAM 域下确实存在 SSO Cookie。
                由前端登录时调用 setIDPCookie 建立。若被浏览器按「跨站写 Cookie」
                拦截，此前提不成立。排查方法见 docs/IAM出站SSO-浏览器Cookie验证.md
            前提2（目标系统侧）：目标系统已接入同一套 IAM，并实现 getIDPToken 换票。
                未接入的系统只会退回自己的登录页 —— 这属于目标系统 / IAM 侧的配置，
                需由信息化确认，本系统无法代为解决。

        本 action 保留的作用是记录出站跳转日志，便于排查 SSO 是否被触发、目标是否可达。

        ⚠️ 历史遗留（已于 2026-09-18 移除）

        本方法曾实现「用 tokenId 换 accountId → 调
        {IAM}/apphub/account/getSSOSecurityCode 取一次性安全码 → 跳
        {IAM}/apphub/account/sso/{code}」。移除原因：

            1. getSSOSecurityCode 在竹云全部官方文档中【不存在】，无任何依据；
            2. 该分支要求 iam_target_system_id 有值才触发，而生产库中 21 条记录
               该字段【全部为空】，从未实际执行过；
            3. 它并非出站 SSO 的实现路径，保留会误导后续对接。
        """
        link = self.get_object()
        logger.info(
            "出站跳转: link=%s → %s (IAM目标系统ID=%s)",
            link.name, link.url, link.iam_target_system_id or "未登记",
        )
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

    def _verification_actor(self, request):
        return str(
            getattr(request.user, "username", "") or getattr(request.user, "name", "") or ""
        )[:64]

    def _create_verification_record(
        self, request, link, *, level, result, summary, checks=None, environment=None
    ):
        environment = str(environment or request.data.get("environment") or "test").strip()
        if environment not in {"test", "production"}:
            environment = "test"
        record = SsoVerificationRecord.objects.create(
            app=link,
            creator=request.user if getattr(request.user, "is_authenticated", False) else None,
            level=level,
            result=result,
            environment=environment,
            protocol=link.access_mode or "link",
            summary=str(summary or "")[:255],
            error_code=str(request.data.get("error_code") or "")[:64],
            evidence_url=str(request.data.get("evidence_url") or "")[:512],
            executed_by=self._verification_actor(request),
            executed_at=timezone.now(),
            correlation_id=str(request.data.get("correlation_id") or uuid.uuid4().hex[:16])[:64],
            checks=checks or {},
        )
        return record

    @action(detail=True, methods=["post"], url_path="validate-registration")
    def validate_registration(self, request, pk=None):
        """执行不发起外部登录的 L0/L1 配置检查，并保存验证历史。"""
        link = self.get_object()
        level = str(request.data.get("level") or "l0").lower()
        try:
            result = run_registration_checks(link, level=level)
        except ValueError as exc:
            return ErrorResponse(msg=str(exc), code=4000)
        record = self._create_verification_record(
            request,
            link,
            level=result["level"],
            result=result["result"],
            summary=result["summary"],
            checks=result["checks"],
        )
        return DetailResponse(
            data={
                "record": SsoVerificationRecordSerializer(record).data,
                "checks": result["checks"],
            },
            msg=result["summary"],
        )

    @action(detail=True, methods=["post"], url_path="record-verification")
    def record_verification(self, request, pk=None):
        """登记 L2/L3 真实验收结果；L2 通过后才会更新应用为已验证。"""
        link = self.get_object()
        level = str(request.data.get("level") or "").lower()
        result = str(request.data.get("result") or "").lower()
        summary = str(request.data.get("summary") or "").strip()
        if level not in {"l2", "l3"}:
            return ErrorResponse(msg="人工验收只支持 L2 或 L3", code=4000)
        if result not in {"passed", "failed", "pending"}:
            return ErrorResponse(msg="验证结果必须是 pending、passed 或 failed", code=4000)
        if not summary:
            return ErrorResponse(msg="请填写验证结果摘要", code=4000)
        evidence_url = str(request.data.get("evidence_url") or "").strip()
        if evidence_url and not evidence_url.lower().startswith(("http://", "https://")):
            return ErrorResponse(msg="验证证据地址必须是 HTTP(S) 地址", code=4000)
        record = self._create_verification_record(
            request,
            link,
            level=level,
            result=result,
            summary=summary,
            checks={"manual": {"label": "人工验收", "passed": result == "passed", "detail": summary}},
        )
        promoted = False
        release_downgraded = False
        if level == "l2" and result == "passed":
            if record.environment == "production":
                link.verification_status = "verified"
                link.last_verified_at = record.executed_at
                link.last_verified_by = record.executed_by
                link.save(update_fields=["verification_status", "last_verified_at", "last_verified_by", "update_datetime"])
                promoted = True
            elif link.verification_status in {"unverified", "expired"}:
                link.verification_status = "testing"
                link.save(update_fields=["verification_status", "update_datetime"])
        elif level == "l2" and result == "failed" and record.environment == "production":
            link.verification_status = "expired"
            update_fields = ["verification_status", "update_datetime"]
            if link.release_state == "sso":
                link.release_state = "link"
                update_fields.append("release_state")
                release_downgraded = True
            link.save(update_fields=update_fields)
        return DetailResponse(
            data={
                "record": SsoVerificationRecordSerializer(record).data,
                "verification_status": link.verification_status,
                "release_state": link.release_state,
                "promoted": promoted,
                "release_downgraded": release_downgraded,
            },
            msg=(
                "生产环境真实用户验收通过，应用已具备发布条件"
                if promoted
                else "生产环境 L2 验收失败，验证状态已失效并切回仅链接"
                if release_downgraded
                else "测试环境验收通过，仍需生产环境 L2 才能发布免密"
                if level == "l2" and result == "passed" and record.environment == "test"
                else "已登记验证结果"
            ),
        )

    @action(detail=True, methods=["post"], url_path="mark-verified")
    def mark_verified(self, request, pk=None):
        """登记一次真实链路验证结果，补齐验证时间和验证人。"""
        link = self.get_object()
        record = self._create_verification_record(
            request,
            link,
            level="l2",
            result="passed",
            summary="管理员登记真实链路验证通过",
            checks={"manual": {"label": "人工验收", "passed": True, "detail": "通过现有验证动作登记"}},
            environment="production",
        )
        link.verification_status = "verified"
        link.last_verified_at = record.executed_at
        link.last_verified_by = record.executed_by
        link.save(update_fields=["verification_status", "last_verified_at", "last_verified_by", "update_datetime"])
        return DetailResponse(
            data={
                "id": link.id,
                "verification_status": link.verification_status,
                "last_verified_at": link.last_verified_at,
                "last_verified_by": link.last_verified_by,
            },
            msg="已登记为真实链路验证通过",
        )

    @action(detail=True, methods=["post"], url_path="invalidate-verification")
    def invalidate_verification(self, request, pk=None):
        """外部系统变更或链路失效时，快速撤销验证状态。"""
        link = self.get_object()
        self._create_verification_record(
            request,
            link,
            level="l2",
            result="failed",
            summary="管理员撤销真实链路验证状态",
            checks={"manual": {"label": "人工验收", "passed": False, "detail": "验证状态被撤销"}},
            environment="production",
        )
        link.verification_status = "expired"
        update_fields = ["verification_status", "update_datetime"]
        release_downgraded = link.release_state == "sso"
        if release_downgraded:
            link.release_state = "link"
            update_fields.append("release_state")
        link.save(update_fields=update_fields)
        return DetailResponse(
            data={
                "id": link.id,
                "verification_status": link.verification_status,
                "release_state": link.release_state,
                "release_downgraded": release_downgraded,
            },
            msg="已撤销验证状态并切回仅链接" if release_downgraded else "已撤销验证状态",
        )

    @action(detail=True, methods=["post"], url_path="check-health")
    def check_health(self, request, pk=None):
        """只探测登记册中的健康地址，并保存低敏结果。"""
        link = self.get_object()
        if not str(link.health_check_url or "").strip():
            link.health_status = "unknown"
            link.last_health_checked_at = timezone.now()
            link.last_health_message = "未登记健康检查地址"
            link.save(update_fields=[
                "health_status", "last_health_checked_at", "last_health_message", "update_datetime",
            ])
            return DetailResponse(
                data={
                    "id": link.id,
                    "health_status": link.health_status,
                    "last_health_checked_at": link.last_health_checked_at,
                    "last_health_message": link.last_health_message,
                },
                msg="未登记健康检查地址",
            )

        try:
            result = probe_health_url(link.health_check_url)
        except ValueError:
            result = {"status": "unhealthy", "message": "登记地址格式无效"}
        link.health_status = result["status"]
        link.last_health_checked_at = timezone.now()
        link.last_health_message = result["message"][:255]
        link.save(update_fields=[
            "health_status", "last_health_checked_at", "last_health_message", "update_datetime",
        ])
        return DetailResponse(
            data={
                "id": link.id,
                "health_status": link.health_status,
                "last_health_checked_at": link.last_health_checked_at,
                "last_health_message": link.last_health_message,
            },
            msg="健康检查通过" if link.health_status == "healthy" else "健康检查异常",
        )

    @action(detail=True, methods=["post"], url_path="check-api")
    def check_api(self, request, pk=None):
        """检查已登记的业务 API 地址，不接受前端临时 URL，也不携带业务凭证。"""
        link = self.get_object()
        now = timezone.now()
        api_url = str(link.api_base_url or "").strip()
        if not api_url:
            link.api_status = "unknown"
            link.last_api_checked_at = now
            link.last_api_message = "未登记业务 API 地址"
            link.save(update_fields=[
                "api_status", "last_api_checked_at", "last_api_message", "update_datetime",
            ])
            return DetailResponse(
                data={
                    "id": link.id,
                    "api_status": link.api_status,
                    "last_api_checked_at": link.last_api_checked_at,
                    "last_api_message": link.last_api_message,
                },
                msg="未登记业务 API 地址",
            )

        try:
            result = probe_api_url(api_url)
        except ValueError:
            result = {"status": "unavailable", "message": "登记 API 地址格式无效"}
        link.api_status = result["status"]
        link.last_api_checked_at = now
        link.last_api_message = result["message"][:255]
        link.save(update_fields=[
            "api_status", "last_api_checked_at", "last_api_message", "update_datetime",
        ])
        return DetailResponse(
            data={
                "id": link.id,
                "api_status": link.api_status,
                "last_api_checked_at": link.last_api_checked_at,
                "last_api_message": link.last_api_message,
            },
            msg=(
                "业务 API 可访问"
                if link.api_status == "available"
                else "业务 API 可达但需要授权"
                if link.api_status == "unauthorized"
                else "业务 API 检查异常"
            ),
        )
