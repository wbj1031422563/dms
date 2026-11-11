# 前端质量检查与 CI 指南

更新：2026-11-10；对应 EN-02 首批。覆盖 ESLint 兼容、增量检查与前端 CI，类型检查和全量历史问题治理继续推进。

## 1. 当前工具基线

原环境为 ESLint 9 + `.eslintrc.js` + TypeScript ESLint 5：默认找不到配置，兼容模式又报 `context.getScope`。本批迁移到 `eslint.config.mjs`，删除已替代的旧配置/ignore，保留有效旧规则并使用 Vue 3 配置。ESLint 9 默认使用 flat config，配置与忽略方式见 [官方迁移说明](https://eslint.org/docs/latest/use/configure/migration-guide)。

| 工具 | 锁定版本 |
|---|---|
| ESLint / @eslint/js | 9.39.4 |
| @typescript-eslint/parser / eslint-plugin | 8.72.2 |
| eslint-plugin-vue | 9.33.0 |
| vue-eslint-parser | 9.4.3 |
| globals | 17.14.0 |
| TypeScript | 4.9.5，保持现有主版本 |
| pnpm | 10.12.4 |

版本已按 registry peer/engines 元数据核对；TypeScript ESLint 支持区间和 Vue 解析器组合分别参考 [依赖版本说明](https://typescript-eslint.io/users/dependency-versions/) 与 [Vue ESLint 指南](https://eslint.vuejs.org/user-guide/)。JSX 设置只应用于 JSX 文件，避免把普通 Vue TypeScript 的 `<HTMLElement>` 断言误解析成 JSX；此场景已纳入回归。

本地验证环境为 Windows / Node 24.22.0，CI 使用 Node 24；工具链要求 `^18.18.0 || ^20.9.0 || >=21.1.0`。当前以已入库 `web/pnpm-lock.yaml` 为依赖真值，不同时维护 npm/yarn 锁。旧 Node 16/Yarn Docker 构建基座留在 EN-01 后续升级，本批不更换生产容器。

所有运行依赖的锁文件 importer 解析前后相同。本批只更新开发检查依赖；pnpm 构建脚本允许列表限定为 esbuild、vue-demi。独立目录的干净冻结安装、检查和构建已通过。

## 2. 本地执行

在 `web` 目录：

```powershell
pnpm install --frozen-lockfile
pnpm run test:quality
pnpm run lint:platform
pnpm run lint:changed
pnpm run build:dev
```

增量命令默认检查当前 HEAD 相对工作树的修改、暂存和未跟踪前端文件；检查尚未推送的提交时，显式给出基线：

```powershell
pnpm run lint:changed -- --base origin/develop
pnpm run lint:changed -- --base HEAD~1
# 只修复同一增量范围中 ESLint 可以安全自动处理的问题
pnpm run lint:changed -- --fix
```

基线无效、配置损坏或参数拼写错误会失败退出，不会退化为“没有改动”。中文/空格/特殊字符路径使用 Git NUL 分隔与直接参数数组传递，不交给 shell 拼接执行；删除文件跳过，重命名检查新路径。工具或依赖配置变动会自动扩展到公共平台范围。

`lint:platform` 的维护范围见 `web/quality-scope.json`，当前覆盖 56 个文件，包括公共页面组件、低代码表单、引导、门户页面、图文投放、Widget、相关 API 与检查工具。`lint:changed` 对实际改动文件执行同一规则，两个门禁均要求 **0 error、0 warning**。不依据旧扫描快照豁免新问题。

全量扫描和报告：

```powershell
pnpm run lint -- --report ../qa-artifacts/frontend-quality/full.json
```

报告只包含文件、诊断、行列及统计，不复制整份源码；目录默认被 Git 忽略。`lint-fix` 仍提供全量自动修复入口，但会改动存量文件，日常优先使用增量 `--fix`，不要为了本批提交对所有旧页面执行自动改写。

## 3. 已验证结果与边界

| 验证 | 2026-11-10 结果 |
|---|---|
| 检查器回归 | 9 项通过：Vue setup/TS、重复声明、非法语法、JSX/TSX、尖括号断言、损坏模板、console/未用变量、参数边界、真实 Git 变更收集 |
| 公共平台范围 | 38 文件，0 错误 / 0 告警 |
| 本批增量 | 38 文件，0 错误 / 0 告警；工具配置变更触发公共范围检查 |
| 独立目录冻结安装 | 从本机离线 store 新建 node_modules，安装/检查/构建通过 |
| GitHub Linux CI | `ba7d112` 对应运行已成功：冻结安装、9 项回归、公共/增量门禁及 4GB 上限构建通过，见下方运行证据 |
| 页面回归 | 引导、公共表单、文章卡片 mock 回归通过；包含全部 32 个 C0 控制字符拒绝，运行时错误 0 |
| 全量扫描 | 494 文件，146 错误 / 312 告警，命令按预期返回失败 |

全量问题主要为历史未用变量、console、Vue 列表 key/表达式及 props 修改等，未批量禁用规则或加入逐项 suppression。扫描详情可用上述命令重现；当前没有把整个前端记作静态检查已通过。

ESLint 当前执行语法和规则检查，不等于 `vue-tsc` 完整类型检查，也不替代构建或页面测试。后续 EN-02：选定兼容 TypeScript 4.9 的类型检查方案、逐模块消化全量问题、扩大公共范围和关键业务测试 CI。

## 4. GitHub CI

配置：`.github/workflows/frontend-quality.yml`。

- 对 develop/master 的相关 push、PR 及手动运行生效；Node 24 + pnpm 10.12.4 + frozen lockfile。
- 先运行检查器回归、公共平台检查，再按 PR base SHA 或 push before SHA 做增量检查，最后构建；任一步失败即失败。
- 第一次推送/手动运行没有比较基线时，仍执行公共平台范围和构建。检出完整历史，基线缺失不会被默默忽略。
- 权限只读，不使用真实 IAM/OA/数据库凭据，不发布网站或上传业务文件。Actions 版本按已核实 tag 对应 SHA 固定。

Actions 配置方式参考 [checkout](https://github.com/actions/checkout)、[setup-node](https://github.com/actions/setup-node)、[pnpm setup](https://github.com/pnpm/action-setup) 官方说明。本地通过是 Windows 证据，GitHub Linux job 是否通过以对应运行结果为准；分支保护的 required check 仍需仓库管理设置，本批不自动修改仓库权限策略。

首次远端运行在 checkout 后立即清理凭据时失败，原因是 4 个既有 Skills gitlink 缺少 `.gitmodules` 映射。CI 沿用 checkout 默认的 job 期只读凭据、不拉取子模块，结束后执行 post 清理；该兼容配置不修改本地 Skills 或正式仓库 gitlink。元数据来源确认与修复继续登记 EN-01，不能为通过 CI 猜测子模块 URL。

后续远端安装、检查器与 lint 均通过，但构建在约 2GB 默认 Node 堆限制处退出。构建步骤单独设置 `NODE_OPTIONS=--max-old-space-size=4096`，与本地约 4GB 的验证容量对齐；不更改业务运行环境。后续按 OP-04 继续测量构建峰值、包体与拆分收益。

2026-11-10 已观察 [GitHub Linux 成功运行 #42822392881](https://github.com/wbj1031422563/dms/actions/runs/42822392881)，对应 `ba7d112`。本地同样 4096MB 上限构建通过。该结论仅覆盖本节前端 job，未增加生产或 IAM/OA 链路验收结论。

## 5. 后续顺序

1. 每次前端修改维持公共范围与增量门禁通过，存量文件触达后逐步修复。
2. 明确类型检查范围和全量问题分批清单，补关键业务的 CI 运行依赖。
3. 门户发布检查和组件版本绑定已纳入维护范围，运行与升级见 [门户组件契约指南](门户组件契约与发布升级指南.md)。
