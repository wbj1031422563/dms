# DMS 设计基准（Design Tokens）使用约定

> 建立：2026-11-04（[04-投入方向评审](../../../docs/研发门户B侧规划/04-投入方向评审.md) §2.2，评审优先级第 1 项）。
> 视觉基准（用户拍板）：**泛微 OA 式门户**——浅灰底 + 白卡片 + 柔和阴影；门户首页布局可拖、卡片可拖拽换位、可扩展（门户引擎两档布局，[00 规划](../../../docs/研发门户B侧规划/00-总体规划-ABC关系与重构路线.md) §4.3）。

## 规矩（三条，评审照此执行）

1. **新代码只许引用 tokens**：颜色/间距/字号/圆角/阴影一律 `var(--dms-*)`；品牌主色用 `var(--el-color-primary)`（element 主色，换肤只改一处）。SCSS 里同样用法，无需 `@import`（CSS 自定义属性全局可用）。
2. **样式评审红线**：新代码出现硬编码色值（`#xxx`/`rgb()`）或阶梯外魔法间距/字号 px → 打回。例外：第三方组件覆盖、一次性定位微调（加注释说明）。
3. **存量渐进迁移**：不强求一次改完，触达即迁移（改到哪个页面顺手换哪个页面）；首页随门户引擎阶段 1 重构时全量切换。

## 文件

| 文件 | 内容 |
|---|---|
| `tokens.scss` | 唯一 token 源（页面底/卡片/圆角/阴影/间距/字号/文字/边线/品牌色锚点/拖拽编辑态），含暗色模式覆盖 |
| 本目录其余 `*.scss` | dvadmin 既有体系（app/element/dark/media…），逐步收敛到引用 tokens |

## 常用速查

```scss
.page        { background: var(--dms-page-bg); }
.card        { background: var(--dms-card-bg); border: 1px solid var(--dms-card-border);
               border-radius: var(--dms-radius-md); box-shadow: var(--dms-shadow-card); }
.card:hover  { box-shadow: var(--dms-shadow-card-hover); }
.card-title  { font-size: var(--dms-font-lg); font-weight: var(--dms-card-header-weight);
               color: var(--dms-text-primary); height: var(--dms-card-header-height); }
.gap         { gap: var(--dms-space-4); }            /* 卡片间距 */
.muted-text  { color: var(--dms-text-secondary); font-size: var(--dms-font-sm); }
```

新增 token：命名 `--dms-<域>-<语义>`，加进 `tokens.scss` 并在注释里说明用途；**不要在组件里另起变量**。
