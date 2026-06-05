# Generated migration to copy AiAssistant data into BiReport table

from django.db import migrations


def copy_ai_assistants(apps, schema_editor):
    """将 AiAssistant 数据迁移到 BiReport 表（type='ai_assistant'）。"""
    AiAssistant = apps.get_model('ai_knowledge', 'AiAssistant')
    BiReport = apps.get_model('bi_report', 'BiReport')

    # 使用 _default_manager 绕过自定义 manager 的 soft-delete 过滤
    created = 0
    for aa in AiAssistant._default_manager.all().iterator():
        # 跳过已存在的同名+同 URL 记录（幂等保护）
        exists = BiReport._default_manager.filter(
            type='ai_assistant',
            name=aa.name,
            iframe_url=aa.iframe_url,
        ).exists()
        if exists:
            continue

        br = BiReport._default_manager.create(
            type='ai_assistant',
            name=aa.name,
            iframe_url=aa.iframe_url,
            icon=aa.icon or 'ChatDotRound',
            icon_image=aa.icon_image or '',
            sort=aa.sort,
            status=aa.status,
            memo=aa.memo,
            is_all=aa.is_all,
            is_deleted=aa.is_deleted,
            creator=aa.creator,
            modifier=aa.modifier,
            dept_belong_id=aa.dept_belong_id,
            create_datetime=aa.create_datetime,
            update_datetime=aa.update_datetime,
        )
        # 复制 M2M 关系
        br.target_user.set(aa.target_user.all())
        br.target_role.set(aa.target_role.all())
        br.target_dept.set(aa.target_dept.all())
        created += 1

    print(f"  [OK] 已迁移 {created} 条 AI 助手记录到 BiReport 表")


def reverse_copy(apps, schema_editor):
    """回滚：删除从 AiAssistant 迁移过来的记录（真删除）。"""
    BiReport = apps.get_model('bi_report', 'BiReport')
    count = 0
    for obj in BiReport._default_manager.filter(type='ai_assistant'):
        obj.hard_delete()
        count += 1
    print(f"  [OK] 已删除 {count} 条 type=ai_assistant 记录")


class Migration(migrations.Migration):

    dependencies = [
        ('bi_report', '0002_add_type_icon_fields'),
        ('ai_knowledge', '0004_add_icon_fields'),
    ]

    operations = [
        migrations.RunPython(copy_ai_assistants, reverse_copy),
    ]
