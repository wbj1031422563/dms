#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
第三方 Cookie / iframe 嵌入测试（OA 免密跳转「方案二 隐藏 iframe」验证用）

作用
----
1. GET /start —— 服务器代取一张新 ssoToken（测试环境，模拟 DMS 后端），返回测试页。
   测试页流程：iframe ① 加载 OA wui 建会话 → ② 加载 ssoapp.jsp 出票
   （url 指向本服务器的 /sink）
2. GET /sink —— 若会话种进浏览器且出票成功，OA 会把 iframe 跳到这里。
   服务器收到 ticket 即打印「✅ 第三方 Cookie 未被拦截」。

用法
----
    python ticket_sink.py            # 默认 127.0.0.1:8126
    浏览器打开 http://127.0.0.1:8126/start

判定
----
- 服务器日志出现 /sink … ticket=…        → 机制可行 ✅
  再查浏览器 DevTools → Console 有没有「Refused to display … in a frame」：
    有 → OA 拒绝被嵌（显示层被拦）→ 方案二需 OA 放开 frame 限制，或回退方案一/三
- iframe 停在「获取OA用户信息失败」        → 第三方 Cookie 被浏览器拦截
  → 回退方案一（可见跳转）
- 整个顶层页面被 OA 顶掉（frame-busting）  → OA 不允许被嵌，同上回退

[!] 仅测试环境。浏览器再开「阻止第三方 Cookie」模式跑一遍，对比失败表现。
"""

import os
import sys
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

for _s in (sys.stdout, sys.stderr):
    try:
        if _s.encoding and _s.encoding.lower().replace("-", "") != "utf8":
            _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

LOGFILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ticket_sink.log")


def logline(s):
    """同时写终端和日志文件（后台运行时靠文件看结果）。"""
    line = f"[{time.strftime('%H:%M:%S')}] {s}"
    print(line, flush=True)
    try:
        with open(LOGFILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass

OA = "http://10.3.61.223:8080"
TOKEN_APPID = "a8c03241-a4e8-4afa-ae17-3bdec84dd4f1"
LOGINID = "zhuyongning"
TARGET_APPID = "ed4763ed"      # LOVOL_PMS（appid 仅透传，任意在册值均可）
PORT = 8126


def mint_token():
    url = f"{OA}/ssologin/getToken?appid={TOKEN_APPID}&loginid={LOGINID}"
    with urllib.request.urlopen(url, timeout=20) as r:
        return r.read().decode("utf-8").strip()


PAGE = """<!doctype html><meta charset="utf-8">
<title>OA iframe 第三方 Cookie 测试</title>
<style>
 body{{font:14px/1.6 sans-serif;margin:24px}}
 #f{{width:520px;height:300px;border:1px solid #888;background:#fff}}
 .log{{margin:12px 0;font-size:13px;color:#333}}
 .hint{{background:#fffbe6;border-left:3px solid #f0c000;padding:8px 12px;font-size:13px}}
</style>
<h3>OA iframe 第三方 Cookie / 嵌入测试（方案二验证）</h3>
<div>第①步 iframe 加载 OA wui 建会话；第②步 ssoapp.jsp 出票跳 /sink。观察下方 iframe 里的页面变化。</div>
<div class="log" id="log"></div>
<div class="hint">结论判断见终端日志（ticket_sink.py 的输出）与 DevTools Console。</div>
<iframe id="f"></iframe>
<script>
function log(s){{document.getElementById('log').innerHTML+=s+'<br>';}}
var tok='{tok}';
log('ssoToken: '+tok.slice(0,16)+'…（已由测试服务器现取，仅一次有效）');
var f=document.getElementById('f');
var step=0;
f.onload=function(){{
  if(step===0){{
    step=1;
    log('① wui 加载完成 → 开始 ② ssoapp.jsp 出票…');
    f.src='{oa}/weaverjn/sso/ssoapp.jsp?appid={appid}&url=http://127.0.0.1:{port}/sink';
  }} else if(step===1){{
    log('② 导航完成。若下方页面是「收到票据」绿色页 → 成功。');
  }}
}};
log('开始加载 wui（第①步）…');
f.src='{oa}/wui/index.html?ssoToken='+encodeURIComponent(tok)+'#/main';
</script>
"""


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        logline("  · " + (fmt % a))

    def _html(self, code, body):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/start":
            try:
                tok = mint_token()
            except Exception as e:
                return self._html(500, f"<meta charset=utf-8>取 ssoToken 失败：{e}")
            logline(f"★ /start：已代取 ssoToken（{tok[:16]}…），测试页下发")
            return self._html(200, PAGE.format(tok=tok, oa=OA,
                                               appid=TARGET_APPID, port=PORT))
        if u.path == "/sink":
            ticket = q.get("ticket", "")
            if ticket:
                logline("★ /sink 收到跳转：appid=%s ticket=%s" % (q.get("appid"), ticket))
                logline("✅ 第三方 Cookie 未被拦截，iframe 链路机械可行！")
                body = ("<h3 style='color:#0a7d28'>✅ 收到票据（本页由 OA 跳转而来）</h3>"
                        "<p>ticket = %s</p>"
                        "<p>说明：OA 会话已种进本浏览器（OA 域下），ssoapp.jsp 成功出票。</p>"
                        "<p>再去 DevTools → Console 看有无「Refused to display … in a frame」"
                        "—— 有则 OA 拒绝被嵌（仅显示层），需 OA 放开 frame 限制或回退方案一。</p>"
                        % ticket)
                return self._html(200, body)
            return self._html(400, "<h3>收到跳转但没带 ticket —— 异常</h3>")
        return self._html(404, "<meta charset=utf-8>没有这个路径。请打开 /start")


if __name__ == "__main__":
    print("=" * 70)
    print("  OA iframe 第三方 Cookie 测试服务")
    print("=" * 70)
    print(f"  监听: http://127.0.0.1:{PORT}")
    print(f"  请在浏览器打开: http://127.0.0.1:{PORT}/start")
    print(f"  会话账号: {LOGINID}（Token 认证，服务器代取，仅测试环境）")
    print(f"  目标 appid: {TARGET_APPID}（仅透传，可改）")
    print("=" * 70 + "\n")
    HTTPServer(("127.0.0.1", PORT), H).serve_forever()
