"""ExcelService 单元测试：导入校验、错误汇总、批量写入与导出列结构。"""

from __future__ import annotations

import io
from datetime import datetime

import pandas as pd
import pytest
from fakes import FakeConnection

from common import db
from common.exceptions import BizError, ParamError, PermissionDenied
from config import EXCEL_TEMPLATE_COLUMNS
from service.book_service import BookService
from service.excel_service import ExcelService

pytestmark = pytest.mark.unit

ADMIN = {"id": 1, "username": "admin", "role": "admin"}

VALID_ISBN = "9787115473898"


@pytest.fixture
def service(book_mapper, borrow_mapper):
    book_service = BookService(mapper=book_mapper)
    return ExcelService(
        book_service=book_service, book_mapper=book_mapper, borrow_mapper=borrow_mapper
    )


@pytest.fixture
def scripted(monkeypatch):
    def _make(script: list[dict] | None = None) -> FakeConnection:
        conn = FakeConnection(script)
        monkeypatch.setattr(db, "_connect", lambda: conn)
        return conn

    return _make


def _xlsx(rows: list[dict]) -> bytes:
    buffer = io.BytesIO()
    pd.DataFrame(rows).to_excel(buffer, index=False, engine="openpyxl")
    return buffer.getvalue()


def _row(**overrides) -> dict:
    data = {
        "isbn": VALID_ISBN,
        "title": "Python编程从入门到实践",
        "author": "Eric Matthes",
        "total": "3",
        "category": "计算机",
        "publisher": "人民邮电出版社",
    }
    data.update(overrides)
    return data


# ---------------------------------------------------------------- 权限与入参
def test_import_requires_admin(service, reader):
    with pytest.raises(PermissionDenied):
        service.import_books(reader, _xlsx([_row()]))


def test_import_requires_file(service):
    with pytest.raises(ParamError) as excinfo:
        service.import_books(ADMIN, b"")
    assert excinfo.value.message == "请先选择要导入的 Excel 文件"


def test_import_rejects_unparsable_file(service):
    with pytest.raises(BizError) as excinfo:
        service.import_books(ADMIN, b"not-an-excel")
    assert excinfo.value.message.startswith("文件解析失败")


def test_import_rejects_empty_sheet(service):
    with pytest.raises(BizError) as excinfo:
        service.import_books(ADMIN, _xlsx([]))
    assert excinfo.value.message == "文件中没有数据行"


def test_import_rejects_missing_columns(service):
    payload = _xlsx([{"isbn": VALID_ISBN, "title": "书名"}])
    with pytest.raises(BizError) as excinfo:
        service.import_books(ADMIN, payload)
    assert "缺少必要列" in excinfo.value.message
    assert "author" in excinfo.value.message


# ---------------------------------------------------------------- 逐行校验
@pytest.mark.parametrize("field", ["isbn", "title", "author"])
def test_import_collects_empty_field_error(service, scripted, field):
    scripted()
    report = service.import_books(ADMIN, _xlsx([_row(**{field: ""})]))
    assert report["imported"] == 0
    assert report["errors"] == ["第2行：ISBN、书名与作者均不能为空"]


@pytest.mark.parametrize("total", ["0", "-3", "abc"])
def test_import_collects_bad_total_error(service, scripted, total):
    scripted()
    report = service.import_books(ADMIN, _xlsx([_row(total=total)]))
    assert report["imported"] == 0
    assert report["errors"] == ["第2行：馆藏数量须为正整数"]


def test_import_detects_duplicate_isbn_inside_file(service, scripted):
    scripted()
    report = service.import_books(ADMIN, _xlsx([_row(), _row(title="另一本")]))
    assert report["imported"] == 0
    assert report["errors"] == [f"第3行：文件内 ISBN {VALID_ISBN} 重复"]


def test_import_detects_isbn_conflict_with_database(service, scripted, book_mapper):
    scripted()
    book_mapper.seed(VALID_ISBN, "已存在")
    report = service.import_books(ADMIN, _xlsx([_row()]))
    assert report["imported"] == 0
    assert report["errors"] == [f"第2行：ISBN {VALID_ISBN} 已存在于图书库中"]


def test_import_reports_all_rows_before_writing(service, scripted):
    conn = scripted()
    report = service.import_books(ADMIN, _xlsx([_row(title=""), _row(isbn="123456789X", title="")]))
    assert report["imported"] == 0
    assert report["errors"] == [
        "第2行：ISBN、书名与作者均不能为空",
        "第3行：ISBN、书名与作者均不能为空",
    ]
    assert conn.cursor_obj.executed == []
    assert conn.commits == 0


def test_import_rejects_unknown_category_when_auto_create_disabled(service, scripted):
    scripted()
    report = service.import_books(
        ADMIN, _xlsx([_row(category="不存在的分类")]), auto_create_category=False
    )
    assert report["imported"] == 0
    assert "第2行" in report["errors"][0]


def test_import_creates_missing_category(service, scripted, book_mapper):
    conn = scripted([{"expect": "INSERT INTO book"}])
    report = service.import_books(ADMIN, _xlsx([_row(category="  天文  ")]))
    assert report["imported"] == 1
    assert book_mapper.get_category_by_name("天文") is not None
    assert conn.commits == 1


# ---------------------------------------------------------------- 批量写入
def test_import_writes_all_rows_with_stock_equal_total(service, scripted):
    conn = scripted([{"expect": "INSERT INTO book"}])
    payload = _xlsx([_row(), _row(isbn="123456789X", title="第二本", total="5")])

    report = service.import_books(ADMIN, payload)
    assert report == {"imported": 2, "errors": []}
    assert conn.commits == 1
    assert conn.closed == 1

    sql, params = conn.cursor_obj.executed[0]
    assert "INSERT INTO book" in sql
    assert len(params) == 2
    assert params[0][5] == params[0][6] == 3
    assert params[1][5] == params[1][6] == 5
    assert params[0][3] is not None


def test_import_treats_nan_text_as_blank(service, scripted):
    scripted()
    payload = _xlsx([_row(publisher=None)])
    report = service.import_books(ADMIN, payload)
    assert report["imported"] == 1


# ---------------------------------------------------------------- 导出
def test_export_books_builds_expected_columns(service, book_mapper):
    book_mapper.seed(VALID_ISBN, "Python编程", author="Eric", total=4, stock=1)
    data = service.export_books()

    frame = pd.read_excel(io.BytesIO(data), dtype=str)
    assert list(frame.columns) == [
        "序号",
        "ISBN",
        "书名",
        "作者",
        "分类",
        "出版社",
        "馆藏总量",
        "可借数量",
        "在借数量",
        "入库时间",
    ]
    assert frame.loc[0, "书名"] == "Python编程"
    assert frame.loc[0, "在借数量"] == "3"
    assert frame.loc[0, "分类"] == "计算机"


def test_export_books_marks_uncategorized(service, book_mapper):
    book_mapper.seed(VALID_ISBN, "无分类书", category_id=None)
    frame = pd.read_excel(io.BytesIO(service.export_books()), dtype=str)
    assert frame.loc[0, "分类"] == "未分类"


def test_export_books_forwards_filters(service, book_mapper):
    book_mapper.seed(VALID_ISBN, "Python编程")
    book_mapper.seed("123456789X", "无关图书")
    frame = pd.read_excel(io.BytesIO(service.export_books(keyword="python")), dtype=str)
    assert len(frame) == 1
    assert frame.loc[0, "ISBN"] == VALID_ISBN


def test_export_records_requires_admin(service, reader):
    with pytest.raises(PermissionDenied):
        service.export_borrow_records(reader)


def test_export_records_maps_status_labels(service, borrow_mapper):
    borrow_mapper.seed(2, 10, status="returned", return_at=datetime(2026, 6, 2, 9, 0, 0))
    data = service.export_borrow_records(ADMIN)

    frame = pd.read_excel(io.BytesIO(data), dtype=str)
    assert list(frame.columns) == [
        "记录编号",
        "借阅人账号",
        "借阅人姓名",
        "书名",
        "ISBN",
        "借出时间",
        "应还时间",
        "归还时间",
        "状态",
    ]
    assert frame.loc[0, "状态"] == "已归还"
    assert frame.loc[0, "归还时间"] == "2026-06-02 09:00:00"


def test_export_records_respects_status_filter(service, borrow_mapper):
    borrow_mapper.seed(2, 10, status="returned")
    borrow_mapper.seed(2, 11, status="borrowing")
    frame = pd.read_excel(io.BytesIO(service.export_borrow_records(ADMIN, status="borrowing")))
    assert len(frame) == 1


# ---------------------------------------------------------------- 模板
def test_template_has_expected_header_and_sample(service):
    frame = pd.read_excel(io.BytesIO(service.template_bytes()), dtype=str)
    assert list(frame.columns) == EXCEL_TEMPLATE_COLUMNS
    assert len(frame) == 1
    assert frame.loc[0, "isbn"] == VALID_ISBN
