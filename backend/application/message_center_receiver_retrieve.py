# -*- coding: utf-8 -*-
"""
旧版「系统管理 → 消息中心」里「我的接收」标签：用户点「查看」某条消息时调用的接口。

- 路由：GET /api/system/message_center/<id>/receiver_retrieve/
- 作用：按「超管 / 发件人 / 收件人」校验后返回详情，并标记已读、推 websocket。
- 原因：标准 retrieve 会走数据权限过滤，收件人不是创建人时会 404，故单独开此入口。
- 与 inform_notic 无关；新通知发布/收件请用 /api/notice/ 下接口。
"""
from django.http import Http404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from dvadmin.system.models import MessageCenter, MessageCenterTargetUser
from dvadmin.system.views.message_center import MessageCenterSerializer, websocket_push
from dvadmin.utils.json_response import DetailResponse


def _get_message_center_for_user(user, pk: int):
    instance = MessageCenter.objects.filter(pk=pk).first()
    if not instance:
        raise Http404
    if getattr(user, "is_superuser", 0) == 1:
        return instance
    if getattr(instance, "creator_id", None) == user.id:
        return instance
    if MessageCenterTargetUser.objects.filter(
        messagecenter_id=pk, users_id=user.id
    ).exists():
        return instance
    raise Http404


class MessageCenterReceiverRetrieveView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            pk = int(pk)
        except (TypeError, ValueError):
            raise Http404
        user = request.user
        instance = _get_message_center_for_user(user, pk)

        link = MessageCenterTargetUser.objects.filter(
            users__id=user.id, messagecenter_id=pk
        ).first()
        if link:
            link.is_read = True
            link.save()

        serializer = MessageCenterSerializer(instance, context={"request": request})
        unread_count = MessageCenterTargetUser.objects.filter(
            users__id=user.id, is_read=False
        ).count()
        websocket_push(
            user.id,
            message={
                "sender": "system",
                "contentType": "TEXT",
                "content": "您查看了一条消息~",
                "unread": unread_count,
            },
        )
        return DetailResponse(data=serializer.data, msg="获取成功")
