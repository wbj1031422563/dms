import json
import time

import jwt
from django.core.cache import cache
from django.http import JsonResponse, StreamingHttpResponse

from application import settings
from dvadmin.system.models import MessageCenterTargetUser


def event_stream(user_id):
    last_sent_time = 0
    last_heartbeat = time.monotonic()

    # 立即发送注释帧，避免反向代理把刚建立的连接误判为无响应。
    yield ": connected\n\n"

    while True:
        last_db_change_time = cache.get("last_db_change_time", 0)
        if last_db_change_time and last_db_change_time > last_sent_time:
            msg_count = MessageCenterTargetUser.objects.filter(
                users=user_id, is_read=False
            ).count()
            payload = json.dumps({"msg": msg_count})
            yield f"data: {payload}\n\n"
            last_sent_time = time.time()

        # 保持长连接活跃；客户端无需把注释帧当作业务消息处理。
        if time.monotonic() - last_heartbeat >= 15:
            yield ": keep-alive\n\n"
            last_heartbeat = time.monotonic()

        time.sleep(1)


def sse_view(request):
    token = request.GET.get("token")
    if not token:
        authorization = request.headers.get("Authorization", "")
        if authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
    if not token:
        return JsonResponse({"detail": "缺少 token 参数"}, status=401)
    try:
        decoded = jwt.decode(token, settings.SECRET_KEY, algorithms=['HS256'])
    except jwt.ExpiredSignatureError:
        return JsonResponse({"detail": "token 已过期"}, status=401)
    except jwt.InvalidTokenError:
        return JsonResponse({"detail": "无效的 token"}, status=401)
    user_id = decoded.get('user_id')
    if not user_id:
        return JsonResponse({"detail": "token 中缺少 user_id"}, status=401)
    response = StreamingHttpResponse(event_stream(user_id), content_type='text/event-stream')
    response['Cache-Control'] = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    response['Connection'] = 'keep-alive'
    return response
