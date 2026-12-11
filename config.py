"""全局配置：数据库连接参数与业务常量。

连接参数优先从环境变量读取，未设置时使用下方默认值，
便于在本机与实验室机器之间切换而无需改动业务代码。
"""

import os

# 数据库连接参数（与 sql/schema.sql 中的库名保持一致）
DB_CONFIG = {
    "host": os.getenv("LIBRARY_DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("LIBRARY_DB_PORT", "3306")),
    "user": os.getenv("LIBRARY_DB_USER", "root"),
    "password": os.getenv("LIBRARY_DB_PASSWORD", "yan1234"),
    "database": os.getenv("LIBRARY_DB_NAME", "library_db"),
    "charset": "utf8mb4",
    "connect_timeout": 5,
}

# 应用基础信息
APP_TITLE = "图书借阅管理系统"
APP_ICON = "📚"

# 业务常量
LOAN_DAYS = 30            # 借期（天）
PAGE_SIZE = 10            # 列表默认每页条数
MAX_PAGE_SIZE = 100       # 每页条数上限
PASSWORD_MIN_LEN = 6      # 密码最小长度

# 角色
ROLE_ADMIN = "admin"
ROLE_READER = "reader"
ROLE_LABELS = {ROLE_ADMIN: "管理员", ROLE_READER: "读者"}

# 借阅状态
STATUS_BORROWING = "borrowing"
STATUS_RETURNED = "returned"
STATUS_OVERDUE = "overdue"
STATUS_LABELS = {
    STATUS_BORROWING: "借阅中",
    STATUS_RETURNED: "已归还",
    STATUS_OVERDUE: "已逾期",
}

# Excel 导入图书时必需的表头列
EXCEL_TEMPLATE_COLUMNS = ["isbn", "title", "author", "total", "category", "publisher"]
