---
name: rd-portal-architecture
description: 研究总院研发门户的架构口径 — 竹云认人、泛微只承接已接 OA 的老系统、DMS 做入口和跳转中转、权限与分组沿用现有机制、新系统复用认证客户端。当讨论或开发门户、应用目录、新研发系统接入、SSO 中转、权限分组、把 DMS 当集成中枢时使用。
---

# 研究总院研发门户架构

> 长文：`docs/研究总院研发门户总体架构与实施路线.md`
> 竹云接口细节用技能 `iam-restful-integration`。泛微免密用技能 `weaver-oa-sso`。本文不写密钥。

## 1. 口径

一句话：**竹云认人，门户认场景，业务系统认业务，OA 认集团流程。**

| 系统 | 角色 |
| --- | --- |
| 竹云 IAM（`iam.weichai.com`，应用 `LovolDMS`） | 全集团身份源。账号、组织、认证、浏览器 SSO Cookie |
| 泛微 e-cology | 集团流程，以及已经用泛微 `ticket` 接好的老异构系统 |
| DMS | 研究总院已上线的基础版门户。入口、院内内容、跳转中转 |

新研发系统按 DMS 接竹云：单独注册应用编号，浏览器换票，对方自己验票，按工号建本地会话。不实现泛微 `/getticket`，不复用 `LovolDMS` 的应用编号，不把业务代码和业务库并进 DMS。

门户中转的是浏览器和入口。不签发跨系统令牌，不把业务明细放进门户库。两个业务系统要传数据时，用工号直接对接口。

## 2. 三条跳转

| 接入方式 | 门户动作 | 对方怎么认人 |
| --- | --- | --- |
| `iam` 且发布状态为可免密 | 前端 `/sso-jump`，浏览器向竹云换新票 | 对方用自己的竹云应用编号验票 |
| `oa` | 见 `weaver-oa-sso`。生产条件未齐时按普通链接打开 | 对方沿用泛微 `getTicketInfo` |
| `link` 或建设中 | 建设中不可点；其余直接打开网址 | 对方自己的登录页 |

`getIDPToken` 必须浏览器直连。服务端代调会被拒绝。全局注销必须是浏览器打开竹云 GLO。

厂商系统若本身支持 OIDC、SAML 或 CAS，由 IAM 管理员在竹云应用中心配置，门户只登记入口。员工登录门户继续走已上线的竹云 REST，不并行再开一条 CAS 或 OAuth2 员工登录。登录页上的 `dvadmin3_social_oauth2` 不是竹云。文档《10、单点登录》里「门户当 OIDC 提供方、竹云来认门户」这条不采用。

## 3. 权限和分组

不新增权限体系。

| 已有机制 | 用于 |
| --- | --- |
| 菜单 + 按钮 | 能不能维护门户后台，包括 SSO 应用管理 |
| `data_range` | 门户自己的业务数据。全院入口不用它，否则会按创建人部门把卡片滤掉 |
| `scope_type`（全员 / 按部门 / 按角色） | 首页谁能看见某个系统。选中上级部门则下级科室可见。部门链同时看 `dept`（科室 `bm`）和 `section_dept`（部门 `sectionBm`） |
| 各系统自己的角色 | 进入该系统之后的菜单和数据 |

应用目录在 `sso_apps`。管理接口 `/api/sso_app_links/`，首页 `GET /api/sso_app_links/public/`，中转页 `/sso-jump`。分组：项目、试验、数据、质量、知识、办公、未分类。可见范围默认全员。`SsoAppLinkViewSet.extra_filter_class = []`。

分组和可见范围的迁移是 `sso_apps/migrations/0004_ssoapplink_group_and_scope.py`。未在服务器执行前，线上仍是旧卡片字段。

竹云角色同步未对齐，不拿它做业务授权。

## 4. 后面复用的两份接口

1. **认证客户端**：从 `backend/iam_integration` 抽出验票、取属性、错误码、客户端 IP、种 Cookie 和全局注销的地址拼装。工号、姓名、登录名的返回保持稳定。各系统保留自己的用户表、会话和权限。DMS 改为调用这份客户端，避免再复制一份集成代码。BIM 同步和门户 JWT 留在门户内。小系统登录时按工号写入即可；要组织树的系统再实现 BIM。
2. **应用目录**：继续扩展 `/api/sso_app_links/`，不另做自动注册协议。新系统的竹云应用编号由 IAM 管理员发放，门户只登记地址、分组、可见范围和接入方式。

抽客户端放在工号字段收束之后、第二套系统开写之前。收束规则：用户表独立工号字段；密码登录和票据换票用同一个查找函数，先工号、再登录名；工号不再只存在 `first_name`。

## 5. 人员主键

全系统对齐用竹云 `employeeNumber`（工号）。登录名 `spRoleList[0]` 经常是 OA 拼音账号，不等于工号。从 OA 进来时另做「OA 账号 → 工号」对照，不能默认两者相等。

## 6. 门户引擎（2026-11-04 起，阶段 1 后端已落）

规划与评审：`docs/研发门户B侧规划/00~04`。视觉基准用户已拍板：泛微 OA 式门户（卡片可拖/可扩展/个人自定义，手机桌面式）。

- **五模型**（`backend/portal`）：`PortalPage`（两档 layout_mode + slots 百分比）、`PortalWidgetType`（注册表 + `allow_user_add` 组件市场开关）、`PortalWidgetInstance`（模板实例，`status=2` 占位）、`PortalUserLayout`（个人覆盖：hidden/位置，uniq(user,instance)）、`PortalUserWidget`（个人自助组件，每类型上限 3 份）。
- **渲染合并**：模板（过 scope_type 可见范围，复用 `sso_apps.visibility.user_org_ids` 部门祖先链，不另建权限）→ 个人覆盖 → 个人组件。接口 `GET /api/portal/home/`；管理端 `/api/portal/pages|widget-types|widget-instances` + `batch_layout`；个人端 `widget-types/market`、`user-layout/`（upsert+reset）、`user-widgets/`。
- **前端**：`/portal-home` 验证路由（`views/portalHome/`），旧首页不动留作 fallback，Strangler-fig 验证通过后再切换。WidgetRegistry = type code → 异步组件；未注册类型回退 WidgetUnknown。编辑态：跨栏拖拽（vue-draggable-plus，HTML5 DnD——合成事件无效，自动化测试要用真实鼠标）+「+ 添加组件」市场弹窗 + 个人组件移除叉。
- **门户管理中心**（阶段 2，2026-11-05）：`views/portalAdmin/index.vue`，菜单「门户管理 → 门户首页」`/#/portal_admin`。三页签：模板排版（`batch_layout`，改全员默认，不是个人层）/ 卡片实例 / 组件库上架。管理端 ViewSet `extra_filter_class=[]`（可见范围走 scope_type）。实例列表不要用 query.`page` 过滤，会和分页参数撞名。
- **已验证闭环**（11-04 真实鼠标端到端）：拖拽换位→`user-layout` 落库→刷新仍在；市场添加「我的应用」→卡片内自选（sso_apps 权限过滤）→`user-widgets/{id}/config/` 落库。
- **新增 Widget 四步**：后端登记类型（含 config_schema）→ `widgets/` 建组件（props：config/chrome/dataAdapter/widgetId）→ registry 按运行版本登记 → 管理中心上架实例并检查发布。已绑定卡片按对应版本装载，契约损坏或版本缺失时显示单卡诊断。升级与回滚见 `docs/门户组件契约与发布升级指南.md`。
- **后端两个坑**（11-04 已修，别再踩）：①序列化器 `fields="__all__"` 会把 `user` 当必填——用户注入字段必须显式 `read_only`；②dvadmin `DataLevelPermissionsFilter.methodList` 不含 PATCH，部分更新会 500 `ValueError`——个人组件配置走专用动作 `POST user-widgets/{id}/config/`，别开 PATCH。
- **板块样式拍板**（11-04）：旧首页 8 模块"原样剥离"进引擎（模板/状态/样式零改动，仅外层宽 100%），勿顺手重画内部。11-05 已补 `party-carousel`/`bi-report-list`/`tool-download-list`（registry + moreHandlers），引擎页「建设中」消失；此前重画的三组件（profile/article/sso-grid）待按此口径返工或保留由用户定。通知公告旧首页是三 Tab 收件箱，当前仍是包壳列表。
- **样式**：只许引 tokens（`web/src/theme/tokens.scss` + README 三条规矩）；硬编码色值/魔法 px 评审打回。
- **⚠️ 服务器**：`portal` 迁移 0001/0002 只在本地跑过；上线时需 `migrate portal` + 执行种子 `python manage.py seed_portal_home`（幂等）。本地 makemigrations 必须带显式 app 名（老教训）。
- **内部 SSO 安全升级（2026-11-05）**：内部票据 payload 已绑定 `target`/`issuer`，签名覆盖 `target|ticket|ts`，消费增加短锁；`INTERNAL_SSO_TARGETS` 支持每个目标系统独立 `secret`，`INTERNAL_SSO_SHARED_SECRET` 仅作为兼容配置。新系统优先使用独立 secret，并在 `Introspect` 请求中携带 `target`。
- **内部 SSO 接入执行（2026-11-05）**：真实子系统接入前运行 `python manage.py check_internal_sso_targets --strict`；HMAC 只能在目标系统后端完成，浏览器只提交一次性 ticket；目标系统按 `docs/统一认证框架设计/07-首个自研子系统内部SSO接入模板.md` 完成 L0/L1/L2 验收后，门户应用才允许发布为 `sso`。
- **本地启动与审计（2026-11-05）**：开发启动前运行 `python manage.py check_local_runtime --json`；`--strict` 用于发布前阻止 Redis、迁移或门户种子缺失。IAM/OA/Internal 登录和跳转统一写 `AuthAuditLog`，错误响应保留数字 `code` 并增加稳定 `error_code`，不把 ticket/token/secret 写入审计。
- **复用客户端（2026-11-05）**：后续自研子系统优先复用 `backend/internal_sso/protocol.py` + `client.py`；前者是无 Django 依赖的协议层，后者是服务端 introspect 客户端。复制到独立系统后仍须保持 `target|ticket|ts` 字段顺序和服务端密钥边界。
