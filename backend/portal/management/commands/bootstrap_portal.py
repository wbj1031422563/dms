"""在 MySQL 补齐缺失的门户基础数据，亦可导出同一套 SQL。"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, models, transaction

from dvadmin.system.models import Menu, MenuButton, Role, RoleMenuButtonPermission, RoleMenuPermission
from portal.management.commands.seed_portal_home import DEFAULT_CHROME, INSTANCES, WIDGET_TYPES
from portal.models import PortalPage, PortalPageRelease, PortalWidgetInstance, PortalWidgetType

BUTTONS = [
    ("PageList", "查询门户页面", "pages/", 0),
    ("PageCreate", "新建专题", "pages/", 1),
    ("PageUpdate", "维护门户页面", "pages/{id}/", 2),
    ("EnsureDraft", "准备门户草稿", "pages/ensure-draft/", 1),
    ("ListReleases", "查看发布历史", "pages/releases/", 0),
    ("Publish", "发布门户草稿", "pages/publish-draft/", 1),
    ("RollbackRelease", "回滚门户发布", "pages/rollback-release/", 1),
    ("LayoutRevisions", "查看布局历史", "pages/{id}/layout-revisions/", 0),
    ("RollbackLayout", "回滚布局", "pages/{id}/rollback-layout/", 1),
    ("WidgetTypes", "查看组件库", "widget-types/", 0),
    ("WidgetTypeUpdate", "维护组件库", "widget-types/{id}/", 2),
    ("WidgetInstances", "查看卡片", "widget-instances/", 0),
    ("WidgetInstanceCreate", "新增卡片", "widget-instances/", 1),
    ("WidgetInstanceUpdate", "修改卡片", "widget-instances/{id}/", 2),
    ("WidgetInstanceDelete", "移除卡片", "widget-instances/{id}/", 3),
    ("BatchLayout", "保存排版", "widget-instances/batch_layout/", 2),
    ("AuditLogs", "查看门户审计", "audit-logs/", 0),
]


class Sql(str):
    """内部生成的 SQL 表达式，区别于待转义的业务文本。"""


def _literal(value):
    if isinstance(value, Sql):
        return str(value)
    if value is None:
        return "NULL"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, bool):
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    if "\\" in value or "\r" in value or "\n" in value:
        return f"CONVERT(X'{value.encode('utf-8').hex()}' USING utf8mb4)"
    return "'" + value.replace("'", "''") + "'"


def _table(model):
    return "`" + model._meta.db_table.replace("`", "``") + "`"


def _insert(instance, condition, **overrides):
    values = {}
    for field in instance._meta.concrete_fields:
        if field.primary_key:
            continue
        value = overrides.get(field.attname, getattr(instance, field.attname))
        if isinstance(field, models.DateTimeField) and (field.auto_now or field.auto_now_add):
            value = Sql("UTC_TIMESTAMP(6)")
        if value is not None or not field.null:
            values[field.column] = value
    columns = ", ".join(f"`{name}`" for name in values)
    data = ", ".join(_literal(value) for value in values.values())
    return f"INSERT INTO {_table(type(instance))} ({columns})\nSELECT {data}\nWHERE {condition}"


def bootstrap_statements():
    pages, types, instances, releases = map(_table, (PortalPage, PortalWidgetType, PortalWidgetInstance, PortalPageRelease))
    menus, buttons, roles = map(_table, (Menu, MenuButton, Role))
    role_menus, role_buttons = map(_table, (RoleMenuPermission, RoleMenuButtonPermission))
    menu_match = "web_path IN ('/portal_admin','/portal-admin') OR component_name = 'portalAdmin'"
    yield _insert(
        Menu(name="门户管理中心", web_path="/portal_admin", component="/portalAdmin/index", component_name="portalAdmin", icon="Platform", sort=90),
        f"NOT EXISTS (SELECT 1 FROM {menus} WHERE {menu_match})",
    )
    yield f"SET @dms_portal_menu = (SELECT MIN(id) FROM {menus} WHERE {menu_match})"
    yield f"SET @dms_portal_role = (SELECT id FROM {roles} WHERE `key` = @dms_portal_role_key AND status = 1 LIMIT 1)"
    yield _insert(
        RoleMenuPermission(), f"@dms_portal_role IS NOT NULL AND @dms_portal_menu IS NOT NULL AND NOT EXISTS "
        f"(SELECT 1 FROM {role_menus} WHERE role_id = @dms_portal_role AND menu_id = @dms_portal_menu)",
        role_id=Sql("@dms_portal_role"), menu_id=Sql("@dms_portal_menu"),
    )
    for suffix, name, route, method in BUTTONS:
        value = f"portalAdmin:{suffix}"
        api = f"/api/portal/{route}"
        exact = f"menu_id = @dms_portal_menu AND value = {_literal(value)} AND api = {_literal(api)} AND method = {method}"
        yield _insert(
            MenuButton(name=name, value=value, api=api, method=method),
            f"@dms_portal_menu IS NOT NULL AND NOT EXISTS (SELECT 1 FROM {buttons} WHERE value = {_literal(value)})",
            menu_id=Sql("@dms_portal_menu"),
        )
        yield f"SET @dms_portal_button = (SELECT id FROM {buttons} WHERE {exact} LIMIT 1)"
        yield _insert(
            RoleMenuButtonPermission(data_range=3),
            f"@dms_portal_role IS NOT NULL AND @dms_portal_button IS NOT NULL AND NOT EXISTS "
            f"(SELECT 1 FROM {role_buttons} WHERE role_id = @dms_portal_role AND menu_button_id = @dms_portal_button)",
            role_id=Sql("@dms_portal_role"), menu_button_id=Sql("@dms_portal_button"),
        )
    layout = {"slots": [{"flag": slot, "size": size} for slot, size in [("left", "25%"), ("center", "50%"), ("right", "25%")]]}
    yield _insert(PortalPage(code="home", name="首页", layout_config=layout), f"NOT EXISTS (SELECT 1 FROM {pages} WHERE code = 'home')")
    yield f"SET @dms_portal_home = (SELECT id FROM {pages} WHERE code = 'home' AND is_deleted = 0 AND status = 1)"
    yield (
        f"SET @dms_portal_seed_widgets = @dms_portal_home IS NOT NULL AND "
        f"NOT EXISTS (SELECT 1 FROM {instances} WHERE page_id = @dms_portal_home) AND "
        f"NOT EXISTS (SELECT 1 FROM {releases} WHERE page_id = @dms_portal_home) AND "
        f"NOT EXISTS (SELECT 1 FROM {pages} WHERE code = 'home__draft')"
    )
    for code, name, category, schema, slot, builtin, sort in WIDGET_TYPES:
        yield _insert(
            PortalWidgetType(code=code, name=name, category=category, config_schema=schema, default_slot=slot,
                             default_chrome=DEFAULT_CHROME, is_builtin=builtin, sort=sort,
                             allow_user_add=code in {"article-list", "page-guide-entry", "tool-download-list", "app-shortcuts"}),
            f"NOT EXISTS (SELECT 1 FROM {types} WHERE code = {_literal(code)})",
        )
    for title, code, slot, sort, config, adapter, status, extra in INSTANCES:
        yield f"SET @dms_portal_type = (SELECT id FROM {types} WHERE code = {_literal(code)} AND is_deleted = 0)"
        yield _insert(
            PortalWidgetInstance(title=title, slot=slot, sort=sort, config=config, data_adapter=adapter, status=status,
                                 chrome={**DEFAULT_CHROME, **extra}, scope_type=3),
            "@dms_portal_seed_widgets AND @dms_portal_type IS NOT NULL",
            page_id=Sql("@dms_portal_home"), widget_type_id=Sql("@dms_portal_type"),
        )


def bootstrap_sql():
    header = (
        "-- Generated by manage.py bootstrap_portal --export. Run Django migrations first.\n"
        "-- Adds missing portal defaults only. Set @dms_portal_role_key explicitly to grant portal administration.\n"
        "SET NAMES utf8mb4;\nSTART TRANSACTION;\n\n"
    )
    return header + ";\n\n".join(bootstrap_statements()) + ";\n\nCOMMIT;\n"


class Command(BaseCommand):
    help = "补齐门户菜单、组件类型和初始模板。默认保留既有数据，授权只接受显式角色标识。"

    def add_arguments(self, parser):
        action = parser.add_mutually_exclusive_group(required=True)
        action.add_argument("--apply", action="store_true")
        action.add_argument("--export", metavar="FILE")
        parser.add_argument("--role-key", default="")

    def handle(self, *args, **options):
        if options["export"]:
            path = Path(options["export"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(bootstrap_sql(), encoding="utf-8")
            self.stdout.write(f"已导出 {path}")
            return
        if connection.vendor != "mysql":
            raise CommandError("该初始化脚本适用于 MySQL/MariaDB，请先完成数据库迁移。")
        key = options["role_key"].strip()
        if key and not Role.objects.filter(key=key, status=True).exists():
            raise CommandError("指定角色不存在或未启用，未执行任何写入。")
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute("SET @dms_portal_role_key = %s", [key or None])
            for statement in bootstrap_statements():
                cursor.execute(statement)
            cursor.execute("SET @dms_portal_role_key = NULL")
        self.stdout.write(self.style.SUCCESS("门户初始化完成，已有配置未覆盖。"))
