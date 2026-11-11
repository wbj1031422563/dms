# 06 · 文档与 Git 规范

## 一、docs/ 分类（新文档对号入座）

| 分类 | 判据 | 示例 |
|---|---|---|
| 通知 | 面向用户的上线/变更告知 | `新版智能门户上线通知.md` |
| 方案 | 设计/评估/对比，含未决项 | `IAM登录改造方案-顶层跳转评估.md` |
| 手册 | 操作步骤，可照着做 | `服务器部署运维手册.md`、`智能门户操作手册.md` |
| 记录 | 实测/复盘/时间线（事实，不是计划） | `IAM-SSO全景记录.md`、`真实系统⑤实测记录.md` |
| 规范 | 本文件夹：该怎么做 | `docs/工程规范/` |
| 集成文档 | 外部原件/接口文档/实测脚本 | `docs/统一身份认证restful集成文档/` |

命名：中文短名，有日期语义加 `-YYYYMMDD`；同一主题多版本用 `_v2/_精简版` 后缀（既有惯例）。docx/xlsx 与 md 双版本时，**md 为准**，docx 是给外部看的导出物。

## 二、docs 索引（必建必维护）

1. 新建 `docs/README.md`：按上表分类列出全部一级文档（一句话说明 + 更新日期），子目录（统一身份认证restful集成文档、统一认证框架设计、工程规范）各带一行入口。
2. **维护规则**：新增/删除文档必须同步更新索引——"文档进库，索引先行"。
3. 知识三层防漂移：索引（在哪）→ 规范（怎么做）→ 技能（速查）。同一事实只写一处，其余引用（如：OA 凭据生成规则只存在 iam-restful-integration 技能里）。

## 三、work-log 格式（沿用并固化）

`docs/work-log/工作日志.md`：`## YYYY-MM-DD` 分节，条目格式：`- [状态] 分类：内容（相关 commit 短哈希）`，状态用 `[完成]/[进行中]/[待办]/[阻塞]`。当天事当天记，阻塞项必须出现在最新一节直到解除。

## 四、Git 规范

### commit

```
type(scope): 中文一句话描述 —— 补充说明（实测结论/原因）
```

- type：feat / fix / docs / chore / refactor / test / perf（Conventional Commits）。
- scope：模块名（oa、iam、duty_schedule、gallery…），跨模块用逗号或省略。
- "——"后写"为什么"或实测结论（项目已有惯例，保留）：如 `docs(oa): iframe 实测被拦 —— X-Frame-Options: sameorigin，前端默认改方案一`。
- 一条 commit 一个主题；**禁止提交**：*.tar.gz、备份 SQL、密钥文件、Office 锁文件、日志（.gitignore 已覆盖大部分，新增违规文件先补 .gitignore 再提交）。
- 数据库结构变更随 Django 迁移入库。影响新环境的门户默认菜单或数据时，更新 `bootstrap_portal` 并重新导出 [初始化 SQL](../../backend/portal/sql/portal_bootstrap.mysql.sql)。SQL 使用源码中的默认值，执行与复验步骤见 [开发设备门户初始化指南](../开发设备门户初始化指南.md)。

### 分支与 tag

- `master` 主干（生产）、`develop` 日常开发、`feature/<主题>` 功能分支（现 `feature/home-sso-optimization` 风格）。
- 合并走 PR/合并请求：功能分支 → develop → （发布前）→ master；发布节点打 tag（当前 0 个 tag，建议 `v2026.10.xx` 起步，与发布包日期对应）。

### 提交前自检

1. `git status` 里没有意外文件（临时文件、tar.gz、.env 改动）。
2. 敏感信息 grep 零命中（见 07 检查单）。
3. 前端改动通过公共范围与增量 lint（已提交开发显式给 base）；检查器回归通过。需自动修复时限定增量范围，命令见前端质量指南。
4. commit 首行 50 字内讲清"改了什么"，body 讲"为什么"。
