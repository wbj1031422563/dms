-- 资讯快报定向推送字段手动迁移脚本
-- 适用于 MySQL 5.7+/8.0
-- 执行前请先备份数据

-- 1) 接收范围类型：0 指定用户 / 1 按部门 / 2 全员 / 3 指定用户+部门
ALTER TABLE inform_bulletin_item
    ADD COLUMN scope_type INT NOT NULL DEFAULT 2 COMMENT '接收范围类型：0 指定用户 / 1 按部门 / 2 全员 / 3 指定用户+部门';

-- 2) 目标用户多对多关系表
CREATE TABLE IF NOT EXISTS inform_bulletin_item_target_user (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    bulletinitem_id BIGINT NOT NULL COMMENT '资讯快报 ID',
    users_id BIGINT NOT NULL COMMENT '用户 ID',
    UNIQUE KEY inform_bulletin_item_target_user_uniq (bulletinitem_id, users_id),
    KEY inform_bulletin_item_target_user_users_idx (users_id),
    KEY inform_bulletin_item_target_user_item_idx (bulletinitem_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='资讯快报目标用户';

-- 3) 目标部门多对多关系表
CREATE TABLE IF NOT EXISTS inform_bulletin_item_target_dept (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    bulletinitem_id BIGINT NOT NULL COMMENT '资讯快报 ID',
    dept_id BIGINT NOT NULL COMMENT '部门 ID',
    UNIQUE KEY inform_bulletin_item_target_dept_uniq (bulletinitem_id, dept_id),
    KEY inform_bulletin_item_target_dept_dept_idx (dept_id),
    KEY inform_bulletin_item_target_dept_item_idx (bulletinitem_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci COMMENT='资讯快报目标部门';

-- 4) 已有已发布数据默认设为全员可见（保持原有公开可见性不变）
UPDATE inform_bulletin_item SET scope_type = 2 WHERE scope_type IS NULL;
