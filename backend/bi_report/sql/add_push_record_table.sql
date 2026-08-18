-- BI报表推送记录表
-- 说明：该表用于记录 BI 报表已向哪些用户完成推送，支持补推时筛选新增授权用户。
-- 注意：表前缀使用 dvadmin_，与 BiReportPushRecord 模型中的 table_prefix 保持一致。

CREATE TABLE IF NOT EXISTS dvadmin_bi_report_push_record (
    id bigint(20) NOT NULL AUTO_INCREMENT,
    description varchar(255) DEFAULT NULL COMMENT '描述',
    creator_id bigint(20) DEFAULT NULL COMMENT '创建人 ID',
    modifier varchar(255) DEFAULT NULL COMMENT '修改人',
    dept_belong_id varchar(255) DEFAULT NULL COMMENT '数据归属部门',
    update_datetime datetime(6) DEFAULT NULL COMMENT '修改时间',
    create_datetime datetime(6) DEFAULT NULL COMMENT '创建时间',
    report_id bigint(20) NOT NULL COMMENT 'BI 报表 ID',
    user_id bigint(20) NOT NULL COMMENT '目标用户 ID',
    pushed_at datetime(6) NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '推送时间',
    PRIMARY KEY (id),
    UNIQUE KEY dvadmin_unique_bi_report_push_record_report_user (report_id, user_id),
    KEY dvadmin_idx_bi_report_push_report_id (report_id),
    KEY dvadmin_idx_bi_report_push_user_id (user_id),
    KEY dvadmin_idx_bi_report_push_pushed_at (pushed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='BI报表推送记录';
