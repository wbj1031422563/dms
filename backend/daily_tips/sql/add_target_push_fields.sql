-- 日常贴士目标推送字段手动迁移脚本
-- 适用于 MySQL 5.7+/8.0，表前缀 dvadmin_
-- 运行前请确认 TABLE_PREFIX 与数据库一致
--
-- 注意：若此前已按旧映射写入数据（旧映射 0 全员 / 1 指定用户 / 2 按部门 / 3 指定用户+部门），
-- 请手动将历史数据迁移为新映射：旧 0 -> 3，旧 1 -> 0，旧 3 -> 4，旧 2 保持不变。

-- 1) 接收范围类型：0 指定用户 / 1 按角色 / 2 按部门 / 3 全员 / 4 指定用户+部门
ALTER TABLE dvadmin_daily_tip
    ADD COLUMN scope_type INT(11) NOT NULL DEFAULT 3 COMMENT '接收范围' AFTER publish_end;

-- 2) 目标用户 M2M
CREATE TABLE IF NOT EXISTS dvadmin_daily_tip_target_user (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '自增主键',
    dailytip_id BIGINT NOT NULL COMMENT '日常贴士 ID',
    users_id BIGINT NOT NULL COMMENT '用户 ID',
    UNIQUE KEY dvadmin_daily_tip_target_user_unique (dailytip_id, users_id),
    KEY dvadmin_daily_tip_target_user_users (users_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='日常贴士目标用户';

-- 3) 目标部门 M2M
CREATE TABLE IF NOT EXISTS dvadmin_daily_tip_target_dept (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '自增主键',
    dailytip_id BIGINT NOT NULL COMMENT '日常贴士 ID',
    dept_id BIGINT NOT NULL COMMENT '部门 ID',
    UNIQUE KEY dvadmin_daily_tip_target_dept_unique (dailytip_id, dept_id),
    KEY dvadmin_daily_tip_target_dept_dept (dept_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='日常贴士目标部门';

-- 4) 已推送用户 M2M（用于补推去重）
CREATE TABLE IF NOT EXISTS dvadmin_daily_tip_pushed_user (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '自增主键',
    dailytip_id BIGINT NOT NULL COMMENT '日常贴士 ID',
    users_id BIGINT NOT NULL COMMENT '用户 ID',
    UNIQUE KEY dvadmin_daily_tip_pushed_user_unique (dailytip_id, users_id),
    KEY dvadmin_daily_tip_pushed_user_users (users_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='日常贴士已推送用户';
