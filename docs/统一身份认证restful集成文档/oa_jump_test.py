#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
潍柴雷沃泛微 OA —— 「OA 跳转异构系统」端到端测试脚本

对应文档：docs/OA跳转异构功能.md
配套工具：OA接口测试.postman_collection.json（本脚本是它的可批处理版本）

它做什么
--------
把 OA → 异构系统 这条链按顺序跑一遍，逐步打印结果，卡在哪一步一眼可见：

    ① 取 ssoToken          GET  /ssologin/getToken
    ② 建 OA 会话           GET  /wui/index.html?ssoToken=...
    ③ 取 ticket            GET  /weaverjn/sso/ssoapp.jsp?appid=&url=
    ④ ticket → 用户身份    POST /getAccessToken + /getTicketInfo
    ⑤ 【可选】真实跳到 X    GET  {X的getticket}?appid=&ticket=...

    ①②③ 是 OA 侧；④ 是【代替 X】验证票据有效；⑤ 才是真的跳进 X。

用法
----
    python oa_jump_test.py                    # 跑 ①~④，不需要目标系统配合
    python oa_jump_test.py --getticket https://wms.xxx.com/getticket   # 加测 ⑤
    python oa_jump_test.py --loginid 11016165 # 换个人测
    python oa_jump_test.py --help

依赖
----
    pip install requests

appSecret
---------
本文件【不含】任何 appSecret。需要时用环境变量或参数传：
    export OA_TARGET_APPSECRET=xxx
    python oa_jump_test.py --target-appsecret xxx
实测 OA 并不校验 appSecret（IP 白名单才是唯一防线），留空照样跑通。

[!] 仅用于 OA 测试环境。不要对生产 OA 刷 getToken。
"""

import argparse
import os
import re
import sys
from urllib.parse import quote, unquote

try:
    import requests
except ImportError:
    sys.exit("缺少依赖：请先执行  pip install requests")

# Windows 下 stdout 被重定向/管道时用的是系统 locale（GBK），emoji 会直接崩。
# 强制 UTF-8，崩不了；errors=replace 保证再离谱的终端也只是显示成问号。
for _s in (sys.stdout, sys.stderr):
    try:
        if _s.encoding and _s.encoding.lower().replace("-", "") != "utf8":
            _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# ─────────────────────────── 默认配置 ───────────────────────────
# 全部可用命令行参数覆盖，不必改文件
#
# ⚠️ 只放【测试环境】(10.3.61.223:8080) 的非敏感值。
#    appid 是「应用标识」，本来就由 OA 管理员交给第三方（见 Token 认证文档 §2.2），
#    写在这里没问题；**appSecret 一律不写进文件**，见下面 target_appsecret。

CONFIG = {
    # ── OA 测试环境 ──
    "base_url": "http://10.3.61.223:8080",

    # ── 发起方：DMS 在 OA 的 Token 应用（用于 ①② 建会话）──
    "appid": "a8c03241-a4e8-4afa-ae17-3bdec84dd4f1",
    # 账号映射规则对应的字段值（本测试应用实测为「OA 账号」）
    "loginid": "10114463",

    # ── 目标系统 X 在 OA 的凭据（用于 ③④）──
    "target_appid": "d36460ec",        # 已知 = 测试环境 lovol-WMS。appid 非机密，可入库
    # ★ appSecret 不落盘。三种传法，任选其一：
    #     1) export OA_TARGET_APPSECRET=xxx
    #     2) python oa_jump_test.py --target-appsecret xxx
    #     3) 在脚本同目录建 .oa_test_secret，里面只写一行密钥（已 gitignore）
    #   缺了它步骤 ④ 会被跳过 —— /getAccessToken 实测【必填且校验】
    #   （空 → code -4「appSecret必填」，填错 → code -6「appSecret错误」）
    "target_appsecret": os.environ.get("OA_TARGET_APPSECRET", ""),

    # ── ★ 目标系统 X 的 getticket 地址（缺它只能跑到 ④）──
    "target_getticket": "",            # 例: https://wms.xxx.com/getticket

    # ── ③ 的 url 落点。没有 X 时用这个假地址，只为看 ticket 长什么样 ──
    "probe_url": "https://example.com/getticket",
}

TIMEOUT = 20

# 本地密钥文件（只写一行 appSecret）。已 gitignore，绝不会进库。
SECRET_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".oa_test_secret")


def load_local_secret():
    """从 .oa_test_secret 读密钥；容忍 # 注释和行尾空白。没有就返回空串。"""
    try:
        with open(SECRET_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if line:
                    return line
    except OSError:
        pass
    return ""

# ssoapp.jsp 用 JS 跳转，不是 HTTP 302 —— Postman/curl 不会执行 JS，必须自己解析
JS_REDIRECT_RE = re.compile(r"""window\.location\.href\s*=\s*["']([^"']+)["']""")


# ─────────────────────────── 输出辅助 ───────────────────────────
class C:
    """ANSI 颜色。重定向到文件、或设了 NO_COLOR 时自动关掉，免得日志里全是转义符。"""
    _on = sys.stdout.isatty() and not os.environ.get("NO_COLOR")

    G = "\033[32m" if _on else ""   # 绿
    R = "\033[31m" if _on else ""   # 红
    Y = "\033[33m" if _on else ""   # 黄
    B = "\033[36m" if _on else ""   # 青
    D = "\033[90m" if _on else ""   # 灰
    X = "\033[0m" if _on else ""    # 重置


def head(n, title):
    print(f"\n{C.B}{'─' * 70}{C.X}")
    print(f"{C.B}  步骤 {n}  {title}{C.X}")
    print(f"{C.B}{'─' * 70}{C.X}")


def ok(msg):
    print(f"  {C.G}✅ {msg}{C.X}")


def bad(msg):
    print(f"  {C.R}❌ {msg}{C.X}")


def warn(msg):
    print(f"  {C.Y}⚠️  {msg}{C.X}")


def info(msg):
    print(f"     {C.D}{msg}{C.X}")


def qs_get(url, key):
    """从一个 URL 里取查询参数（不依赖 urlparse，兼容 JS 里拼出来的串）。"""
    m = re.search(rf"[?&]{re.escape(key)}=([^&#]+)", url or "")
    return unquote(m.group(1)) if m else None


# ─────────────────────────── 各步骤 ───────────────────────────
class Runner:
    def __init__(self, cfg):
        self.c = cfg
        self.sess = requests.Session()
        self.sess.headers["User-Agent"] = "oa-jump-test/1.0"
        self.sso_token = None
        self.ticket = None
        self.access_token = None
        self.redirect_url = None
        self.record = []          # [(步骤名, True/False/None)]  None=跳过

    def _mark(self, name, state):
        self.record.append((name, state))

    # ① ─────────────────────────────────────────────
    def step1_get_token(self):
        head(1, "取 ssoToken（验证 Token 认证已开启 + appid/loginid 正确）")
        url = f"{self.c['base_url']}/ssologin/getToken"
        info(f"GET {url}?appid={self.c['appid']}&loginid={self.c['loginid']}")
        try:
            r = self.sess.get(
                url,
                params={"appid": self.c["appid"], "loginid": self.c["loginid"]},
                timeout=TIMEOUT,
            )
        except Exception as e:
            bad(f"请求失败：{e}")
            self._mark("① 取 ssoToken", False)
            return False

        text = (r.text or "").strip()
        if "失败" in text or not text:
            bad(f"OA 返回：{text or '(空)'}")
            if "未启用" in text:
                info("→ 该 OA 未开启 Token 认证（【集成中心】→【统一认证中心】→【认证服务管理】→【Token认证】）")
            elif "未注册" in text:
                info("→ appid 未在 OA 注册，或填错了")
            elif "找不到相关人员" in text:
                info("→ loginid 不存在，或「账号映射规则」字段没对上")
            self._mark("① 取 ssoToken", False)
            return False

        self.sso_token = text
        ok(f"拿到 ssoToken（{len(text)} 位）：{text[:24]}…")
        self._mark("① 取 ssoToken", True)
        return True

    # ② ─────────────────────────────────────────────
    def step2_establish_session(self):
        head(2, "建立 OA 会话（★ 硬前提，跳过这步 ③ 必失败）")
        # ssoToken 必须拼在 # 之前 —— # 后面的内容不会发给服务器
        url = f"{self.c['base_url']}/wui/index.html"
        info(f"GET {url}?ssoToken=…")
        try:
            r = self.sess.get(url, params={"ssoToken": self.sso_token}, timeout=TIMEOUT)
        except Exception as e:
            bad(f"请求失败：{e}")
            self._mark("② 建立 OA 会话", False)
            return False

        jar = {c.name: c.value for c in self.sess.cookies}
        info(f"HTTP {r.status_code}，会话 cookie：{', '.join(jar) or '(无)'}")

        if "loginidweaver" not in jar:
            bad("没有拿到 loginidweaver 会话 cookie —— 会话没建立起来")
            info("→ 常见原因：ssoToken 被用过（仅一次有效）、或拼在了 # 之后")
            self._mark("② 建立 OA 会话", False)
            return False

        ok(f"会话已建立（loginidweaver={jar['loginidweaver'][:12]}…）")
        self._mark("② 建立 OA 会话", True)
        return True

    # ③ ─────────────────────────────────────────────
    def step3_mint_ticket(self):
        head(3, "取 ticket（★ 原 T1 未验证项 —— 确认可程序化触发，无需人工点击）")
        # 没给 X 的 getticket 时，url 指向一个假地址，只为看 ticket
        landing = self.c["target_getticket"] or self.c["probe_url"]
        url = f"{self.c['base_url']}/weaverjn/sso/ssoapp.jsp"
        info(f"GET {url}?appid={self.c['target_appid']}&url={landing}")
        try:
            r = self.sess.get(
                url,
                params={"appid": self.c["target_appid"], "url": landing},
                timeout=TIMEOUT,
            )
        except Exception as e:
            bad(f"请求失败：{e}")
            self._mark("③ 取 ticket", False)
            return False

        body = r.text or ""

        if "获取OA用户信息失败" in body:
            bad("OA 返回「获取OA用户信息失败」—— 没有 OA 会话")
            info("→ 说明 ssoapp.jsp 以 OA 会话为硬前提，必须先做步骤 ②")
            self._mark("③ 取 ticket", False)
            return False

        m = JS_REDIRECT_RE.search(body)
        if m:
            self.redirect_url = m.group(1)
            self.ticket = qs_get(self.redirect_url, "ticket")
            ok("拿到 JS 跳转（★ 不需要人工点击，T1 成立）")
            info(f"跳转目标：{self.redirect_url}")
            if self.ticket:
                ok(f"ticket = {self.ticket}")
            else:
                bad("跳转 URL 里没有 ticket 参数")
                self._mark("③ 取 ticket", False)
                return False
        elif "ticket=" in body:
            # 兜底：某些版本可能直接 302
            self.ticket = qs_get(body, "ticket")
            warn("未见 JS 跳转，但从响应里抠到了 ticket（可能是 302 版本）")
            info(f"ticket = {self.ticket}")
        else:
            bad("响应里既没有 JS 跳转也没有 ticket")
            info(f"HTTP {r.status_code}，响应体前 300 字：")
            info(body[:300].replace("\n", " "))
            info("→ 可能 appid 无效、或 OA 未配置该异构系统")
            self._mark("③ 取 ticket", False)
            return False

        self._mark("③ 取 ticket", True)
        return True

    # ④ ─────────────────────────────────────────────
    def step4_ticket_to_identity(self):
        head(4, "ticket → 用户身份（【代替 X】验证票据有效，不等于 X 会正常工作）")

        if not self.c["target_appsecret"]:
            # 缺输入 ≠ 测试失败，所以标「跳过」而不是「失败」
            warn("未提供 target_appsecret，步骤 ④ 无法执行")
            info("/getAccessToken 实测【必填且校验】appSecret：")
            info("  空    → {'code': '-4', 'message': 'appSecret必填'}")
            info("  填错  → {'code': '-6', 'message': 'appSecret错误'}")
            info("三种传法任选：")
            info("  1) export OA_TARGET_APPSECRET=xxx")
            info("  2) python oa_jump_test.py --target-appsecret xxx")
            info(f"  3) 建 {os.path.basename(SECRET_FILE)}（同目录，已 gitignore），只写一行密钥")
            self._mark("④ 换用户身份", None)
            return None

        api = f"{self.c['base_url']}/getAccessToken"
        info(f"POST {api}")
        try:
            r = self.sess.post(
                api,
                json={
                    "appId": self.c["target_appid"],
                    "appSecret": self.c["target_appsecret"],
                },
                timeout=TIMEOUT,
            )
            j = r.json()
        except Exception as e:
            bad(f"请求失败：{e}")
            self._mark("④ 换用户身份", False)
            return False

        if str(j.get("code")) != "200":
            bad(f"getAccessToken 失败：{j}")
            self._mark("④ 换用户身份", False)
            return False

        self.access_token = j.get("accessToken")
        ok(f"accessToken = {self.access_token}")

        api2 = f"{self.c['base_url']}/getTicketInfo"
        info(f"POST {api2}")
        try:
            r2 = self.sess.post(
                api2,
                json={"accessToken": self.access_token, "ticket": self.ticket},
                timeout=TIMEOUT,
            )
            j2 = r2.json()
        except Exception as e:
            bad(f"请求失败：{e}")
            self._mark("④ 换用户身份", False)
            return False

        if str(j2.get("code")) != "200":
            bad(f"getTicketInfo 失败：{j2}")
            self._mark("④ 换用户身份", False)
            return False

        ok("换出用户身份：")
        for k in ("userName", "realName", "workNo", "ssoId", "avatar"):
            if k in j2:
                v = j2[k]
                mark = f"{C.Y}  ← 空，注意{C.X}" if v == "" else ""
                info(f"{k} = {v!r}{mark}")
        if not j2.get("workNo"):
            warn("workNo 为空 —— 若目标系统按【工号】匹配用户，会匹配不上")
        self.identity = j2
        self._mark("④ 换用户身份", True)
        return True

    # ⑤ ─────────────────────────────────────────────
    def step5_real_jump(self):
        if not self.c["target_getticket"]:
            head(5, "真实跳到 X —— 已跳过")
            warn("未提供 --getticket，跳过")
            info("需要：目标系统 X 接收 ticket 的地址（即 OA 里配的 url 参数）")
            self._mark("⑤ 真实跳到 X", None)
            return None

        head(5, "真实跳到 X（这一步才是「用户免密进入 X」）")
        # 重新取一张票：④ 已用过，虽然实测可复用，但真实场景是「一票一跳」
        if not self._remint():
            self._mark("⑤ 真实跳到 X", False)
            return False

        url = self.c["target_getticket"]
        info(f"GET {url}?appid={self.c['target_appid']}&ticket={self.ticket}")
        try:
            r = self.sess.get(
                url,
                params={"appid": self.c["target_appid"], "ticket": self.ticket},
                timeout=TIMEOUT,
                allow_redirects=True,
            )
        except Exception as e:
            bad(f"请求失败：{e}")
            info("→ X 的地址不可达（网络不通 / 域名解析失败 / 服务未启动）")
            self._mark("⑤ 真实跳到 X", False)
            return False

        info(f"HTTP {r.status_code}")
        info(f"最终落地：{r.url}")

        new_cookies = [
            ck.name for ck in self.sess.cookies
            if ck.domain and ck.domain.strip(".") not in self.c["base_url"]
        ]
        if new_cookies:
            ok(f"X 域下种下了会话 cookie：{', '.join(new_cookies)}")
        else:
            warn("没有看到 X 域下的新 cookie")

        if re.search(r"login|signin|sso/error|unauthor", r.url, re.I):
            bad("最终落在了登录页 —— X 没有接受这张票")
            info("→ 排查方向：X 是否已接 OA、appId/appSecret 是否配对、ticket 是否被消费过")
            self._mark("⑤ 真实跳到 X", False)
            return False

        ok("没有落到登录页（需人工在浏览器里最终确认）")
        warn("脚本只能走到这里 —— 真正的「是否免密进入」请用浏览器无痕窗口复核")
        self._mark("⑤ 真实跳到 X", True)
        return True

    def _remint(self):
        """重新走一遍 ②③ 拿一张新票。"""
        try:
            t = self.sess.get(
                f"{self.c['base_url']}/ssologin/getToken",
                params={"appid": self.c["appid"], "loginid": self.c["loginid"]},
                timeout=TIMEOUT,
            ).text.strip()
            self.sess.get(
                f"{self.c['base_url']}/wui/index.html",
                params={"ssoToken": t},
                timeout=TIMEOUT,
            )
            body = self.sess.get(
                f"{self.c['base_url']}/weaverjn/sso/ssoapp.jsp",
                params={"appid": self.c["target_appid"], "url": self.c["target_getticket"]},
                timeout=TIMEOUT,
            ).text
            m = JS_REDIRECT_RE.search(body)
            self.ticket = qs_get(m.group(1), "ticket") if m else None
            self.redirect_url = m.group(1) if m else None
            return bool(self.ticket)
        except Exception as e:
            bad(f"重新取票失败：{e}")
            return False

    # 汇总 ───────────────────────────────────────────
    def summary(self):
        print(f"\n{C.B}{'═' * 70}{C.X}")
        print(f"{C.B}  测试汇总{C.X}")
        print(f"{C.B}{'═' * 70}{C.X}")
        for name, state in self.record:
            if state is True:
                print(f"  {C.G}✅ 通过{C.X}  {name}")
            elif state is False:
                print(f"  {C.R}❌ 失败{C.X}  {name}")
            else:
                print(f"  {C.Y}⏭️  跳过{C.X}  {name}")

        print()
        oa_rows = [(n, s) for n, s in self.record if n[0] in "①②③④"]
        oa_failed = [n for n, s in oa_rows if s is False]
        oa_skipped = [n for n, s in oa_rows if s is None]

        if not oa_failed and not oa_skipped:
            print(f"  {C.G}OA 侧链路（①→④）全部通过。{C.X}")
            print("  → 这证明 OA 能正确签发票据并交付出用户身份。")
            print("  → 但【不能】据此断定目标系统 X 会正常工作 —— 那由 X 自己的实现决定。")
        elif not oa_failed:
            print(f"  {C.G}OA 侧已知步骤全部通过{C.X}，但有 {len(oa_skipped)} 步因缺输入没跑：")
            for n in oa_skipped:
                print(f"       {C.Y}⏭️  {n}{C.X}")

        if any(n[0] == "⑤" and s is None for n, s in self.record):
            print(f"  {C.Y}要测「用户真的免密进入 X」，请补上目标系统的 getticket 地址：{C.X}")
            print("     python oa_jump_test.py --getticket https://<X的域名>/getticket")
        print()


def print_browser_urls(cfg):
    """打印两个「粘进浏览器」的地址，用于配合 mock_getticket.py 做真实浏览器验证。

    脚本自己 GET 只能证明「X 的接口能被程序调到」；
    真正的「用户点一下就进去了」必须让浏览器走一遍跳转。
    """
    print()
    print("=" * 70)
    print("  浏览器验证模式")
    print("=" * 70)

    try:
        tok = requests.get(
            f"{cfg['base_url']}/ssologin/getToken",
            params={"appid": cfg["appid"], "loginid": cfg["loginid"]},
            timeout=TIMEOUT,
        ).text.strip()
    except Exception as e:
        bad(f"取 ssoToken 失败：{e}")
        return

    if "失败" in tok or len(tok) < 20:
        bad(f"取 ssoToken 失败：{tok}")
        return

    landing = cfg["target_getticket"] or "http://localhost:8000/getticket"
    url1 = f"{cfg['base_url']}/wui/index.html?ssoToken={tok}#/main"
    url2 = (
        f"{cfg['base_url']}/weaverjn/sso/ssoapp.jsp"
        f"?appid={cfg['target_appid']}&url={quote(landing, safe='')}"
    )

    ok("已取到一张【未使用】的 ssoToken（脚本没消费它，留给浏览器）")
    print()
    print(f"  {C.Y}⚠️  全程用【无痕窗口】，且两个地址必须在【同一个】浏览器里打开{C.X}")
    print(f"  {C.Y}    —— 浏览器残留的会话会让你误判成功{C.X}")
    print()
    print(f"  ① 先打开这个（给浏览器建立 OA 会话）：")
    print(f"     {C.B}{url1}{C.X}")
    print()
    print(f"  ② 等服务端就绪后，再打开这个（OA 会把你跳到目标系统）：")
    print(f"     {C.B}{url2}{C.X}")
    print()
    info(f"目标落地地址：{landing}")
    if not cfg["target_getticket"]:
        info("(未指定 --getticket，默认指向本机 8000 端口的 mock_getticket.py)")
    print()
    print(f"  {C.G}判断标准：第 ② 步打开后，页面上出现【真实姓名】= 免密跳转成立。{C.X}")
    print(f"  {C.D}ssoToken 仅一次有效，别刷新第 ① 步；第 ② 步复用会话，不需要新票。{C.X}")
    print("=" * 70)
    print()


# ─────────────────────────── 入口 ───────────────────────────
def main():
    p = argparse.ArgumentParser(
        description="OA 跳转异构系统 —— 端到端测试脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    p.add_argument("--base-url", help=f"OA 地址（默认 {CONFIG['base_url']}）")
    p.add_argument("--appid", help="DMS 在 OA 的 Token 应用 appid（用于建会话）")
    p.add_argument("--loginid", help=f"OA 账号/工号（默认 {CONFIG['loginid']}）")
    p.add_argument("--target-appid", help=f"目标系统在 OA 的 appid（默认 {CONFIG['target_appid']}）")
    p.add_argument("--target-appsecret", help="目标系统在 OA 的 appSecret")
    p.add_argument("--getticket", help="★ 目标系统的 getticket 地址，填了才会跑步骤 ⑤")
    p.add_argument("--browser-url", action="store_true",
                   help="只打印供浏览器粘贴的两个地址（配合 mock_getticket.py），不跑测试")
    args = p.parse_args()

    for k, v in [
        ("base_url", args.base_url),
        ("appid", args.appid),
        ("loginid", args.loginid),
        ("target_appid", args.target_appid),
        ("target_appsecret", args.target_appsecret),
        ("target_getticket", args.getticket),
    ]:
        if v:
            CONFIG[k] = v

    # 命令行 > 环境变量 > 本地密钥文件
    if not CONFIG["target_appsecret"]:
        CONFIG["target_appsecret"] = load_local_secret()

    if args.browser_url:
        return print_browser_urls(CONFIG)

    print(f"{C.B}")
    print("  ╔" + "═" * 66 + "╗")
    print("  ║  潍柴雷沃泛微 OA —— 「OA 跳转异构系统」测试" + " " * 21 + "║")
    print("  ╚" + "═" * 66 + "╝")
    print(f"{C.X}")
    info(f"OA 地址      : {CONFIG['base_url']}")
    info(f"发起方 appid : {CONFIG['appid']}")
    info(f"loginid      : {CONFIG['loginid']}")
    info(f"目标 appid   : {CONFIG['target_appid']}")
    info(f"目标 getticket: {CONFIG['target_getticket'] or '(未提供 —— 只跑 ①~④)'}")

    if "10.3" not in CONFIG["base_url"] and "test" not in CONFIG["base_url"].lower():
        print()
        warn(f"当前目标是 {CONFIG['base_url']} —— 请确认这不是生产环境！")
        if input("  继续？(yes/NO) ").strip().lower() != "yes":
            sys.exit("已取消")

    ru = Runner(CONFIG)
    try:
        if ru.step1_get_token() and ru.step2_establish_session() and ru.step3_mint_ticket():
            ru.step4_ticket_to_identity()
            ru.step5_real_jump()
        else:
            ru._mark("④ 换用户身份", None)
            ru._mark("⑤ 真实跳到 X", None)
    except KeyboardInterrupt:
        print("\n已中断")
    finally:
        ru.summary()


if __name__ == "__main__":
    main()
