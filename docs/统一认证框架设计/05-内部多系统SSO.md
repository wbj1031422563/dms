# 05 — 内部多系统 SSO（DMS 内部身份中心）

> 维护人：王柏景。创建：2026-10-29。状态：**P1 已实现（DMS 侧两接口 + 本规范），首个目标系统接入待做**。

## 一、定位

DMS 及后续自研系统之间的免密互跳。**唯一零外部阻塞的 SSO 场景**：两端都是自己开发的，IAM 票据三绑定（appId/16 分钟/IP）、目标系统 A4、信息化 Q4/Q5 等历史卡点全部消失。

**核心思想**：DMS 是内部身份中心（mini-OA）。IAM 负责"用户是谁"，DMS 负责"把身份安全地转交给兄弟系统"。**IAM 原始票据绝不透传**，DMS 用 IAM 换来的身份签发自己的内部票据。

## 二、协议总览

```
【出站：DMS → 系统 X】
用户已登录 DMS，点「系统 X」卡片
  → 前端带 JWT POST /api/internal-sso/issue-ticket/ {target: "sys_x"}
  → DMS 为目标系统 X 签发一次性 ticket（缓存 60 秒）
  → 返回跳转 URL：http://x/sso-ticket?ticket=xxx
  → 浏览器落到系统 X 落地页
  → 系统 X 前端 POST 本系统 /api/internal-sso/exchange/ {ticket}
  → 系统 X 后端（HMAC 签名）POST DMS /api/internal-sso/introspect/ {ticket, target, ts, sig}
  → DMS 验签 + 取票（用后即删）→ 返回 {username, name, work_no, email, mobile, dept_id, dept_name}
  → 系统 X 匹配/自动建号 → 发自己的 JWT → 进首页 ✅

【入站：系统 X → DMS】（同一协议反向，DMS 侧落地页 P1b 待做）
```

## 三、为什么不用 IAM 原始票据透传（定案依据）

| IAM 票据约束 | 后果 |
| --- | --- |
| appId 绑定 | 票发给 LovolDMS，系统 X 验不了 |
| 16 分钟寿命 | DMS 会话长期有效，票早已过期 |
| remoteIp 绑定 | 从 X 服务端验票，来源 IP 变了 |

**对比路线（长期可选）**：每个系统各自在 IAM 注册 appId、自己实现浏览器直连 getIDPToken（DMS 已跑通的全套模式复制过去）。优点是不依赖 DMS 存活；缺点是每个系统都要找信息化注册 + 忍受 16 分钟窗口。**建议内部协议先行（零外部依赖），等系统多了再考虑各自接 IAM。**

## 四、DMS 侧接口规范（已实现）

### 4.1 签发票据

```
POST /api/internal-sso/issue-ticket/          （需 DMS 登录态 JWT）
请求: {"target": "sys_x"}
成功: {"code": 2000, "data": {"url": "http://x/sso-ticket?ticket=<64位hex>"}}
失败: 4000 缺少 target / 4001 未登记的目标系统
```

- `target` 必须在服务器 `conf/env.py` 的 `INTERNAL_SSO_TARGETS` 里登记（白名单，防开放重定向）：

```python
INTERNAL_SSO_SHARED_SECRET = "旧版本兼容密钥；新系统优先使用目标系统独立 secret"
INTERNAL_SSO_REQUIRE_TARGET_SECRET = True
INTERNAL_SSO_TARGETS = {
    # "sys_x": {
    #     "landing": "http://10.4.1.xxx/sso-ticket",                 # 出站落地页
    #     "introspect": "http://10.4.1.xxx/api/sso-ticket/introspect/",  # 入站时换身份接口
    #     "secret": "目标系统独立密钥（只放服务器 env.py）",
    # },
}
```

### 4.2 换身份（introspect）

```
POST /api/internal-sso/introspect/            （AllowAny，靠 HMAC 签名认证）
请求: {"ticket": "...", "target": "sys_x", "ts": 1698567890, "sig": "<HMAC-SHA256(secret, target|ticket|ts) 的 hex>"}
成功: {"code": 2000, "data": {"user_id", "username", "name", "work_no", "email", "mobile", "dept_id", "dept_name"}}
失败: 4001 签名无效或已过期 / 票据无效或已过期
```

### 4.3 入站换会话（兄弟系统 → DMS）

```
POST /api/internal-sso/sso-ticket-exchange/    （AllowAny）
请求: {"ticket": "...", "target": "sys_x"}
动作: DMS 带 HMAC 签名向 sys_x 的 introspect 换身份 → 匹配/自动建号 → 发 DMS 会话
成功: {"code": 2000, "data": {"access", "refresh", "user": {id, username, name}}}
失败: 4000 缺参数 / 4001 签名或票据无效 / 4002 无身份 / 4003 建号失败
```

前端落地页路由 `/sso-ticket?ticket=…&target=sys_x`（已实现），登录日志 `login_type=5`。

### 4.4 安全设计

内部免密在签发和兑换两个环节都检查应用登记。当前账号须仍有应用访问权限，且应用处于启用、已验证、已发布为免密的状态。降级为普通链接后，门户打开登记地址。应用降级或停用期间，已签发的票据也会被拒绝。目标系统负责管理已经建立的会话。

| 机制 | 参数 |
| --- | --- |
| ticket 一次性 | 缓存 60 秒，Redis 使用原子 `GETDEL` 消费 |
| HMAC-SHA256 签名 | 目标系统独立密钥优先；签名覆盖 `target|ticket|ts`；时间戳偏差允许 ±300 秒；`compare_digest` 防时序攻击 |
| 目标绑定 | 票据 payload 保存 target，换身份请求必须匹配目标；避免一个系统拿到另一个系统的票据 |
| 并发消费保护 | 消费时增加短锁，避免同一票据在并发请求下重复使用 |
| 目标白名单 | 跳转 URL 只能来自 `INTERNAL_SSO_TARGETS`，杜绝开放重定向 |
| 身份字段 | 工号 = 本地 `first_name`（IAM 同步来的 employeeNumber） |

## 五、目标系统接入清单（三步）

本机可以用 `python manage.py check_local_runtime --json` 检查缓存和目标登记。Redis 需支持 `GETDEL`（6.2 起）。本机仅监听回环且未启用密码的实例使用 `redis://127.0.0.1:6379`，配置认证的环境按其实际 Redis 凭据连接。

1. **复制接入模板**（下方代码）：后端一个 exchange 视图 + 前端一个落地页
2. **配置三个键**：DMS 地址、本系统独立 secret、本系统在 DMS 的 `INTERNAL_SSO_TARGETS` 登记；旧系统才兼容全局 `INTERNAL_SSO_SHARED_SECRET`
3. **用户匹配/自动建号**：复用 DMS 的 `_match_local_user_for_oa` / `_create_oa_user` 模式（工号 → first_name 优先，匹配不到自动建号 + 默认角色）

### 接入模板（后端，Django）

```python
# 目标系统侧：POST /sso-ticket/exchange/
import hashlib, hmac, time
import requests
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken

def _sig(ticket, target, ts):
    return hmac.new(settings.INTERNAL_SSO_SECRET.encode(),
                    f"{target}|{ticket}|{ts}".encode(), hashlib.sha256).hexdigest()

class SsoTicketExchangeView(APIView):
    authentication_classes, permission_classes = [], []

    def post(self, request):
        ticket = (request.data.get("ticket") or "").strip()
        target = settings.INTERNAL_SSO_TARGET  # 服务端固定值，不能信任浏览器传入
        ts = int(time.time())
        sig = _sig(ticket, target, ts)
        try:
            r = requests.post(
                f"{settings.DMS_BASE_URL}/api/internal-sso/introspect/",
                json={"ticket": ticket, "target": target, "ts": ts, "sig": sig}, timeout=10)
            body = r.json()
        except Exception as e:
            return Response({"code": 4001, "msg": f"DMS 不可达: {e}"}, status=502)
        if body.get("code") != 2000:
            return Response({"code": 4001, "msg": body.get("msg", "换身份失败")}, status=401)
        ident = body["data"]
        user = match_or_create(ident)          # 见 DMS 的 _match_local_user_for_oa / _create_oa_user
        refresh = RefreshToken.for_user(user)
        return Response({"code": 2000, "data": {
            "access": str(refresh.access_token), "refresh": str(refresh),
            "user": {"id": user.id, "username": user.username, "name": user.name},
        }})
```

### 接入模板（前端落地页 `/sso-ticket`）

前端只读取 URL 中的一次性 `ticket`，然后提交给目标系统自己的后端
`/api/internal-sso/exchange/`。HMAC 签名和 DMS introspect 调用必须在目标系统服务端完成，
不能在浏览器计算签名，也不能把 `INTERNAL_SSO_SECRET` 打进前端包。

```ts
// 路由 /sso-ticket?ticket=xxx → 页面 onMounted：
const ticket = new URLSearchParams(location.search).get('ticket') || '';
const res = await request.post('/api/internal-sso/exchange/', { ticket });
if (res.code === 2000) {
  // 目标系统后端已经建立本系统会话；随后清理 URL 参数并进入首页
  router.replace('/');
} else {
  ElMessage.error(res.msg || '单点登录失败');
}
```

完整的目标系统后端、入站流程和 L0/L1/L2 验收清单见
`docs/统一认证框架设计/07-首个自研子系统内部SSO接入模板.md`。

## 六、三通道并存决策（新系统接入时选）

| 通道 | 适用 | 依赖 |
| --- | --- | --- |
| **内部票据（本方案）** | 自研系统互跳 | 无外部依赖 ✅ |
| IAM 通道 | 已接入潍柴 IAM 的存量/外部系统 | 目标系统注册 appId + 实现换票 |
| OA 中转 | 已接入泛微 OA 的存量系统 | OA 管理员配合 |

**身份源永远统一（IAM 工号）**，三个通道只负责"会话传递"。

## 七、路线图状态

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| P1 | DMS 侧 issue-ticket / introspect + 本规范 | ✅ **2026-10-29 已实现** |
| P1b | 首页卡片接入 issue-ticket（第三种卡片通道）+ DMS 侧 /sso-ticket 落地页（入站） | ✅ **2026-10-29 已实现** |
| P2 | 首个自研系统按模板接入，端到端实测（无痕窗口） | ⏳ 待做 |
| P3 | 新系统接入 = 复制模板 + 登记 `INTERNAL_SSO_TARGETS` | ⏳ |
| P4（可选） | 升级 OAuth2/OIDC Provider（django-oauth-toolkit） | 立项再做 |

**P1b 卡片通道约定**：`sso_apps` 的 `iam_target_system_id` 值以 `internal:` 开头即走内部通道
（如 `internal:sys_x`，跳 `/internal-jump?target=sys_x`），无需新增数据库字段。
