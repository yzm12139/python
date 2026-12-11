"""集成测试：连接真实 MySQL，验证 Mapper 的 SQL、借还事务一致性与 Excel 导入导出。

安全前提：进程环境变量 ``LIBRARY_DB_NAME`` 必须指向独立测试库（默认 library_db_test）。
每个用例执行前都会重建该库（DROP + schema.sql + init_data.sql），
库名等于演示库 ``library_db`` 时整个模块直接跳过，绝不触碰业务演示数据。

运行方式：
    LIBRARY_DB_NAME=library_db_test pytest -m integration
"""

from __future__ import annotations

import io
from pathlib import Path

import pymysql
import pytest
from openpyxl import Workbook, load_workbook

from common import db
from common.exceptions import BizError, DuplicateError
from config import DB_CONFIG, LOAN_DAYS
from mapper.book_mapper import BookMapper
from mapper.user_mapper import UserMapper
from service.auth_service import AuthService, make_hash
from service.book_service import BookService
from service.borrow_service import BorrowService
from service.excel_service import ExcelService

pytestmark = pytest.mark.integration

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = PROJECT_ROOT / "sql"
DB_NAME = DB_CONFIG["database"]
ADMIN = {"id": 1, "username": "admin", "role": "admin"}
ACTIVE_STATUSES = "('borrowing', 'overdue')"

if DB_NAME in ("", "mysql", "library_db"):
    pytest.skip(
        "集成测试需要独立测试库：请设置 LIBRARY_DB_NAME=library_db_test 后再运行",
        allow_module_level=True,
    )


# ------------------------------------------------------------------ 建库工具
def _split_statements(script: str) -> list[str]:
    lines = []
    for line in script.splitlines():
        stripped = line.strip()
        if stripped.startswith("--") or not stripped:
            continue
        lines.append(line)
    return [chunk.strip() for chunk in "\n".join(lines).split(";") if chunk.strip()]


def _run_script(script: str) -> None:
    """按分号切分并逐条执行 SQL 脚本，库名替换为测试库。"""
    conn = pymysql.connect(
        host=DB_CONFIG["host"],
        port=DB_CONFIG["port"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
        charset=DB_CONFIG["charset"],
        autocommit=True,
    )
    try:
        with conn.cursor() as cur:
            for statement in _split_statements(script.replace("library_db", DB_NAME)):
                cur.execute(statement)
    finally:
        conn.close()


def _rebuild_database() -> None:
    """重建测试库并灌入 schema.sql 与 init_data.sql 的基础数据。"""
    for name in ("schema.sql", "init_data.sql"):
        script = (SQL_DIR / name).read_text(encoding="utf-8")
        _run_script(script)


@pytest.fixture()
def fresh_db():
    """每个集成用例前重建测试库，保证用例之间互不影响。"""
    _rebuild_database()
    return DB_NAME


# ------------------------------------------------------------------ 查询工具
def _one(sql: str, params=None):
    return db.query_one(sql, params)


def _scalar(sql: str, params=None, default=0):
    row = db.query_one(sql, params)
    if not row:
        return default
    return list(row.values())[0]


def _reader_id(username: str = "reader01") -> int:
    return _scalar("SELECT id FROM `user` WHERE username=%s", (username,))


def _loanable_book_id(user_id: int) -> int:
    return _scalar(
        "SELECT id FROM book WHERE stock > 0 AND id NOT IN "
        f"(SELECT book_id FROM borrow_record WHERE user_id=%s AND status IN {ACTIVE_STATUSES}) "
        "ORDER BY id LIMIT 1",
        (user_id,),
    )


def _make_xlsx(rows: list[list]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["isbn", "title", "author", "category", "publisher", "total"])
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _sheet_rows(payload: bytes) -> list[list]:
    workbook = load_workbook(io.BytesIO(payload))
    return [list(row) for row in workbook.active.iter_rows(values_only=True)]


# ------------------------------------------------------------------ 基础设施
def test_schema_and_seed_data_loaded(fresh_db):
    assert _scalar("SELECT COUNT(*) FROM `user`") == 3
    assert _scalar("SELECT COUNT(*) FROM book") == 12
    assert _scalar("SELECT COUNT(*) FROM borrow_record") == 6
    assert _scalar("SELECT COUNT(*) FROM category") == 6
    views = db.query_all("SHOW FULL TABLES WHERE Table_type='VIEW'")
    assert any("v_active_borrow" in str(list(row.values())[0]) for row in views)
    assert _scalar(f"SELECT COUNT(*) FROM borrow_record WHERE status IN {ACTIVE_STATUSES}") == 3


# ------------------------------------------------------------------ Mapper 层
def test_user_mapper_insert_and_lookup(fresh_db):
    mapper = UserMapper()
    salt = "itsalt0123456789"
    user_id = mapper.insert("itest_user", make_hash("123456", salt), salt, "reader", "集成测试")
    assert user_id > 0

    row = mapper.get_by_username("itest_user")
    assert row["real_name"] == "集成测试"
    assert row["password_hash"] == make_hash("123456", salt)
    assert mapper.get_by_id(user_id)["username"] == "itest_user"

    with pytest.raises(DuplicateError):
        mapper.insert("itest_user", make_hash("123456", salt), salt, "reader", None)


def test_book_mapper_crud_roundtrip(fresh_db):
    mapper = BookMapper()
    category_id = mapper.insert_category("集成测试分类")
    book_id = mapper.insert(
        "9780000000123", "集成测试图书", "测试作者", category_id, "测试出版社", 7, 5
    )

    stored = mapper.get_by_isbn("9780000000123")
    assert stored["id"] == book_id
    assert int(stored["total"]) == 7
    assert int(stored["stock"]) == 5
    assert mapper.get_by_id(book_id)["title"] == "集成测试图书"

    assert mapper.delete(book_id)
    assert mapper.get_by_id(book_id) is None


# ------------------------------------------------------------------ 借还一致性
def test_borrow_updates_stock_and_record(fresh_db):
    user_id = _reader_id()
    book_id = _loanable_book_id(user_id)
    stock_before = int(_scalar("SELECT stock FROM book WHERE id=%s", (book_id,)))
    active_before = _scalar("SELECT COUNT(*) FROM v_active_borrow")

    record_id = BorrowService().borrow(ADMIN, user_id, book_id)

    assert int(_scalar("SELECT stock FROM book WHERE id=%s", (book_id,))) == stock_before - 1
    record = _one("SELECT * FROM borrow_record WHERE id=%s", (record_id,))
    assert record["status"] == "borrowing"
    assert record["return_at"] is None
    assert (record["due_at"] - record["borrow_at"]).days == LOAN_DAYS
    assert _scalar("SELECT COUNT(*) FROM v_active_borrow") == active_before + 1


def test_borrow_rejects_duplicate_active_loan(fresh_db):
    user_id = _reader_id()
    book_id = _loanable_book_id(user_id)
    service = BorrowService()
    service.borrow(ADMIN, user_id, book_id)
    stock_after_first = int(_scalar("SELECT stock FROM book WHERE id=%s", (book_id,)))

    with pytest.raises(BizError):
        service.borrow(ADMIN, user_id, book_id)

    assert int(_scalar("SELECT stock FROM book WHERE id=%s", (book_id,))) == stock_after_first
    assert (
        _scalar(
            "SELECT COUNT(*) FROM borrow_record WHERE user_id=%s AND book_id=%s "
            f"AND status IN {ACTIVE_STATUSES}",
            (user_id, book_id),
        )
        == 1
    )


def test_borrow_rejects_when_stock_exhausted(fresh_db):
    user_id = _reader_id()
    book_id = _scalar("SELECT id FROM book ORDER BY id LIMIT 1")
    db.execute("UPDATE book SET stock=0 WHERE id=%s", (book_id,))
    records_before = _scalar("SELECT COUNT(*) FROM borrow_record")

    with pytest.raises(BizError):
        BorrowService().borrow(ADMIN, user_id, book_id)

    assert _scalar("SELECT COUNT(*) FROM borrow_record") == records_before
    assert int(_scalar("SELECT stock FROM book WHERE id=%s", (book_id,))) == 0


def test_give_back_restores_stock(fresh_db):
    user_id = _reader_id()
    book_id = _loanable_book_id(user_id)
    stock_before = int(_scalar("SELECT stock FROM book WHERE id=%s", (book_id,)))
    active_before = _scalar("SELECT COUNT(*) FROM v_active_borrow")
    service = BorrowService()
    record_id = service.borrow(ADMIN, user_id, book_id)

    assert service.give_back(ADMIN, record_id) is True

    record = _one("SELECT * FROM borrow_record WHERE id=%s", (record_id,))
    assert record["status"] == "returned"
    assert record["return_at"] is not None
    assert int(_scalar("SELECT stock FROM book WHERE id=%s", (book_id,))) == stock_before
    assert _scalar("SELECT COUNT(*) FROM v_active_borrow") == active_before


def test_borrow_failure_keeps_stock_untouched(fresh_db):
    book_id = _scalar("SELECT id FROM book ORDER BY id LIMIT 1")
    stock_before = int(_scalar("SELECT stock FROM book WHERE id=%s", (book_id,)))
    records_before = _scalar("SELECT COUNT(*) FROM borrow_record")

    with pytest.raises(BizError):
        BorrowService().borrow(ADMIN, 99999, book_id)

    assert int(_scalar("SELECT stock FROM book WHERE id=%s", (book_id,))) == stock_before
    assert _scalar("SELECT COUNT(*) FROM borrow_record") == records_before


def test_mark_overdue_flags_expired_records(fresh_db):
    user_id = _reader_id()
    book_id = _loanable_book_id(user_id)
    service = BorrowService()
    record_id = service.borrow(ADMIN, user_id, book_id)
    db.execute(
        "UPDATE borrow_record SET due_at=DATE_SUB(NOW(), INTERVAL 3 DAY) WHERE id=%s", (record_id,)
    )

    changed = service.mark_overdue()

    assert changed >= 1
    assert _one("SELECT status FROM borrow_record WHERE id=%s", (record_id,))["status"] == "overdue"
    assert (
        _scalar(
            "SELECT COUNT(*) FROM borrow_record WHERE id=%s AND status<>'returned' AND due_at<NOW()",
            (record_id,),
        )
        == 1
    )


def test_delete_book_blocked_by_active_loan(fresh_db):
    book_id = _scalar(
        f"SELECT book_id FROM borrow_record WHERE status IN {ACTIVE_STATUSES} ORDER BY book_id LIMIT 1"
    )
    with pytest.raises(BizError):
        BookService().delete_book(ADMIN, book_id)
    assert _one("SELECT id FROM book WHERE id=%s", (book_id,)) is not None


# ------------------------------------------------------------------ Excel
def test_export_books_matches_database(fresh_db):
    payload = ExcelService().export_books()
    rows = _sheet_rows(payload)
    headers = [str(cell) for cell in rows[0]]
    assert "ISBN" in headers and "书名" in headers
    assert len(rows) - 1 == _scalar("SELECT COUNT(*) FROM book")


def test_import_books_inserts_rows_with_stock(fresh_db):
    books_before = _scalar("SELECT COUNT(*) FROM book")
    payload = _make_xlsx(
        [
            ["9780000000201", "集成导入图书一", "作者甲", "集成导入分类", "测试出版社", 4],
            ["9780000000202", "集成导入图书二", "作者乙", "集成导入分类", "测试出版社", 6],
        ]
    )

    report = ExcelService().import_books(ADMIN, payload)

    assert report["imported"] == 2
    assert report["errors"] == []
    assert _scalar("SELECT COUNT(*) FROM book") == books_before + 2
    imported = _one("SELECT total, stock, category_id FROM book WHERE isbn=%s", ("9780000000201",))
    assert int(imported["total"]) == 4
    assert int(imported["stock"]) == 4
    assert imported["category_id"] is not None
    assert _scalar("SELECT COUNT(*) FROM category WHERE name=%s", ("集成导入分类",)) == 1


def test_import_books_rejects_existing_isbn(fresh_db):
    existing = _scalar("SELECT isbn FROM book ORDER BY id LIMIT 1")
    books_before = _scalar("SELECT COUNT(*) FROM book")
    payload = _make_xlsx([[existing, "重复ISBN图书", "作者丙", "", "测试出版社", 3]])

    report = ExcelService().import_books(ADMIN, payload)

    assert report["imported"] == 0
    assert report["errors"]
    assert _scalar("SELECT COUNT(*) FROM book") == books_before


def test_export_borrow_records_filters_status(fresh_db):
    payload = ExcelService().export_borrow_records(ADMIN, status="borrowing")
    rows = _sheet_rows(payload)
    expected = _scalar("SELECT COUNT(*) FROM borrow_record WHERE status=%s", ("borrowing",))
    assert len(rows) - 1 == expected


# ------------------------------------------------------------------ 认证
def test_login_through_real_mapper(fresh_db):
    session = AuthService().login("reader01", "123456")
    assert session["username"] == "reader01"
    assert "password_hash" not in session
