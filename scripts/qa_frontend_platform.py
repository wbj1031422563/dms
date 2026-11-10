import json
from pathlib import Path

from playwright.sync_api import sync_playwright


ROOT = "http://127.0.0.1:8080"


def api_payload(data):
    return {"code": 2000, "msg": "操作成功", "data": data}


def mock_response(route):
    url = route.request.url
    path = url.split("/api/", 1)[-1].split("?", 1)[0] if "/api/" in url else ""
    if path == "system/user/user_info/":
        data = {
            "id": 1,
            "name": "qa-admin",
            "avatar": "",
            "email": "qa@example.com",
            "mobile": "",
            "gender": "",
            "dept_info": {"dept_id": 1, "dept_name": "研发中心"},
            "role_info": [{"id": 1, "name": "管理员"}],
            "pwd_change_count": 0,
            "is_superuser": True,
        }
    elif path == "system/menu/web_router/":
        data = [
            {
                "id": 1,
                "parent": None,
                "title": "门户管理中心",
                "web_path": "/portal_admin",
                "component_name": "portalAdmin",
                "component": "/portalAdmin/index",
                "visible": True,
                "cache": False,
                "is_affix": False,
                "is_iframe": False,
                "link_url": "",
                "icon": "Platform",
            }
        ]
    elif path == "portal/pages/ensure-draft/":
        data = {
            "draft": {
                "id": 1,
                "name": "研发门户首页",
                "code": "home",
                "layout_mode": "slot",
                "layout_config": {
                    "slots": [
                        {"flag": "left", "size": "25%"},
                        {"flag": "center", "size": "50%"},
                        {"flag": "right", "size": "25%"},
                    ]
                },
                "version": "draft-v3",
                "status": 1,
            },
            "draft_version": "draft-v3",
            "published_version": "v2",
        }
    elif path == "portal/home/":
        data = {"page": {"version": "v2"}}
    elif path == "portal/widget-types/":
        data = [
            {"id": 1, "name": "应用快捷入口", "code": "sso-app-grid", "category": "nav", "description": "系统入口", "status": 1, "allow_user_add": True, "is_builtin": True, "config_schema": {}},
            {"id": 2, "name": "通知列表", "code": "article-list", "category": "info", "description": "展示通知", "status": 1, "allow_user_add": False, "is_builtin": True, "config_schema": {}},
            {"id": 3, "name": "研发数据看板", "code": "bi-report-list", "category": "data", "description": "展示报表", "status": 0, "allow_user_add": False, "is_builtin": False, "config_schema": {}},
        ]
    elif path == "portal/widget-instances/":
        data = [
            {"id": 11, "page": 1, "title": "常用系统", "widget_type": 1, "widget_type_name": "应用快捷入口", "slot": "left", "sort": 1, "scope_type": 3, "status": 1, "config": {}},
            {"id": 12, "page": 1, "title": "最新通知", "widget_type": 2, "widget_type_name": "通知列表", "slot": "center", "sort": 1, "scope_type": 3, "status": 1, "config": {}},
        ]
    elif path == "page_guide/tours/active/":
        data = None
    elif path.startswith("portal/"):
        data = {}
    elif path.startswith("system/"):
        data = []
    else:
        return route.continue_()
    route.fulfill(status=200, content_type="application/json", body=json.dumps(api_payload(data), ensure_ascii=False))


def run():
    output_dir = Path("qa-artifacts")
    output_dir.mkdir(exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        context.add_cookies([{"name": "token", "value": "qa-token", "url": ROOT}])
        context.add_init_script(
            "window.sessionStorage.setItem('userInfo', JSON.stringify({id:1,name:'qa-admin',roles:['admin'],is_superuser:true}));"
        )
        page = context.new_page()
        console_errors = []
        page.on("console", lambda message: console_errors.append(message.text) if message.type == "error" else None)
        page.route("**/api/**", mock_response)
        page.goto(f"{ROOT}/#/portal_admin", wait_until="networkidle")
        page.wait_for_timeout(1200)
        page.screenshot(path=str(output_dir / "portal-admin-wide.png"), full_page=True)
        wide = {
            "url": page.url,
            "scroll_width": page.evaluate("document.documentElement.scrollWidth"),
            "client_width": page.evaluate("document.documentElement.clientWidth"),
            "component_count_text": page.locator(".portal-admin__section-count").nth(1).inner_text() if page.locator(".portal-admin__section-count").count() > 1 else "",
            "has_overview": page.locator(".portal-admin__overview").count() == 1,
        }

        page.get_by_role("tab", name="组件库").click()
        page.wait_for_timeout(300)
        type_filter = page.locator(".portal-admin__filters:visible .portal-admin__filter-control--keyword input")
        type_filter.fill("报表")
        page.wait_for_timeout(200)
        filtered_rows = page.locator(".portal-admin__table--types .el-table__body-wrapper tbody tr:visible").count()
        page.locator(".portal-admin__filters:visible .el-input__clear").click()
        page.wait_for_timeout(200)
        cleared_rows = page.locator(".portal-admin__table--types .el-table__body-wrapper tbody tr:visible").count()
        page.get_by_role("button", name="设计 Schema").first.click()
        page.wait_for_timeout(300)
        schema_dialog = page.locator(".portal-admin__dialog--schema.el-dialog:visible")
        dialog_box = schema_dialog.bounding_box()
        dialog_body = schema_dialog.locator(".el-dialog__body")
        component_library = {
            "filtered_rows_for_report": filtered_rows,
            "rows_after_clear": cleared_rows,
            "schema_dialog_width": round(dialog_box["width"]) if dialog_box else 0,
            "schema_body_scroll_height": round(dialog_body.evaluate("node => node.scrollHeight")) if dialog_body.count() else 0,
        }

        page.set_viewport_size({"width": 600, "height": 900})
        page.wait_for_timeout(400)
        page.screenshot(path=str(output_dir / "portal-admin-narrow.png"), full_page=True)
        narrow_dialog = page.locator(".portal-admin__dialog--schema.el-dialog:visible").bounding_box()
        dialog_within_viewport = bool(
            narrow_dialog
            and narrow_dialog["x"] >= 0
            and narrow_dialog["y"] >= 0
            and narrow_dialog["x"] + narrow_dialog["width"] <= 600
            and narrow_dialog["y"] + narrow_dialog["height"] <= 900
        )
        narrow = {
            "scroll_width": page.evaluate("document.documentElement.scrollWidth"),
            "client_width": page.evaluate("document.documentElement.clientWidth"),
            "dialog_within_viewport": dialog_within_viewport,
        }
        runtime_errors = [message for message in console_errors if "WebSocket connection" not in message]
        assert wide["scroll_width"] == wide["client_width"], wide
        assert narrow["scroll_width"] == narrow["client_width"], narrow
        assert component_library["filtered_rows_for_report"] == 1, component_library
        assert component_library["rows_after_clear"] == 3, component_library
        assert narrow["dialog_within_viewport"], narrow
        assert not runtime_errors, runtime_errors
        print({"wide": wide, "component_library": component_library, "narrow": narrow, "console_errors": console_errors})
        browser.close()


if __name__ == "__main__":
    run()
