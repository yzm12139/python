SET NAMES utf8mb4;
-- 强制客户端以 utf8mb4 交互，避免 mysql 客户端在 latin1 默认字符集下解析中文别名/数据时报语法错误

-- ============================================================
-- 图书借阅管理系统 数据库结构定义
-- 数据库：MySQL 8.0 / utf8mb4
-- 使用方式：mysql -u root -p < sql/schema.sql
-- ============================================================

DROP DATABASE IF EXISTS library_db;
CREATE DATABASE library_db DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE library_db;

-- ------------------------------------------------------------
-- 1. 用户表：管理员与读者共用，用 role 区分身份
-- ------------------------------------------------------------
CREATE TABLE `user` (
    id            INT           NOT NULL AUTO_INCREMENT COMMENT '用户编号',
    username      VARCHAR(20)   NOT NULL                COMMENT '登录账号',
    password_hash CHAR(64)      NOT NULL                COMMENT '密码哈希(SHA-256)',
    salt          CHAR(32)      NOT NULL                COMMENT '随机盐值',
    role          ENUM('admin','reader') NOT NULL DEFAULT 'reader' COMMENT '角色',
    real_name     VARCHAR(50)   DEFAULT NULL            COMMENT '真实姓名',
    created_at    DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '注册时间',
    PRIMARY KEY (id),
    UNIQUE KEY uk_user_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';

-- ------------------------------------------------------------
-- 2. 分类表：支持一级父子关系（parent_id 为空表示顶级分类）
-- ------------------------------------------------------------
CREATE TABLE category (
    id        INT         NOT NULL AUTO_INCREMENT COMMENT '分类编号',
    name      VARCHAR(50) NOT NULL                COMMENT '分类名称',
    parent_id INT         DEFAULT NULL            COMMENT '上级分类编号',
    PRIMARY KEY (id),
    UNIQUE KEY uk_category_name (name),
    KEY idx_category_parent (parent_id),
    CONSTRAINT fk_category_parent FOREIGN KEY (parent_id)
        REFERENCES category (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='图书分类表';

-- ------------------------------------------------------------
-- 3. 图书表：total 为馆藏总量，stock 为当前可借数量
-- ------------------------------------------------------------
CREATE TABLE book (
    id          INT           NOT NULL AUTO_INCREMENT COMMENT '图书编号',
    isbn        VARCHAR(20)   NOT NULL                COMMENT 'ISBN 号',
    title       VARCHAR(100)  NOT NULL                COMMENT '书名',
    author      VARCHAR(50)   NOT NULL                COMMENT '作者',
    category_id INT           DEFAULT NULL            COMMENT '分类编号',
    publisher   VARCHAR(50)   DEFAULT NULL            COMMENT '出版社',
    total       INT           NOT NULL DEFAULT 1      COMMENT '馆藏总量',
    stock       INT           NOT NULL DEFAULT 1      COMMENT '可借数量',
    created_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '入库时间',
    PRIMARY KEY (id),
    UNIQUE KEY uk_book_isbn (isbn),
    KEY idx_book_title (title),
    KEY idx_book_category (category_id),
    CONSTRAINT fk_book_category FOREIGN KEY (category_id)
        REFERENCES category (id) ON DELETE SET NULL,
    CONSTRAINT ck_book_stock CHECK (stock >= 0 AND total >= 0 AND stock <= total)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='图书表';

-- ------------------------------------------------------------
-- 4. 借阅记录表：status 标识借阅中/已归还/已逾期
-- ------------------------------------------------------------
CREATE TABLE borrow_record (
    id        INT       NOT NULL AUTO_INCREMENT COMMENT '记录编号',
    user_id   INT       NOT NULL                COMMENT '借阅人编号',
    book_id   INT       NOT NULL                COMMENT '图书编号',
    borrow_at DATETIME  NOT NULL                COMMENT '借出时间',
    due_at    DATETIME  NOT NULL                COMMENT '应还时间',
    return_at DATETIME  DEFAULT NULL            COMMENT '归还时间',
    status    ENUM('borrowing','returned','overdue') NOT NULL DEFAULT 'borrowing' COMMENT '状态',
    PRIMARY KEY (id),
    KEY idx_borrow_user (user_id),
    KEY idx_borrow_book (book_id),
    KEY idx_borrow_status (status),
    KEY idx_borrow_due (due_at),
    CONSTRAINT fk_borrow_user FOREIGN KEY (user_id)
        REFERENCES `user` (id) ON DELETE RESTRICT,
    CONSTRAINT fk_borrow_book FOREIGN KEY (book_id)
        REFERENCES book (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='借阅记录表';

-- ------------------------------------------------------------
-- 常用视图：未归还借阅明细（含逾期天数），便于报表查询
-- ------------------------------------------------------------
CREATE VIEW v_active_borrow AS
SELECT r.id,
       u.username,
       u.real_name,
       b.title,
       b.isbn,
       r.borrow_at,
       r.due_at,
       r.status,
       DATEDIFF(NOW(), r.due_at) AS overdue_days
FROM borrow_record r
JOIN `user` u ON r.user_id = u.id
JOIN book b ON r.book_id = b.id
WHERE r.status <> 'returned';
