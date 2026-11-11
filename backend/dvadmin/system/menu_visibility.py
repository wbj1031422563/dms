"""根据当前角色获取已启用的系统路由。"""
from dvadmin.system.models import Menu, RoleMenuPermission


def authorized_web_menus(user):
    menus = Menu.objects.filter(status=True)
    if not getattr(user, "is_authenticated", False):
        return menus.none()
    if user.is_superuser:
        return menus
    granted = RoleMenuPermission.objects.filter(role__in=user.role.all()).values("menu_id")
    return menus.filter(pk__in=granted)
