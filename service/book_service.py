"""图书业务：参数校验、唯一性判断、删除前的引用检查。

UI 层只负责收集输入，所有“能不能做”的判断都在本类完成。
"""

import re

from common.exceptions import (
    BizError,
    DuplicateError,
    NotFoundError,
    ParamError,
)
from config import PAGE_SIZE
from mapper.book_mapper import BookMapper
from service.auth_service import require_admin

ISBN_PATTERN = re.compile(r"^(\d{9}[\dXx]|\d{13})$")


class BookService:
    """图书的新增、修改、删除、查询与分类统计。"""

    def __init__(self, mapper: BookMapper = None):
        self.mapper = mapper or BookMapper()

    # ---------- 校验 ----------
    @staticmethod
    def _normalize(isbn: str, title: str, author: str, publisher: str, total) -> dict:
        isbn = (isbn or "").strip().replace("-", "").upper()
        title = (title or "").strip()
        author = (author or "").strip()
        publisher = (publisher or "").strip() or None

        if not isbn:
            raise ParamError("ISBN 不能为空")
        if not ISBN_PATTERN.fullmatch(isbn):
            raise ParamError("ISBN 须为 10 位或 13 位数字（10 位末位可为 X）")
        if not title:
            raise ParamError("书名不能为空")
        if len(title) > 100:
            raise ParamError("书名不得超过 100 个字符")
        if not author:
            raise ParamError("作者不能为空")
        if len(author) > 50:
            raise ParamError("作者不得超过 50 个字符")
        if publisher and len(publisher) > 50:
            raise ParamError("出版社不得超过 50 个字符")
        try:
            total = int(total)
        except (TypeError, ValueError):
            raise ParamError("馆藏总量须为整数") from None
        if total <= 0:
            raise ParamError("馆藏总量须为正整数")
        if total > 9999:
            raise ParamError("单本图书馆藏总量不得超过 9999")
        return {
            "isbn": isbn,
            "title": title,
            "author": author,
            "publisher": publisher,
            "total": total,
        }

    @staticmethod
    def _parse_stock(stock, total: int) -> int:
        try:
            stock = int(stock)
        except (TypeError, ValueError):
            raise ParamError("可借数量须为整数") from None
        if stock < 0:
            raise ParamError("可借数量不得为负数")
        if stock > total:
            raise ParamError("可借数量不得大于馆藏总量")
        return stock

    def _check_category(self, category_id):
        if category_id in (None, "", 0, "0"):
            return None
        try:
            category_id = int(category_id)
        except (TypeError, ValueError):
            raise ParamError("分类编号非法") from None
        exists = {c["id"] for c in self.mapper.list_categories()}
        if category_id not in exists:
            raise ParamError("所选分类不存在")
        return category_id

    # ---------- 写操作 ----------
    def add_book(
        self,
        operator,
        isbn: str,
        title: str,
        author: str,
        category_id=None,
        publisher: str = None,
        total=1,
    ) -> int:
        require_admin(operator)
        data = self._normalize(isbn, title, author, publisher, total)
        category_id = self._check_category(category_id)
        if self.mapper.get_by_isbn(data["isbn"]):
            raise DuplicateError(f"ISBN {data['isbn']} 已存在，请勿重复入库")
        return self.mapper.insert(
            data["isbn"],
            data["title"],
            data["author"],
            category_id,
            data["publisher"],
            data["total"],
            data["total"],
        )

    def update_book(
        self,
        operator,
        book_id: int,
        isbn: str,
        title: str,
        author: str,
        category_id=None,
        publisher: str = None,
        total=1,
        stock=None,
    ) -> bool:
        require_admin(operator)
        book = self.mapper.get_by_id(book_id)
        if not book:
            raise NotFoundError("图书不存在或已被删除")
        data = self._normalize(isbn, title, author, publisher, total)
        category_id = self._check_category(category_id)

        borrowed = int(book["total"]) - int(book["stock"])  # 当前在借册数
        if stock is None or stock == "":
            stock = data["total"] - borrowed
        stock = self._parse_stock(stock, data["total"])
        if data["total"] - stock < borrowed:
            raise ParamError(f"该图书当前有 {borrowed} 册未归还，馆藏总量与可借数量不匹配")

        other = self.mapper.get_by_isbn(data["isbn"])
        if other and other["id"] != book_id:
            raise DuplicateError(f"ISBN {data['isbn']} 已被其他图书占用")

        self.mapper.update(
            book_id,
            data["isbn"],
            data["title"],
            data["author"],
            category_id,
            data["publisher"],
            data["total"],
            stock,
        )
        return True

    def delete_book(self, operator, book_id: int) -> bool:
        require_admin(operator)
        book = self.mapper.get_by_id(book_id)
        if not book:
            raise NotFoundError("图书不存在或已被删除")
        active = self.mapper.count_active_borrow(book_id)
        if active:
            raise BizError(f"《{book['title']}》尚有 {active} 条未归还记录，无法删除")
        self.mapper.delete(book_id)
        return True

    # ---------- 查询 ----------
    def get_book(self, book_id: int) -> dict:
        book = self.mapper.get_by_id(book_id)
        if not book:
            raise NotFoundError("图书不存在或已被删除")
        return book

    def search(
        self,
        keyword: str = None,
        category_id=None,
        only_available: bool = False,
        page: int = 1,
        page_size: int = PAGE_SIZE,
    ):
        """分页查询，返回 (当前页数据, 总条数)。"""
        page = max(int(page), 1)
        page_size = max(int(page_size), 1)
        keyword = (keyword or "").strip() or None
        if category_id in ("", 0, "0"):
            category_id = None
        rows = self.mapper.search(
            keyword,
            category_id,
            only_available,
            limit=page_size,
            offset=(page - 1) * page_size,
        )
        total = self.mapper.count(keyword, category_id, only_available)
        return rows, total

    def categories(self) -> list:
        return self.mapper.list_categories()

    def ensure_category(self, operator, name: str) -> int:
        """按名称获取分类，不存在则创建，供 Excel 导入使用。"""
        require_admin(operator)
        name = (name or "").strip()
        if not name:
            raise ParamError("分类名称不能为空")
        exist = self.mapper.get_category_by_name(name)
        if exist:
            return exist["id"]
        return self.mapper.insert_category(name)

    def count_titles(self) -> int:
        """返回馆藏图书品种数（不区分是否有库存）。"""
        return self.mapper.count_all()

    def count_by_category(self) -> list:
        """分类馆藏统计，末尾补一行“未分类”。"""
        rows = [dict(r) for r in self.mapper.count_by_category()]
        rest = self.mapper.count_uncategorized() or {}
        if rest.get("title_count"):
            rows.append(
                {
                    "id": None,
                    "name": "未分类",
                    "title_count": rest.get("title_count", 0),
                    "total_count": rest.get("total_count", 0),
                    "stock_count": rest.get("stock_count", 0),
                }
            )
        return rows
