#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
OA 测试环境 —— 「调用异构系统」批量测试脚本

对应文档：docs/OA跳转异构功能.md（ssoapp.jsp → getAccessToken → getTicketInfo）
配套工具：oa_jump_test.py（单应用逐步版）、mock_getticket.py（模拟 X）

它做什么
--------
用 lovoladmin 在 OA 测试环境（http://10.3.61.223:8080）建会话后，验证：

  1) 对若干【已注册】异构系统跑 ③ssoapp.jsp 出票 → ④getAccessToken+getTicketInfo 换身份
     —— 证明测试环境里这批存量系统的凭据真实有效、机制可被程序化调用
  2) 对自建应用（.oa_test_app.txt 里的 appid/appSecret）重复 1)
     —— 验证建模表里新写进去的凭据是否已被 OA 认可
  3) 【模拟 ⑤】起 mock_getticket.py 冒充自建应用，脚本替浏览器走完最后一跳
     —— 页面出现真实姓名 = OA → 异构系统 全链路成立

用法
----
    python oa_multi_app_test.py            # 跑 1) 2) 3) 全套
    python oa_multi_app_test.py --no-mock  # 跳过模拟 ⑤

凭据来源（全部运行时读取，脚本本身不含任何秘密）：
    .oa_test_app.txt                     自建应用凭据 + 管理员账号（已 gitignore）
    ../测试系统导出应用信息.xlsx           81 条注册表（已 gitignore）

[!] 仅用于 OA 测试环境。不要对生产 OA 刷 getToken。
"""

import argparse
import os
import re
import socket
import subprocess
import sys
import time
from urllib.parse import unquote

try:
    import requests
except ImportError:
    sys.exit("缺少依赖：请先执行  pip install requests")

for _s in (sys.stdout, sys.stderr):
    try:
        if _s.encoding and _s.encoding.lower().replace("-", "") != "utf8":
            _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
APP_FILE = os.path.join(HERE, ".oa_test_app.txt")
REG_FILE = os.path.join(HERE, "..", "测试系统导出应用信息.xlsx")
MOCK_PY = os.path.join(HERE, "mock_getticket.py")

OA_BASE = "http://10.3.61.223:8080"
TOKEN_APPID = "a8c03241-a4e8-4afa-ae17-3bdec84dd4f1"   # DMS 在 OA 的 Token 应用（建会话用）
TIMEOUT = 20
JS_REDIRECT_RE = re.compile(r"""window\.location\.href\s*=\s*["']([^"']+)["']""")

# ─────────────────────────── 输出辅助 ───────────────────────────
class C:
    _on = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    G = "\033[32m" if _on else ""
    R = "\033[31m" if _on else ""
    Y = "\033[33m" if _on else ""
    B = "\033[36m" if _on else ""
    D = "\033[90m" if _on else ""
    X = "\033[0m" if _on else ""


def ok(msg):
    print(f"  {C.G}✅ {msg}{C.X}")


def bad(msg):
    print(f"  {C.R}❌ {msg}{C.X}")


def warn(msg):
    print(f"  {C.Y}⚠️  {msg}{C.X}")


def info(msg):
    print(f"     {C.D}{msg}{C.X}")


def qs_get(url, key):
    m = re.search(rf"[?&]{re.escape(key)}=([^&#]+)", url or "")
    return unquote(m.group(1)) if m else None


def load_kv(path):
    """读 gitignored 本地文件里的 key=value 行（容忍 # 注释与空白）。"""
    d = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    d[k.strip()] = v.strip()
    except OSError:
        pass
    return d


def load_registry(path):
    """读注册表 TSV：返回 {appId(小写): (系统名, appSecret, 原始大小写appId)}。

    ★ 原始大小写必须保留 —— 实测 OA 的 getAccessToken 对 appId 大小写敏感
    （A5CAC9A0 通过、a5cac9a0 → -5 应用未注册）。
    """
    reg = {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            for i, line in enumerate(f):
                if i == 0:
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) >= 2 and cols[0].strip():
                    name = cols[2].strip() if len(cols) > 2 else ""
                    aid = cols[0].strip()
                    reg[aid.lower()] = (name, cols[1].strip(), aid)
    except OSError:
        pass
    return reg


# ─────────────────────────── OA 会话与链路 ───────────────────────────
class OASession:
    def __init__(self, base, loginid, password, fallback_loginid):
        self.base = base
        self.loginid = loginid
        self.password = password
        self.fallback_loginid = fallback_loginid   # Token 映射规则里已知可用的账号
        self.sess = requests.Session()
        self.sess.headers["User-Agent"] = "oa-multi-app-test/1.0"
        self.method = ""

    def _has_session(self):
        return "loginidweaver" in {c.name for c in self.sess.cookies}

    def _try_token(self, loginid):
        r = self.sess.get(
            f"{self.base}/ssologin/getToken",
            params={"appid": TOKEN_APPID, "loginid": loginid},
            timeout=TIMEOUT,
        )
        tok = (r.text or "").strip()
        if not tok or "失败" in tok:
            warn(f"Token 路线不认 {loginid}：{tok}")
            return False
        self.sess.get(f"{self.base}/wui/index.html",
                      params={"ssoToken": tok}, timeout=TIMEOUT)
        return self._has_session()

    def login(self):
        # 路线 1：表单登录（用管理员给的账号）
        try:
            r = self.sess.post(
                f"{self.base}/login/VerifyLogin.jsp",
                data={"loginid": self.loginid, "userpassword": self.password,
                      "logintype": "1"},
                timeout=TIMEOUT, allow_redirects=False,
            )
            if self._has_session():
                self.method = f"表单登录（{self.loginid}）"
                return True
            warn(f"表单登录被拒（HTTP {r.status_code}，Location={r.headers.get('Location', '-')}）")
        except Exception as e:
            warn(f"表单登录请求异常：{e}")

        # 路线 2：Token 认证（不碰密码；loginid 需在账号映射规则内）
        try:
            if self._try_token(self.loginid):
                self.method = f"Token 认证（{self.loginid}）"
                return True
        except Exception as e:
            warn(f"Token 路线请求异常（{self.loginid}）：{e}")

        # 路线 3：Token 认证用已知可用的测试账号兜底
        if self.fallback_loginid and self.fallback_loginid != self.loginid:
            try:
                if self._try_token(self.fallback_loginid):
                    self.method = f"Token 认证（{self.fallback_loginid}）"
                    return True
            except Exception as e:
                warn(f"Token 路线请求异常（{self.fallback_loginid}）：{e}")
        return False

    def mint_ticket(self, appid, url):
        """GET ssoapp.jsp，返回 (ticket, 跳转URL) 或 (None, 失败原因)。"""
        try:
            r = self.sess.get(
                f"{self.base}/weaverjn/sso/ssoapp.jsp",
                params={"appid": appid, "url": url},
                timeout=TIMEOUT,
            )
        except Exception as e:
            return None, f"请求异常：{e}"
        body = r.text or ""
        if "获取OA用户信息失败" in body:
            return None, "无 OA 会话"
        m = JS_REDIRECT_RE.search(body)
        if m:
            return qs_get(m.group(1), "ticket"), m.group(1)
        return None, f"未解析到跳转（HTTP {r.status_code}）"

    def exchange(self, appid, appsecret, ticket):
        """getAccessToken + getTicketInfo，返回 (身份dict, None) 或 (None, 原因)。"""
        try:
            r1 = self.sess.post(
                f"{self.base}/getAccessToken",
                json={"appId": appid, "appSecret": appsecret},
                timeout=TIMEOUT,
            )
            j1 = r1.json()
        except Exception as e:
            return None, f"getAccessToken 请求异常：{e}"
        if str(j1.get("code")) != "200":
            return None, f"{j1.get('code')} {j1.get('message', '')}".strip()
        try:
            r2 = self.sess.post(
                f"{self.base}/getTicketInfo",
                json={"accessToken": j1.get("accessToken"), "ticket": ticket},
                timeout=TIMEOUT,
            )
            j2 = r2.json()
        except Exception as e:
            return None, f"getTicketInfo 请求异常：{e}"
        if str(j2.get("code")) != "200":
            return None, f"getTicketInfo: {j2}"
        return (
            {k: j2.get(k) for k in ("userName", "realName", "workNo")},
            None,
        )


# ─────────────────────────── 模拟 ⑤ ───────────────────────────
def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def run_mock_jump(oa, appid, appsecret):
    """起 mock_getticket.py 冒充 X，替浏览器走完最后一跳。"""
    port = free_port()
    print(f"\n{C.B}{'─' * 70}{C.X}")
    print(f"{C.B}  模拟 ⑤ —— mock 冒充 LOVOL-DMS（appid={appid}），收 OA 的跳转{C.X}")
    print(f"{C.B}{'─' * 70}{C.X}")

    proc = subprocess.Popen(
        [sys.executable, MOCK_PY, "--port", str(port),
         "--appid", appid, "--appsecret", appsecret],
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    try:
        ready = False
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
                ready = True
                break
            except OSError:
                time.sleep(0.2)
        if not ready:
            bad("mock 服务没起来")
            return

        landing = f"http://127.0.0.1:{port}/getticket"
        ticket, redirect = oa.mint_ticket(appid, landing)
        if not ticket:
            bad(f"重新取票失败：{redirect}")
            return
        ok(f"OA 签出跳转：{redirect}")
        info(f"浏览器将 GET：{redirect}")

        try:
            r = oa.sess.get(redirect, timeout=TIMEOUT, allow_redirects=True)
        except Exception as e:
            bad(f"模拟浏览器跳转失败：{e}")
            return

        body = r.text or ""
        m = re.search(r"<h1[^>]*>(.*?)</h1>", body)
        title = m.group(1).strip() if m else f"(HTTP {r.status_code})"
        if "免密进来了" in body:
            ok(f"mock 页面标题：{title}")
            ok("★ 页面上出现了真实姓名 —— OA → 异构系统 全链路成立（模拟环境）")
        else:
            bad(f"mock 页面标题：{title}")
            hint = re.search(r'<div class="hint"[^>]*>(.*?)</div>', body, re.S)
            if hint:
                info("提示：" + re.sub(r"<[^>]+>", "", hint.group(1)).strip()[:200])
            warn("没有出现身份 —— 见上方提示定位（最常见：建模表里还没有这套凭据）")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


# ─────────────────────────── 主流程 ───────────────────────────
def main():
    p = argparse.ArgumentParser(description="OA 测试环境 —— 调用异构系统批量测试")
    p.add_argument("--no-mock", action="store_true", help="跳过模拟 ⑤")
    p.add_argument("--appid", nargs="+", default=["d36460ec", "e9c47439", "A5CAC9A0"],
                   help="要测的【已注册】应用 appId 列表（默认 d36460ec e9c47439 A5CAC9A0）")
    p.add_argument("--all", action="store_true",
                   help="把注册表全部应用逐个跑 ③④（紧凑输出，覆盖 --appid）")
    p.add_argument("--delay", type=float, default=0.3,
                   help="--all 模式下应用间的间隔秒数（默认 0.3，别给测试 OA 太大压力）")
    p.add_argument("--out", default="",
                   help="把结果导出为 CSV（只含系统名/appId/状态，不含 appSecret）")
    args = p.parse_args()

    kv = load_kv(APP_FILE)
    loginid = kv.get("loginid", "")
    password = kv.get("password", "")
    new_appid = kv.get("appid", "")
    new_secret = kv.get("appsecret", "")
    reg = load_registry(REG_FILE)

    print(f"{C.B}")
    print("  ╔" + "═" * 66 + "╗")
    print("  ║  潍柴雷沃 OA 测试环境 —— 「调用异构系统」批量测试" + " " * 15 + "║")
    print("  ╚" + "═" * 66 + "╝")
    print(f"{C.X}")
    info(f"OA 地址   : {OA_BASE}")
    info(f"登录账号  : {loginid or '(未配置)'}（Token 兜底：10114463）")

    oa = OASession(OA_BASE, loginid, password, fallback_loginid="10114463")
    if not oa.login():
        bad("登录失败 —— 表单登录与 Token 认证都没建起会话")
        sys.exit(1)
    ok(f"已建立 OA 会话（方式：{oa.method}）")

    # 汇总行
    results = []

    def run_app(name, appid, appsecret, tag="", compact=False):
        # results 元组：(系统名, appid, 是否成功, 说明)
        # 紧凑模式：一行一个应用，给 --all 全量扫描用
        if compact:
            ticket, why = oa.mint_ticket(appid, "https://example.com/getticket")
            if not ticket:
                results.append((name, appid, False, why))
                print(f"  {C.R}❌{C.X} {name[:16]:16s} {appid}  ③失败: {why}")
                return
            ident, err = oa.exchange(appid, appsecret, ticket)
            if err:
                results.append((name, appid, False, err))
                print(f"  {C.R}❌{C.X} {name[:16]:16s} {appid}  ④失败: {err}")
                return
            flag = f"{C.Y}⚠️workNo空{C.X}" if not ident.get("workNo") else ""
            results.append((name, appid, True, f"身份: {ident['realName']}"))
            print(f"  {C.G}✅{C.X} {name[:16]:16s} {appid}  身份: {ident['realName']} {flag}")
            return

        print(f"\n{C.B}{'─' * 70}{C.X}")
        print(f"{C.B}  {name}  appid={appid}{tag}{C.X}")
        print(f"{C.B}{'─' * 70}{C.X}")
        ticket, why = oa.mint_ticket(appid, "https://example.com/getticket")
        if not ticket:
            bad(f"③ 取 ticket 失败：{why}")
            results.append((name, appid, False, why))
            return
        ok(f"③ ssoapp.jsp 出票：{ticket[:18]}…")
        ident, err = oa.exchange(appid, appsecret, ticket)
        if err:
            bad(f"④ 换身份失败：{err}")
            results.append((name, appid, False, err))
            return
        ok(f"④ 换出身份：userName={ident['userName']!r} realName={ident['realName']!r} "
           f"workNo={ident['workNo']!r}")
        if not ident.get("workNo"):
            warn("workNo 为空 —— 按【工号】匹配用户的系统会匹配不上")
        results.append((name, appid, True, "身份交换成功"))

    # 1) 已注册的存量应用（凭据来自 81 条注册表）
    print(f"\n{C.B}══════ 一、已注册存量应用（注册表共 {len(reg)} 条）══════{C.X}")
    if args.all:
        info(f"全量模式：逐个跑 ③④（用注册表原始大小写 appId），间隔 {args.delay}s")
        for aid_l, (name, secret, aid_orig) in sorted(reg.items()):
            run_app(name or aid_orig, aid_orig, secret, compact=True)
            time.sleep(args.delay)
    else:
        for aid in args.appid:
            entry = reg.get(aid.lower())
            if not entry:
                bad(f"{aid} 不在注册表里，跳过")
                continue
            name, secret, aid_orig = entry
            run_app(name or aid_orig, aid_orig, secret)

    # 2) 自建应用（凭据来自 .oa_test_app.txt）
    print(f"\n{C.B}══════ 二、自建应用 LOVOL-DMS ══════{C.X}")
    if not (new_appid and new_secret):
        bad(f"{os.path.basename(APP_FILE)} 里缺 appid/appsecret，跳过")
    else:
        run_app("LOVOL-DMS", new_appid, new_secret, tag="（自建）")

    # 3) 模拟 ⑤
    if not args.no_mock and new_appid and new_secret:
        run_mock_jump(oa, new_appid, new_secret)

    # 汇总
    print(f"\n{C.B}{'═' * 70}{C.X}")
    print(f"{C.B}  测试汇总{C.X}")
    print(f"{C.B}{'═' * 70}{C.X}")
    if args.all:
        succ = sum(1 for r in results if r[2])
        fails = [r for r in results if not r[2]]
        print(f"  全量结果：{C.G}{succ}{C.X}/{len(results)} 通过")
        for name, aid, _, why in fails:
            print(f"    {C.R}❌{C.X} {name}  {aid}  {why}")
    else:
        for name, aid, good, why in results:
            mark = f"{C.G}✅{C.X}" if good else f"{C.R}❌{C.X}"
            print(f"  {mark}  {name:12s} {aid}  {why}")
        print()
        if all(g for _, _, g, _ in results):
            print(f"  {C.G}全部应用 ③④ 通过 —— 测试 OA 的异构跳转机制可被程序化调用。{C.X}")
    print()

    if args.out:
        import csv
        out_path = args.out if os.path.isabs(args.out) else os.path.join(HERE, args.out)
        # 保留既有 CSV 里人工填过的 ⑤ 实测结果（重新导出时别抹掉）
        keep5 = {}
        try:
            with open(out_path, encoding="utf-8-sig") as f:
                rd = csv.reader(f)
                header = next(rd, [])
                if len(header) >= 5 and "⑤" in header[3]:
                    for row in rd:
                        if len(row) >= 5 and row[1]:
                            keep5[row[1].lower()] = row[3]
        except OSError:
            pass
        with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            # 两列状态要分清楚：本脚本只测 OA 侧（③④），⑤ 免密进入未测
            w.writerow(["系统名称", "appId", "OA侧凭据校验(③④)", "免密进入实测(⑤)", "说明"])
            for name, aid, good, why in results:
                note = why
                if good and aid != aid.lower():
                    note += "；⚠️ appId 含大写，调用时须原样传参"
                five = keep5.get(aid.lower(), "未测（缺 getticket 地址）")
                w.writerow([name, aid, "通过" if good else "失败", five, note])
        ok(f"结果已导出：{out_path}（不含 appSecret，已保留人工⑤记录）")


if __name__ == "__main__":
    main()
