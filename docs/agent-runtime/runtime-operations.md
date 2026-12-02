# Agent Runtime 运行时回收

## 统一回收命令

```powershell
python manage.py cleanup_agent_runtime --dry-run
python manage.py cleanup_agent_runtime
python manage.py cleanup_agent_runtime --stale-seconds 900
```

命令统一处理两类状态：

- `AgentRun` 处于 queued/running，但已经超过 `deadline_at` 或 `lease_expires_at` 的运行，转为 `interrupted`，原因记录为 `timeout`；
- `McpInvocation` 处于 running 且超过 `DMS_MCP_INVOCATION_STALE_SECONDS` 的调用审计，转为 `timeout`，错误码为 `MCP_AUDIT_STALE`。

默认只读检查可以直接作为计划任务运行。生产环境建议先观察 `--dry-run` 输出，再按分钟或更长周期调度正式回收。回收不会删除运行、事件或审计记录，只会补全终态和回收时间。

## 调度建议

Windows 计划任务、Celery Beat、容器 Cron 或 Kubernetes CronJob 都可以调用同一个管理命令。调度器本身不应直接更新 Agent 表；所有状态迁移仍通过 Agent Runtime service 完成，以保证事件链和终态规则一致。

## 监控字段

重点关注：

- Agent Run 的 `status`、`termination_reason`、`error_code`；
- MCP 调用的 `status`、`error_code`、`duration_ms`；
- `MCP_AUDIT_STALE` 数量和连续增长情况；
- `deadline_at` 与 `lease_expires_at` 过期数量；
- 同一 `request_id`、`run_id` 的事件是否能按 `seq` 连续读取。
