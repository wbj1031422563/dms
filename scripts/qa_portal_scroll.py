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
        data = {"id": 1, "name": "qa-admin", "roles": ["admin"], "is_superuser": True}
    elif path == "portal/home/":
        data = {
            "page": {
                "name": "研发门户首页",
                "code": "home",
                "version": "v2",
                "layoutConfig": {"slots": [{"flag": "right", "size": "100%"}]},
            },
            "widgets": [
                {
                    "id": 101,
                    "title": "工具软件",
                    "type": "tool-download-list",
                    "layout": {"slot": "right", "sort": 1},
                    "config": {"count": 20, "showVersion": True},
                    "chrome": {"toolbar": {"more": False, "refresh": False}, "showHeader": True},
                    "dataAdapter": "tool_software",
                }
            ],
        }
    elif path == "toolSoftwareManage/":
        data = [
            {"id": idx, "name": f"工具软件-{idx:02d}", "version": "1.0.0", "download_url": f"/download/{idx}"}
            for idx in range(1, 13)
        ]
    elif path.startswith("portal/") or path.startswith("system/"):
        data = {}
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
        page.goto(f"{ROOT}/#/portal-home", wait_until="networkidle")
        page.wait_for_selector(".tool-sw-home-scroll")
        page.wait_for_timeout(600)

        scroll = page.locator(".tool-sw-home-scroll")
        wrap = scroll.locator(".el-scrollbar__wrap")
        metrics = wrap.evaluate(
            "el => ({scrollHeight: el.scrollHeight, clientHeight: el.clientHeight, scrollTop: el.scrollTop, scrollWidth: el.scrollWidth, clientWidth: el.clientWidth})"
        )
        vertical_bar = scroll.locator(".el-scrollbar__bar.is-vertical")
        vertical_bar_visible = vertical_bar.evaluate(
            "el => getComputedStyle(el).display !== 'none' && getComputedStyle(el).opacity !== '0'"
        )
        page.screenshot(path=str(output_dir / "portal-home-scroll.png"), full_page=True)
        wrap.evaluate("el => { el.scrollTop = el.scrollHeight; }")
        page.wait_for_timeout(100)
        after_scroll = wrap.evaluate("el => ({scrollTop: el.scrollTop, scrollHeight: el.scrollHeight, clientHeight: el.clientHeight})")
        result = {
            "url": page.url,
            "tool_rows": page.locator(".tool-sw-home-item").count(),
            "scroll": metrics,
            "vertical_bar_visible": vertical_bar_visible,
            "after_scroll": after_scroll,
            "page_scroll_width": page.evaluate("document.documentElement.scrollWidth"),
            "page_client_width": page.evaluate("document.documentElement.clientWidth"),
            "console_errors": console_errors,
        }
        runtime_errors = [message for message in console_errors if "WebSocket connection" not in message]
        assert result["tool_rows"] == 12, result
        assert metrics["scrollHeight"] > metrics["clientHeight"], result
        assert result["vertical_bar_visible"], result
        assert after_scroll["scrollTop"] > 0, result
        assert result["page_scroll_width"] == result["page_client_width"], result
        assert not runtime_errors, runtime_errors
        print(result)
        browser.close()


if __name__ == "__main__":
    run()
