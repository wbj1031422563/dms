-- 党委宣传模块定向推送字段手动升级脚本
-- 适用：MySQL 8.x / MariaDB 10.x
-- 执行前请先备份数据；建议在维护窗口运行。

-- 1. 党委宣传主表增加接收范围类型
ALTER TABLE party_committee_item
    ADD COLUMN scope_type INT NOT NULL DEFAULT 3 COMMENT '接收范围类型：0 指定用户 / 1 角色 / 2 部门 / 3 全员 / 4 指定用户+部门'
    AFTER show_on_home;

ALTER TABLE party_committee_item
    ADD INDEX party_committee_item_scope_type_idx (scope_type);

-- 2. 目标用户多对多关系表
CREATE TABLE IF NOT EXISTS party_committee_item_target_user (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    party_committee_item_id BIGINT NOT NULL,
    users_id BIGINT NOT NULL,
    UNIQUE KEY party_committee_item_target_user_uniq (party_committee_item_id, users_id),
    KEY party_committee_item_target_user_users_idx (users_id),
    KEY party_committee_item_target_user_item_idx (party_committee_item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='党委宣传目标用户';

-- 3. 目标部门多对多关系表
CREATE TABLE IF NOT EXISTS party_committee_item_target_dept (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    party_committee_item_id BIGINT NOT NULL,
    dept_id BIGINT NOT NULL,
    UNIQUE KEY party_committee_item_target_dept_uniq (party_committee_item_id, dept_id),
    KEY party_committee_item_target_dept_dept_idx (dept_id),
    KEY party_committee_item_target_dept_item_idx (party_committee_item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='党委宣传目标部门';

-- 4. 目标角色多对多关系表（可选）
CREATE TABLE IF NOT EXISTS party_committee_item_target_role (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    party_committee_item_id BIGINT NOT NULL,
    role_id BIGINT NOT NULL,
    UNIQUE KEY party_committee_item_target_role_uniq (party_committee_item_id, role_id),
    KEY party_committee_item_target_role_role_idx (role_id),
    KEY party_committee_item_target_role_item_idx (party_committee_item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='党委宣传目标角色';

-- 5. 推送记录表：用于记录实际接收人，支持补推时识别新增用户
CREATE TABLE IF NOT EXISTS party_committee_push_record (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    description VARCHAR(255) DEFAULT NULL,
    creator_id BIGINT DEFAULT NULL,
    modifier VARCHAR(255) DEFAULT NULL,
    dept_belong_id VARCHAR(255) DEFAULT NULL,
    update_datetime DATETIME DEFAULT NULL,
    create_datetime DATETIME DEFAULT NULL,
    is_deleted TINYINT(1) NOT NULL DEFAULT 0,
    party_committee_item_id BIGINT NOT NULL,
    recipient_id BIGINT NOT NULL,
    read_status VARCHAR(16) NOT NULL DEFAULT 'unread' COMMENT 'unread/read',
    read_at DATETIME DEFAULT NULL,
    push_status VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/pushed/failed',
    UNIQUE KEY party_committee_push_record_uniq (party_committee_item_id, recipient_id),
    KEY party_committee_push_record_recipient_read_idx (recipient_id, read_status),
    KEY party_committee_push_record_item_read_idx (party_committee_item_id, read_status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='党委宣传推送记录';

-- 6. 将已有已发布数据默认设为全员可见（保持原有公开可见性不变）
UPDATE party_committee_item SET scope_type = 3 WHERE scope_type IS NULL;
