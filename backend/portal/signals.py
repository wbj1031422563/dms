"""门户模板结构缓存的失效信号。"""

from django.db import transaction
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from portal.models import PortalPage, PortalWidgetInstance, PortalWidgetType
from portal.template_cache import invalidate_portal_template


def _invalidate_after_commit(page_ids):
    ids = {int(page_id) for page_id in page_ids if page_id}
    if not ids:
        return
    transaction.on_commit(lambda: [invalidate_portal_template(page_id) for page_id in ids])


@receiver(post_save, sender=PortalPage)
def invalidate_page_template_on_save(sender, instance, **kwargs):
    _invalidate_after_commit([instance.id])


@receiver(post_save, sender=PortalWidgetInstance)
@receiver(post_delete, sender=PortalWidgetInstance)
def invalidate_instance_template_on_change(sender, instance, **kwargs):
    _invalidate_after_commit([instance.page_id])


@receiver(post_save, sender=PortalWidgetType)
def invalidate_widget_type_templates_on_save(sender, instance, **kwargs):
    page_ids = PortalWidgetInstance.objects.filter(
        widget_type_id=instance.id
    ).values_list("page_id", flat=True)
    _invalidate_after_commit(page_ids)


@receiver(m2m_changed, sender=PortalWidgetInstance.target_dept.through)
@receiver(m2m_changed, sender=PortalWidgetInstance.target_role.through)
def invalidate_instance_template_on_scope_change(sender, instance, action, **kwargs):
    if action in {"post_add", "post_remove", "post_clear"}:
        _invalidate_after_commit([instance.page_id])
