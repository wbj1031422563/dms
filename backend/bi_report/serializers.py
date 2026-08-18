from rest_framework import serializers
from django_restql.fields import DynamicSerializerMethodField
from django.db.models import Count, Max

from application import dispatch
from bi_report.models import BiReport, BiReportPushRecord
from dvadmin.utils.minio_storage import minio_build_url
from dvadmin.utils.serializers import CustomModelSerializer


def _icon_image_display_url(obj) -> str:
    """将 icon_image 的存储键转为可访问 URL"""
    raw = (getattr(obj, "icon_image", None) or "").strip()
    if not raw:
        return ""
    engine = dispatch.get_system_config_values("file_storage.file_engine") or "local"
    if engine == "minio":
        return minio_build_url(raw)
    return raw


class BiReportSerializer(CustomModelSerializer):
    role_info = DynamicSerializerMethodField()
    user_info = DynamicSerializerMethodField()
    dept_info = DynamicSerializerMethodField()
    auth_scope_summary = serializers.SerializerMethodField(read_only=True)
    push_summary = serializers.SerializerMethodField(read_only=True)
    icon_image = serializers.SerializerMethodField(read_only=True)

    def get_icon_image(self, obj):
        return _icon_image_display_url(obj)

    def get_push_summary(self, obj: BiReport):
        """返回该报表的已推送人数与最近推送时间，供列表展示。"""
        agg = BiReportPushRecord.objects.filter(report=obj).aggregate(
            pushed_count=Count("id"), last_pushed_at=Max("pushed_at")
        )
        return {
            "pushed_count": agg["pushed_count"] or 0,
            "last_pushed_at": agg["last_pushed_at"],
        }

    def get_auth_scope_summary(self, obj: BiReport):
        if obj.is_all:
            return "全员可见"
        parts = []
        role_names = list(obj.target_role.all().values_list("name", flat=True))
        if role_names:
            parts.append("角色：" + "、".join(role_names))
        dept_names = list(obj.target_dept.all().values_list("name", flat=True))
        if dept_names:
            parts.append("部门：" + "、".join(dept_names))
        user_names = list(obj.target_user.all().values_list("name", flat=True)[:50])
        if user_names:
            suffix = " …" if obj.target_user.count() > 50 else ""
            parts.append("用户：" + "、".join(user_names) + suffix)
        return "；".join(parts) if parts else "（未授权）"
    
    def get_role_info(self, instance, parsed_query):
        roles = instance.target_role.all()
        from dvadmin.system.views.role import RoleSerializer
        return RoleSerializer(roles, many=True, parsed_query=parsed_query).data
    
    def get_user_info(self, instance, parsed_query):
        users = instance.target_user.all()
        from dvadmin.system.views.user import UserSerializer
        return UserSerializer(users, many=True, parsed_query=parsed_query).data

    def get_dept_info(self, instance, parsed_query):
        dept = instance.target_dept.all()
        from dvadmin.system.views.dept import DeptSerializer
        return DeptSerializer(dept, many=True, parsed_query=parsed_query).data

    class Meta:
        model = BiReport
        fields = "__all__"
        read_only_fields = ["id"]

class BiReportAuthorizedSerializer(CustomModelSerializer):
    """当前用户可见的报表（下拉 / iframe）"""
    icon_image = serializers.SerializerMethodField(read_only=True)

    def get_icon_image(self, obj):
        return _icon_image_display_url(obj)

    class Meta:
        model = BiReport
        fields = ("id", "name", "iframe_url", "sort", "icon", "icon_image")

class BiReportWriteSerializer(CustomModelSerializer):
    """创建/更新基础信息。
    target_user / target_dept 在表单中可直接选择，DRF 会保存为 M2M；
    target_role / is_all 继续在授权管理抽屉中维护，不通过此处覆盖。
    须将 creator / dept_belong_id 纳入 fields（只读），以便 CustomModelSerializer.create
    写入审计与归属字段；否则「仅本人数据权限」下列表无法匹配到新建记录。"""

    def validate_icon(self, value):
        """图标不能为空/null，清空时退回默认值"""
        if not value or not str(value).strip():
            return "DataAnalysis"
        return value

    def validate_icon_image(self, value):
        """自定义图标可以为空"""
        return value or ""

    class Meta:
        model = BiReport
        fields = (
            "id",
            "type",
            "name",
            "iframe_url",
            "sort",
            "status",
            "memo",
            "icon",
            "icon_image",
            "tags",
            "metadata",
            "target_user",
            "target_dept",
            "creator",
            "dept_belong_id",
        )
        read_only_fields = ("id", "creator", "dept_belong_id")
        extra_kwargs = {
            "target_user": {"required": False},
            "target_dept": {"required": False},
        }



