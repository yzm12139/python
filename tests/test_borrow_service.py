"""BorrowService 单元测试：权限守卫、库存联动 SQL、事务提交与回滚分支。

借助脚本化游标替换 ``common.db._connect``，既校验 Service 的 SQL 调用顺序，
也验证 ``common.db.get_cursor`` 真实的提交 / 回滚 / 关闭行为，全程不连数据库。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fakes import FakeConnection

from common import db
from common.exceptions import (
    BizError,
    NotFoundError,
    ParamError,
    PermissionDenied,
)
from config import LOAN_DAYS
from service.borrow_service import BorrowService

pytestmark = pytest.mark.unit

ADMIN = {"id": 1, "username": "admin", "role": "admin"}


@pytest.fixture
def service(borrow_mapper, user_mapper):
    return BorrowService(borrow_mapper=borrow_mapper, user_mapper=user_mapper)


@pytest.fixture
def scripted(monkeypatch):
    """把 get_cursor 内部依赖的连接替换为脚本化假连接。"""

    def _make(script: list[dict] | None = None) -> FakeConnection:
        conn = FakeConnection(script)
        monkeypatch.setattr(db, "_connect", lambda: conn)
        return conn

    return _make


def _user_row(user_id: int = 2) -> dict:
    return {"row": {"id": user_id, "username": "reader01"}}


def _book_row(title: str = "Python编程", stock: int = 2) -> dict:
    return {"row": {"title": title, "stock": stock}}


# ---------------------------------------------------------------- borrow 校验
def test_borrow_requires_admin(service, reader):
    with pytest.raises(PermissionDenied):
        service.borrow(reader, 2, 7)


@pytest.mark.parametrize("user_id,book_id", [(None, 7), (2, None), (0, 7), (2, 0)])
def test_borrow_requires_both_ids(service, user_id, book_id):
    with pytest.raises(ParamError) as excinfo:
        service.borrow(ADMIN, user_id, book_id)
    assert excinfo.value.message == "请选择借阅人与图书"


def test_borrow_rejects_unknown_reader(service, scripted):
    conn = scripted([{"expect": "FROM `user`", "row": None}])
    with pytest.raises(BizError) as excinfo:
        service.borrow(ADMIN, 2, 7)
    assert excinfo.value.message == "借阅人不存在"
    assert conn.commits == 0
    assert conn.rollbacks == 1
    assert conn.closed == 1


def test_borrow_rejects_unknown_book(service, scripted):
    conn = scripted(
        [{"expect": "FROM `user`", **_user_row()}, {"expect": "FOR UPDATE", "row": None}]
    )
    with pytest.raises(BizError) as excinfo:
        service.borrow(ADMIN, 2, 7)
    assert excinfo.value.message == "图书不存在"
    assert conn.rollbacks == 1


def test_borrow_rejects_out_of_stock(service, scripted):
    conn = scripted(
        [{"expect": "FROM `user`", **_user_row()}, {"expect": "FOR UPDATE", **_book_row(stock=0)}]
    )
    with pytest.raises(BizError) as excinfo:
        service.borrow(ADMIN, 2, 7)
    assert excinfo.value.message == "《Python编程》已无可借库存"
    assert conn.rollbacks == 1


def test_borrow_rejects_duplicate_active_record(service, scripted):
    conn = scripted(
        [
            {"expect": "FROM `user`", **_user_row()},
            {"expect": "FOR UPDATE", **_book_row()},
            {"expect": "FROM borrow_record", "row": {"id": 99}},
        ]
    )
    with pytest.raises(BizError) as excinfo:
        service.borrow(ADMIN, 2, 7)
    assert excinfo.value.message == "该读者已借阅此书且尚未归还"
    assert conn.commits == 0
    assert conn.rollbacks == 1


def test_borrow_rolls_back_when_stock_update_affects_no_row(service, scripted):
    conn = scripted(
        [
            {"expect": "FROM `user`", **_user_row()},
            {"expect": "FOR UPDATE", **_book_row()},
            {"expect": "FROM borrow_record", "row": None},
            {"expect": "stock=stock-1", "rowcount": 0},
        ]
    )
    with pytest.raises(BizError) as excinfo:
        service.borrow(ADMIN, 2, 7)
    assert excinfo.value.message == "库存更新失败，请重试"
    assert conn.commits == 0
    assert conn.rollbacks == 1


def test_borrow_success_commits_once_and_returns_record_id(service, scripted):
    conn = scripted(
        [
            {"expect": "FROM `user`", **_user_row()},
            {"expect": "FOR UPDATE", **_book_row()},
            {"expect": "FROM borrow_record", "row": None},
            {"expect": "stock=stock-1", "rowcount": 1},
            {"expect": "INSERT INTO borrow_record", "lastrowid": 4321},
        ]
    )
    record_id = service.borrow(ADMIN, 2, 7)

    assert record_id == 4321
    assert conn.commits == 1
    assert conn.rollbacks == 0
    assert conn.cursor_obj.closed is True
    assert conn.closed == 1

    sqls = [sql for sql, _ in conn.cursor_obj.executed]
    assert "FOR UPDATE" in sqls[1]
    assert sqls[3].startswith("UPDATE book SET stock=stock-1")
    assert conn.cursor_obj.executed[3][1] == (7,)
    insert_params = conn.cursor_obj.executed[4][1]
    assert insert_params[0] == 2 and insert_params[1] == 7
    assert insert_params[4] == "borrowing"
    assert insert_params[3] - insert_params[2] == timedelta(days=LOAN_DAYS)


def test_borrow_uses_row_lock_for_stock_read(service, scripted):
    conn = scripted(
        [
            {"expect": "FROM `user`", **_user_row()},
            {"expect": "FOR UPDATE", **_book_row()},
            {"expect": "FROM borrow_record", "row": None},
            {"expect": "stock=stock-1", "rowcount": 1},
            {"expect": "INSERT INTO borrow_record", "lastrowid": 1},
        ]
    )
    service.borrow(ADMIN, 2, 7)
    assert "FOR UPDATE" in conn.cursor_obj.executed[1][0]


# ---------------------------------------------------------------- give_back
def test_give_back_requires_admin(service, reader):
    with pytest.raises(PermissionDenied):
        service.give_back(reader, 5)


def test_give_back_rejects_unknown_record(service, scripted):
    conn = scripted([{"expect": "FOR UPDATE", "row": None}])
    with pytest.raises(NotFoundError) as excinfo:
        service.give_back(ADMIN, 5)
    assert excinfo.value.message == "借阅记录不存在"
    assert conn.rollbacks == 1


def test_give_back_rejects_already_returned(service, scripted):
    conn = scripted([{"expect": "FOR UPDATE", "row": {"book_id": 7, "status": "returned"}}])
    with pytest.raises(BizError) as excinfo:
        service.give_back(ADMIN, 5)
    assert excinfo.value.message == "该记录已归还，请勿重复操作"
    assert conn.rollbacks == 1


def test_give_back_commits_and_restores_stock(service, scripted):
    conn = scripted(
        [
            {"expect": "FOR UPDATE", "row": {"book_id": 7, "status": "borrowing"}},
            {"expect": "status='returned'", "rowcount": 1},
            {"expect": "stock=stock+1", "rowcount": 1},
        ]
    )
    assert service.give_back(ADMIN, 5) is True
    assert conn.commits == 1
    assert conn.rollbacks == 0
    assert conn.closed == 1

    executed = conn.cursor_obj.executed
    assert "status='returned'" in executed[1][0]
    assert "stock=stock+1" in executed[2][0]
    assert executed[2][1] == (7,)


# ---------------------------------------------------------------- mark_overdue
def test_mark_overdue_returns_affected_rows(service, scripted):
    conn = scripted([{"expect": "status='overdue'", "rowcount": 3}])
    assert BorrowService.mark_overdue() == 3
    assert conn.commits == 1
    sql = conn.cursor_obj.executed[0][0]
    assert "due_at < NOW()" in sql
    assert "status='borrowing'" in sql


# ---------------------------------------------------------------- 查询
def test_my_records_requires_login(service):
    with pytest.raises(BizError) as excinfo:
        service.my_records(None)
    assert excinfo.value.message == "请先登录"


def test_my_records_filters_by_user_and_pages(service, borrow_mapper):
    for index in range(3):
        borrow_mapper.seed(2, 10 + index, username="reader01")
    borrow_mapper.seed(3, 20, username="reader02")

    rows, total = service.my_records({"id": 2, "username": "reader01"}, page=1, page_size=2)
    assert total == 3
    assert len(rows) == 2
    assert {row["user_id"] for row in rows} == {2}


def test_my_records_normalizes_page(service, borrow_mapper):
    borrow_mapper.seed(2, 10)
    rows, total = service.my_records({"id": 2}, page=0, page_size=0)
    assert total == 1 and len(rows) == 1


def test_all_records_requires_admin(service, reader):
    with pytest.raises(PermissionDenied):
        service.all_records(reader)


def test_all_records_strips_blank_keyword(service, borrow_mapper):
    borrow_mapper.seed(2, 10, title="Python编程")
    _, total = service.all_records(ADMIN, keyword="   ")
    assert total == 1


def test_all_records_supports_overdue_filter(service, borrow_mapper):
    borrow_mapper.seed(2, 10, status="borrowing", due_at=datetime.now() - timedelta(days=1))
    borrow_mapper.seed(2, 11, status="borrowing", due_at=datetime.now() + timedelta(days=1))
    rows, total = service.all_records(ADMIN, overdue_only=True)
    assert total == 1
    assert rows[0]["book_id"] == 10


def test_get_record_raises_when_missing(service):
    with pytest.raises(NotFoundError):
        service.get_record(404)


def test_get_record_returns_row(service, borrow_mapper):
    record_id = borrow_mapper.seed(2, 10)
    assert service.get_record(record_id)["id"] == record_id


# ---------------------------------------------------------------- 统计
def test_statistics_counts_three_states(service, borrow_mapper):
    borrow_mapper.seed(2, 10, status="borrowing", due_at=datetime.now() - timedelta(days=2))
    borrow_mapper.seed(2, 11, status="returned")
    borrow_mapper.seed(3, 12, status="borrowing", due_at=datetime.now() + timedelta(days=5))

    stats = service.statistics()
    # 统计口径：borrowing 按 status 字段计数，overdue 为未归还且已过应还日期的派生过滤
    assert stats["borrowing"] == 2
    assert stats["overdue"] == 1
    assert stats["total"] == 3


def test_my_statistics_requires_user_id(service):
    with pytest.raises(ParamError) as excinfo:
        service.my_statistics(None)
    assert excinfo.value.message == "读者编号不能为空"


def test_my_statistics_counts_only_target_user(service, borrow_mapper):
    borrow_mapper.seed(2, 10, status="borrowing")
    borrow_mapper.seed(2, 11, status="returned")
    borrow_mapper.seed(3, 12, status="borrowing")

    stats = service.my_statistics(2)
    assert stats["borrowing"] == 1
    assert stats["total"] == 2


def test_monthly_and_ranking_passthrough(service, borrow_mapper):
    borrow_mapper.seed(2, 10, borrow_at=datetime(2026, 5, 1, 9, 0, 0))
    borrow_mapper.seed(2, 10, borrow_at=datetime(2026, 5, 2, 9, 0, 0))
    borrow_mapper.seed(3, 11, borrow_at=datetime(2026, 6, 1, 9, 0, 0))

    months = service.count_by_month(6)
    assert {row["month"] for row in months} == {"2026-05", "2026-06"}

    top = service.top_books(2)
    assert top[0]["id"] == 10
    assert top[0]["borrow_count"] == 2

    ranking = service.reader_ranking(2)
    assert ranking[0]["id"] == 2
    assert ranking[0]["borrow_count"] == 2
