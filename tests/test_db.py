"""common/db 数据库封装层测试：提交、回滚、连接关闭与查询封装。"""

from __future__ import annotations

import pymysql
import pytest
from fakes import FakeConnection

from common import db
from common.exceptions import BizError, DbError

pytestmark = pytest.mark.unit


@pytest.fixture
def patched(monkeypatch):
    """替换与 MySQL 的连接工厂，返回脚本化连接。"""

    def _make(script: list[dict] | None = None) -> FakeConnection:
        conn = FakeConnection(script)
        monkeypatch.setattr(db, "_connect", lambda: conn)
        return conn

    return _make


# ---------------------------------------------------------------- get_cursor
def test_get_cursor_commits_on_success_when_commit_true(patched):
    conn = patched([{"expect": "UPDATE book", "rowcount": 1}])
    with db.get_cursor(commit=True) as cur:
        cur.execute("UPDATE book SET stock=stock-1 WHERE id=%s", (1,))

    assert conn.commits == 1
    assert conn.rollbacks == 0
    assert conn.cursor_obj.closed is True
    assert conn.closed == 1


def test_get_cursor_skips_commit_by_default(patched):
    conn = patched([{"expect": "SELECT 1"}])
    with db.get_cursor() as cur:
        cur.execute("SELECT 1")

    assert conn.commits == 0
    assert conn.rollbacks == 0
    assert conn.closed == 1


def test_get_cursor_rolls_back_and_reraises_business_error(patched):
    conn = patched()
    with pytest.raises(BizError) as excinfo:
        with db.get_cursor(commit=True):
            raise BizError("业务校验失败")

    assert excinfo.value.message == "业务校验失败"
    assert conn.commits == 0
    assert conn.rollbacks == 1
    assert conn.closed == 1


def test_get_cursor_wraps_mysql_error_as_db_error(patched, monkeypatch):
    conn = patched()

    def boom(sql, params=None):
        raise pymysql.err.OperationalError(2006, "gone away")

    monkeypatch.setattr(conn.cursor_obj, "execute", boom)
    with pytest.raises(DbError) as excinfo:
        with db.get_cursor(commit=True) as cur:
            cur.execute("INSERT INTO book VALUES (1)")

    assert excinfo.value.message.startswith("数据库操作失败")
    assert conn.commits == 0
    assert conn.rollbacks == 1
    assert conn.closed == 1


def test_connect_failure_is_reported_as_db_error(monkeypatch):
    def boom(**kwargs):
        raise pymysql.err.OperationalError(2003, "can't connect")

    monkeypatch.setattr(db.pymysql, "connect", boom)
    with pytest.raises(DbError) as excinfo:
        db._connect()
    assert "数据库连接失败" in excinfo.value.message


# ---------------------------------------------------------------- 查询封装
def test_query_all_returns_list_and_default_params(patched):
    conn = patched([{"expect": "SELECT id FROM `user`", "rows": [{"id": 1}]}])
    assert db.query_all("SELECT id FROM `user`") == [{"id": 1}]
    assert conn.cursor_obj.executed[0][1] == ()


def test_query_one_returns_none_when_no_row(patched):
    patched([{"expect": "SELECT id FROM `user`", "row": None}])
    assert db.query_one("SELECT id FROM `user` WHERE id=%s", (404,)) is None


def test_query_value_returns_first_column(patched):
    patched([{"expect": "SELECT COUNT(*) AS c", "row": {"c": 7}}])
    assert db.query_value("SELECT COUNT(*) AS c FROM book") == 7


def test_query_value_falls_back_to_default(patched):
    patched([{"expect": "SELECT MAX(id) AS m", "row": {"m": None}}])
    assert db.query_value("SELECT MAX(id) AS m FROM book", default=-1) == -1


def test_query_value_returns_default_without_row(patched):
    patched([{"expect": "SELECT MAX(id) AS m", "row": None}])
    assert db.query_value("SELECT MAX(id) AS m FROM book") == 0


def test_execute_returns_rowcount_and_commits(patched):
    conn = patched([{"expect": "UPDATE book", "rowcount": 2}])
    assert db.execute("UPDATE book SET stock=stock-1 WHERE category_id=%s", (1,)) == 2
    assert conn.commits == 1
    assert conn.cursor_obj.executed[0][1] == (1,)


def test_ping_reports_true_when_database_answers(patched):
    patched([{"expect": "SELECT 1 AS ok", "row": {"ok": 1}}])
    assert db.ping() is True


def test_ping_reports_false_without_row(patched):
    patched([{"expect": "SELECT 1 AS ok", "row": None}])
    assert db.ping() is False
