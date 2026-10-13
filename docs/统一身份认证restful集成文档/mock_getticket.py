#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
最小「异构系统 X」—— 用来把 OA 免密跳转这条路端到端跑通。

【它不是玩具，它就是 DMS 将来要实现的那个接口的最小样板】
OA 跳转异构系统的约定（见 docs/OA跳转异构功能.md）：
    OA 把浏览器跳到  {X的getticket地址}?appid=xxx&ticket=yyy
    X 拿到 ticket 后，用 appId + appSecret 换 accessToken，
    再拿 accessToken + ticket 换用户身份，然后放人进去。

本脚本把上面三件事做了，并把换到的身份直接显示在页面里。
**页面上显示出真实姓名 = 免密跳转成立。**

用法
----
    # 1) 起服务（appSecret 三种传法同 oa_jump_test.py）
    export OA_TARGET_APPSECRET=xxx
    python mock_getticket.py                 # 默认监听 8000

    # 2) 另开一个终端，拿浏览器用的地址
    python oa_jump_test.py --browser-url

    # 3) 按打印出来的提示，在【同一个浏览器】里依次打开两个地址

依赖：无（纯标准库）
"""

import argparse
import html
import json
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

for _s in (sys.stdout, sys.stderr):
    try:
        if _s.encoding and _s.encoding.lower().replace("-", "") != "utf8":
            _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
SECRET_FILE = os.path.join(HERE, ".oa_test_secret")


def load_local_secret():
    try:
        with open(SECRET_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if line:
                    return line
    except OSError:
        pass
    return ""


CFG = {
    "oa_base": "http://10.3.61.223:8080",
    "appid": "d36460ec",       # 本 mock 冒充的异构系统（测试环境 lovol-WMS）
    "appsecret": os.environ.get("OA_TARGET_APPSECRET", ""),
    "port": 8000,
}


def post_json(url, obj):
    data = json.dumps(obj).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


PAGE = """<!doctype html><meta charset="utf-8">
<title>{title}</title>
<style>
 body{{font:15px/1.7 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;
      max-width:760px;margin:48px auto;padding:0 20px;color:#222}}
 h1{{font-size:22px;margin:0 0 6px}} .ok{{color:#0a7d28}} .err{{color:#c0392b}}
 .sub{{color:#666;font-size:13px;margin-bottom:24px}}
 table{{border-collapse:collapse;width:100%;margin:16px 0}}
 td{{border:1px solid #e2e2e2;padding:8px 12px}} td:first-child{{width:150px;
      color:#666;background:#fafafa;font-family:ui-monospace,Consolas,monospace}}
 pre{{background:#f6f8fa;padding:12px;border-radius:6px;overflow:auto;font-size:13px}}
 .hint{{background:#fffbe6;border-left:3px solid #f0c000;padding:10px 14px;
      font-size:13px;margin:16px 0}}
 code{{background:#f0f0f0;padding:1px 5px;border-radius:3px}}
</style>
<h1 class="{cls}">{title}</h1>
<div class="sub">{sub}</div>
{body}
"""


def render(title, sub="", body="", cls="ok"):
    return PAGE.format(title=html.escape(title), sub=sub, body=body, cls=cls).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "mock-getticket/1.0"

    def log_message(self, fmt, *a):
        sys.stdout.write(f"  · {self.address_string()} {fmt % a}\n")
        sys.stdout.flush()

    def _send(self, code, payload):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}

        if u.path == "/getticket":
            return self.handle_getticket(q)
        if u.path in ("/", "/index.html"):
            return self.handle_home()
        self._send(404, render("404", f"没有这个路径：{html.escape(u.path)}",
                               cls="err"))

    # ★ 整个文件的核心，就这一段
    def handle_getticket(self, q):
        appid = q.get("appid") or CFG["appid"]
        ticket = q.get("ticket")

        print(f"\n  ★ 收到 OA 跳转：appid={appid} ticket={ticket}")

        if not ticket:
            return self._send(400, render(
                "没收到 ticket",
                "OA 跳转过来时 URL 里应该带 ?ticket=…，这次没有。",
                "<div class='hint'>请确认是经 <code>ssoapp.jsp</code> 跳过来的，"
                "而不是直接访问本页。</div>", cls="err"))

        if not CFG["appsecret"]:
            return self._send(500, render(
                "缺 appSecret，换不了身份",
                "本服务需要它才能调 OA 的 /getAccessToken。",
                "<div class='hint'>设置环境变量后重启：<br>"
                "<code>export OA_TARGET_APPSECRET=xxx</code></div>", cls="err"))

        # 第 1 步：appId + appSecret → accessToken
        try:
            r1 = post_json(f"{CFG['oa_base']}/getAccessToken",
                           {"appId": appid, "appSecret": CFG["appsecret"]})
        except Exception as e:
            return self._send(502, render("连不上 OA", html.escape(str(e)),
                                          f"<pre>{html.escape(CFG['oa_base'])}</pre>", cls="err"))
        if str(r1.get("code")) != "200":
            return self._send(502, render("getAccessToken 失败", "OA 拒绝了应用凭据。",
                                          f"<pre>{html.escape(json.dumps(r1, ensure_ascii=False, indent=2))}</pre>",
                                          cls="err"))
        access_token = r1.get("accessToken")
        print(f"  ├─ accessToken = {access_token}")

        # 第 2 步：accessToken + ticket → 用户身份
        try:
            r2 = post_json(f"{CFG['oa_base']}/getTicketInfo",
                           {"accessToken": access_token, "ticket": ticket})
        except Exception as e:
            return self._send(502, render("连不上 OA", html.escape(str(e)), cls="err"))
        if str(r2.get("code")) != "200":
            return self._send(401, render(
                "票据无效", "OA 不认这张 ticket（可能已过期，或已被用过）。",
                f"<pre>{html.escape(json.dumps(r2, ensure_ascii=False, indent=2))}</pre>",
                cls="err"))

        real = r2.get("realName") or r2.get("userName") or "?"
        print(f"  └─ 身份 = {real} ({r2.get('userName')})  ★ 免密跳转成立\n")

        rows = "".join(
            f"<tr><td>{html.escape(k)}</td><td>{html.escape(repr(v))}</td></tr>"
            for k, v in r2.items() if k != "code"
        )
        self._send(200, render(
            f"免密进来了：{real}",
            "本页是模拟的异构系统。真实系统在这里应当已经建好自己的会话、"
            "把用户放进去 —— 本 mock 只把换到的身份显示出来作证。",
            f"<table>{rows}</table>"
            "<div class='hint'>页面上能看到真实姓名，说明 "
            "<b>OA → 目标系统</b> 这一跳是通的。<br>"
            "换到真实系统时，把上面的 <code>realName/workNo</code> 映射到你自己的用户表即可。</div>"))

    def handle_home(self):
        base = f"http://localhost:{CFG['port']}"
        self._send(200, render(
            "模拟异构系统 X 已就绪",
            "这是 mock 的首页，说明服务活着。真正的测试是从 OA 跳过来。",
            f"<p>本服务冒充的应用：<code>appid={html.escape(CFG['appid'])}</code></p>"
            f"<p>接收票据的地址：<code>{base}/getticket</code></p>"
            "<div class='hint'><b>下一步</b><br>"
            "另开一个终端跑 <code>python oa_jump_test.py --browser-url</code>，"
            "按打印出来的提示操作。</div>"))


def main():
    p = argparse.ArgumentParser(description="最小异构系统 X —— 验证 OA 免密跳转")
    p.add_argument("--oa-base", default=CFG["oa_base"])
    p.add_argument("--appid", default=CFG["appid"])
    p.add_argument("--appsecret", default="")
    p.add_argument("--port", type=int, default=CFG["port"])
    a = p.parse_args()

    CFG.update(oa_base=a.oa_base, appid=a.appid, port=a.port)
    CFG["appsecret"] = a.appsecret or CFG["appsecret"] or load_local_secret()

    print("=" * 70)
    print("  模拟异构系统 X")
    print("=" * 70)
    print(f"  监听          : http://localhost:{CFG['port']}")
    print(f"  冒充的 appid  : {CFG['appid']}")
    print(f"  对接的 OA     : {CFG['oa_base']}")
    print(f"  appSecret     : {'已提供（%d 位）' % len(CFG['appsecret']) if CFG['appsecret'] else '✗ 未提供 —— 跳过来会报错'}")
    print("\n  浏览器里打开 http://localhost:%d/ 看下一步提示\n" % CFG["port"])
    print("=" * 70 + "\n")

    HTTPServer(("0.0.0.0", CFG["port"]), Handler).serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已停止")
