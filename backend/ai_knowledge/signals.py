# -*- coding: utf-8 -*-
"""
用户、角色、部门变更时，同步重写「按角色 / 按部门 / 全员」类助手的中间表 AiAssistantTargetUser。

按用户（target_type=0）仅维护显式勾选用户，展开逻辑不依赖此处信号。
"""
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver

from ai_knowledge.models import AiAssistant
from ai_knowledge.serializers import rebuild_ai_assistant_target_users
from dvadmin.system.models import Dept, Role, Users


def _rebuild_assistants_by_roles(role_ids):
    role_ids = [x for x in role_ids if x]
    if not role_ids:
        return
    qs = AiAssistant.objects.filter(target_type=1, target_role__id__in=role_ids).distinct()
    for assistant in qs.iterator(chunk_size=32):
        rebuild_ai_assistant_target_users(assistant)


def _rebuild_assistants_by_depts(dept_ids):
    dept_ids = [x for x in dept_ids if x]
    if not dept_ids:
        return
    qs = AiAssistant.objects.filter(target_type=2, target_dept__id__in=dept_ids).distinct()
    for assistant in qs.iterator(chunk_size=32):
        rebuild_ai_assistant_target_users(assistant)


def _rebuild_all_type_all_users():
    for assistant in AiAssistant.objects.filter(target_type=3).iterator(chunk_size=16):
        rebuild_ai_assistant_target_users(assistant)


# ----- 用户部门（FK） -----


@receiver(pre_save, sender=Users)
def _ai_assistant_cache_user_old_dept(sender, instance, **kwargs):
    if not instance.pk:
        instance._ai_old_dept_id = None
        return
    try:
        old = Users.objects.only("dept_id").get(pk=instance.pk)
        instance._ai_old_dept_id = old.dept_id
    except Users.DoesNotExist:
        instance._ai_old_dept_id = None


@receiver(post_save, sender=Users)
def _ai_assistant_sync_on_user_dept_change(sender, instance, created, **kwargs):
    if created:
        if instance.dept_id:
            _rebuild_assistants_by_depts([instance.dept_id])
        _rebuild_all_type_all_users()
        return
    old = getattr(instance, "_ai_old_dept_id", None)
    if old == instance.dept_id:
        return
    _rebuild_assistants_by_depts([x for x in (old, instance.dept_id) if x])


# ----- 用户角色（M2M，含从 Role.users_set 维护成员） -----


@receiver(m2m_changed, sender=Users.role.through)
def _ai_assistant_sync_on_user_role_m2m(sender, instance, action, pk_set, **kwargs):
    if isinstance(instance, Users):
        if action == "pre_clear":
            instance._ai_role_ids_before_clear = list(instance.role.values_list("pk", flat=True))
            return
        if action == "post_clear":
            ids = getattr(instance, "_ai_role_ids_before_clear", None) or []
            _rebuild_assistants_by_roles(ids)
            return
        if action in ("post_add", "post_remove"):
            _rebuild_assistants_by_roles(list(pk_set or []))
        return
    if isinstance(instance, Role):
        if action in ("post_add", "post_remove", "post_clear"):
            _rebuild_assistants_by_roles([instance.pk])
        return


# ----- 用户删除 -----


@receiver(pre_delete, sender=Users)
def _ai_assistant_cache_user_before_delete(sender, instance, **kwargs):
    instance._ai_sync_dept_id = instance.dept_id
    instance._ai_sync_role_ids = list(instance.role.values_list("pk", flat=True))


@receiver(post_delete, sender=Users)
def _ai_assistant_sync_on_user_delete(sender, instance, **kwargs):
    dept_id = getattr(instance, "_ai_sync_dept_id", None)
    role_ids = getattr(instance, "_ai_sync_role_ids", []) or []
    _rebuild_assistants_by_depts([dept_id] if dept_id else [])
    _rebuild_assistants_by_roles(role_ids)
    _rebuild_all_type_all_users()


# ----- 角色 / 部门删除（仍在 M2M 上时先展开一次，再随库级联清理） -----


@receiver(pre_delete, sender=Role)
def _ai_assistant_sync_before_role_delete(sender, instance, **kwargs):
    _rebuild_assistants_by_roles([instance.pk])


@receiver(pre_delete, sender=Dept)
def _ai_assistant_sync_before_dept_delete(sender, instance, **kwargs):
    _rebuild_assistants_by_depts([instance.pk])
