-- 领导值班排班表手动迁移脚本
-- 说明：daily_tips.DutySchedule 模型对应表 dvadmin_daily_tip_duty_schedule。
-- 由于 daily_tips 应用未启用 Django 迁移，需手动执行此脚本建表。
-- 适用于 MySQL 5.7+/8.0，表前缀 dvadmin_。
-- 执行前请先备份数据库。

CREATE TABLE IF NOT EXISTS dvadmin_daily_tip_duty_schedule (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '自增主键',
    description VARCHAR(255) DEFAULT NULL COMMENT '描述',
    creator_id BIGINT DEFAULT NULL COMMENT '创建人 ID',
    modifier VARCHAR(255) DEFAULT NULL COMMENT '修改人',
    dept_belong_id VARCHAR(255) DEFAULT NULL COMMENT '数据归属部门',
    update_datetime DATETIME DEFAULT NULL COMMENT '修改时间',
    create_datetime DATETIME DEFAULT NULL COMMENT '创建时间',
    is_deleted TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否删除',
    duty_date DATE NOT NULL COMMENT '值班日期',
    leader_name VARCHAR(64) NOT NULL COMMENT '值班人员',
    leader_title VARCHAR(128) DEFAULT '' COMMENT '职务/部门',
    leader_phone VARCHAR(32) DEFAULT '' COMMENT '联系电话',
    duty_type VARCHAR(16) NOT NULL DEFAULT 'leader' COMMENT '值班类型：leader/ holiday/ night/ other',
    time_slot VARCHAR(16) NOT NULL DEFAULT 'all_day' COMMENT '时段：all_day/ morning/ afternoon/ night',
    remark TEXT COMMENT '值班备注',
    user_id BIGINT DEFAULT NULL COMMENT '关联系统用户 ID',
    sort INT NOT NULL DEFAULT 1 COMMENT '排序',
    KEY dvadmin_daily_tip_duty_schedule_duty_date_idx (duty_date),
    KEY dvadmin_daily_tip_duty_schedule_duty_date_type_idx (duty_date, duty_type),
    KEY dvadmin_daily_tip_duty_schedule_user_idx (user_id),
    UNIQUE KEY dvadmin_daily_tip_duty_schedule_uniq (duty_date, leader_name, time_slot)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='领导值班排班';
