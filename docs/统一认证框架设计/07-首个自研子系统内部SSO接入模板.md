# 首个自研子系统内部 SSO 接入模板

> 适用范围：DMS 与公司内部自研系统之间的互跳免密。
>
> 核心口径：DMS 作为内部票据中心负责统一入口和票据签发，目标系统负责自己的本地会话和业务权限；浏览器只传一次性 ticket，密钥只存在服务端。这里的“全局”指 DMS 统一签发，不指所有系统共享长期 token 或浏览器 Cookie。

## 一、接入前登记信息

选择首个试点系统后，先补齐下面这张表，再开始开发：

| 字段 | 示例 | 说明 |
| --- | --- | --- |
| `system_code` | `sys_x` | 全局唯一，只允许字母、数字、`_`、`.`、`:`、`-` |
| 系统名称 | 试验管理系统 | 目标系统自己的名称 |
| 责任部门 | 研究院某部门 | 负责业务和联调验收的部门 |
| `landing` | `https://sys-x.example/sso-ticket` | DMS 出站时浏览器访问的目标系统落地页 |
| `introspect` | `https://sys-x.example/api/internal-sso/introspect/` | DMS 入站时向目标系统换身份的服务端接口 |
| 目标系统独立 secret | 由密码管理工具下发 | DMS 与目标系统各保存一份，禁止写入 Git |
| 工号字段 | `employeeNumber` | 目标系统本地用户匹配主键 |
| 首批验收账号 | 2 个以上 | 至少覆盖普通员工和目标系统管理员 |

登记到 DMS 的 `backend/conf/env.py`（生产只通过服务器配置或密钥注入）：

```python
INTERNAL_SSO_REQUIRE_TARGET_SECRET = True
INTERNAL_SSO_TARGETS = {
    "sys_x": {
        "landing": "https://sys-x.example/sso-ticket",
        "introspect": "https://sys-x.example/api/internal-sso/introspect/",
        "secret": os.environ["DMS_SSO_SYS_X_SECRET"],
    },
}
```

执行发布前检查：

```powershell
python manage.py check_internal_sso_targets --strict
```

命令只输出地址和密钥是否配置，不输出密钥本身。没有真实目标系统时，本地可以不配置目标；进入试点联调后必须使用 `--strict`。

## 二、出站：DMS 进入目标系统

### 2.1 浏览器流程

```text
DMS 登录用户
  → DMS /api/internal-sso/issue-ticket/ {target: sys_x}
  → DMS 校验白名单和目标独立 secret
  → 返回 https://sys-x.example/sso-ticket?ticket=xxx
  → 浏览器访问目标系统落地页
  → 目标系统后端用 ticket + HMAC 调 DMS introspect
  → 目标系统按工号匹配本地用户并建立自己的会话
```

目标系统前端落地页可以读取 URL 中的 `ticket`，但只能把它提交给目标系统自己的后端；不能在浏览器中计算 HMAC，也不能把目标系统 secret 编译进前端包。

如果目标系统是 Python/Django，可以直接复用 DMS 当前仓库的
`backend/internal_sso/client.py` 和 `protocol.py`；它们不依赖 Django 业务模型，只负责协议、请求和最小身份字段校验。复制到目标系统后端的集成目录即可：

```python
from internal_sso_client import InternalSsoClient

client = InternalSsoClient(
    introspect_url=f"{settings.DMS_BASE_URL}/api/internal-sso/introspect/",
    target=settings.INTERNAL_SSO_TARGET,
    secret=settings.INTERNAL_SSO_SECRET,
)
ok, identity_or_error = client.exchange_ticket(ticket)
if not ok:
    return Response({"code": 4010, "msg": "单点身份交换失败"}, status=401)
identity = identity_or_error
```

后续非 Python 系统也应按 `protocol.py` 中的固定规则实现：签名原文为
`target|ticket|ts`，算法为 HMAC-SHA256，结果为小写 hex；不要按语言自行变更字段顺序。

### 2.2 目标系统后端示例

目标系统后端建议提供 `POST /api/internal-sso/exchange/`，由前端落地页提交 ticket：

```python
import hashlib
import hmac
import time

import requests
from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView


def sign_ticket(ticket: str, target: str, timestamp: int) -> str:
    message = f"{target}|{ticket}|{timestamp}"
    return hmac.new(
        settings.INTERNAL_SSO_SECRET.encode(),
        message.encode(),
        hashlib.sha256,
    ).hexdigest()


class InternalSsoExchangeView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        ticket = (request.data.get("ticket") or "").strip()
        target = settings.INTERNAL_SSO_TARGET  # 服务端固定值，不能信任浏览器传入
        if not ticket:
            return Response({"code": 4000, "msg": "缺少票据"}, status=400)

        timestamp = int(time.time())
        try:
            response = requests.post(
                f"{settings.DMS_BASE_URL}/api/internal-sso/introspect/",
                json={
                    "ticket": ticket,
                    "target": target,
                    "ts": timestamp,
                    "sig": sign_ticket(ticket, target, timestamp),
                },
                timeout=10,
            )
            response.raise_for_status()
            body = response.json()
        except requests.RequestException:
            return Response({"code": 5020, "msg": "DMS 不可达"}, status=502)
        except ValueError:
            return Response({"code": 5021, "msg": "DMS 响应格式异常"}, status=502)

        if body.get("code") != 2000 or not isinstance(body.get("data"), dict):
            return Response({"code": 4010, "msg": "票据无效或已过期"}, status=401)

        identity = body["data"]
        user = match_local_user_by_work_no(identity.get("work_no"))
        if user is None:
            user = create_local_user_from_identity(identity)
        establish_local_session(user)  # 只创建目标系统自己的会话
        return Response({"code": 2000, "data": {"user": serialize_user(user)}})
```

目标系统侧的 `settings.py` 只放本系统配置名，secret 由环境变量或密码管理系统注入：

```python
DMS_BASE_URL = os.environ["DMS_BASE_URL"]
INTERNAL_SSO_TARGET = "sys_x"
INTERNAL_SSO_SECRET = os.environ["DMS_SSO_SYS_X_SECRET"]
```

### 2.3 目标系统前端落地页示例

```ts
const ticket = new URLSearchParams(location.search).get('ticket') || '';
const response = await request.post('/api/internal-sso/exchange/', { ticket });
if (response.code === 2000) {
  router.replace('/');
} else {
  showLoginError(response.msg || '单点登录失败');
}
```

前端不保存 ticket 作为长期凭证。目标系统后端成功换取身份后，应立即清理 URL 参数并建立本系统会话。

### 2.4 从子系统自己的地址进入

子系统可以同时提供自己的入口和 DMS 门户卡片。用户从子系统进入且没有子系统会话时，由子系统发起 DMS 授权。DMS 已登录时直接签票，未登录时完成 DMS 登录后继续回到子系统。

1. 在该 target 的服务端登记中设置独立 `secret` 和固定 `landing`。子系统完成下述回调校验后，配置 `standalone_enabled=True`。应用目录继续按已启用、当前账号可见、已验证和发布为免密检查。
2. 子系统服务端生成随机 `state`，例如 Python 的 `secrets.token_urlsafe(32)`。把它和原业务路径保存在本系统的短时登录事务里，绑定当前浏览器会话。原业务路径须是本系统已允许的站内路径。
3. 用 `internal_sso.protocol.build_authorize_url(dms_base_url, target, state)` 生成 DMS 登录入口，浏览器顶层跳转。入口形如 `https://dms.example/#/internal-authorize?target=sys_x&state=<state>`。DMS 按服务端登记的 `landing` 回送 `ticket` 和 `state`。
4. 子系统回调后端先校验并一次性消费当前浏览器的登录事务，再调用 `InternalSsoClient(...).exchange_ticket(ticket, state=state)`。DMS 验票时也会检查同一个 `state`。成功后，目标系统按本地账号与权限规则建立自己的会话，再重定向到先前保存的业务路径并清理票据参数。

门户卡片继续使用原来的无 `state` 票据。独立入口回调的 `state` 缺失、不匹配或已过期时，应让用户从子系统入口重新发起。同服务器部署也需要区分各系统的会话 Cookie，Cookie 作用域不会按端口隔离。

## 三、入站：目标系统进入 DMS

目标系统如果也要跳转 DMS：

1. 目标系统签发自己的一次性 ticket，并将浏览器跳转到 `DMS_BASE_URL/#/sso-ticket?ticket=xxx&target=sys_x`。
2. DMS 落地页把 `ticket` 和 `target` 交给 DMS 后端。
3. DMS 后端按登记册中的 `introspect` 地址向目标系统服务端换身份。
4. 目标系统按同一 `target|ticket|ts` HMAC 规则验签，返回工号、姓名、登录名等最小身份字段。
5. DMS 按工号匹配本地用户并创建 DMS 会话。

目标系统的 introspect 接口必须满足：

- 只接受 `POST`，请求体包括 `ticket`、`target`、`ts`、`sig`。
- 校验 `target` 是本系统固定值、时间戳偏差不超过 5 分钟、签名正确。
- ticket 只能消费一次，缓存 TTL 建议不超过 60 秒。
- 返回 `work_no`、`username`、`name` 等最小字段，不返回密码、角色全量或业务数据。
- 重放、目标不匹配、签名错误统一返回失败，不泄露内部校验细节。

## 四、联调验收清单

### L0：配置与代码检查

- [ ] `system_code`、责任部门、维护人已经登记。
- [ ] DMS 与目标系统都使用同一目标独立 secret，且未提交到 Git。
- [ ] `python manage.py check_internal_sso_targets --strict` 通过。
- [ ] 目标系统固定 `target`，不直接信任浏览器传入的目标标识。
- [ ] 浏览器包、日志、异常信息中没有 secret。

### L1：协议安全检查

- [ ] 正确 ticket 可以成功换身份。
- [ ] 同一 ticket 第二次请求失败。
- [ ] 修改 `target`、`ts` 或 `sig` 后请求失败。
- [ ] 使用另一个系统的 secret 后请求失败。
- [ ] 过期 ticket、伪造 ticket、空 ticket 均失败。
- [ ] 并发发送同一 ticket 时最多一个请求成功。

### L2：业务闭环检查

- [ ] 普通员工可以从 DMS 进入目标系统。
- [ ] 目标系统管理员进入后仍只拥有目标系统自己的管理员权限。
- [ ] 目标系统不存在本地账号时，按公司账号规则创建或阻止登录，不能静默创建高权限账号。
- [ ] 目标系统返回 DMS 时，DMS 能正常建立会话并记录 `login_type=5`。
- [ ] DMS 应用登记册已记录验证状态、验证时间、验证人和责任部门。

## 五、上线与回滚

1. 先以 `release_state=link` 或建设中状态登记，完成 L0/L1。
2. 真实账号完成出站和入站 L2 后，管理员执行“验证通过”。
3. 再将入口发布为 `sso`；未验证的免密入口不允许发布。
4. 目标系统异常时，将入口临时切回普通链接或建设中状态；不要删除登记记录，保留审计信息。
5. secret 轮换按“双密钥窗口”实施：先让目标系统支持新旧密钥，再更新 DMS，验证后撤销旧密钥。

## 六、当前项目下一步

当前 DMS 已具备：目标绑定票据、独立 secret、一次性消费、并发消费保护、目标登记自检、DMS 入站落地页和协议契约测试。还缺少真实目标系统的三个外部条件：

- 首个试点系统及 `system_code`；
- 目标系统的落地页、introspect 地址和责任人；
- 两个以上真实账号的端到端联调窗口。

这三个条件确认后，按本模板复制目标系统侧代码，先完成 L0/L1，再进入门户应用登记册的真实验证和 PPT 证据页更新。
