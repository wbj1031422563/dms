# 门户卡片运行与文章列表契约

> PT-01/02 首版，2026-11-10。沿用现有业务接口、受众和正文阅读流程；真实 IAM/OA/子系统接入不在本批范围。

## 单卡刷新

`PortalCard` 发出 `refresh`，门户按实例 ID 调用相应 `WidgetHost.reload()`。Host 优先调用组件暴露的 `reload()`；未实现该方法时只重建该组件，不请求整个门户配置。

- 重复点击由当前实例的刷新状态合并。
- 文章刷新回到第一页并回到卡片滚动顶部，保留当前通知分类。
- 同来源的不同实例互不刷新，其它卡片的加载页数和滚动位置保留。
- 刷新/更多为有名称的原生按钮，提示框不拦截 Enter/空格；占位卡片不提供刷新。
- 其它组件需要实现异步 `reload(): Promise<void>`，以便外壳正确展示刷新状态；不要在其中触发整个门户重载。

## 文章列表配置与边界

| 配置 | 含义 | 运行约束 |
|---|---|---|
| `dataSource` | 通知、资讯、贴士 | `inform_notic` / `inform_bulletin` / `daily_tips` |
| `count` | 每批请求量 | 默认 8，运行时限制 1～20；不是可视行数 |
| `maxHeight` | 列表最大高度（像素） | 默认 240，限制 120～600；短列表自然收缩，长列表内部滚动 |
| `compact` | 紧凑/舒适行距 | 默认紧凑；不改变请求量 |

高度与密度变更只改变排版；来源、每批请求量或通知分类改变时重新加载第一页。存量超范围值由运行时限幅；升级命令不会覆盖管理员已有的 Schema 约束或实例配置。

追加内容时显示已加载数与服务端总数。最多保留 **200 条或 20 页**，先到为止；达到上限后使用“查看完整列表”。不使用滚动事件无限发请求。追加失败保留当前内容并重试原页；刷新、切分类或组件卸载后，旧响应失效。返回重复页时停止追加并提供完整列表入口。

通知保留旧首页的三类：紧急未读、普通未读、已读。前两类同时过滤类型和 `read_status`，已读包含两种类型。加载列表不标记已读，进入详情继续沿用通知收件箱自己的鉴权与已读动作；返回被缓存的首页时重新获取当前分类。

## API 兼容

| 来源 | 接口 | 本批变化 |
|---|---|---|
| 通知 | `/api/notice/inbox/` | 复用既有分页及类型/阅读状态过滤 |
| 资讯 | `/api/bulletin/public/home/` | 传 `page` 启用分页，单批后端上限 50 |
| 贴士 | `/api/daily_tips/home/` | 传 `page` 启用分页，单批后端上限 20 |

资讯/贴士不传 `page` 时仍返回原 `DetailResponse` 的 Top N 数组；传 `page` 时增加 `page/limit/total/is_next/is_previous`，`data` 仍是数组。排序、受众、发布/有效期和 `show_on_home` 条件保持原样。

前端集中适配在 `src/api/portalArticles.ts`。遇到没有分页元数据的旧后端，不反复请求相同 Top N，改用完整列表入口；不会把 Top N 数量当作系统总量。无权限与加载失败分别提示，不能显示成“暂无内容”。

## 存量环境配置升级

本批没有模型迁移。新安装继续走门户初始化；已有环境只执行以下增量命令，**不要为了补字段重新运行整个首页种子**：

```powershell
cd backend
python manage.py sync_portal_article_schema --dry-run
python manage.py sync_portal_article_schema
```

命令只补 `article-list` 缺失字段与标签/说明，保留原字段默认值、约束、页面、卡片和发布记录；实际变更写门户审计，重复执行不新增审计。当前本地已完成同步；其它环境仍需随发布执行。共享类型仍没有完整的发布版本绑定，PT-03/LC-01 继续按台账推进。

## 验证

```powershell
cd backend
python manage.py test portal --keepdb --noinput
cd ..
python scripts/qa_portal_articles.py
python scripts/qa_portal_scroll.py
python scripts/qa_frontend_platform.py
```

API 测试使用隔离测试数据库，覆盖旧格式兼容、分页顺序/上限/非法页、定向和过期过滤、匿名拒绝、通知阅读边界及配置增量升级。浏览器使用本地 mock，覆盖同来源卡片隔离、追加失败恢复、刷新/分类竞态、加载上限、旧接口回退及 1280/600/390px 卡片边界，不能作为生产用户验收证据。既有 ESLint 版本兼容问题仍见 EN-02。
