"""数据库连接的创建、事务控制与常用查询封装。

业务代码不直接调用 pymysql.connect，统一经由本模块，
保证“异常回滚、连接释放”两件事只在一个地方实现。
"""

from contextlib import contextmanager

import pymysql

from common.exceptions import DbError, DuplicateError
from config import DB_CONFIG


def _connect():
    """按配置建立一条新连接，失败时抛出可读的 DbError。"""
    try:
        return pymysql.connect(
            host=DB_CONFIG["host"],
            port=DB_CONFIG["port"],
            user=DB_CONFIG["user"],
            password=DB_CONFIG["password"],
            database=DB_CONFIG["database"],
            charset=DB_CONFIG["charset"],
            connect_timeout=DB_CONFIG.get("connect_timeout", 5),
            autocommit=False,
        )
    except pymysql.MySQLError as exc:
        raise DbError(
            "数据库连接失败，请确认 MySQL 服务已启动，"
            f"并检查 config.py 中的主机、端口、账号与库名：{exc}"
        ) from exc


@contextmanager
def get_cursor(commit: bool = False):
    """统一管理连接的创建、游标、提交与关闭。

    commit=True 时在代码块正常结束后提交；出现任何异常则回滚并向上抛出，
    因此借出、归还等多步写操作只要包在同一个 with 中即构成单事务。
    """
    conn = _connect()
    cursor = conn.cursor(pymysql.cursors.DictCursor)
    try:
        yield cursor
        if commit:
            conn.commit()
    except pymysql.err.IntegrityError as exc:
        conn.rollback()
        raise DuplicateError(f"数据违反唯一性或完整性约束：{exc}") from exc
    except pymysql.MySQLError as exc:
        conn.rollback()
        raise DbError(f"数据库操作失败：{exc}") from exc
    except Exception:
        conn.rollback()
        raise
    finally:
        try:
            cursor.close()
        finally:
            conn.close()


def query_all(sql: str, params=None) -> list:
    """执行查询并返回全部结果（字典列表）。"""
    with get_cursor() as cur:
        cur.execute(sql, params or ())
        return list(cur.fetchall())


def query_one(sql: str, params=None):
    """执行查询并返回首行字典，无结果返回 None。"""
    with get_cursor() as cur:
        cur.execute(sql, params or ())
        return cur.fetchone()


def query_value(sql: str, params=None, default=0):
    """执行单值查询（如 COUNT / SUM），无结果时返回默认值。"""
    with get_cursor() as cur:
        cur.execute(sql, params or ())
        row = cur.fetchone()
        if not row:
            return default
        value = next(iter(row.values()), None)
        return default if value is None else value


def execute(sql: str, params=None) -> int:
    """执行单条写语句并返回受影响行数。"""
    with get_cursor(commit=True) as cur:
        cur.execute(sql, params or ())
        return cur.rowcount


def ping() -> bool:
    """连通性自检，供程序启动时判断数据库是否可用。"""
    with get_cursor() as cur:
        cur.execute("SELECT 1 AS ok")
        row = cur.fetchone()
        return bool(row and row.get("ok") == 1)
