# 公共页面组件（首版）

> 2026-11-10，FE-01 / FE-02 首批。维护范围：前端平台；样式使用 `src/theme/tokens.scss`，不新增 UI 依赖。

## 组件契约

| 组件 | 输入 | 插槽 / 事件 | 职责 |
|---|---|---|---|
| PageShell | `title`（必填）、`description` | 默认内容、`actions` | 页面背景、留白、页头和内容排列 |
| PageHeader | `title`、`description` | `actions` | 页面唯一 h1、说明与可换行操作区；也可独立使用 |
| PageSection | `title`、`label`（无标题时给区域命名） | 默认内容 | 白卡片区域、可选 h2，不设置固定高度 |
| PageToolbar | `label`，默认“筛选与操作” | 默认筛选/按钮、`actions` | 控件与操作分组、自动换行和按钮间距 |
| PageState | `kind=loading/empty/error/forbidden`、`title`、`description`、`actionLabel` | `action` | 骨架、状态说明与恢复入口；不请求数据，不推断权限 |
| PageDialog | `v-model`、`title`、`width` | 默认内容、`footer`；Element Plus 属性和监听器透传 | 视口宽高约束，内容内部滚动，标题/底部保持可达 |
| PageDrawer | `v-model`、`title`、`size` | 默认内容、`footer`；Element Plus 属性和监听器透传 | 内容内部滚动，左右抽屉在 768px 以内全宽 |
| PageTable | `rows`、`label`、`rowKey=id`、`loading/error`、可选 `selection` 与状态文案 | 默认列、`empty`；`retry/empty-action/selection-change`；其它属性/事件透传 el-table | 表格状态、窄屏滚动提示、当前页选择计数与清空；暴露 `clearSelection()` |
| PageTableActions | `disabled`、`label` | 默认按钮 | 行操作换行、统一间距、阻止行点击冒泡；disabled 使用原生 fieldset 禁用按钮 |
| PagePagination | `page/pageSize/total`、`disabled/unavailable`、`label` | 单次 `change({page,pageSize})` | 10/20/50/100 条、窄屏换行；条数变化从第 1 页开始，错误时显示总数暂不可用 |
| useCompactPage | 无 | 返回响应式 boolean | 与 768px 断点一致；控制表格固定列等组件属性，卸载时清理监听 |
| usePagedList | `initialFilters`、`fetch`、`pageSize`、可选 `onRequest` | 状态 refs，`search/reload/changePage` | 提交筛选、分页、最新响应生效、离开后失效、末页收缩有界纠正 |

`PageDialog` / `PageDrawer` 继续使用 Element Plus 原有的关闭、焦点和事件机制，支持 `destroy-on-close`、`before-close`、`closed` 等既有属性。需要自定义头部或其他插槽时应扩展明确契约，不把它们当作所有 Element Plus 插槽的完整替代。

## 页面写法

```vue
<PageShell title="通知管理" description="维护通知草稿、发布范围与阅读反馈。">
  <template #actions><el-button @click="load">刷新</el-button></template>
  <PageSection label="通知筛选与列表">
    <PageToolbar label="通知筛选">
      <el-input v-model="keyword" placeholder="搜索通知" />
      <template #actions><el-button @click="search">查询</el-button></template>
    </PageToolbar>
    <PageState v-if="failed" kind="error" title="加载失败" action-label="重新加载" @action="load" />
    <el-table v-else :data="rows">
      <template #empty>
        <PageState title="没有匹配的通知" action-label="清空筛选" @action="reset" />
      </template>
    </el-table>
  </PageSection>
</PageShell>
```

页面负责请求映射、业务动作、筛选字段及权限；公共组件承载布局和状态，`usePagedList` 承载可复用的分页请求时序。操作按钮继续使用现有 `v-auth`，恢复按钮不能成为新的越权业务入口。只有接口明确返回无权限时才选择 `forbidden`；不能把空列表推断为没有权限。

刷新已有表格可保留 `v-loading`；首次加载相册或配置时使用骨架。异步列表使用请求序号，只接纳最新请求，失败时提供重试，批量选择随新结果清空。

## 服务端分页与筛选契约（2026-11-10 增量）

通知管理与页面引导已接入公共列表。接口必须返回数组 `data` 与非负整数 `total`，页面将其映射为 `{rows,total}`；缺失总数、错误类型或超过每页条数的结果进入可重试错误态，不用当前页长度猜测总量。现有不分页的有限配置列表不套用此控制器。

```ts
const list = usePagedList<GuideTour, { search: string }>({
  initialFilters: { search: '' },
  fetch: async (query) => {
    const result = await listGuides(query); // query 含 page/limit
    return { rows: result.data, total: result.total as number };
  },
});
// 查询按钮：提交新条件并回到第一页。
list.search({ search: keyword.value.trim() });
// 刷新、业务操作成功后：使用上次已查询条件。
list.reload();
// PagePagination 只发一个 change 事件。
list.changePage({ page: 1, pageSize: 50 });
```

输入条件与已提交条件分开。查询/重置、通知状态标签或引导状态下拉是明确的查询动作；翻页、修改条数、刷新及操作后重载沿用已提交条件。输入未提交时显示提示，空态使用已提交条件判断。

控制器只接纳最后一次请求结果；旧成功/失败不覆盖当前行、总数和 loading，卸载或 keep-alive 停用后也不回写。当前采用请求序号失效，不主动取消已经发出的网络请求；统一请求层的鉴权和错误处理仍保留。筛选对象需为可 JSON 序列化的查询值。

末页删除/总量收缩时，按真实 total 计算最后有效页，最多额外请求一次；第二次继续越界则提示失败供用户重试，不循环重试。共享后端 `CustomPagination` 现保留越界页真实总数；无效、零或负页码返回既有格式的校验错误，`last` 和原 limit 上限/回退保持兼容。本批无需数据库迁移。

选择仅属于当前结果页：请求开始、结果替换、失败时清空选中状态和计数；没有跨页累计或“全选所有结果”。业务页提供 selection 列和权限，固定操作列继续由 `useCompactPage` 关闭。`PageTable` 只承诺列和空态插槽，未封装 Element Plus 的全部插槽/实例方法。

行操作槽使用 Element Plus 原生按钮，`PageTableActions.disabled` 能禁用这些按钮；自定义链接/非按钮组件须由业务自行处理禁用。通知批量操作固定确认时的 ID，处理中阻止重复操作，取消保留选择；发布后保留成功/失败/未确认统计及失败原因，不把未确认项报为成功。失败后可根据新列表状态重新选择重试，当前不自动重试写操作。

## 已接入的四个页面

- `views/portalAdmin/index.vue`：公共页头、配置区、两类列表工具栏、无结果恢复、配置加载失败重试，以及四个配置/历史弹窗。
- `views/gallery/index.vue`：公共页头、筛选区、视图/下载工具栏、相册/图片加载与失败恢复、空筛选恢复，以及视频弹窗。列表容器明确 `width:100%`，避免弹性布局中的自动边距使网格收缩。
- `views/inform_notic/notice_manage/`：公共页头、操作工具栏、列表空/错状态、通知编辑抽屉和两个业务弹窗。窄屏取消固定操作列，通过表格内部横向滚动查看完整内容与操作，避免操作列遮住标题。
- `views/pageGuide/index.vue`：公共页头、表格、分页、行操作与弹层；管理动作沿用 capabilities 和服务端 API 权限，跨页引导本身见 [引导指南](../../../../docs/页面引导配置与跨页面验收指南.md)。

外围布局复用 `layout/main/useLayoutScrollbars.ts`。路由/主题变化合并滚动复位，卸载时取消延迟任务，避免快速缩放或切页读取空引用。

## 本地回归

前端已运行时执行：

```powershell
python scripts/qa_page_foundation.py
python scripts/qa_frontend_platform.py
python scripts/qa_page_lists.py
```

脚本使用 Playwright 本地浏览器和 mock 业务数据，不写真实业务记录。可用 `DMS_QA_BASE_URL` 指定测试前端地址。证据输出到被 Git 忽略的 `qa-artifacts/page-foundation/`。

首版覆盖三个页面的 1280/600/390px 宽度、加载骨架、失败重试、筛选恢复、最新请求生效、窄屏长表单/抽屉、键盘打开/关闭和无按钮权限场景。未覆盖生产用户验收、所有表格列配置、跨模块批量操作和完整无障碍认证。

列表增量另覆盖两个真实消费者：筛选未提交时翻页/刷新、单次条数请求、末页删除纠正、选择清理、批量取消/部分失败、非法响应、请求竞态和两次纠正上限；机读结果及宽窄屏/分页截图位于 `qa-artifacts/page-lists/`。后端运行 `python manage.py test dvadmin.utils.test_pagination page_guide portal --keepdb --noinput` 可验证分页及既有关键接口。

FE-02 仍按首版开发中登记：列配置持久化、跨模块批量协议、所有业务页接入与业务/生产验收尚未完成；不计为完整低代码列表引擎。

原 ESLint 9/旧配置与 TypeScript ESLint 5 不兼容问题已在 EN-02 首批修复。公共范围与增量门禁已通过；全量历史问题和完整类型检查仍待后续，命令/版本/CI 与验证边界见 [前端质量指南](../../../../docs/前端质量检查与CI指南.md)。
