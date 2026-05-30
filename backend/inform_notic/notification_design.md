# 通知公告管理功能设计文档

## 1. 文档目标

本文档用于指导 `inform_notic` 模块的通知公告能力建设，满足以下核心诉求：

- 支持**实时通知（紧急通知）**与**非实时通知（普通公告）**两种模式。
- 紧急通知发布后，相关人员界面右下角立即弹框提示。
- 普通公告由相关人员进入通知模块主动查看。
- 前端编辑器支持富文本（图片、视频等），并明确 Fast-CRUD 不满足时的技术切换方案。

---

## 2. 与现有消息中心体系的关系

### 2.1 现状分析

项目 `dvadmin.system` 中已有以下消息能力：

| 现有能力 | 位置 | 说明 |
|----------|------|------|
| `MessageCenter` 模型 | `dvadmin/system/models.py` | 仅 title + content 文本，无草稿/发布/撤回生命周期 |
| `MessageCenterTargetUser` 模型 | 同上 | 仅 is_read 布尔值，无确认回执、推送状态 |
| `MegCenter` WebSocket Consumer | `application/websocketConfig.py` | JWT 鉴权，按 `user_{id}` 分组，支持 `push.message` 事件 |
| `websocket_push()` 同步推送函数 | 同上 | 供业务侧同步调用 channel_layer 推送 |
| `create_message_push()` 组合函数 | 同上 | 创建消息记录 + 展开接收人 + 逐用户推送 |
| SSE 未读数推送 | `application/sse_views.py` | 基于 cache 轮询 `MessageCenterTargetUser` 未读数 |
| 信号驱动 cache 更新 | `dvadmin/system/signals.py` | `MessageCenterTargetUser` 变更时写 `last_db_change_time` |

### 2.2 复用策略

采用**扩展复用**策略：`inform_notic` 模块建立独立的数据模型（`Notice` / `NoticeRecipient`），但**复用现有 WebSocket 通道与推送机制**：

| 层面 | 策略 |
|------|------|
| **数据模型** | 独立建表，不修改 `MessageCenter` 系列表。新模型拥有完整的通知生命周期（草稿→发布→撤回→归档）和丰富的元数据 |
| **WebSocket 通道** | 复用已有的 `MegCenter` Consumer 和 `user_{id}` 分组。紧急通知发布时通过 `websocket_push()` 函数推送，消息体中以 `contentType` 字段区分消息来源 |
| **SSE 未读数** | 扩展 `sse_views.py` 的 `event_stream`，将 `NoticeRecipient` 的未读数合并到推送数据中 |
| **前端连接** | 无需新建 WebSocket 连接，复用前端已有的 WS 连接实例 |

### 2.3 WebSocket 消息协议扩展

在现有 `set_message` 结构基础上，为通知模块定义专用消息类型：

```json
{
  "sender": "system",
  "contentType": "NOTICE_URGENT",
  "content": "您有一条紧急通知",
  "unread": 5,
  "notice": {
    "notice_id": 123,
    "title": "系统维护公告",
    "brief": "今晚 22:00-次日 02:00 系统将进行...",
    "notice_type": "urgent",
    "publish_at": "2026-04-13 15:30:00"
  }
}
```

`contentType` 枚举扩展：

| 值 | 说明 | 前端行为 |
|----|------|----------|
| `SYSTEM` | 现有系统消息（保持不变） | 消息中心显示 |
| `NOTICE_URGENT` | 紧急通知 | 右下角弹框 + 通知中心 |
| `NOTICE_REVOKE` | 通知撤回 | 关闭已弹出的弹框、移除列表项 |
| `NOTICE_UNREAD` | 未读数更新 | 更新通知角标 |

---

## 3. 业务范围与角色

### 3.1 业务范围

- 通知创建、编辑、发布、撤回、归档
- 通知对象管理（按用户/角色/部门/全员）
- 通知阅读状态追踪（未读、已读、确认）
- 紧急通知实时推送与弹框提醒
- 普通公告列表与详情展示

### 3.2 角色定义

- **通知发布者**：创建并发布通知（一般为管理员、部门负责人）。
- **通知接收者**：查看通知、标记已读、确认回执。
- **系统管理员**：维护分类、模板、发布权限与审计日志。

---

## 4. 通知类型定义

### 4.1 紧急通知（实时通知）

- 类型标识：`urgent`
- 触发方式：发布后立即进入实时推送流程
- 展示方式：系统界面右下角弹框 + 通知中心记录
- 适用场景：故障告警、重要变更、紧急会议通知等

### 4.2 普通公告（非实时通知）

- 类型标识：`normal`
- 触发方式：发布后写入通知中心
- 展示方式：接收者进入"通知公告"模块查看
- 适用场景：制度更新、活动公告、常规通知等

---

## 5. 核心流程设计

### 5.1 紧急通知流程

1. 发布者创建通知并选择"紧急通知"。
2. 系统校验内容、接收范围、发布时间。
3. 写入 `Notice` 主表（status=`published`）并批量生成 `NoticeRecipient` 记录。
4. 通过 `websocket_push()` 向在线目标用户推送 `NOTICE_URGENT` 消息。
5. 前端收到消息后在右下角弹框展示（可点击进入详情）。
6. 用户点击"已读/确认"后更新 `NoticeRecipient` 的阅读状态。
7. 对离线用户，保留未读记录，登录后通过 `inbox` + `unread-count` 补偿拉取。

### 5.2 普通公告流程

1. 发布者创建并发布普通公告。
2. 系统生成 `NoticeRecipient` 记录（`read_status=unread`）。
3. 用户进入通知模块，按列表查看未读/已读。
4. 用户打开详情后自动标记已读（可配置是否需要"确认"）。

### 5.3 撤回流程

1. 发布者对已发布通知执行"撤回"操作。
2. `Notice` 状态变更为 `revoked`（软状态，不删除数据）。
3. 若为紧急通知，通过 WebSocket 推送 `NOTICE_REVOKE` 消息。
4. 前端收到撤回消息后：关闭已弹出的弹框、从通知列表移除该条目。
5. 已读用户进入详情页时显示"该通知已被撤回"。
6. 撤回操作写入 `NoticeAuditLog` 审计日志。

---

## 6. 后端设计（Django + DRF）

### 6.1 数据模型

所有模型继承 `SoftDeleteCoreModel`（`dvadmin.utils.soft_delete_model`），统一软删除。

> `SoftDeleteCoreModel` 继承自 `CoreModel`，已包含：`id`、`description`、`creator`、`modifier`、`dept_belong_id`、`create_datetime`、`update_datetime`。额外提供 `is_deleted` 字段和 `SoftDeleteManager`，`delete()` 默认执行软删除。

#### 6.1.1 Notice（通知主表）

```python
from django.db import models
from dvadmin.utils.models import table_prefix
from dvadmin.utils.soft_delete_model import SoftDeleteCoreModel


class Notice(SoftDeleteCoreModel):
    NOTICE_TYPE_CHOICES = (
        ("urgent", "紧急通知"),
        ("normal", "普通公告"),
    )
    STATUS_CHOICES = (
        ("draft", "草稿"),
        ("published", "已发布"),
        ("revoked", "已撤回"),
        ("archived", "已归档"),
    )
    SCOPE_TYPE_CHOICES = (
        (0, "指定用户"),
        (1, "按角色"),
        (2, "按部门"),
        (3, "全员"),
    )

    title = models.CharField(max_length=200, verbose_name="标题", help_text="标题")
    content = models.TextField(verbose_name="内容", help_text="富文本内容（HTML）")
    notice_type = models.CharField(
        max_length=16, choices=NOTICE_TYPE_CHOICES, default="normal",
        verbose_name="通知类型", help_text="通知类型"
    )
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default="draft",
        verbose_name="状态", help_text="通知状态"
    )
    publish_at = models.DateTimeField(
        null=True, blank=True, verbose_name="发布时间", help_text="发布时间"
    )
    expire_at = models.DateTimeField(
        null=True, blank=True, verbose_name="失效时间", help_text="失效时间，可空"
    )
    scope_type = models.IntegerField(
        choices=SCOPE_TYPE_CHOICES, default=0,
        verbose_name="接收范围类型", help_text="接收范围类型（与 MessageCenter.target_type 对齐）"
    )
    target_user = models.ManyToManyField(
        to="system.Users", blank=True, db_constraint=False,
        related_name="notice_target_users",
        verbose_name="目标用户", help_text="scope_type=0 时指定"
    )
    target_dept = models.ManyToManyField(
        to="system.Dept", blank=True, db_constraint=False,
        related_name="notice_target_depts",
        verbose_name="目标部门", help_text="scope_type=2 时指定"
    )
    target_role = models.ManyToManyField(
        to="system.Role", blank=True, db_constraint=False,
        related_name="notice_target_roles",
        verbose_name="目标角色", help_text="scope_type=1 时指定"
    )
    category = models.ForeignKey(
        "NoticeCategory", null=True, blank=True, on_delete=models.SET_NULL,
        db_constraint=False, verbose_name="通知分类", help_text="通知分类"
    )
    is_top = models.BooleanField(
        default=False, verbose_name="是否置顶", help_text="是否置顶"
    )
    require_confirm = models.BooleanField(
        default=False, verbose_name="是否需要确认回执", help_text="是否需要确认回执"
    )

    class Meta:
        db_table = table_prefix + "notice"
        verbose_name = "通知公告"
        verbose_name_plural = verbose_name
        ordering = ("-is_top", "-publish_at", "-create_datetime")
        indexes = [
            models.Index(fields=["notice_type", "status"]),
            models.Index(fields=["publish_at"]),
            models.Index(fields=["scope_type"]),
        ]
```

#### 6.1.2 NoticeRecipient（接收人状态表）

```python
class NoticeRecipient(SoftDeleteCoreModel):
    READ_STATUS_CHOICES = (
        ("unread", "未读"),
        ("read", "已读"),
        ("confirmed", "已确认"),
    )
    PUSH_STATUS_CHOICES = (
        ("pending", "待推送"),
        ("pushed", "已推送"),
        ("failed", "推送失败"),
    )

    notice = models.ForeignKey(
        Notice, on_delete=models.CASCADE, db_constraint=False,
        related_name="recipients", verbose_name="关联通知", help_text="关联通知"
    )
    recipient = models.ForeignKey(
        "system.Users", on_delete=models.CASCADE, db_constraint=False,
        related_name="notice_received", verbose_name="接收人", help_text="接收人"
    )
    read_status = models.CharField(
        max_length=16, choices=READ_STATUS_CHOICES, default="unread",
        verbose_name="阅读状态", help_text="阅读状态"
    )
    read_at = models.DateTimeField(
        null=True, blank=True, verbose_name="阅读时间", help_text="阅读时间"
    )
    confirm_at = models.DateTimeField(
        null=True, blank=True, verbose_name="确认时间", help_text="确认时间"
    )
    push_status = models.CharField(
        max_length=16, choices=PUSH_STATUS_CHOICES, default="pending",
        verbose_name="推送状态", help_text="推送状态"
    )

    class Meta:
        db_table = table_prefix + "notice_recipient"
        verbose_name = "通知接收人"
        verbose_name_plural = verbose_name
        unique_together = ("notice", "recipient")
        indexes = [
            models.Index(fields=["recipient", "read_status"]),
            models.Index(fields=["notice", "read_status"]),
        ]
```

#### 6.1.3 NoticeCategory（通知分类）

```python
class NoticeCategory(SoftDeleteCoreModel):
    name = models.CharField(max_length=64, verbose_name="分类名称", help_text="分类名称")
    code = models.CharField(
        max_length=32, unique=True, verbose_name="分类编码", help_text="分类编码"
    )
    sort = models.IntegerField(default=0, verbose_name="排序", help_text="排序")

    class Meta:
        db_table = table_prefix + "notice_category"
        verbose_name = "通知分类"
        verbose_name_plural = verbose_name
        ordering = ("sort",)
```

#### 6.1.4 NoticeAttachment（通知附件）

```python
class NoticeAttachment(SoftDeleteCoreModel):
    notice = models.ForeignKey(
        Notice, on_delete=models.CASCADE, db_constraint=False,
        related_name="attachments", verbose_name="关联通知", help_text="关联通知"
    )
    file_name = models.CharField(
        max_length=255, verbose_name="文件名", help_text="原始文件名"
    )
    file_url = models.CharField(
        max_length=1024, verbose_name="文件地址",
        help_text="MinIO 存储地址"
    )
    file_size = models.BigIntegerField(
        null=True, blank=True, verbose_name="文件大小", help_text="字节数"
    )

    class Meta:
        db_table = table_prefix + "notice_attachment"
        verbose_name = "通知附件"
        verbose_name_plural = verbose_name
        ordering = ("id",)
```

#### 6.1.5 NoticeAuditLog（审计日志）

```python
class NoticeAuditLog(SoftDeleteCoreModel):
    ACTION_CHOICES = (
        ("create", "创建"),
        ("publish", "发布"),
        ("revoke", "撤回"),
        ("archive", "归档"),
        ("delete", "删除"),
    )

    notice = models.ForeignKey(
        Notice, on_delete=models.CASCADE, db_constraint=False,
        related_name="audit_logs", verbose_name="关联通知", help_text="关联通知"
    )
    action = models.CharField(
        max_length=16, choices=ACTION_CHOICES, verbose_name="操作类型", help_text="操作类型"
    )
    operator = models.ForeignKey(
        "system.Users", on_delete=models.SET_NULL, null=True,
        db_constraint=False, verbose_name="操作人", help_text="操作人"
    )
    detail = models.TextField(
        blank=True, default="", verbose_name="操作详情", help_text="操作详情"
    )

    class Meta:
        db_table = table_prefix + "notice_audit_log"
        verbose_name = "通知审计日志"
        verbose_name_plural = verbose_name
        ordering = ("-create_datetime",)
```

### 6.2 模型关系图

```
NoticeCategory  1 ──── N  Notice  1 ──── N  NoticeRecipient
                                   │
                                   ├──── N  NoticeAttachment
                                   │
                                   └──── N  NoticeAuditLog
                                   
Notice  M ──── N  system.Users  (target_user)
Notice  M ──── N  system.Dept   (target_dept)
Notice  M ──── N  system.Role   (target_role)
```

### 6.3 API 设计

路由前缀：`/api/notice/`，采用 `SimpleRouter` + `SoftDeleteViewSet` 风格，与项目统一。

#### 6.3.1 通知管理（发布者视角）

| 方法 | 路径 | 说明 | ViewSet 方法 |
|------|------|------|-------------|
| GET | `/api/notice/notices/` | 通知列表（我创建的） | `list` |
| POST | `/api/notice/notices/` | 创建通知（草稿） | `create` |
| GET | `/api/notice/notices/{id}/` | 通知详情 | `retrieve` |
| PUT | `/api/notice/notices/{id}/` | 编辑通知（仅草稿状态） | `update` |
| DELETE | `/api/notice/notices/{id}/` | 软删除通知 | `destroy` |
| DELETE | `/api/notice/notices/multiple_delete/` | 批量软删除 | `multiple_delete` |
| POST | `/api/notice/notices/{id}/publish/` | 发布通知 | `@action publish` |
| POST | `/api/notice/notices/{id}/revoke/` | 撤回通知 | `@action revoke` |
| POST | `/api/notice/notices/{id}/archive/` | 归档通知 | `@action archive` |
| GET | `/api/notice/notices/{id}/read_stats/` | 阅读统计 | `@action read_stats` |

#### 6.3.2 通知中心（接收者视角）

| 方法 | 路径 | 说明 | ViewSet 方法 |
|------|------|------|-------------|
| GET | `/api/notice/inbox/` | 我的通知列表 | `InboxViewSet.list` |
| GET | `/api/notice/inbox/{id}/` | 通知详情（自动标记已读） | `InboxViewSet.retrieve` |
| POST | `/api/notice/inbox/{id}/confirm/` | 确认回执 | `@action confirm` |
| GET | `/api/notice/inbox/unread_count/` | 未读数量 | `@action unread_count` |

#### 6.3.3 通知分类管理

| 方法 | 路径 | 说明 |
|------|------|------|
| GET/POST | `/api/notice/categories/` | 分类列表 / 新增 |
| GET/PUT/DELETE | `/api/notice/categories/{id}/` | 分类详情 / 修改 / 删除 |

#### 6.3.4 URL 注册示例

```python
# inform_notic/urls.py
from rest_framework.routers import SimpleRouter
from inform_notic.views import NoticeViewSet, InboxViewSet, NoticeCategoryViewSet

app_name = "inform_notic"

router = SimpleRouter()
router.register("api/notice/notices", NoticeViewSet, basename="notice")
router.register("api/notice/inbox", InboxViewSet, basename="notice-inbox")
router.register("api/notice/categories", NoticeCategoryViewSet, basename="notice-category")

urlpatterns = [] + router.urls
```

### 6.4 序列化器设计

遵循项目规范，统一继承 `CustomModelSerializer`：

```python
# inform_notic/serializers.py
from dvadmin.utils.serializers import CustomModelSerializer
from inform_notic.models import Notice, NoticeRecipient, NoticeCategory, NoticeAttachment


class NoticeCategorySerializer(CustomModelSerializer):
    class Meta:
        model = NoticeCategory
        fields = "__all__"
        read_only_fields = ["id"]


class NoticeAttachmentSerializer(CustomModelSerializer):
    class Meta:
        model = NoticeAttachment
        fields = ["id", "file_name", "file_url", "file_size"]
        read_only_fields = ["id"]


class NoticeListSerializer(CustomModelSerializer):
    """列表序列化器（轻量字段）"""
    category_name = serializers.CharField(source="category.name", read_only=True, default="")

    class Meta:
        model = Notice
        fields = [
            "id", "title", "notice_type", "status", "publish_at",
            "expire_at", "scope_type", "category", "category_name",
            "is_top", "require_confirm", "creator_name", "create_datetime"
        ]
        read_only_fields = ["id"]


class NoticeDetailSerializer(CustomModelSerializer):
    """详情序列化器（含附件、接收范围）"""
    attachments = NoticeAttachmentSerializer(many=True, read_only=True)

    class Meta:
        model = Notice
        fields = "__all__"
        read_only_fields = ["id"]


class NoticeCreateUpdateSerializer(CustomModelSerializer):
    """创建/编辑序列化器"""
    class Meta:
        model = Notice
        fields = "__all__"
        read_only_fields = ["id", "status", "publish_at"]


class InboxListSerializer(CustomModelSerializer):
    """接收者通知列表序列化器"""
    notice_title = serializers.CharField(source="notice.title", read_only=True)
    notice_type = serializers.CharField(source="notice.notice_type", read_only=True)
    publish_at = serializers.DateTimeField(source="notice.publish_at", read_only=True)

    class Meta:
        model = NoticeRecipient
        fields = [
            "id", "notice", "notice_title", "notice_type",
            "publish_at", "read_status", "read_at", "confirm_at"
        ]
        read_only_fields = ["id"]
```

### 6.5 ViewSet 设计

遵循项目规范，继承 `SoftDeleteViewSet`：

```python
# inform_notic/views.py
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from dvadmin.utils.json_response import DetailResponse, ErrorResponse, SuccessResponse
from dvadmin.utils.soft_delete_viewset import SoftDeleteViewSet
from inform_notic.models import Notice, NoticeRecipient, NoticeCategory
from inform_notic.serializers import (
    NoticeListSerializer, NoticeDetailSerializer,
    NoticeCreateUpdateSerializer, InboxListSerializer,
    NoticeCategorySerializer,
)
from inform_notic.services import publish_notice, revoke_notice


class NoticeViewSet(SoftDeleteViewSet):
    """通知管理（发布者视角）"""
    queryset = Notice.objects.all()
    serializer_class = NoticeListSerializer
    create_serializer_class = NoticeCreateUpdateSerializer
    update_serializer_class = NoticeCreateUpdateSerializer
    retrieve_serializer_class = NoticeDetailSerializer

    def get_queryset(self):
        return Notice.objects.filter(creator=self.request.user)

    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def publish(self, request, pk=None):
        """发布通知：展开接收人 + 实时推送（紧急通知）"""
        instance = self.get_object()
        if instance.status != "draft":
            return ErrorResponse(msg="仅草稿状态可发布")
        publish_notice(instance, request)
        return DetailResponse(msg="发布成功")

    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def revoke(self, request, pk=None):
        """撤回通知"""
        instance = self.get_object()
        if instance.status != "published":
            return ErrorResponse(msg="仅已发布状态可撤回")
        revoke_notice(instance, request)
        return DetailResponse(msg="撤回成功")

    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def archive(self, request, pk=None):
        """归档通知"""
        instance = self.get_object()
        instance.status = "archived"
        instance.save()
        return DetailResponse(msg="归档成功")

    @action(methods=["get"], detail=True, permission_classes=[IsAuthenticated])
    def read_stats(self, request, pk=None):
        """阅读统计"""
        instance = self.get_object()
        qs = NoticeRecipient.objects.filter(notice=instance)
        total = qs.count()
        read = qs.exclude(read_status="unread").count()
        confirmed = qs.filter(read_status="confirmed").count()
        return DetailResponse(data={
            "total": total, "read": read, "confirmed": confirmed,
            "unread": total - read
        })


class InboxViewSet(SoftDeleteViewSet):
    """通知中心（接收者视角）"""
    queryset = NoticeRecipient.objects.all()
    serializer_class = InboxListSerializer

    def get_queryset(self):
        return NoticeRecipient.objects.filter(
            recipient=self.request.user,
            notice__status="published"
        ).select_related("notice").order_by("-notice__publish_at")

    def retrieve(self, request, *args, **kwargs):
        """查看详情时自动标记已读"""
        instance = self.get_object()
        if instance.read_status == "unread":
            instance.read_status = "read"
            instance.read_at = timezone.now()
            instance.save(update_fields=["read_status", "read_at"])
        serializer = NoticeDetailSerializer(instance.notice, request=request)
        return DetailResponse(data=serializer.data)

    @action(methods=["post"], detail=True, permission_classes=[IsAuthenticated])
    def confirm(self, request, pk=None):
        """确认回执"""
        instance = self.get_object()
        if instance.read_status == "confirmed":
            return DetailResponse(msg="已确认")
        instance.read_status = "confirmed"
        instance.confirm_at = timezone.now()
        if not instance.read_at:
            instance.read_at = timezone.now()
        instance.save(update_fields=["read_status", "read_at", "confirm_at"])
        return DetailResponse(msg="确认成功")

    @action(methods=["get"], detail=False, permission_classes=[IsAuthenticated])
    def unread_count(self, request):
        """未读数量"""
        count = NoticeRecipient.objects.filter(
            recipient=request.user, read_status="unread",
            notice__status="published"
        ).count()
        return DetailResponse(data={"count": count})
```

### 6.6 核心业务服务层

将发布/撤回的复杂逻辑抽离到 `services.py`，保持 ViewSet 精简：

```python
# inform_notic/services.py
from django.utils import timezone
from dvadmin.system.models import Users
from application.websocketConfig import websocket_push
from inform_notic.models import Notice, NoticeRecipient, NoticeAuditLog


def _expand_recipients(notice):
    """根据 scope_type 展开接收人列表，返回用户 ID 列表"""
    if notice.scope_type == 0:  # 指定用户
        return list(notice.target_user.values_list("id", flat=True))
    elif notice.scope_type == 1:  # 按角色
        return list(Users.objects.filter(
            role__in=notice.target_role.all()
        ).values_list("id", flat=True).distinct())
    elif notice.scope_type == 2:  # 按部门
        return list(Users.objects.filter(
            dept__in=notice.target_dept.all()
        ).values_list("id", flat=True).distinct())
    elif notice.scope_type == 3:  # 全员
        return list(Users.objects.values_list("id", flat=True))
    return []


def publish_notice(notice: Notice, request):
    """
    发布通知：
    1. 更新状态
    2. 批量创建接收人记录
    3. 紧急通知通过 WebSocket 推送
    4. 写审计日志
    """
    now = timezone.now()
    notice.status = "published"
    notice.publish_at = now
    notice.save(update_fields=["status", "publish_at"])

    user_ids = _expand_recipients(notice)
    recipients = [
        NoticeRecipient(
            notice=notice,
            recipient_id=uid,
            push_status="pending",
            creator=request.user,
            modifier=str(request.user.id),
            dept_belong_id=str(getattr(request.user, "dept_id", "")),
        )
        for uid in user_ids
    ]
    NoticeRecipient.objects.bulk_create(recipients, ignore_conflicts=True)

    # 紧急通知：逐用户推送 WebSocket 消息
    if notice.notice_type == "urgent":
        brief = notice.content[:100] if notice.content else ""
        for uid in user_ids:
            unread = NoticeRecipient.objects.filter(
                recipient_id=uid, read_status="unread",
                notice__status="published"
            ).count()
            websocket_push(uid, {
                "sender": "system",
                "contentType": "NOTICE_URGENT",
                "content": "您有一条紧急通知",
                "unread": unread,
                "notice": {
                    "notice_id": notice.id,
                    "title": notice.title,
                    "brief": brief,
                    "notice_type": "urgent",
                    "publish_at": str(notice.publish_at),
                },
            })
        NoticeRecipient.objects.filter(
            notice=notice, push_status="pending"
        ).update(push_status="pushed")

    NoticeAuditLog.objects.create(
        notice=notice, action="publish",
        operator=request.user,
        detail=f"发布通知，接收人数：{len(user_ids)}",
        creator=request.user,
        modifier=str(request.user.id),
    )


def revoke_notice(notice: Notice, request):
    """
    撤回通知：
    1. 更新状态
    2. 紧急通知推送撤回消息
    3. 写审计日志
    """
    notice.status = "revoked"
    notice.save(update_fields=["status"])

    if notice.notice_type == "urgent":
        user_ids = NoticeRecipient.objects.filter(
            notice=notice
        ).values_list("recipient_id", flat=True)
        for uid in user_ids:
            websocket_push(uid, {
                "sender": "system",
                "contentType": "NOTICE_REVOKE",
                "content": "一条紧急通知已被撤回",
                "notice": {"notice_id": notice.id},
            })

    NoticeAuditLog.objects.create(
        notice=notice, action="revoke",
        operator=request.user,
        detail="撤回通知",
        creator=request.user,
        modifier=str(request.user.id),
    )
```

### 6.7 附件与 MinIO 集成

项目已配置 MinIO 对象存储（`settings.py` 中 `MINIO_*` 系列配置），附件处理策略：

1. **富文本中的图片/视频**：前端编辑器配置上传接口，调用项目已有的 `minio_upload()` 函数上传到 MinIO，返回 URL 后插入富文本内容。
2. **独立附件**：通过 `NoticeAttachment` 模型管理，上传流程同 `tool_software` 模块。
3. **存储路径**：`media/notice/{notice_id}/` 前缀，便于按通知隔离管理。
4. **软删除联动**：通知软删除时，附件记录同步标记 `is_deleted=True`；物理清理由定期任务处理。

### 6.8 与 Celery 异步任务集成

项目已集成 `dvadmin3_celery`，以下场景使用 Celery Task：

| 场景 | Task 说明 |
|------|-----------|
| 大范围通知发布 | 全员通知时接收人可能数千，`bulk_create` 和逐用户推送放入异步任务 |
| 定时发布 | M3 阶段实现，通过 Celery Beat 定时触发 |
| 推送失败重试 | `push_status=failed` 的记录由定时任务扫描重推（指数退避，最大 3 次） |
| 过期通知自动归档 | 定时扫描 `expire_at < now` 且 `status=published` 的记录，自动归档 |

### 6.9 权限与数据隔离

- **发布权限**：通过 dvadmin 的菜单权限和角色权限控制，管理员、部门负责人可创建发布。
- **查看权限**：`InboxViewSet` 仅返回 `recipient=当前用户` 的记录，接收范围外用户不可见。
- **编辑限制**：已发布通知不允许编辑内容（`update` 方法校验 `status=draft`），仅允许撤回或归档。
- **软删除隔离**：所有 `objects` 管理器自动过滤 `is_deleted=True` 的记录。

---

## 7. 实时推送技术方案

### 7.1 架构概览

```
┌─────────────┐    HTTP POST publish     ┌──────────────────┐
│  发布者前端   │ ────────────────────────▸│  NoticeViewSet   │
└─────────────┘                          │  .publish()      │
                                         └────────┬─────────┘
                                                  │
                                         ┌────────▼─────────┐
                                         │  services.py     │
                                         │  publish_notice()│
                                         └────────┬─────────┘
                                                  │
                              ┌────────────────────┼────────────────────┐
                              │                    │                    │
                     ┌────────▼────────┐  ┌───────▼────────┐  ┌──────▼────────┐
                     │  bulk_create    │  │ websocket_push │  │ AuditLog     │
                     │  Recipients    │  │  (per user)    │  │ .create()    │
                     └────────────────┘  └───────┬────────┘  └──────────────┘
                                                 │
                                        ┌────────▼─────────┐
                                        │  Channel Layer   │
                                        │  group_send()    │
                                        └────────┬─────────┘
                                                 │
                                        ┌────────▼─────────┐
                                        │  MegCenter       │
                                        │  Consumer        │
                                        │  push_message()  │
                                        └────────┬─────────┘
                                                 │ WebSocket
                                        ┌────────▼─────────┐
                                        │  接收者前端       │
                                        │  弹框/通知角标    │
                                        └──────────────────┘
```

### 7.2 复用现有 WebSocket 通道

**不新建 Consumer**，直接复用 `application/websocketConfig.py` 中的：

1. **`DvadminWebSocket`**：已实现 JWT 鉴权、`user_{id}` 分组加入。
2. **`MegCenter.push_message()`**：已实现消息下发。
3. **`websocket_push(user_id, message)`**：同步侧调用入口，内部通过 `channel_layer.group_send` 投递到对应用户组。

通知模块只需构造符合约定的消息体，调用 `websocket_push()` 即可完成推送，零额外 WebSocket 配置。

### 7.3 推送消息格式定义

```python
# 紧急通知推送
{
    "sender": "system",
    "contentType": "NOTICE_URGENT",
    "content": "您有一条紧急通知",
    "unread": 5,       # 当前总未读数（含通知+消息中心）
    "notice": {
        "notice_id": 123,
        "title": "系统维护公告",
        "brief": "今晚 22:00-次日 02:00 系统将进行...",
        "notice_type": "urgent",
        "publish_at": "2026-04-13 15:30:00"
    }
}

# 撤回推送
{
    "sender": "system",
    "contentType": "NOTICE_REVOKE",
    "content": "一条紧急通知已被撤回",
    "notice": {
        "notice_id": 123
    }
}
```

### 7.4 离线补偿

- 用户登录后，前端首次进入系统时调用 `GET /api/notice/inbox/unread_count/` 获取未读数。
- 若有紧急未读通知，前端调用 `GET /api/notice/inbox/?read_status=unread&notice_type=urgent` 拉取列表，对最近 N 条紧急通知弹框展示。
- WebSocket 连接建立时，现有 `DvadminWebSocket.connect()` 已会推送未读数，可作为补偿触发。

### 7.5 SSE 未读数扩展

扩展现有 `sse_views.py`，将通知未读数合并：

```python
# 在 event_stream 中增加 NoticeRecipient 未读数
from inform_notic.models import NoticeRecipient

def event_stream(user_id):
    last_sent_time = 0
    while True:
        last_db_change_time = cache.get('last_db_change_time', 0)
        if last_db_change_time and last_db_change_time > last_sent_time:
            msg_count = MessageCenterTargetUser.objects.filter(
                users=user_id, is_read=False
            ).count()
            notice_count = NoticeRecipient.objects.filter(
                recipient_id=user_id, read_status="unread",
                notice__status="published"
            ).count()
            yield f"data: {json.dumps({'msg': msg_count, 'notice': notice_count})}\n\n"
            last_sent_time = time.time()
        time.sleep(1)
```

同时在 `inform_notic` 的 signal 中注册 `NoticeRecipient` 的变更信号，驱动 cache 更新：

```python
# inform_notic/signals.py
import time
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.core.cache import cache
from inform_notic.models import NoticeRecipient

@receiver(post_save, sender=NoticeRecipient)
@receiver(post_delete, sender=NoticeRecipient)
def update_notice_change_time(sender, **kwargs):
    cache.set('last_db_change_time', time.time(), timeout=None)
```

### 7.6 Channel Layer 生产环境配置

当前使用 `InMemoryChannelLayer`，**仅适用于单进程开发环境**。生产部署须切换为 Redis：

```python
# settings.py 生产环境
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            "hosts": [(REDIS_HOST, REDIS_PORT)],
        },
    },
}
```

依赖：`pip install channels-redis`

---

## 8. 前端设计与技术选型

### 8.1 页面结构建议

- 通知管理（发布端）
  - 通知列表页（草稿、已发布、已撤回、已归档，Tab 切换）
  - 通知编辑页（标题、类型、分类、范围、内容、附件）
  - 阅读统计弹窗
- 通知中心（接收端）
  - 我的通知列表（全部/未读/紧急）
  - 通知详情页
- 全局右下角弹框组件（仅紧急通知触发）
- Header 通知角标（未读数展示）

### 8.2 富文本编辑器选型建议

你反馈 `wangEditor` 在当前环境存在按钮不可用问题，可能与 Fast-CRUD 的渲染封装或版本兼容有关。建议采用分层决策：

1. **第一阶段（低改造）**：继续用 Fast-CRUD 页面容器，但替换为独立富文本组件。
2. **第二阶段（兜底方案）**：若 Fast-CRUD 无法稳定承载复杂富文本交互，切换到 `Vue3 + Element Plus + 富文本组件` 单独实现通知编辑页。

推荐编辑器（按优先级）：

- `Tiptap`（扩展能力强，Vue3 生态友好）
- `Quill`（成熟稳定，图片扩展较多）
- `TinyMCE`（功能全，企业场景成熟）

最低能力要求：

- 支持图片上传、视频插入、超链接、表格、代码块
- 粘贴内容清洗（防 XSS）
- 与后端 MinIO 附件服务解耦（先上传后回填 URL）

### 8.3 Fast-CRUD 兼容性判断标准

满足以下条件可继续使用 Fast-CRUD：

- 编辑器工具栏功能可正常触发
- 图片/视频上传与回显稳定
- 内容保存与二次编辑不丢格式
- 无明显输入卡顿与样式错乱

任一关键条件不满足，建议切换到独立 `Vue3 + Element Plus` 页面实现。

### 8.4 前端 WebSocket 消息处理

前端已有 WebSocket 连接（连接到 `ws/<jwt_token>/`），只需在消息处理函数中扩展 `contentType` 判断：

```javascript
// 伪代码
ws.onmessage = (event) => {
  const data = JSON.parse(event.data)
  switch (data.contentType) {
    case 'SYSTEM':
      // 现有消息中心处理逻辑（保持不变）
      break
    case 'NOTICE_URGENT':
      // 右下角弹框展示
      showNoticePopup(data.notice)
      // 更新通知角标
      updateNoticeBadge(data.unread)
      break
    case 'NOTICE_REVOKE':
      // 关闭已弹出的弹框
      closeNoticePopup(data.notice.notice_id)
      // 刷新通知列表
      refreshInboxList()
      break
    case 'NOTICE_UNREAD':
      updateNoticeBadge(data.unread)
      break
  }
}
```

---

## 9. 安全与合规

- 富文本内容进行服务端白名单清洗（防 XSS），推荐使用 `bleach` 库。
- 附件上传做类型与大小限制，复用 `tool_software` 模块的校验逻辑。
- 所有发布/撤回/归档/删除操作写 `NoticeAuditLog` 审计日志。
- 紧急通知可配置 `require_confirm` 字段实现"二次确认发布"防误发。
- 软删除确保数据不会被物理清除，满足审计追溯需求。

---

## 10. 性能与可用性

### 10.1 数据库索引

| 索引 | 覆盖场景 |
|------|----------|
| `Notice(notice_type, status)` | 按类型+状态筛选列表 |
| `Notice(publish_at)` | 按发布时间排序 |
| `Notice(scope_type)` | 按范围类型筛选 |
| `NoticeRecipient(recipient, read_status)` | 我的未读/已读列表 |
| `NoticeRecipient(notice, read_status)` | 单条通知的阅读统计 |
| `NoticeRecipient(notice, recipient)` UNIQUE | 防止重复接收记录 |

### 10.2 性能优化策略

- **批量创建**：接收人记录使用 `bulk_create(ignore_conflicts=True)`，全员通知场景（数千用户）可分批（每批 500）写入。
- **列表分页**：复用项目自带的 `CustomPagination` 分页器。
- **查询优化**：`InboxViewSet` 使用 `select_related("notice")` 减少 N+1 查询。
- **实时推送**：大量用户推送时走 Celery 异步，避免阻塞 HTTP 请求。
- **高频弹框防抖**：前端短时间内多条紧急通知合并为列表展示，避免弹框堆叠。

### 10.3 容量预估

| 指标 | 预估值 |
|------|--------|
| 系统用户数 | < 5000 |
| 日均通知发布量 | < 50 条 |
| 单条通知最大接收人 | ≤ 5000（全员） |
| NoticeRecipient 日增长 | < 250,000 行 |
| 建议定期归档 | 90 天前已读记录可归档 |

---

## 11. 归档策略

### 11.1 自动归档

- **触发条件**：`expire_at` 不为空且已过期的已发布通知。
- **执行方式**：Celery Beat 定时任务，每日凌晨扫描并将状态更新为 `archived`。
- **接收人记录**：归档后接收人记录保留，但不再出现在 `inbox` 默认列表中（需增加 `status=published` 过滤）。

### 11.2 手动归档

- 发布者可对已发布通知手动执行归档操作（`POST /api/notice/notices/{id}/archive/`）。

### 11.3 历史数据清理

- 超过 180 天的已归档通知接收人记录，可通过管理命令物理删除（`hard_delete`）以释放存储。
- 审计日志永久保留，不参与清理。

---

## 12. 迭代计划（建议）

### 里程碑 M1（基础可用）

- [x] 设计文档完善
- [ ] Notice / NoticeRecipient / NoticeCategory / NoticeAttachment / NoticeAuditLog 模型建表
- [ ] 通知 CRUD API（草稿创建、编辑、删除）
- [ ] 发布 + 接收人展开 + 已读状态
- [ ] 紧急通知发布后通过现有 WebSocket 实时弹框
- [ ] 普通公告列表与详情
- [ ] 未读数量接口 + 通知角标
- [ ] 基础前端页面（通知管理 + 通知中心）

### 里程碑 M2（完善体验）

- [ ] 确认回执与催办
- [ ] 富文本编辑器升级（图片/视频上传到 MinIO）
- [ ] 通知分类管理
- [ ] 阅读统计面板
- [ ] 审计日志查看
- [ ] 通知筛选与搜索（按类型、状态、时间、分类）

### 里程碑 M3（增强能力）

- [ ] 定时发布（Celery Beat）
- [ ] 过期自动归档
- [ ] 大范围推送异步化（Celery Task）
- [ ] 多渠道通知（站内 + 邮件/企业微信）
- [ ] 模板化通知与变量渲染
- [ ] Channel Layer 切换 Redis（生产部署）

---

## 13. 验收标准（关键）

- 紧急通知发布后，目标在线用户可在 **3 秒内** 看到右下角弹框。
- 普通公告仅在通知中心展示，不主动弹框。
- 接收范围准确，非目标用户不可见。
- 富文本内容可稳定保存与回显（含图片、视频）。
- 未读/已读统计准确，列表与详情状态一致。
- 撤回通知后，前端弹框自动关闭，列表移除该条目。
- 所有表软删除生效，`objects` 管理器不返回已删记录，`all_objects` 可查全量。
- 所有关键操作有审计日志记录。

---

## 14. 风险与应对

| 风险 | 等级 | 应对方案 |
|------|------|----------|
| 编辑器兼容问题持续存在 | 高 | 尽早做 POC，对比 Fast-CRUD 集成与独立页面方案 |
| InMemoryChannelLayer 不支持多进程 | 中 | M3 阶段切换 Redis Channel Layer；开发阶段单进程可用 |
| 全员通知接收人展开性能瓶颈 | 中 | bulk_create 分批写入 + Celery 异步推送 |
| 通知误发影响范围大 | 高 | 紧急通知 `require_confirm` 二次确认 + 撤回机制 + 审计日志 |
| 富文本 XSS 攻击 | 高 | 服务端 bleach 白名单清洗 + CSP 策略 |
| SSE 长连接占用服务端资源 | 低 | 当前用户量小可接受；大规模时考虑替换为纯 WebSocket 方案 |

---

## 15. 结论

`inform_notic` 模块采用"**独立模型 + 复用推送通道**"的策略：数据层面建立完善的通知生命周期管理（5 张表，均继承 `SoftDeleteCoreModel`）；推送层面完全复用现有 `MegCenter` WebSocket Consumer 和 `websocket_push()` 函数，通过扩展 `contentType` 消息类型实现紧急通知实时弹框和撤回通知，零 WebSocket 基础设施改造。

建议按"先可用、再完善、后扩展"的策略推进。优先落地紧急通知实时弹框与普通公告中心化查看两条主线；前端编辑器以可用性为第一目标，若 Fast-CRUD 不能稳定承载，应尽快切换到 `Vue3 + Element Plus + 专业富文本组件` 的独立实现方案。
