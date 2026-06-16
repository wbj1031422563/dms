"""
Django 管理命令: 手动同步 IAM 角色

用法:
    python manage.py sync_iam_roles --user-id=1 --token-id=xxx
    python manage.py sync_iam_roles --all-users  (需要 IAM 批量接口支持)
    python manage.py sync_iam_roles --clear-cache
    python manage.py sync_iam_roles --stats
"""
import logging
from django.core.management.base import BaseCommand, CommandError
from dvadmin.system.models import Users
from iam_role_integration.sync_service import role_sync_engine
from iam_role_integration.cache import role_cache_manager
from iam_role_integration.models import IAMRoleMapping, RoleSyncLog
from iam_role_integration.role_service import iam_role_service

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'IAM 角色同步管理命令'

    def add_arguments(self, parser):
        parser.add_argument(
            '--user-id', type=int, default=None,
            help='同步指定用户 ID 的角色'
        )
        parser.add_argument(
            '--token-id', type=str, default='',
            help='IAM 票据 ID（同步指定用户时使用）'
        )
        parser.add_argument(
            '--all-users', action='store_true',
            help='同步所有活跃用户的角色'
        )
        parser.add_argument(
            '--clear-cache', action='store_true',
            help='清除所有角色缓存'
        )
        parser.add_argument(
            '--stats', action='store_true',
            help='显示同步统计信息'
        )
        parser.add_argument(
            '--list-mappings', action='store_true',
            help='列出所有角色映射'
        )

    def handle(self, *args, **options):
        if options['clear_cache']:
            self._clear_cache()
            return

        if options['stats']:
            self._show_stats()
            return

        if options['list_mappings']:
            self._list_mappings()
            return

        if options['all_users']:
            self._sync_all_users()
            return

        if options['user_id']:
            self._sync_single_user(options['user_id'], options['token_id'])
            return

        # 无参数时显示帮助
        self.print_help(None, None)

    def _sync_single_user(self, user_id: int, token_id: str):
        """同步单个用户"""
        try:
            user = Users.objects.get(id=user_id)
        except Users.DoesNotExist:
            raise CommandError(f'用户 ID {user_id} 不存在')

        if not token_id:
            self.stdout.write(self.style.WARNING(
                '未提供 --token-id，将清除缓存并在用户下次登录时同步'
            ))
            role_cache_manager.delete_user_roles(user.id)
            return

        self.stdout.write(f'正在同步用户 {user.username} (ID={user_id}) 的 IAM 角色...')

        success, summary = role_sync_engine.refresh_user_roles(
            user=user, token_id=token_id, remote_ip='127.0.0.1'
        )

        if success:
            self.stdout.write(self.style.SUCCESS(
                f'同步成功: 新增角色={summary.get("added_roles", [])}, '
                f'移除角色={summary.get("removed_roles", [])}'
            ))
        else:
            self.stdout.write(self.style.ERROR(
                f'同步失败: {summary.get("error", "未知错误")}'
            ))

    def _sync_all_users(self):
        """同步所有用户"""
        self.stdout.write(self.style.WARNING(
            '批量同步需要 IAM 提供批量查询接口支持。'
        ))
        self.stdout.write(
            '当前实现需要每个用户都有有效的 IAM tokenId，'
            '因此仅适合在用户活跃登录期间执行。'
        )

        stats = role_sync_engine.batch_sync_all_users()
        self.stdout.write(f'总计: {stats["total"]}, 成功: {stats["success"]}, '
                         f'失败: {stats["failed"]}, 跳过: {stats["skipped"]}')

    def _clear_cache(self):
        """清除所有缓存"""
        role_cache_manager.flush_all()
        self.stdout.write(self.style.SUCCESS('所有角色缓存已清除'))

    def _show_stats(self):
        """显示统计信息"""
        from django.db.models import Count

        total_mappings = IAMRoleMapping.objects.count()
        active_mappings = IAMRoleMapping.objects.filter(is_active=True).count()
        recent_logs = RoleSyncLog.objects.order_by('-create_datetime')[:10]

        self.stdout.write('=' * 50)
        self.stdout.write('IAM 角色集成统计')
        self.stdout.write('=' * 50)
        self.stdout.write(f'角色映射总数: {total_mappings}')
        self.stdout.write(f'活跃映射数: {active_mappings}')
        self.stdout.write(f'停用映射数: {total_mappings - active_mappings}')
        self.stdout.write('')
        self.stdout.write('最近 10 条同步记录:')
        for log in recent_logs:
            self.stdout.write(
                f'  [{log.create_datetime.strftime("%Y-%m-%d %H:%M")}] '
                f'{log.user.username} — {log.get_sync_action_display()} '
                f'→ {log.get_sync_result_display()}'
            )

    def _list_mappings(self):
        """列出所有角色映射"""
        mappings = IAMRoleMapping.objects.select_related('local_role').all()
        self.stdout.write('=' * 70)
        self.stdout.write(f'{"IAM角色编码":<25} {"IAM角色名":<20} {"本地角色":<15} {"状态"}')
        self.stdout.write('=' * 70)
        for m in mappings:
            status = '✓ 启用' if m.is_active else '✗ 停用'
            auto = '[自动]' if m.auto_sync else '[手动]'
            self.stdout.write(
                f'{m.iam_role_code:<25} {m.iam_role_name:<20} '
                f'{m.local_role.name:<15} {status} {auto}'
            )
