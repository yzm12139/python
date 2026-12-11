SET NAMES utf8mb4;
-- 强制客户端以 utf8mb4 交互，避免 mysql 客户端在 latin1 默认字符集下解析中文别名/数据时报语法错误

-- ============================================================
-- 图书借阅管理系统 初始化数据
-- 执行顺序：先 schema.sql，再本文件
-- mysql -u root -p library_db < sql/init_data.sql
--
-- 初始账号（密码均为 123456，密码以 sha256(salt + 明文) 存储）：
--   admin    / 123456  管理员
--   reader01 / 123456  读者
--   reader02 / 123456  读者
-- ============================================================

USE library_db;

SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE borrow_record;
TRUNCATE TABLE book;
TRUNCATE TABLE category;
TRUNCATE TABLE `user`;
SET FOREIGN_KEY_CHECKS = 1;

-- ------------------------------------------------------------
-- 1. 用户数据
-- ------------------------------------------------------------
INSERT INTO `user` (id, username, password_hash, salt, role, real_name, created_at) VALUES
(1, 'admin',
 'b95d641f132b5880c5321bbdbdf7444b69a345587a26859400db47b9cc04beca',
 '3f8a1c9d5e7b2a4c6d8e0f1a2b3c4d5e', 'admin', '系统管理员',
 DATE_SUB(NOW(), INTERVAL 90 DAY)),
(2, 'reader01',
 'd68d514c72fa50ddf2e11393e310d65f6f60755c6e7d4cc26c06b799216a9e93',
 '7b2d4f6a8c0e1f3a5b7d9c2e4f6a8b0c', 'reader', '张伟',
 DATE_SUB(NOW(), INTERVAL 60 DAY)),
(3, 'reader02',
 'f6c3225de4ab90a89cea8d6ded9b995b0add2d0850893141f785299285066ff7',
 '9c4e6a8b0d2f4a6c8e1b3d5f7a9c0e2d', 'reader', '李娜',
 DATE_SUB(NOW(), INTERVAL 45 DAY));

-- ------------------------------------------------------------
-- 2. 图书分类
-- ------------------------------------------------------------
INSERT INTO category (id, name, parent_id) VALUES
(1, '计算机', NULL),
(2, '文学', NULL),
(3, '经济管理', NULL),
(4, '历史地理', NULL),
(5, '科普读物', NULL),
(6, '教材', NULL);

-- ------------------------------------------------------------
-- 3. 图书数据（stock 已扣除下方借阅记录中的在借册数）
-- ------------------------------------------------------------
INSERT INTO book (id, isbn, title, author, category_id, publisher, total, stock, created_at) VALUES
(1,  '9787115473898', 'Python编程从入门到实践', 'Eric Matthes',        1, '人民邮电出版社',     5, 4, DATE_SUB(NOW(), INTERVAL 80 DAY)),
(2,  '9787111213826', '算法导论',               'Thomas H. Cormen',    1, '机械工业出版社',     3, 3, DATE_SUB(NOW(), INTERVAL 78 DAY)),
(3,  '9787121344247', '深入理解计算机系统',     'Randal E. Bryant',    1, '电子工业出版社',     2, 2, DATE_SUB(NOW(), INTERVAL 75 DAY)),
(4,  '9787020024759', '红楼梦',                 '曹雪芹',              2, '人民文学出版社',     6, 5, DATE_SUB(NOW(), INTERVAL 70 DAY)),
(5,  '9787532777914', '活着',                   '余华',                2, '上海文艺出版社',     4, 4, DATE_SUB(NOW(), INTERVAL 68 DAY)),
(6,  '9787508678467', '人类简史',               '尤瓦尔·赫拉利',       4, '中信出版社',         4, 4, DATE_SUB(NOW(), INTERVAL 65 DAY)),
(7,  '9787111558422', 'Java编程思想',           'Bruce Eckel',         1, '机械工业出版社',     3, 3, DATE_SUB(NOW(), INTERVAL 60 DAY)),
(8,  '9787302515978', '数据库系统概论',         '王珊',                6, '高等教育出版社',     8, 7, DATE_SUB(NOW(), INTERVAL 55 DAY)),
(9,  '9787040396638', '高等数学（上册）',       '同济大学数学系',      6, '高等教育出版社',    10,10, DATE_SUB(NOW(), INTERVAL 50 DAY)),
(10, '9787521704119', '穷查理宝典',             '彼得·考夫曼',         3, '中信出版社',         2, 2, DATE_SUB(NOW(), INTERVAL 40 DAY)),
(11, '9787544273476', '万历十五年',             '黄仁宇',              4, '生活·读书·新知三联书店', 3, 3, DATE_SUB(NOW(), INTERVAL 35 DAY)),
(12, '9787115475816', '时间简史',               '史蒂芬·霍金',         5, '湖南科学技术出版社', 2, 2, DATE_SUB(NOW(), INTERVAL 20 DAY));

-- ------------------------------------------------------------
-- 4. 借阅记录（3 条在借，其中 1 条已逾期；3 条已归还）
-- ------------------------------------------------------------
INSERT INTO borrow_record (id, user_id, book_id, borrow_at, due_at, return_at, status) VALUES
-- 在借：reader01 借《Python编程从入门到实践》，尚未到期
(1, 2, 1, DATE_SUB(NOW(), INTERVAL 20 DAY), DATE_ADD(NOW(), INTERVAL 10 DAY), NULL, 'borrowing'),
-- 逾期：reader01 借《数据库系统概论》，已超期 10 天
(2, 2, 8, DATE_SUB(NOW(), INTERVAL 40 DAY), DATE_SUB(NOW(), INTERVAL 10 DAY), NULL, 'overdue'),
-- 在借：reader02 借《红楼梦》
(3, 3, 4, DATE_SUB(NOW(), INTERVAL 5 DAY),  DATE_ADD(NOW(), INTERVAL 25 DAY), NULL, 'borrowing'),
-- 已归还：reader02 借阅《算法导论》
(4, 3, 2, DATE_SUB(NOW(), INTERVAL 60 DAY), DATE_SUB(NOW(), INTERVAL 30 DAY),
           DATE_SUB(NOW(), INTERVAL 32 DAY), 'returned'),
-- 已归还：reader01 借阅《活着》
(5, 2, 5, DATE_SUB(NOW(), INTERVAL 45 DAY), DATE_SUB(NOW(), INTERVAL 15 DAY),
           DATE_SUB(NOW(), INTERVAL 18 DAY), 'returned'),
-- 已归还：reader02 借阅《人类简史》
(6, 3, 6, DATE_SUB(NOW(), INTERVAL 25 DAY), DATE_ADD(NOW(), INTERVAL 5 DAY),
           DATE_SUB(NOW(), INTERVAL 8 DAY), 'returned');

-- ------------------------------------------------------------
-- 5. 数据校验
-- ------------------------------------------------------------
SELECT '用户数' AS 项目, COUNT(*) AS 数量 FROM `user`
UNION ALL SELECT '分类数', COUNT(*) FROM category
UNION ALL SELECT '图书种数', COUNT(*) FROM book
UNION ALL SELECT '馆藏总量', IFNULL(SUM(total), 0) FROM book
UNION ALL SELECT '可借册数', IFNULL(SUM(stock), 0) FROM book
UNION ALL SELECT '借阅记录数', COUNT(*) FROM borrow_record
UNION ALL SELECT '在借记录数', COUNT(*) FROM borrow_record WHERE status <> 'returned';
