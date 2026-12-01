"""智能助手入口、对话发送与流式事件回归。"""

import asyncio
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.async_api import async_playwright, expect

from qa_page_foundation import context_for


BASE = os.environ.get("DMS_QA_BASE_URL", "http://127.0.0.1:8081")
OUT = Path(__file__).resolve().parents[1] / "qa-artifacts" / "agent-assistant"


class AssistantFixtures:
    permissions = []

    async def handle(self, route):
        request = route.request
        if request.resource_type not in ("fetch", "xhr"):
            return await route.continue_()
        parsed = urlsplit(request.url)
        path = parsed.path.split("/api/", 1)[-1]

        if path == "system/user/user_info/":
            data = {"id": 1, "name": "对话测试用户", "roles": ["admin"], "is_superuser": True}
            return await route.fulfill(status=200, json={"code": 2000, "msg": "ok", "data": data})
        if path == "system/menu/web_router/":
            return await route.fulfill(status=200, json={"code": 2000, "msg": "ok", "data": []})
        if path == "system/menu_button/menu_button_all_permission/":
            return await route.fulfill(status=200, json={"code": 2000, "msg": "ok", "data": []})
        if path == "agent-runtime/assistant/" and request.method == "POST":
            data = {
                "run_id": "11111111-1111-1111-1111-111111111111",
                "session_id": "22222222-2222-2222-2222-222222222222",
                "scene": "portal.assistant",
                "title": "门户智能助手",
                "status": "completed",
                "route": {"code": "portal.assistant.v1", "version": "v1"},
                "provider": "internal-dms-readonly",
                "request_id": "portal-qa",
                "attempt": 1,
                "started_at": "2026-12-01T00:00:00Z",
                "completed_at": "2026-12-01T00:00:01Z",
                "deadline_at": None,
                "last_heartbeat_at": "2026-12-01T00:00:01Z",
                "termination_reason": "",
                "error_code": "",
                "result": {"answer": "你有 1 条待办，来自门户流程中心。", "intent": "task_center", "cards": [{"kind": "task", "id": 7, "title": "审批耗材采购申请", "source": "流程中心", "status_label": "待处理", "target": {"path": "/task-center", "query": {"status": "pending"}}}]},
            }
            return await route.fulfill(status=200, json={"code": 2000, "msg": "ok", "data": data})
        if path == "agent-runtime/runs/11111111-1111-1111-1111-111111111111/events/":
            query = parse_qs(parsed.query)
            assert query.get("stream") == ["1"], query
            payloads = [
                {"schema_version": "v1", "event_id": "e1", "run_id": "11111111-1111-1111-1111-111111111111", "seq": 1, "event_type": "run.running", "status": "running", "occurred_at": "2026-12-01T00:00:00Z", "payload": {}},
                {"schema_version": "v1", "event_id": "e2", "run_id": "11111111-1111-1111-1111-111111111111", "seq": 2, "event_type": "output.delta", "status": "running", "occurred_at": "2026-12-01T00:00:00Z", "payload": {"text": "你有 1 条待办，来自门户流程中心。"}},
                {"schema_version": "v1", "event_id": "e3", "run_id": "11111111-1111-1111-1111-111111111111", "seq": 3, "event_type": "run.completed", "status": "completed", "occurred_at": "2026-12-01T00:00:01Z", "payload": {}},
            ]
            body = "".join(f"id: {event['seq']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n" for event in payloads)
            return await route.fulfill(status=200, headers={"Content-Type": "text/event-stream"}, body=body)
        if path == "agent-runtime/runs/11111111-1111-1111-1111-111111111111/" and request.method == "GET":
            data = {"status": "completed", "result": {"answer": "你有 1 条待办，来自门户流程中心。", "intent": "task_center", "cards": [{"kind": "task", "id": 7, "title": "审批耗材采购申请", "source": "流程中心", "status_label": "待处理", "target": {"path": "/task-center", "query": {"status": "pending"}}}]}}
            return await route.fulfill(status=200, json={"code": 2000, "msg": "ok", "data": data})
        return await route.fulfill(status=200, json={"code": 2000, "msg": "ok", "data": {}})


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        fixtures = AssistantFixtures()
        context = await context_for(browser, fixtures)
        page = await context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        await page.goto(f"{BASE}/#/agent-assistant", wait_until="networkidle")
        await expect(page.get_by_role("heading", name="智能助手", exact=True)).to_be_visible()
        await expect(page.get_by_text("任务中心", exact=True)).to_be_visible()
        await page.get_by_role("button", name="我有哪些待办？", exact=True).click()
        await expect(page.get_by_text("你有 1 条待办，来自门户流程中心。", exact=True)).to_be_visible(timeout=10000)
        await expect(page.get_by_text("审批耗材采购申请", exact=True)).to_be_visible()
        await expect(page.get_by_text("已完成", exact=True).first).to_be_visible()
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.screenshot(path=OUT / "agent-assistant-mobile.png", full_page=True)
        widths = await page.evaluate("({content: document.documentElement.scrollWidth, viewport: document.documentElement.clientWidth})")
        assert widths["content"] == widths["viewport"], widths
        assert not errors, errors
        await context.close()
        await browser.close()
    print("智能助手浏览器回归通过")


if __name__ == "__main__":
    asyncio.run(main())
