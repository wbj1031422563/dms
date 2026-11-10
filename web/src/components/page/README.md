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
| useCompactPage | 无 | 返回响应式 boolean | 与 768px 断点一致；控制表格固定列等组件属性，卸载时清理监听 |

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

页面负责数据加载、分页、筛选及权限；公共组件只承载布局和状态。操作按钮继续使用现有 `v-auth`，恢复按钮不能成为新的越权业务入口。只有接口明确返回无权限时才选择 `forbidden`；不能把空列表推断为没有权限。

刷新已有表格可保留 `v-loading`；首次加载相册或配置时使用骨架。异步列表使用请求序号，只接纳最新请求，失败时提供重试，批量选择随新结果清空。

## 已接入的三个页面

- `views/portalAdmin/index.vue`：公共页头、配置区、两类列表工具栏、无结果恢复、配置加载失败重试，以及四个配置/历史弹窗。
- `views/gallery/index.vue`：公共页头、筛选区、视图/下载工具栏、相册/图片加载与失败恢复、空筛选恢复，以及视频弹窗。列表容器明确 `width:100%`，避免弹性布局中的自动边距使网格收缩。
- `views/inform_notic/notice_manage/`：公共页头、操作工具栏、列表空/错状态、通知编辑抽屉和两个业务弹窗。窄屏取消固定操作列，通过表格内部横向滚动查看完整内容与操作，避免操作列遮住标题。

外围布局复用 `layout/main/useLayoutScrollbars.ts`。路由/主题变化合并滚动复位，卸载时取消延迟任务，避免快速缩放或切页读取空引用。

## 本地回归

前端已运行时执行：

```powershell
python scripts/qa_page_foundation.py
python scripts/qa_frontend_platform.py
```

脚本使用 Playwright 本地浏览器和 mock 业务数据，不写真实业务记录。可用 `DMS_QA_BASE_URL` 指定测试前端地址。证据输出到被 Git 忽略的 `qa-artifacts/page-foundation/`。

首版覆盖三个页面的 1280/600/390px 宽度、加载骨架、失败重试、筛选恢复、最新请求生效、窄屏长表单/抽屉、键盘打开/关闭和无按钮权限场景。未覆盖生产用户验收、所有表格列配置、跨模块批量操作和完整无障碍认证。

项目当前 `pnpm run lint-fix` 受 ESLint 9 与 `.eslintrc.js` / TypeScript ESLint 5 不兼容影响；兼容模式也会触发 `context.getScope` 错误。此项列入 EN-02，不通过关闭规则或改写所有存量页面掩盖。
