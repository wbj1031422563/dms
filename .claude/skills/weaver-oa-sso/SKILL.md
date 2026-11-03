---
name: weaver-oa-sso
description: 泛微 e-cology 与 DMS 的免密边界 — 用 OA 登录名向 OA 换 ssoToken 进入 OA，用 ticket 进入已接 OA 的异构系统，测试环境先测、正式环境最后确认。当用户提到泛微、e-cology、OA 免密、再输一次 OA 密码、ssoToken、getticket、异构系统单点时使用。
---

# 泛微 e-cology 免密

> 实证：`docs/OA单点登录方案与开发指南.md`、`docs/OA跳转异构功能.md`、`docs/统一身份认证restful集成文档/泛微OA_Token认证功能介绍(异构跳转OA).md`
> 脚本：`docs/统一身份认证restful集成文档/oa_jump_test.py`、`mock_getticket.py`
> 门户口径用技能 `rd-portal-architecture`。本文不写密钥。

版本：e-cology 9.00.2504.01。测试 OA：`http://10.3.61.223:8080`。生产 Token 认证默认关闭。

## 1. 两套票不能混

| | Token 认证 | 异构票据 |
| --- | --- | --- |
| 入口 | `GET /ssologin/getToken?appid=&loginid=` | 浏览器打开 `/weaverjn/sso/ssoapp.jsp?appid=&url=` |
| 产出 | `ssoToken`，一次性 | `ticket` |
| 谁能拿 | DMS 服务器。调用方 IP 必须在 OA 白名单 | 只有浏览器里已经有 OA 会话时，OA 才会签 |
| 能换出身份吗 | 不能。`/ssologin/checkToken` 只回是否有效 | 能。`POST /getAccessToken` 再 `POST /getTicketInfo`，得到 `userName`、`realName`、`workNo` |
| 用途 | 只进入 OA 自己 | 已接 OA 的老系统按原逻辑登录 |

`/ssologin/getToken` 不校验应用密钥。`/getAccessToken` 校验密钥，空返回 -4，错返回 -6。密钥只放服务器配置。

`ssoapp.jsp` 的响应是一段 `window.location.href` 脚本，不是 HTTP 302。验票地址不在 OA 的查询接口里，只在管理员配置的单点链接的 `url` 参数中。

## 2. 参数用 OA 登录名，不用工号

DMS 与 OA 分属两台服务器，不妨碍这条链路。用户的浏览器要能打开两边，DMS 服务器要能访问 OA 内网地址。

不能把竹云 `tokenId` 交给 OA。OA 不认竹云的票。

正确调用：

```
人已用竹云登录 DMS
loginid = 竹云登录名 spRoleList[0]（通常就是 OA 账号）
DMS 服务器 GET {OA}/ssologin/getToken?appid={门户在OA的应用}&loginid={loginid}
浏览器打开 {OA}/wui/index.html?ssoToken=...#/main
```

`ssoToken` 拼在 `#` 前面。每次点击现取，不缓存。服务器拿到票不等于用户已登录，必须由浏览器打开。

工号 `employeeNumber` 不作 `loginid`。测试中 `getTicketInfo` 出现过 `userName` 有值、`workNo` 为空。门户里以 `6` 开头的纯数字工号也不能当作 IAM 登录名。

## 3. 为什么现在的 OA 入口还要再输密码

首页上的 OA 和异构系统目前是普通网址。对方打开的是自己的登录页，没有 `ssoToken`，也没有 `ticket`。刷新竹云 Cookie 再跳过去也没用：OA 和这批老系统没有实现竹云 `getIDPToken`。

异构系统要免密，浏览器里必须先有 OA 会话，然后打开的是 OA 配置的单点链接，不是该系统首页。

## 4. 测试顺序

测试环境已通过：取 `ssoToken`、浏览器进入 OA、程序化触发 `ssoapp.jsp`、换出姓名。未通过：无痕进入一个正在使用的业务系统。已知测试 appid `d36460ec` 是 lovol-WMS，仍缺它的验票地址。

顺序：

1. 测试环境。有验票地址就进真实系统；没有就用 `mock_getticket.py`，页面出现真实姓名即中转通过。`oa_jump_test.py --browser-url` 只打印地址，不消费 token。
2. 正式环境只做上线前确认。前提：生产 Token 认证已开、白名单只有 DMS 出口 IP、生产 appid 和验票地址已给。无痕进入且不再出现登录页，才把正式首页从普通链接改成免密。

测试通过不能当成生产结论。协议摸索不在生产做。

产品上的 OIDC、OAuth2、CAS 要在 OA【集成中心 → 统一认证中心 → 认证服务管理】里确认已启用才算数。未启用时，开发只做上面的 Token 中转和 `ticket` 中转。

## 5. 门户侧还没做的

- 正式首页的 OA 卡片仍是外链，尚未改成现取 `ssoToken`。
- 门户还没有自己的 `/getticket`。OA 菜单点进 DMS 要按 `mock_getticket.py` 实现，并用 OA 账号对照到工号。
- 新研发系统不走本节，走竹云。本节只覆盖进 OA，以及已经接在泛微上的老系统。
