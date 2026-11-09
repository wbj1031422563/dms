"""门户引擎初始数据（阶段 1 · 2026-11-04）。

把现有硬编码首页（web/src/views/system/home/index.vue 的 8 张卡片）落成引擎数据：
1 个 Page(home, 三栏槽位) + 9 个 WidgetType(首批评审通过清单) + 9 个 WidgetInstance
（8 张在线卡片 + 1 个"OA 待办"扩展占位实例，演示占位机制）。

幂等：按唯一 code update_or_create，可重复执行。
依据：docs/研发门户B侧规划/01-阶段0盘点。数据源对照旧首页：资讯快报=inform_bulletin、通知公告=inform_notic、贴士=daily_tips、党建=party_committee、看板=bi_report、应用=sso_apps。
"""

from django.core.management.base import BaseCommand

from portal.models import PortalPage, PortalWidgetInstance, PortalWidgetType

# 默认外壳（02 附录 A 字段子集；实例 chrome 为空时生效）
DEFAULT_CHROME = {
    "toolbar": {"more": True, "refresh": True, "close": False, "setting": False, "lock": False},
    "cornerTopRadian": "md",
    "cornerBottomRadian": "md",
    "fontStyle": {"titlefontsize": "lg", "contentfontsize": "md"},
    "showHeader": True,
}

WIDGET_TYPES = [
    # (code, name, category, config_schema, default_slot, builtin, sort)
    ("profile-card", "个人信息卡", "info",
     {"fields": {"type": "array", "items": ["avatar", "name", "dept", "centerBtn"], "userEditable": False}},
     "left", True, 1),
    ("sso-app-grid", "单点登录应用格", "nav",
     {"showGroups": {"type": "bool", "default": True, "userEditable": False}, "emptyText": {"type": "string", "userEditable": False}},
     "left", True, 2),
    ("bi-report-list", "智析看板列表", "data",
     {"count": {"type": "int", "default": 6, "userEditable": False}, "moreHref": {"type": "string", "userEditable": False}},
     "left", True, 3),
    ("article-list", "文章列表（资讯/公告/贴士通吃）", "info",
     {"dataSource": {"type": "enum", "items": ["inform_notic", "inform_bulletin", "daily_tips"], "userEditable": True},
      "count": {"type": "int", "default": 8, "userEditable": True}, "compact": {"type": "bool", "default": True, "userEditable": True}},
     "center", True, 4),
    ("party-carousel", "党建封面轮播", "media",
     {"interval": {"type": "int", "default": 4000, "userEditable": False}, "coverRatio": {"type": "string", "default": "16:9", "userEditable": False}},
     "center", True, 5),
    ("tool-download-list", "工具软件下载列表", "tool",
     {"count": {"type": "int", "default": 6, "userEditable": True}, "showVersion": {"type": "bool", "default": True, "userEditable": True}},
     "right", True, 6),
    ("page-guide-entry", "页面引导入口", "nav",
     {"topic": {"type": "string", "userEditable": True}, "trigger": {"type": "enum", "items": ["click", "auto"], "userEditable": True}},
     "right", False, 7),
    ("todo-aggregator", "跨系统待办聚合", "data",
     {"sources": {"type": "array", "items": ["oa"], "note": "OA 待办走 OpenAPI，见泛微知识库 05", "userEditable": False}},
     "left", False, 8),
    ("iframe-embed", "外部系统嵌入容器", "embed",
     {"target": {"type": "string", "userEditable": False}, "ticketMode": {"type": "enum", "items": ["sso-ticket", "none"], "userEditable": False}},
     "center", False, 9),
    # 2026-11-04 用户拍板：子系统入口做成 APP 图标式个人组件（跟着 sso_apps 权限走，自助增删排序）
    ("app-shortcuts", "我的应用（APP 图标入口）", "nav",
     {"appIds": {"type": "array", "items": "int", "note": "用户自选的 sso_apps id 有序列表，渲染时再按权限过滤", "userEditable": True}},
     "right", False, 10),
]

# (title, type_code, slot, sort, config, data_adapter, status, chrome_extra)
INSTANCES = [
    ("个人信息", "profile-card", "left", 1, {}, "", 1, {}),
    ("智析看板", "bi-report-list", "left", 2, {"count": 6}, "bi_report", 1, {}),
    ("单点登录", "sso-app-grid", "left", 3, {"showGroups": True}, "sso_apps", 1, {}),
    ("OA 待办", "todo-aggregator", "left", 4, {"sources": ["oa"]}, "oa_integration", 2,
     {"toolbar": {"more": True, "refresh": True, "close": False, "setting": False, "lock": False},
      "placeholderText": "待 OA 侧开通 appid 后点亮（F1，见泛微知识库 05）"}),
    ("党建园地", "party-carousel", "center", 1, {}, "party_committee", 1,
     {"toolbar": {"more": True, "refresh": False, "close": False, "setting": False, "lock": False}}),
    # 旧首页对照：资讯快报=内部宣传栏(inform_bulletin)，通知公告=通知收件箱(inform_notic)
    ("资讯快报", "article-list", "center", 2, {"dataSource": "inform_bulletin", "count": 8}, "inform_bulletin", 1, {}),
    ("通知公告", "article-list", "right", 1, {"dataSource": "inform_notic", "count": 8}, "inform_notic", 1, {}),
    ("日常贴士", "article-list", "right", 2, {"dataSource": "daily_tips", "count": 8}, "daily_tips", 1, {}),
    ("工具软件", "tool-download-list", "right", 3, {"showVersion": True}, "tool_software", 1, {}),
]


class Command(BaseCommand):
    help = "门户引擎初始数据：home 页面 + 9 组件类型 + 8 在线卡片实例 + 1 占位实例（幂等）"

    def handle(self, *args, **options):
        page, created = PortalPage.objects.update_or_create(
            code="home",
            defaults=dict(
                name="首页",
                layout_mode="slot",
                layout_config={"slots": [
                    {"flag": "left", "size": "25%"},
                    {"flag": "center", "size": "50%"},
                    {"flag": "right", "size": "25%"},
                ]},
                bgcolor="#f3f5f9",
                status=1,
                sort=1,
            ),
        )
        self.stdout.write(f"Page home: {'created' if created else 'updated'}")

        # 允许用户自助添加的类型（组件市场，2026-11-04 拍板）：
        # article-list 可加多份配不同数据源；页面引导/工具软件是典型个人向组件
        ALLOW_USER_ADD = {"article-list", "page-guide-entry", "tool-download-list", "app-shortcuts"}

        type_map = {}
        for code, name, category, schema, slot, builtin, sort in WIDGET_TYPES:
            wt, created = PortalWidgetType.objects.update_or_create(
                code=code,
                defaults=dict(
                    name=name, category=category, config_schema=schema,
                    default_chrome=DEFAULT_CHROME, default_slot=slot,
                    is_builtin=builtin, status=1, sort=sort,
                    allow_user_add=code in ALLOW_USER_ADD,
                ),
            )
            type_map[code] = wt
            self.stdout.write(f"  WidgetType {code}: {'created' if created else 'updated'}")

        for title, code, slot, sort, config, adapter, status, chrome_extra in INSTANCES:
            wt = type_map[code]
            chrome = dict(DEFAULT_CHROME)
            if chrome_extra:
                chrome.update(chrome_extra)
            inst, created = PortalWidgetInstance.objects.update_or_create(
                page=page, widget_type=wt, title=title,
                defaults=dict(
                    slot=slot, sort=sort, config=config, data_adapter=adapter,
                    chrome=chrome, status=status, scope_type=3,
                ),
            )
            self.stdout.write(
                f"  Instance [{slot}#{sort}] {title}({code}) status={status}: "
                f"{'created' if created else 'updated'}"
            )

        self.stdout.write(self.style.SUCCESS(
            f"seed 完成：page=1, types={len(type_map)}, instances={len(INSTANCES)}"
        ))
