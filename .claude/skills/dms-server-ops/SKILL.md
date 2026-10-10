---
name: dms-server-ops
description: DMS 服务器运维知识库 — 服务器/数据库/配置/部署/故障排查的完整操作手册。当需要操作服务器、部署代码、备份恢复数据库、排查 IAM 或 Nginx 问题时使用。
---

# DMS 服务器运维手册

## 1. 服务器访问

| 项目      | 值                                     |
| --------- | -------------------------------------- |
| 服务器 IP | `10.4.1.161`（内网，需通过堡垒机）     |
| 堡垒机    | `https://blj.lovol.com`（网页登录）    |
| SSH 端口  | 22                                     |
| 登录账号  | `root` / `wangbaijing`                 |
| 登录密码  | `root` / `WANG#jing253`                |
| 终端工具  | Putty（堡垒机内） / WinSCP（文件传输） |

**注意：** 本机无法直连服务器，所有操作通过堡垒机网页 + Putty 完成。

---

## 2. 部署结构

```
/opt/dms/
├── backend/                 # Django 后端（systemd: dms-backend）
│   ├── conf/env.py          # ★ 核心配置（数据库/Redis/MinIO/IAM密钥）
│   ├── iam_integration/     # IAM 集成（21个BIM接口+SM4）
│   ├── daily_tips/          # 日常贴士
│   ├── dvadmin/             # 系统框架
│   └── logs/                # server.log / error.log
├── web/dist/                # 前端编译产物（Nginx 静态目录）
├── venv/                    # Python 虚拟环境
└── (tar.gz 部署包)
```

**systemd 服务：**

```
WorkingDirectory=/opt/dms/backend
ExecStart=/opt/dms/venv/bin/uvicorn application.asgi:application --host 0.0.0.0 --port 8000 --workers 8
```

---

## 3. 数据库

| 项目   | 值                                                     |
| ------ | ------------------------------------------------------ |
| MySQL  | Docker 容器（`docker ps \| grep mysql`）               |
| 密码   | `DmsMysql@2024`                                        |
| 主库   | `dms`                                                  |
| KPI库  | `kpi_db`                                               |
| 表前缀 | `dvadmin_`                                             |
| 用户表 | `dvadmin_system_users`（含 dept_id / section_dept_id） |
| 部门表 | `dvadmin_system_dept`（key 为 IAM 编码）               |

**常用 SQL 别名：**

```bash
CONTAINER=$(docker ps --format '{{.Names}}' | grep -i mysql | head -1)
docker exec -i "$CONTAINER" mysql -uroot -pDmsMysql@2024 -e "USE dms; ..." 2>/dev/null
```

**备份命令：**

```bash
docker exec -i "$CONTAINER" mysqldump -uroot -pDmsMysql@2024 --single-transaction --routines --triggers --databases dms kpi_db > /opt/dms_full_backup_$(date +%Y%m%d_%H%M).sql
```

**★ 自动备份体系（2026-09-24 v2 重写，去 docker 依赖）：**

| 项       | 值                                                                                      |
| -------- | --------------------------------------------------------------------------------------- |
| 脚本     | `/opt/db_backup.sh`（每日凌晨 3:00，cron）                                              |
| 备份方式 | 优先本机 `mysqldump`（凭据走 `/tmp/.mybackup_*.cnf` 0600 临时文件，不进命令行/ps）；无 mysqldump 时回退 `manage.py dumpdata` |
| 备份目录 | `/opt/backups/dms_db_backup_YYYYMMDD_HHMMSS.sql.gz`（gzip 约 4.6M，原始 SQL 约 33M）    |
| 清理策略 | `find -mtime +14 -delete` 自动删 14 天前备份（只匹配 .gz / dumpdata .json，不动手动 .sql） |
| 日志     | `/var/log/db_backup.log`（脚本内 exec 重定向，成功失败都在这；不再发 root 邮件）        |
| 失败检测 | mysqldump 非零退出即报错；SQL < 100KB 判定异常并保留原文件待排查；脚本内必须 `export DJANGO_SETTINGS_MODULE=application.settings` |

**⚠️ 2026-09-24 教训**：8-20 旧版脚本用 `docker exec mysqldump`，服务器卸掉 docker 后每天 03:00 静默失败（报错只在 root 邮件），**数据库曾 17 天零自动备份（9-07~9-24）**才被发现。排查线索：`ls -lt /opt/backups/` 看最新备份 mtime + `tail /var/spool/mail/root` 看 cron 报错。9-20 重写 clear_login_locks/weekly_login_report 时**漏掉了 db_backup.sh**，这次一并修复。

**cron 任务清单（当前）：**

```bash
0 2 * * *  /opt/clear_login_locks.sh >> /var/log/clear_login_locks.log 2>&1   # 每天2点 解锁账号（2026-09-20 改 Django ORM 版）
0 8 * * 1  /opt/weekly_login_report.sh >> /var/log/weekly_login_report.log 2>&1   # 周一8点 周登录报表（调 /opt/iam_weekly_report.py，输出 /opt/iam_reports/）
0 3 * * *  /opt/db_backup.sh                # 每天3点 数据库备份+14天清理（2026-09-24 v2 去 docker）
30 2 * * * /usr/local/bin/check_help.sh     # 每天2:30 巡检（注意：在 /usr/local/bin/ 不是 /opt/）
35 3 * * * /opt/clear_stale_message_unread.sh   # 每天3:35 消息中心30天未读清理+孤立行+刷SSE缓存（2026-09-24 重建，9-07 方案此前从未部署）
```

⚠️ **2026-09-24 核对实际 crontab 发现并修正**：9-07 记录的 `/opt/clear_stale_message_unread.sh`（3:35）**当时只写了方案，从未真正部署**（服务器无此脚本、cron 无此条目、/var/log/cron 无执行记录）。当日已重建脚本（Django ORM：30 天前未读置已读 + `exclude(messagecenter_id__in=MessageCenter.objects.values('id'))` 删孤立行 + 刷 SSE 缓存）并补回 cron。日志 `/var/log/clear_stale_message_unread.log`。

### 消息中心未读/角标（★ 2026-09-07 排查沉淀）

**表结构（易错！）：**
- 消息主表 `dvadmin_message_center`（target_type 3=系统全员通知）
- 收件人未读表 `dvadmin_message_center_target_user` —— **表名没有中间 system**（table_prefix 只加在开头），SQL 写错会 1146 且被 `2>/dev/null` 吞成空输出，易误判"数据为空"

**角标数字链路：**
- websocket 连接（`/ws/<jwt>/`，websocketConfig.py）时：未读>0 推"请查看您的未读消息~"+unread=N，否则推"您已上线"unread=0
- SSE（`/sse/?token=`，sse_views.py）：**只在 `last_db_change_time` 缓存变化后推一次**真实未读数（首连不推）——SQL 直改数据后必须手动 `cache.set('last_db_change_time', time.time())` 否则在线页面角标不变
- 前端 store `messageCenter.ts` → user.vue 铃铛 badge

**"全员每账号固定 N 条未读清不掉"的根因：**
- 系统群发（target_type=3）给**全部 IAM 账号**各插一行 target_user，含从不登录的账号
- 大量历史群发积累 → 全库数万未读（实测 43442 条），每个人看到的固定 20 条是同一批历史群发
- 单条"查看"才标已读，用户不看就永远挂角标

**根治三件套：**
1. 前端机制：mark_all_read 接口（白名单免按钮权限）+ 进消息中心页自动清 + 铃铛"全部已读"按钮
2. cron：`/opt/clear_stale_message_unread.sh`（30 天前未读置已读 + 清孤立行 + 刷 SSE 缓存）
3. 规范：系统群发前评估必要性；ORM 删除消息会级联删 target_user 行（Django 层 CASCADE，db_constraint=False 只关数据库约束）

**清零命令模板（ORM 触发信号，勿用裸 SQL 否则角标不刷新）：**
```bash
cd /opt/dms/backend && DJANGO_SETTINGS_MODULE=application.settings /opt/dms/venv/bin/python3 manage.py shell -c "
from dvadmin.system.models import MessageCenterTargetUser as M
from django.core.cache import cache
import time
q = M.objects.filter(is_read=0); print('清零条数:', q.count())
q.update(is_read=True)
cache.set('last_db_change_time', time.time(), timeout=None)"
```

**⚠️ 批量部署粘贴教训（2026-09-07）：** 整块粘贴多行命令时，若前一条命令未结束（如 docker exec 等待中），后续行只被回显不执行——tar 等关键命令**逐条执行**，且解压后用 `grep -c` / `ls -la` 验证 mtime 确认真的生效。

**手动备份（部署前必做）：**

```bash
mkdir -p /opt/backups
docker exec -i "$CONTAINER" mysqldump -uroot -pDmsMysql@2024 --single-transaction --routines --triggers --databases dms kpi_db > /opt/backups/dms_db_backup_$(date +%Y%m%d_%H%M%S).sql
cp -r /opt/dms/web/dist /opt/backups/web_dist_backup_$(date +%Y%m%d_%H%M%S)
tar -czf /opt/backups/backend_backup_$(date +%Y%m%d_%H%M%S).tar.gz -C /opt/dms backend
```

---

## 4. 关键配置文件

| 文件                                         | 内容                                                   |
| -------------------------------------------- | ------------------------------------------------------ |
| `/opt/dms/backend/conf/env.py`               | MySQL/Redis/MinIO 密码、IAM 密钥、SM4 开关             |
| `/opt/dms/backend/iam_integration/config.py` | IAM AppID、SM4密钥、认证路径                           |
| `/etc/nginx/conf.d/dms.conf`                 | Nginx 站点（80端口、/api/ 代理、/api/api/ 双前缀修复） |
| `/etc/nginx/conf.d/iam-7001.conf`            | IAM 专用 7001 端口                                     |
| `/etc/systemd/system/dms-backend.service`    | 后端服务定义                                           |

**Nginx 检查：** `nginx -t` && `ss -tlnp | grep -E ':80|:8000|:7001'`

---

## 5. IAM 集成关键知识

### 字段映射（★ 易错点）

| IAM 定义 | IAM 字段    | DMS 存储          | 优先级   |
| -------- | ----------- | ----------------- | -------- |
| 所在科室 | `bm`        | `dept_id`         | **优先** |
| 所在部门 | `sectionBm` | `section_dept_id` | 兜底     |

代码逻辑（views.py 两处）：

```python
resolved_bm = bm if bm else section_bm  # bm优先（科室）
```

### 认证配置

- AppID: `LovolDMS`
- IAM 地址: `https://iam.weichai.com`（正式）/ `iamtest.weichai.com`（测试）
- 密码传输: 明文（IAM 生产环境接受明文，SM4 加密密码反而报错）
- SM4 密钥（BIM数据同步）: `K7M2XQ9FVT3BGL6R`
- BIM 同步账号: `dms_bim_sync` / `Dms#Bim@Sync!2026#Kx9`
- 签名验证: `IAM_SYNC_SIGNATURE_VERIFY=False`（当前关闭）

### 已知坑

- IAM 密码**不支持 `<>` 尖括号**（返回 Parameters_missing）→ 已加友好提示
- `IAM_SYNC_LOG_REQUESTS=True` 可追踪推送数据（日志: `journalctl -u dms-backend | grep UserCreate/UserUpdate`）
- 组织编码如 `11000125`=研发数据工程管理部，`11000121`=收获机械研究院，`11000143`=液压电控技术中心

### IAM 登录日志（2026-08-14 新增）

- `login_type=3` 标识 IAM 登录（model choices 只有 1=普通/2=微信，3 为扩展值）
- `auth_views.py` 的 `_save_iam_login_log()` 写入，与本地登录同表 `dvadmin_system_login_log`
- 周报脚本：`/opt/weekly_login_report.sh`（按周统计人次/IP数/账号数 + 活跃账号TOP10）
- 统计 SQL：

```sql
SELECT YEARWEEK(create_datetime,1) AS 周, COUNT(*) AS 人次,
  COUNT(DISTINCT ip) AS IP数, COUNT(DISTINCT username) AS 账号数
FROM dvadmin_system_login_log WHERE login_type=3
GROUP BY YEARWEEK(create_datetime,1) ORDER BY 周 DESC;
```

### SSO 免密跳转

- ⚠️ **机制已澄清（2026-09-18）**：出站免密靠 **IDP 域 Cookie**，不是后端换票。
  登录时前端 JSONP 调 `setIDPCookie` 在 `iam.weichai.com` 域种 Cookie → 跳转目标系统 →
  **目标系统自己**调 `getIDPToken` 读 Cookie 换 tokenId。本系统不做换票动作。
- 原先基于 `getSSOSecurityCode` 的实现在官方文档中**不存在**，且生产库 21 条记录
  `iam_target_system_id` 全为空从未执行，已于 2026-09-18 移除。
- `sso_apps/views.py` 的 `iam_redirect` action 现仅记日志后 302 到目标 URL，
  不再要求前端传 `iamTokenId`（票据不应进 URL / 浏览器历史 / nginx 访问日志）。
- **未打通的前提**：浏览器需持有 IAM 域 SSO Cookie（跨站写法可能被浏览器拦截）。
  验证步骤见 `docs/IAM出站SSO-浏览器Cookie验证.md`

---

## 6. 部署流程（★ 标准操作）

```bash
# 1. 备份
cp 目标文件 目标文件.bak
cp -r /opt/dms/web/dist /opt/dms/web/dist.bak

# 2. 部署（tar.gz 上传到 /opt/ 后）
tar -xzf /opt/xxx.tar.gz -C /opt/dms/

# 3. 数据库迁移（如有模型变更，必须执行！）
cd /opt/dms/backend
DJANGO_SETTINGS_MODULE=application.settings /opt/dms/venv/bin/python3 manage.py makemigrations
DJANGO_SETTINGS_MODULE=application.settings /opt/dms/venv/bin/python3 manage.py migrate

# 4. 重启
systemctl restart dms-backend
nginx -s reload

# 5. 验证
curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/api/init/settings/
```

### ★ 部署事故教训

1. **模型+序列化器+视图+迁移必须一起打包** — 缺迁移会导致 `ImportError: cannot import name 'DutySchedule'`
2. **服务器 cp 被别名成 cp -i** — 覆盖文件用 `\cp -f` 或 `cat a > b`
3. **部署后必须验证** — `curl` API 状态码 + `grep` 检查关键代码
4. **部署包覆盖同名迁移文件会导致 KeyError**（2026-08-18 事故）— 本地 git 与服务器的迁移线已分叉：
   - 服务器本地生成过：`0003_remove_dailytip_replaces`、`0004_remove_dailytip_external_url`、`0005_alter_attachment_mime_type_length`、`0006_publish_window_date_fields`、各模块 `attachment_download_fields`、`bireport_type`
   - 本地 git 的 `0001_initial`/`0002` 与服务器版内容不同（缺 replaces/external_url 字段），**直接解压覆盖会破坏已应用迁移的 state**
   - ✅ 正确做法：解压备份 → `\rm -rf` 当前 migrations → `\cp -rf` 备份版 → **只拷回部署包中"备份里没有的"新增迁移** → `makemigrations --merge --noinput` → `migrate`
5. **重复迁移用 --fake**：同字段的重复迁移（如 sso_apps 新旧两个 iam_target_system_id）用 `migrate <app> <migration> --fake` 跳过
6. **rm 也被别名成 rm -i** — 批量删除用 `\rm -rf`
7. **公开内容被部门级数据过滤误伤**（DataLevelPermissionMargeFilter）：
   - 现象：普通用户看不到公开内容（贴士/资讯快报/图库相册与图片），超管正常
   - 根因：`CustomModelViewSet.extra_filter_class` 默认含 `DataLevelPermissionMargeFilter`，按 `dept_belong_id`（创建人部门）过滤
   - 修复：公开内容模块的 ViewSet 加 `extra_filter_class = []`
   - ✅ 已修模块：daily_tips（贴士/分类）、inform_bulletin（资讯快报）、gallery（相册+图片，2026-09-04）
   - ⚠️ 新增公开内容模块时先检查是否禁用部门过滤
8. **conf/env.py 三副本分叉，部署包绝不能带 conf/**（2026-09-24 排查 IAM 配置时确认）：
   - 服务器 `/opt/dms/backend/conf/env.py`（≥126 行）是**唯一完整真值**：IAM_BASE_URL/IAM_APP_ID 默认值被就地改成生产值（`https://iam.weichai.com` / `LovolDMS`），未用环境变量（5 个 IAM 环境变量全未设置）
   - 本地 `backend/conf/env.py`（83 行，残缺存根，默认 `iamtest.weichai.com` / `RDP`）与 `docs/server-config/env.py`（75 行脱敏备份，同为测试默认值）都不是真值，且**三份都不在 git**
   - 危险场景：部署包若含 `backend/conf/`，解压会把服务器配置回落成测试值 → IAM 登录全断、DB 密码变 `123456` 连不上库
   - ✅ 防护：打包必须 `--exclude='backend/conf' --exclude='backend/logs' --exclude='backend/media' --exclude='__pycache__'`；服务器侧解压前 `tar -tzf | grep -E "backend/conf/"` 预检；部署后 `manage.py shell -c` 验证 `settings.IAM_BASE_URL` 无 `iamtest`；服务器 env.py 已备份到 `/opt/backups/env.py.<日期>`

### 菜单按钮权限补充（值班排班 2026-08-18 已建）

- 菜单表 `dvadmin_system_menu`：领导排班 id=71，挂日常贴士(61)下，component=`daily_tips/duty_schedule/index`
- 按钮表 `dvadmin_system_menu_button`：14 个 duty 按钮（value 前缀 dutyQuery/dutyCalendar/dutyPush...），method: 0=GET 1=POST 2=PUT 3=DELETE
- 角色关联 `dvadmin_role_menu_button_permission`：admin 角色(id=1) data_range=3
- SQL 模板：`/tmp/add_duty_buttons.sql`（菜单 INSERT → LAST_INSERT_ID → 按钮 VALUES → INSERT..SELECT 关联）

### 权限问题排查速查（2026-08-18 总结）

**错误文案与含义**（前端 service.ts 拦截器格式 `msg: url`）：

| 文案                       | 后端来源                                               | 含义                     |
| -------------------------- | ------------------------------------------------------ | ------------------------ |
| `您没有执行该操作的权限。` | DRF PermissionDenied 中文翻译 → CustomExceptionHandler | 按钮权限不匹配           |
| `接口地址不正确`           | exception.py 的 Http404 分支                           | 资源不存在（含重复删除） |

**关键知识点**：

1. **has_api_permission 匹配规则**（permission.py）：请求 `api:method` 与角色按钮 pattern 正则匹配；按钮 api 里 `{id}` → `([a-zA-Z0-9-]+)`。**method 必须完全匹配**（0=GET 1=POST 2=PUT/PATCH 3=DELETE）
2. **按钮表可能缺 GET 详情定义**：`/api/system/user/{id}/` 原来只有 PUT/DELETE 按钮，OrgUserPicker 回显调 GET 永远 403 → 已补 `userDetail` 按钮
3. **OrgUserPicker 依赖 4 个接口**，发布内容的角色（4-11 专业管理员）都要有：
   - `GET /api/system/user/`（全局搜人）
   - `GET /api/system/user/{id}/`（回显已选，需 userDetail 按钮）
   - `GET /api/system/dept/all_dept/`（部门树）
   - `GET /api/system/dept/users_by_dept/`（部门用户，IsAuthenticated 免按钮）
4. **超管 is_superuser 绕过一切按钮权限** → 排查权限时用普通用户测，别用超管（测不出问题）
5. **前端静默处理**：service.ts 的 `case 4000` 可对特定 URL 调 `errorCreate(msg, false)` 静默（me 接口已加）
6. **角色补权限 SQL 模板**：`INSERT INTO dvadmin_role_menu_button_permission ... SELECT r.id, mb.id, 3 ... WHERE NOT EXISTS`（data_range=3 全部数据）

---

## 7. 版本管理

| 服务器 tar.gz                                    | 内容                                                                                 |
| ------------------------------------------------ | ------------------------------------------------------------------------------------ |
| `dev_update-20260806稳定版本(日历更新前).tar.gz` | ★ 稳定版（前端+3个后端文件）                                                         |
| `dev_update_20260806日历排版开发.tar.gz`         | 日历开发版（有 DutySchedule，缺迁移→事故源）                                         |
| `dms_full_backup_20260807_1730.sql`              | 8月7日完整数据库备份（部门数据正确版）                                               |
| `duty_schedule_iam_fix.tar.gz`                   | 排班日历+IAM修复（本机打包，未完整部署）                                             |
| `iam_login_log.tar.gz`                           | IAM 登录日志修复（login_type=3，已部署 ✅）                                          |
| `backend_deploy_20260818.tar.gz`                 | ★ 2026-08-18 部署：定向推送(4+1模块)+部门层级选人+排班提醒推送+首页优化（已部署 ✅） |
| `web_deploy_20260818.tar.gz`                     | 同上（前端 dist）                                                                    |
| `backend_backup_20260818.tar.gz`                 | ★ 8月18日部署前备份（服务器 /opt/backups/，三份：DB+dist+后端）                      |

**git 版本（本机）：**

- `09f07ef` = 最新（值班排班详情面板+按月列表视图）
- `6789da9` = 首页值班横幅+个人排班弹窗
- `0e2f812` = 日历增强（阴历/节气/节假日）
- `cb63ca7` = 排班日历完整实现（含迁移文件）
- `e5201a9` = 排班日历之前的稳定版（服务器当前后端）

**本机 server_snapshot/ 目录（2026-08-14 从服务器下载）：**

- `conf/env.py` — 服务器生产配置（MySQL/Redis/MinIO/IAM 密钥）
- `iam_integration/config.py` — 生产 IAM 配置（AppID/SM4 密钥）
- `iam_integration/auth_views.py` / `views.py` — 服务器实际运行版本
- ⚠️ 含生产密钥，已在 .gitignore，禁止提交 git

---

## 8. 快速故障排查

| 症状             | 排查命令                                                                             |
| ---------------- | ------------------------------------------------------------------------------------ |
| 前端报"网关错误" | `systemctl status dms-backend` + `curl 127.0.0.1:8000/api/init/settings/`            |
| API 500          | `journalctl -u dms-backend --since "5 min ago" \| grep -i "error\|import"`           |
| 导入错误         | `grep -rn "类名" /opt/dms/backend/` 找残留引用                                       |
| IAM 登录失败     | `journalctl \| grep "IAM\|authenticate"` 看错误码（001密码错/004锁定/invalid_appId） |
| 部门不对         | 查 `dvadmin_system_users.dept_id` 和 `section_dept_id`                               |
| 权限不足         | 查 `dvadmin_role_menu_button_permission` 补按钮                                      |

**一键补全 admin 按钮权限：** `bash /opt/fix_admin_buttons.sh`

---

## 9. 常用运维命令速查

```bash
# 重启服务
systemctl restart dms-backend

# 查日志（实时）
journalctl -u dms-backend -f

# 查错误日志文件
tail -100 /opt/dms/backend/logs/error.log

# 前端部署（替换 dist）
rm -rf /opt/dms/web/dist && tar -xzf xxx.tar.gz -C /opt/dms/ && nginx -s reload

# MySQL 快速查询
docker exec -i "$CONTAINER" mysql -uroot -pDmsMysql@2024 -e "USE dms; SHOW TABLES;" 2>/dev/null

# 每天自动解锁账号（已配置 cron 凌晨2点）
crontab -l
```

---

## 10. 服务器定时任务（cron 清单）

| cron        | 脚本                          | 说明                                |
| ----------- | ----------------------------- | ----------------------------------- |
| `0 2 * * *` | `/opt/clear_login_locks.sh`   | 每天凌晨 2 点：清零 login_error_count 并解锁「因登录失败被锁」的账号（**不动**管理员手动停用的账号） |
| `0 8 * * 1` | `/opt/weekly_login_report.sh` | 每周一 8 点生成 IAM 登录周报（login_type=3）到 `/opt/iam_reports/`：txt/json + 周汇总/部门统计/部门统计按周/按月/活跃账号Top20 五个 CSV（utf-8-sig，Excel 直接打开） |
| `0 3 * * *` | `/opt/db_backup.sh`           | 每天凌晨 3 点数据库备份 + 30 天清理 |
| `30 2 * * *` | `/usr/local/bin/check_help.sh` | 服务器巡检 |

**查看/修改：** `crontab -l` / `crontab -e`

**✅ 2026-09-20 已修复**：`clear_login_locks.sh` 与 `weekly_login_report.sh` 原版用 `docker exec mysql`（cron 环境找不到 docker + 明文 root 密码），从未跑成功过。已重写为 **Django ORM 版**（`/opt/dms/venv/bin/python3 manage.py shell`）：不依赖 docker、无密码、按北京时间统计。旧版 clear_login_locks.sh 还会解锁**所有** is_active=0 账号（含手动停用），新版只解锁 `is_active=0 AND login_error_count>=5`。

---

## 11. 访问统计（登录数据 SQL）

> 登录日志表 `dvadmin_system_login_log`，`login_type=3` 为 IAM 统一认证登录（1=本地普通，2=微信）。统计 IAM 访问用 login_type=3；统计全部访问则去掉该条件。

```bash
CONTAINER=$(docker ps --format '{{.Names}}' | grep -i mysql | head -1)

# 1. 上周总体（周一~周日，人次/IP数/账号数）
docker exec -i "$CONTAINER" mysql -uroot -pDmsMysql@2024 -e "
USE dms;
SELECT
  DATE_SUB(CURDATE(), INTERVAL WEEKDAY(CURDATE())+7 DAY) AS 上周一,
  DATE_SUB(CURDATE(), INTERVAL WEEKDAY(CURDATE())+1 DAY) AS 上周日,
  COUNT(*) AS 人次,
  COUNT(DISTINCT ip) AS IP数,
  COUNT(DISTINCT username) AS 账号数
FROM dvadmin_system_login_log
WHERE login_type=3
  AND create_datetime >= DATE_SUB(CURDATE(), INTERVAL WEEKDAY(CURDATE())+7 DAY)
  AND create_datetime <  DATE_SUB(CURDATE(), INTERVAL WEEKDAY(CURDATE()) DAY);
" 2>/dev/null

# 2. 上周每日趋势
docker exec -i "$CONTAINER" mysql -uroot -pDmsMysql@2024 -e "
USE dms;
SELECT DATE_FORMAT(create_datetime, '%m-%d') AS 日期,
  COUNT(*) AS 人次, COUNT(DISTINCT username) AS 账号数
FROM dvadmin_system_login_log
WHERE login_type=3
  AND create_datetime >= DATE_SUB(CURDATE(), INTERVAL WEEKDAY(CURDATE())+7 DAY)
  AND create_datetime <  DATE_SUB(CURDATE(), INTERVAL WEEKDAY(CURDATE()) DAY)
GROUP BY DATE(create_datetime) ORDER BY DATE(create_datetime);
" 2>/dev/null

# 3. 上周活跃账号 TOP10
docker exec -i "$CONTAINER" mysql -uroot -pDmsMysql@2024 -e "
USE dms;
SELECT username, COUNT(*) AS 登录次数, COUNT(DISTINCT ip) AS IP数
FROM dvadmin_system_login_log
WHERE login_type=3
  AND create_datetime >= DATE_SUB(CURDATE(), INTERVAL WEEKDAY(CURDATE())+7 DAY)
  AND create_datetime <  DATE_SUB(CURDATE(), INTERVAL WEEKDAY(CURDATE()) DAY)
GROUP BY username ORDER BY 登录次数 DESC LIMIT 10;
" 2>/dev/null

# 4. 整体概况（上线至今）
docker exec -i "$CONTAINER" mysql -uroot -pDmsMysql@2024 -e "
USE dms;
SELECT
  MIN(DATE(create_datetime)) AS 最早登录日,
  MAX(DATE(create_datetime)) AS 最近登录日,
  COUNT(*) AS 总人次,
  COUNT(DISTINCT username) AS 总账号数,
  COUNT(DISTINCT ip) AS 总IP数
FROM dvadmin_system_login_log WHERE login_type=3;
" 2>/dev/null

# 5. 按周趋势（每周人次/账号数/IP数）
docker exec -i "$CONTAINER" mysql -uroot -pDmsMysql@2024 -e "
USE dms;
SELECT
  DATE_FORMAT(DATE_SUB(DATE(create_datetime), INTERVAL WEEKDAY(create_datetime) DAY), '%Y-%m-%d') AS 周起始,
  COUNT(*) AS 人次,
  COUNT(DISTINCT username) AS 账号数,
  COUNT(DISTINCT ip) AS IP数
FROM dvadmin_system_login_log
WHERE login_type=3
GROUP BY 周起始 ORDER BY 周起始;
" 2>/dev/null

# 6. 按部门分布（IAM 账号按 dept_id 归属）
docker exec -i "$CONTAINER" mysql -uroot -pDmsMysql@2024 -e "
USE dms;
SELECT d.name AS 部门, COUNT(DISTINCT l.username) AS 账号数, COUNT(*) AS 人次
FROM dvadmin_system_login_log l
LEFT JOIN dvadmin_system_users u ON u.username = l.username
LEFT JOIN dvadmin_system_dept d ON d.id = u.dept_id
WHERE l.login_type=3
GROUP BY d.name ORDER BY 账号数 DESC LIMIT 20;
" 2>/dev/null
```

```

```
