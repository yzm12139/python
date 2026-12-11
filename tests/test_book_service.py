"""BookService 单元测试：ISBN 校验、库存一致性、重复拦截、权限守卫。"""

from __future__ import annotations

import pytest

from common.exceptions import (
    BizError,
    DuplicateError,
    NotFoundError,
    ParamError,
    PermissionDenied,
)
from service.book_service import BookService

pytestmark = pytest.mark.unit

VALID_ISBN = "9787115473898"


@pytest.fixture
def service(book_mapper):
    return BookService(mapper=book_mapper)


# ---------------------------------------------------------------- _normalize
def test_normalize_strips_dashes_and_uppercases_isbn(service):
    data = service._normalize("978-7-115-47389-8", "  书名  ", " 作者 ", "  ", "3")
    assert data["isbn"] == VALID_ISBN
    assert data["title"] == "书名"
    assert data["author"] == "作者"
    assert data["publisher"] is None
    assert data["total"] == 3


def test_normalize_accepts_isbn10_with_trailing_x(service):
    assert service._normalize("123456789x", "书名", "作者", None, 1)["isbn"] == "123456789X"


@pytest.mark.parametrize(
    "isbn,message",
    [
        ("", "ISBN 不能为空"),
        ("123", "ISBN 须为 10 位或 13 位数字（10 位末位可为 X）"),
        ("97871154738981", "ISBN 须为 10 位或 13 位数字（10 位末位可为 X）"),
        ("978711547389a", "ISBN 须为 10 位或 13 位数字（10 位末位可为 X）"),
    ],
)
def test_normalize_rejects_bad_isbn(service, isbn, message):
    with pytest.raises(ParamError) as excinfo:
        service._normalize(isbn, "书名", "作者", None, 1)
    assert excinfo.value.message == message


def test_normalize_rejects_missing_title(service):
    with pytest.raises(ParamError) as excinfo:
        service._normalize(VALID_ISBN, "   ", "作者", None, 1)
    assert excinfo.value.message == "书名不能为空"


def test_normalize_rejects_too_long_title(service):
    with pytest.raises(ParamError) as excinfo:
        service._normalize(VALID_ISBN, "书" * 101, "作者", None, 1)
    assert excinfo.value.message == "书名不得超过 100 个字符"


def test_normalize_rejects_missing_author(service):
    with pytest.raises(ParamError) as excinfo:
        service._normalize(VALID_ISBN, "书名", "", None, 1)
    assert excinfo.value.message == "作者不能为空"


def test_normalize_rejects_too_long_author(service):
    with pytest.raises(ParamError) as excinfo:
        service._normalize(VALID_ISBN, "书名", "作" * 51, None, 1)
    assert excinfo.value.message == "作者不得超过 50 个字符"


def test_normalize_rejects_too_long_publisher(service):
    with pytest.raises(ParamError) as excinfo:
        service._normalize(VALID_ISBN, "书名", "作者", "社" * 51, 1)
    assert excinfo.value.message == "出版社不得超过 50 个字符"


@pytest.mark.parametrize(
    "total,message",
    [
        ("abc", "馆藏总量须为整数"),
        ("0", "馆藏总量须为正整数"),
        ("-1", "馆藏总量须为正整数"),
        ("10000", "单本图书馆藏总量不得超过 9999"),
    ],
)
def test_normalize_rejects_bad_total(service, total, message):
    with pytest.raises(ParamError) as excinfo:
        service._normalize(VALID_ISBN, "书名", "作者", None, total)
    assert excinfo.value.message == message


# ---------------------------------------------------------------- _parse_stock
@pytest.mark.parametrize(
    "stock,message",
    [("abc", "可借数量须为整数"), ("-1", "可借数量不得为负数"), ("5", "可借数量不得大于馆藏总量")],
)
def test_parse_stock_rejects_invalid(service, stock, message):
    with pytest.raises(ParamError) as excinfo:
        service._parse_stock(stock, 3)
    assert excinfo.value.message == message


def test_parse_stock_accepts_zero(service):
    assert service._parse_stock("0", 3) == 0


# ---------------------------------------------------------------- _check_category
@pytest.mark.parametrize("category_id", [None, "", 0, "0"])
def test_check_category_treats_blank_as_none(service, category_id):
    assert service._check_category(category_id) is None


def test_check_category_rejects_non_numeric(service):
    with pytest.raises(ParamError) as excinfo:
        service._check_category("abc")
    assert excinfo.value.message == "分类编号非法"


def test_check_category_rejects_unknown(service):
    with pytest.raises(ParamError) as excinfo:
        service._check_category(99)
    assert excinfo.value.message == "所选分类不存在"


def test_check_category_returns_int_id(service):
    assert service._check_category("1") == 1


# ---------------------------------------------------------------- add_book
def test_add_book_requires_admin(service, reader):
    with pytest.raises(PermissionDenied):
        service.add_book(reader, VALID_ISBN, "书名", "作者")


def test_add_book_initializes_stock_equals_total(service, admin, book_mapper):
    book_id = service.add_book(admin, VALID_ISBN, "书名", "作者", 1, "人民邮电出版社", 4)
    stored = book_mapper.get_by_id(book_id)
    assert stored["total"] == 4
    assert stored["stock"] == 4
    assert stored["category_id"] == 1


def test_add_book_rejects_duplicate_isbn(service, admin, book_mapper):
    book_mapper.seed(VALID_ISBN, "已有图书")
    with pytest.raises(DuplicateError) as excinfo:
        service.add_book(admin, VALID_ISBN, "书名", "作者")
    assert VALID_ISBN in excinfo.value.message


def test_add_book_validates_before_insert(service, admin, book_mapper):
    with pytest.raises(ParamError):
        service.add_book(admin, "bad-isbn", "书名", "作者")
    assert book_mapper.count_all() == 0


# ---------------------------------------------------------------- update_book
def test_update_book_requires_admin(service, reader, book_mapper):
    book_id = book_mapper.seed(VALID_ISBN, "书名")
    with pytest.raises(PermissionDenied):
        service.update_book(reader, book_id, VALID_ISBN, "书名", "作者")


def test_update_book_requires_existing_book(service, admin):
    with pytest.raises(NotFoundError) as excinfo:
        service.update_book(admin, 404, VALID_ISBN, "书名", "作者")
    assert excinfo.value.message == "图书不存在或已被删除"


def test_update_book_keeps_stock_when_not_given(service, admin, book_mapper):
    book_id = book_mapper.seed(VALID_ISBN, "旧书名", total=5, stock=3)
    assert service.update_book(admin, book_id, VALID_ISBN, "新书名", "作者", 1, None, 6) is True
    stored = book_mapper.get_by_id(book_id)
    assert stored["title"] == "新书名"
    assert stored["total"] == 6
    assert stored["stock"] == 4


def test_update_book_rejects_total_shrink_below_borrowed(service, admin, book_mapper):
    book_id = book_mapper.seed(VALID_ISBN, "书名", total=5, stock=2)  # 在借 3 册
    with pytest.raises(ParamError) as excinfo:
        service.update_book(admin, book_id, VALID_ISBN, "书名", "作者", 1, None, 2, 2)
    assert "3 册未归还" in excinfo.value.message


def test_update_book_rejects_stock_greater_than_total(service, admin, book_mapper):
    book_id = book_mapper.seed(VALID_ISBN, "书名", total=5, stock=5)
    with pytest.raises(ParamError) as excinfo:
        service.update_book(admin, book_id, VALID_ISBN, "书名", "作者", 1, None, 5, 9)
    assert excinfo.value.message == "可借数量不得大于馆藏总量"


def test_update_book_rejects_isbn_taken_by_another_book(service, admin, book_mapper):
    book_mapper.seed("123456789X", "另一本")
    book_id = book_mapper.seed(VALID_ISBN, "书名")
    with pytest.raises(DuplicateError) as excinfo:
        service.update_book(admin, book_id, "123456789X", "书名", "作者")
    assert "123456789X" in excinfo.value.message


def test_update_book_allows_same_isbn(service, admin, book_mapper):
    book_id = book_mapper.seed(VALID_ISBN, "书名", total=3, stock=3)
    assert service.update_book(admin, book_id, VALID_ISBN, "改名", "作者", 2, "社", 3) is True
    assert book_mapper.get_by_id(book_id)["category_id"] == 2


# ---------------------------------------------------------------- delete_book
def test_delete_book_requires_admin(service, reader, book_mapper):
    book_id = book_mapper.seed(VALID_ISBN, "书名")
    with pytest.raises(PermissionDenied):
        service.delete_book(reader, book_id)


def test_delete_book_requires_existing(service, admin):
    with pytest.raises(NotFoundError):
        service.delete_book(admin, 404)


def test_delete_book_blocks_when_borrowed(service, admin, book_mapper):
    book_id = book_mapper.seed(VALID_ISBN, "书名")
    book_mapper.active_borrow[book_id] = 1
    with pytest.raises(BizError) as excinfo:
        service.delete_book(admin, book_id)
    assert "1 条未归还记录" in excinfo.value.message
    assert book_mapper.get_by_id(book_id) is not None


def test_delete_book_succeeds_when_idle(service, admin, book_mapper):
    book_id = book_mapper.seed(VALID_ISBN, "书名")
    assert service.delete_book(admin, book_id) is True
    assert book_mapper.get_by_id(book_id) is None


# ---------------------------------------------------------------- 查询
def test_get_book_raises_when_missing(service):
    with pytest.raises(NotFoundError):
        service.get_book(404)


def test_search_returns_rows_and_total_with_pagination(service, book_mapper):
    for index in range(5):
        book_mapper.seed(f"123456789{index}", f"Python 教程 {index}")
    rows, total = service.search("python", page=2, page_size=2)
    assert total == 5
    assert len(rows) == 2


def test_search_normalizes_page_arguments(service, book_mapper):
    book_mapper.seed(VALID_ISBN, "书名")
    rows, total = service.search("", page=0, page_size=0)
    assert total == 1
    assert len(rows) == 1


def test_search_treats_zero_category_as_none(service, book_mapper):
    book_mapper.seed(VALID_ISBN, "书名", category_id=None)
    rows, total = service.search(category_id=0)
    assert total == 1 and rows[0]["category_name"] is None


def test_search_only_available_filters_out_of_stock(service, book_mapper):
    book_mapper.seed("123456789X", "无库存", stock=0)
    book_mapper.seed(VALID_ISBN, "有库存", stock=2)
    _, total = service.search(only_available=True)
    assert total == 1


def test_categories_passthrough(service):
    assert [c["name"] for c in service.categories()] == ["计算机", "文学"]


def test_count_titles(service, book_mapper):
    book_mapper.seed(VALID_ISBN, "书名")
    assert service.count_titles() == 1


# ---------------------------------------------------------------- ensure_category
def test_ensure_category_requires_admin(service, reader):
    with pytest.raises(PermissionDenied):
        service.ensure_category(reader, "历史")


def test_ensure_category_rejects_blank_name(service, admin):
    with pytest.raises(ParamError) as excinfo:
        service.ensure_category(admin, "  ")
    assert excinfo.value.message == "分类名称不能为空"


def test_ensure_category_returns_existing_id(service, admin):
    assert service.ensure_category(admin, "计算机") == 1


def test_ensure_category_creates_new_one(service, admin, book_mapper):
    new_id = service.ensure_category(admin, "  历史  ")
    assert new_id > 2
    assert book_mapper.get_category_by_name("历史")["id"] == new_id


# ---------------------------------------------------------------- 分类统计
def test_count_by_category_appends_uncategorized_row(service, book_mapper):
    book_mapper.seed(VALID_ISBN, "已分类", category_id=1, total=4, stock=1)
    book_mapper.seed("123456789X", "未分类", category_id=None, total=2, stock=2)
    rows = service.count_by_category()
    assert rows[0]["title_count"] == 1
    assert rows[0]["total_count"] == 4
    assert rows[-1]["name"] == "未分类"
    assert rows[-1]["stock_count"] == 2
