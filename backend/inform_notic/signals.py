import time

from django.core.cache import cache
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from inform_notic.models import Notice, NoticeRecipient


@receiver(post_save, sender=NoticeRecipient)
@receiver(post_delete, sender=NoticeRecipient)
@receiver(post_save, sender=Notice)
def update_notice_change_time(sender, **kwargs):
    """
    单条 save/delete 时更新缓存时间戳。
    注意：bulk_create / queryset.update 不触发 Django 信号，
    services.py 中的批量操作已在函数末尾手动调用 cache.set。
    """
    cache.set("last_db_change_time", time.time(), timeout=None)
