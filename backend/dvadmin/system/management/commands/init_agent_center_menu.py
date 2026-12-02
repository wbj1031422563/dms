"""初始化任务中心与智能能力中心菜单。

用法：
  python manage.py init_agent_center_menu

任务中心面向所有已登记角色；智能能力中心授予统一智能能力管理员角色，接口层仍会再次校验权限。
"""

from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = "初始化任务中心和智能能力中心菜单，并按角色授权"

    def handle(self, *args, **options):
        from agent_registry.permissions import (
            AGENT_REGISTRY_ADMIN_ROLE_KEYS,
            AGENT_REGISTRY_ADMIN_ROLE_NAMES,
        )
        from dvadmin.system.models import Menu, Role, RoleMenuPermission

        with transaction.atomic():
            catalog, created = Menu.objects.update_or_create(
                web_path="/platform-capabilities",
                defaults={
                    "parent": None,
                    "name": "平台协同",
                    "icon": "iconfont icon-gongzuotai",
                    "sort": 57,
                    "is_link": False,
                    "is_catalog": True,
                    "component": "",
                    "component_name": "",
                    "status": True,
                    "visible": True,
                    "cache": False,
                },
            )
            self.stdout.write(f"平台协同目录: {'新建' if created else '已更新'} (id={catalog.id})")

            menu_specs = [
                {
                    "name": "任务中心",
                    "web_path": "/task-center",
                    "component": "taskCenter/index",
                    "component_name": "taskCenter",
                    "sort": 1,
                    "icon": "iconfont icon-daiban",
                },
                {
                    "name": "智能能力中心",
                    "web_path": "/agent-center",
                    "component": "agentCenter/index",
                    "component_name": "agentCenter",
                    "sort": 2,
                    "icon": "iconfont icon-zhineng",
                },
            ]
            menus = {}
            for spec in menu_specs:
                menu, item_created = Menu.objects.update_or_create(
                    web_path=spec["web_path"],
                    defaults={
                        **spec,
                        "parent": catalog,
                        "is_link": False,
                        "is_catalog": False,
                        "status": True,
                        "visible": True,
                        "cache": False,
                    },
                )
                menus[spec["component_name"]] = menu
                self.stdout.write(f"  - {spec['name']}: {'新建' if item_created else '已更新'}")

            for role in Role.objects.all():
                RoleMenuPermission.objects.get_or_create(role=role, menu=catalog)
                RoleMenuPermission.objects.get_or_create(role=role, menu=menus["taskCenter"])
                if role.key in AGENT_REGISTRY_ADMIN_ROLE_KEYS or role.name in AGENT_REGISTRY_ADMIN_ROLE_NAMES:
                    RoleMenuPermission.objects.get_or_create(role=role, menu=menus["agentCenter"])
                else:
                    RoleMenuPermission.objects.filter(role=role, menu=menus["agentCenter"]).delete()

        self.stdout.write(self.style.SUCCESS("完成。请重新登录或刷新菜单缓存。"))
