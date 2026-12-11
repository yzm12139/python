"""book 与 category 表数据访问。

模糊查询条件在 Service 层组装好之后传入，本层只拼装占位符并执行。
"""

from common.db import get_cursor, query_all, query_one, query_value

BOOK_COLUMNS = (
    "b.id, b.isbn, b.title, b.author, b.category_id, c.name AS category_name, "
    "b.publisher, b.total, b.stock, b.created_at"
)

BOOK_FROM = "FROM book b LEFT JOIN category c ON b.category_id = c.id"


class BookMapper:
    """图书与分类的数据访问。"""

    # ---------- 图书 ----------
    def get_by_id(self, book_id: int):
        return query_one(
            f"SELECT {BOOK_COLUMNS} {BOOK_FROM} WHERE b.id=%s", (book_id,)
        )

    def get_by_isbn(self, isbn: str):
        return query_one(
            f"SELECT {BOOK_COLUMNS} {BOOK_FROM} WHERE b.isbn=%s", (isbn,)
        )

    def insert(self, isbn: str, title: str, author: str, category_id,
               publisher, total: int, stock: int) -> int:
        with get_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO book(isbn, title, author, category_id, publisher, total, stock) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (isbn, title, author, category_id, publisher, total, stock),
            )
            return cur.lastrowid

    def update(self, book_id: int, isbn: str, title: str, author: str,
               category_id, publisher, total: int, stock: int) -> int:
        with get_cursor(commit=True) as cur:
            cur.execute(
                "UPDATE book SET isbn=%s, title=%s, author=%s, category_id=%s, "
                "publisher=%s, total=%s, stock=%s WHERE id=%s",
                (isbn, title, author, category_id, publisher, total, stock, book_id),
            )
            return cur.rowcount

    def delete(self, book_id: int) -> int:
        with get_cursor(commit=True) as cur:
            cur.execute("DELETE FROM book WHERE id=%s", (book_id,))
            return cur.rowcount

    def count_active_borrow(self, book_id: int) -> int:
        """统计该图书未归还的借阅记录数，删除前用于拦截。"""
        return int(
            query_value(
                "SELECT COUNT(*) AS c FROM borrow_record "
                "WHERE book_id=%s AND status<>'returned'",
                (book_id,),
            )
        )

    def _build_where(self, keyword: str = None, category_id=None,
                     only_available: bool = False):
        sql = " WHERE 1=1"
        params = []
        if keyword:
            sql += " AND (b.title LIKE %s OR b.author LIKE %s OR b.isbn LIKE %s)"
            like = f"%{keyword}%"
            params += [like, like, like]
        if category_id:
            sql += " AND b.category_id=%s"
            params.append(category_id)
        if only_available:
            sql += " AND b.stock > 0"
        return sql, params

    def search(self, keyword: str = None, category_id=None,
               only_available: bool = False, limit: int = 10, offset: int = 0) -> list:
        where, params = self._build_where(keyword, category_id, only_available)
        sql = (
            f"SELECT {BOOK_COLUMNS} {BOOK_FROM}{where} "
            "ORDER BY b.id DESC LIMIT %s OFFSET %s"
        )
        return query_all(sql, tuple(params + [int(limit), int(offset)]))

    def count(self, keyword: str = None, category_id=None,
              only_available: bool = False) -> int:
        where, params = self._build_where(keyword, category_id, only_available)
        return int(
            query_value(f"SELECT COUNT(*) AS c FROM book b{where}", tuple(params))
        )

    def count_all(self) -> int:
        return int(query_value("SELECT COUNT(*) AS c FROM book"))

    # ---------- 分类 ----------
    def list_categories(self) -> list:
        return query_all(
            "SELECT id, name, parent_id FROM category ORDER BY id ASC"
        )

    def get_category_by_name(self, name: str):
        return query_one("SELECT id, name FROM category WHERE name=%s", (name,))

    def insert_category(self, name: str, parent_id=None) -> int:
        with get_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO category(name, parent_id) VALUES (%s, %s)",
                (name, parent_id),
            )
            return cur.lastrowid

    # ---------- 统计 ----------
    def count_by_category(self) -> list:
        """按分类统计种数与馆藏总量。"""
        return query_all(
            "SELECT c.id, c.name, COUNT(b.id) AS title_count, "
            "IFNULL(SUM(b.total), 0) AS total_count, IFNULL(SUM(b.stock), 0) AS stock_count "
            "FROM category c LEFT JOIN book b ON b.category_id=c.id "
            "GROUP BY c.id, c.name ORDER BY c.id ASC"
        )

    def count_uncategorized(self) -> dict:
        return query_one(
            "SELECT COUNT(*) AS title_count, IFNULL(SUM(total),0) AS total_count, "
            "IFNULL(SUM(stock),0) AS stock_count FROM book WHERE category_id IS NULL"
        )
