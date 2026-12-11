"""自定义异常体系。

业务层通过抛出 BizError 及其子类表达“可预期的失败”，
UI 层统一捕获后转成用户可读的提示，程序不会中断。
"""


class BizError(Exception):
    """业务异常基类：消息可直接展示给用户。"""

    def __init__(self, message: str = "操作失败"):
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:  # pragma: no cover - 仅用于日志与调试
        return self.message


class ParamError(BizError):
    """参数缺失或格式非法。"""


class PermissionDenied(BizError):
    """当前角色无权执行该操作。"""


class StockNotEnough(BizError):
    """图书可借库存不足。"""


class DuplicateError(BizError):
    """唯一约束冲突，如账号已注册、ISBN 已存在。"""


class NotFoundError(BizError):
    """目标数据不存在或已被删除。"""


class DbError(BizError):
    """数据库连接失败或 SQL 执行失败。"""
