import re
from urllib.parse import urlparse

from rest_framework import serializers

from application import dispatch
from dvadmin.utils.minio_storage import minio_build_url
from dvadmin.utils.serializers import CustomModelSerializer
from sso_apps.models import SsoAppCapability, SsoAppCapabilityInvocation, SsoAppLink, SsoVerificationRecord


SYSTEM_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
INTERNAL_TARGET_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,63}$")
CAPABILITY_CODE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,127}$")
SENSITIVE_SCHEMA_KEYS = {
    "password",
    "secret",
    "token",
    "authorization",
    "cookie",
    "credential",
    "api_key",
    "apikey",
}


def _is_http_url(value):
    parsed = urlparse(str(value or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _icon_image_display_url(obj) -> str:
    raw = (getattr(obj, "icon_image", None) or "").strip()
    if not raw:
        return ""
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    if engine == "minio":
        return minio_build_url(raw)
    return raw


class SsoAppLinkSerializer(CustomModelSerializer):
    icon_image = serializers.SerializerMethodField(read_only=True)

    def get_icon_image(self, obj):
        return _icon_image_display_url(obj)

    class Meta:
        model = SsoAppLink
        fields = "__all__"


class SsoAppLinkCreateUpdateSerializer(CustomModelSerializer):
    def validate(self, attrs):
        """把应用目录中的明显配置错误挡在发布前。"""
        instance = getattr(self, "instance", None)
        url = str(attrs.get("url", getattr(instance, "url", "")) or "").strip()
        if not re.match(r"^https?://", url, re.IGNORECASE):
            raise serializers.ValidationError({"url": "跳转地址必须是 http:// 或 https:// 地址"})

        system_code = str(attrs.get("system_code", getattr(instance, "system_code", "")) or "").strip()
        if system_code and not SYSTEM_CODE_RE.fullmatch(system_code):
            raise serializers.ValidationError({"system_code": "系统标识只能使用字母开头的字母、数字、下划线、点、冒号或短横线"})
        if system_code:
            duplicate = SsoAppLink.objects.filter(system_code=system_code, is_deleted=False)
            if instance is not None:
                duplicate = duplicate.exclude(id=instance.id)
            if duplicate.exists():
                raise serializers.ValidationError({"system_code": "系统标识已存在，必须保持唯一"})
        attrs["system_code"] = system_code

        for field in ("getticket_url", "health_check_url", "api_base_url", "logout_url"):
            value = str(attrs.get(field, getattr(instance, field, "")) or "").strip()
            if value and not _is_http_url(value):
                raise serializers.ValidationError({field: "地址必须是 http:// 或 https:// URL"})
            attrs[field] = value

        deployment_topology = attrs.get(
            "deployment_topology", getattr(instance, "deployment_topology", "unknown")
        )
        valid_topologies = {item[0] for item in SsoAppLink.DEPLOYMENT_TOPOLOGY_CHOICES}
        if deployment_topology not in valid_topologies:
            raise serializers.ValidationError({"deployment_topology": "部署拓扑选项不合法"})
        user_master_source = attrs.get(
            "user_master_source", getattr(instance, "user_master_source", "dms")
        )
        valid_sources = {item[0] for item in SsoAppLink.USER_MASTER_SOURCE_CHOICES}
        if user_master_source not in valid_sources:
            raise serializers.ValidationError({"user_master_source": "用户主数据来源选项不合法"})

        if instance is not None and "health_check_url" in attrs:
            old_health_url = str(getattr(instance, "health_check_url", "") or "").strip()
            if attrs["health_check_url"] != old_health_url:
                attrs.update({
                    "health_status": "unknown",
                    "last_health_checked_at": None,
                    "last_health_message": "",
                })

        if instance is not None and "api_base_url" in attrs:
            old_api_url = str(getattr(instance, "api_base_url", "") or "").strip()
            if attrs["api_base_url"] != old_api_url:
                attrs.update({
                    "api_status": "unknown",
                    "last_api_checked_at": None,
                    "last_api_message": "",
                })

        access_mode = attrs.get("access_mode", getattr(instance, "access_mode", "link"))
        release_state = attrs.get("release_state", getattr(instance, "release_state", "link"))
        verification_status = attrs.get(
            "verification_status", getattr(instance, "verification_status", "unverified")
        )
        target_id = str(
            attrs.get("iam_target_system_id", getattr(instance, "iam_target_system_id", "")) or ""
        ).strip()
        if access_mode != "link" and not system_code:
            raise serializers.ValidationError({
                "system_code": "IAM、OA 和内部票据接入必须填写稳定且唯一的系统标识",
            })
        if access_mode == "internal" and not target_id.startswith("internal:"):
            raise serializers.ValidationError({
                "iam_target_system_id": "内部票据接入必须填写 internal:<目标系统标识>",
            })
        if access_mode == "internal":
            internal_target = target_id[len("internal:"):].strip()
            if not INTERNAL_TARGET_RE.fullmatch(internal_target):
                raise serializers.ValidationError({
                    "iam_target_system_id": "内部目标标识格式不合法",
                })
        if release_state == "sso" and access_mode == "iam" and not target_id:
            raise serializers.ValidationError({
                "iam_target_system_id": "竹云免密发布前必须填写目标系统 appId",
            })
        if release_state == "sso" and access_mode == "internal" and not target_id:
            raise serializers.ValidationError({
                "iam_target_system_id": "内部票据发布前必须填写目标系统标识",
            })
        if release_state == "sso" and access_mode not in {"iam", "internal"}:
            raise serializers.ValidationError({
                "release_state": "只有 IAM 或内部票据接入方式可以发布为可免密",
            })
        if release_state == "sso" and verification_status != "verified":
            raise serializers.ValidationError({
                "verification_status": "只有真实链路验证通过后才能发布为可免密",
            })
        return attrs

    class Meta:
        model = SsoAppLink
        fields = "__all__"
        read_only_fields = (
            "health_status",
            "last_health_checked_at",
            "last_health_message",
            "api_status",
            "last_api_checked_at",
            "last_api_message",
            "verification_status",
            "last_verified_at",
            "last_verified_by",
        )


def _validate_capability_schema(value, field_name):
    """能力字段定义只允许描述输入输出，不允许把凭证登记进 JSON。"""
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise serializers.ValidationError({field_name: "字段定义必须是 JSON 对象"})
    if len(str(value)) > 16000:
        raise serializers.ValidationError({field_name: "字段定义过大，请只保留字段名、类型和说明"})

    def walk(item):
        if isinstance(item, dict):
            for key, nested in item.items():
                normalized = str(key).strip().lower().replace("-", "_")
                if normalized in SENSITIVE_SCHEMA_KEYS or any(
                    token in normalized for token in ("password", "secret", "token", "authorization", "cookie")
                ):
                    raise serializers.ValidationError({field_name: f"不允许在字段定义中登记敏感字段：{key}"})
                walk(nested)
        elif isinstance(item, list):
            for nested in item:
                walk(nested)

    walk(value)
    return value


class SsoAppCapabilitySerializer(CustomModelSerializer):
    app_name = serializers.CharField(source="app.name", read_only=True)
    system_code = serializers.CharField(source="app.system_code", read_only=True)
    method_label = serializers.CharField(source="get_method_display", read_only=True)
    operation_label = serializers.CharField(source="get_operation_display", read_only=True)
    risk_level_label = serializers.CharField(source="get_risk_level_display", read_only=True)
    review_status_label = serializers.CharField(source="get_review_status_display", read_only=True)
    access_scope_label = serializers.CharField(source="get_access_scope_display", read_only=True)
    target_role_names = serializers.SerializerMethodField(read_only=True)
    target_dept_names = serializers.SerializerMethodField(read_only=True)
    runtime_ready = serializers.SerializerMethodField(read_only=True)

    def get_target_role_names(self, obj):
        return list(obj.target_role.values_list("name", flat=True))

    def get_target_dept_names(self, obj):
        return list(obj.target_dept.values_list("name", flat=True))

    def get_runtime_ready(self, obj):
        return bool(
            obj.is_enabled
            and obj.review_status == "approved"
            and not obj.is_deleted
            and obj.app.is_enabled
            and not obj.app.is_deleted
        )

    class Meta:
        model = SsoAppCapability
        fields = "__all__"


class SsoAppCapabilityCreateUpdateSerializer(CustomModelSerializer):
    app = serializers.PrimaryKeyRelatedField(queryset=SsoAppLink.objects.all())

    def validate(self, attrs):
        instance = getattr(self, "instance", None)
        app = attrs.get("app", getattr(instance, "app", None))
        if app is None or app.is_deleted:
            raise serializers.ValidationError({"app": "所属系统不存在或已删除"})

        code = str(attrs.get("code", getattr(instance, "code", "")) or "").strip()
        if not CAPABILITY_CODE_RE.fullmatch(code):
            raise serializers.ValidationError({"code": "能力编码只能使用字母开头的字母、数字、下划线、点、冒号或短横线"})
        duplicate = SsoAppCapability.objects.filter(code=code)
        if instance is not None:
            duplicate = duplicate.exclude(id=instance.id)
        if duplicate.exists():
            raise serializers.ValidationError({"code": "能力编码已存在，必须保持全局唯一"})
        attrs["code"] = code

        path = str(attrs.get("path", getattr(instance, "path", "")) or "").strip()
        if (
            not path.startswith("/")
            or path.startswith("//")
            or "://" in path
            or "\\" in path
            or ".." in path
            or "?" in path
            or "#" in path
            or any(char.isspace() for char in path)
        ):
            raise serializers.ValidationError({"path": "只能填写不带域名、查询串或片段的安全相对路径"})
        attrs["path"] = path

        method = str(attrs.get("method", getattr(instance, "method", "GET")) or "GET").upper()
        valid_methods = {item[0] for item in SsoAppCapability.METHOD_CHOICES}
        if method not in valid_methods:
            raise serializers.ValidationError({"method": "HTTP 方法不合法"})
        attrs["method"] = method

        operation = attrs.get("operation", getattr(instance, "operation", "read"))
        risk_level = attrs.get("risk_level", getattr(instance, "risk_level", "low"))
        requires_confirmation = attrs.get(
            "requires_confirmation", getattr(instance, "requires_confirmation", False)
        )
        idempotency_required = attrs.get(
            "idempotency_required", getattr(instance, "idempotency_required", False)
        )
        if operation not in {item[0] for item in SsoAppCapability.OPERATION_CHOICES}:
            raise serializers.ValidationError({"operation": "操作类型不合法"})
        if risk_level not in {item[0] for item in SsoAppCapability.RISK_LEVEL_CHOICES}:
            raise serializers.ValidationError({"risk_level": "风险等级不合法"})
        if operation == "read" and (method != "GET" or risk_level != "low" or requires_confirmation):
            raise serializers.ValidationError({"operation": "查询能力必须是 GET、低风险且无需确认"})
        if operation == "action" and (method == "GET" or risk_level == "low" or not requires_confirmation):
            raise serializers.ValidationError({"operation": "业务动作必须是非 GET、需确认且风险等级为需确认或管理员"})
        if operation == "action" and not idempotency_required:
            raise serializers.ValidationError({"idempotency_required": "业务动作必须要求幂等键，避免重复提交"})
        attrs["operation"] = operation
        attrs["risk_level"] = risk_level
        attrs["requires_confirmation"] = bool(requires_confirmation)

        try:
            timeout_seconds = int(attrs.get("timeout_seconds", getattr(instance, "timeout_seconds", 10)))
        except (TypeError, ValueError):
            timeout_seconds = 0
        if not 1 <= timeout_seconds <= 60:
            raise serializers.ValidationError({"timeout_seconds": "超时秒数必须在 1 到 60 之间"})
        attrs["timeout_seconds"] = timeout_seconds

        attrs["input_schema"] = _validate_capability_schema(
            attrs.get("input_schema", getattr(instance, "input_schema", {})), "input_schema"
        )
        attrs["output_schema"] = _validate_capability_schema(
            attrs.get("output_schema", getattr(instance, "output_schema", {})), "output_schema"
        )
        attrs["permission_code"] = str(
            attrs.get("permission_code", getattr(instance, "permission_code", "")) or ""
        ).strip()
        attrs["version"] = str(attrs.get("version", getattr(instance, "version", "v1")) or "v1").strip() or "v1"

        access_scope = attrs.get("access_scope", getattr(instance, "access_scope", "inherit_app"))
        valid_scopes = {item[0] for item in SsoAppCapability.ACCESS_SCOPE_CHOICES}
        if access_scope not in valid_scopes:
            raise serializers.ValidationError({"access_scope": "调用范围不合法"})
        target_roles = attrs.get("target_role")
        target_depts = attrs.get("target_dept")
        if instance is not None:
            if target_roles is None:
                target_roles = instance.target_role.all()
            if target_depts is None:
                target_depts = instance.target_dept.all()
        if access_scope == "role" and not target_roles:
            raise serializers.ValidationError({"target_role": "指定角色范围至少选择一个本地角色"})
        if access_scope == "dept" and not target_depts:
            raise serializers.ValidationError({"target_dept": "指定部门范围至少选择一个本地部门"})
        attrs["access_scope"] = access_scope

        if operation == "action":
            attrs["audit_required"] = True

        if instance is not None and set(attrs).intersection({
            "app", "code", "name", "description", "method", "path", "operation",
            "risk_level", "requires_confirmation", "permission_code", "timeout_seconds",
            "idempotency_required", "audit_required", "input_schema", "output_schema", "version",
            "access_scope", "target_role", "target_dept",
        }):
            attrs.update({
                "review_status": "draft",
                "is_enabled": False,
                "review_note": "",
                "reviewed_by": "",
                "reviewed_at": None,
            })
        return attrs

    class Meta:
        model = SsoAppCapability
        fields = "__all__"
        read_only_fields = (
            "review_status",
            "review_note",
            "reviewed_by",
            "reviewed_at",
            "is_enabled",
            "is_deleted",
            "creator",
            "modifier",
            "dept_belong_id",
            "create_datetime",
            "update_datetime",
        )


class SsoAppCapabilityInvocationSerializer(serializers.ModelSerializer):
    capability_code = serializers.SerializerMethodField()
    capability_name = serializers.SerializerMethodField()
    app_name = serializers.SerializerMethodField()
    system_code = serializers.SerializerMethodField()
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = SsoAppCapabilityInvocation
        fields = (
            "id", "invocation_id", "capability_code", "capability_name", "app_name", "system_code",
            "actor_name", "source", "run_id", "request_id", "trace_id", "status", "arguments", "result",
            "error_code", "error_message", "started_at", "completed_at", "duration_ms", "create_datetime",
        )
        read_only_fields = fields

    def get_capability_code(self, obj):
        return obj.capability.code if obj.capability_id and obj.capability else "—"

    def get_capability_name(self, obj):
        return obj.capability.name if obj.capability_id and obj.capability else "已删除能力"

    def get_app_name(self, obj):
        if obj.capability_id and obj.capability and obj.capability.app_id and obj.capability.app:
            return obj.capability.app.name
        return "已删除系统"

    def get_system_code(self, obj):
        if obj.capability_id and obj.capability and obj.capability.app_id and obj.capability.app:
            return obj.capability.app.system_code
        return ""

    def get_actor_name(self, obj):
        if not obj.actor_id or not obj.actor:
            return "系统或已删除用户"
        return str(getattr(obj.actor, "name", "") or getattr(obj.actor, "username", "") or obj.actor_id)


class SsoVerificationRecordSerializer(CustomModelSerializer):
    app_name = serializers.CharField(source="app.name", read_only=True)
    system_code = serializers.CharField(source="app.system_code", read_only=True)
    level_label = serializers.CharField(source="get_level_display", read_only=True)
    result_label = serializers.CharField(source="get_result_display", read_only=True)
    environment_label = serializers.CharField(source="get_environment_display", read_only=True)
    protocol_label = serializers.CharField(source="get_protocol_display", read_only=True)

    class Meta:
        model = SsoVerificationRecord
        fields = "__all__"
        read_only_fields = (
            "app_name",
            "system_code",
            "level_label",
            "result_label",
            "environment_label",
            "protocol_label",
            "creator",
            "modifier",
            "dept_belong_id",
            "create_datetime",
            "update_datetime",
        )
