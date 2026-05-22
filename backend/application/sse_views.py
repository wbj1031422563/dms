import json
import time

import jwt
from django.core.cache import cache
from django.http import JsonResponse, StreamingHttpResponse

from application import settings
from dvadmin.system.models import MessageCenterTargetUser


def event_stream(user_id):
    last_sent_time = 0

    while True:
        last_db_change_time = cache.get("last_db_change_time", 0)
        if last_db_change_time and last_db_change_time > last_sent_time:
            msg_count = MessageCenterTargetUser.objects.filter(
                users=user_id, is_read=False
            ).count()
            payload = json.dumps({"msg": msg_count})
            yield f"data: {payload}\n\n"
            last_sent_time = time.time()

        time.sleep(1)


def sse_view(request):
    token = request.GET.get('token')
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
    return response
