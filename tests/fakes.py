"""测试替身：内存版 Mapper 与脚本化游标。

单元测试不连接数据库，Service 层依赖的 Mapper 全部替换为本文件中的内存实现；
唯一性冲突、库存联动、筛选与分页等行为与 SQL 层保持一致，便于直接断言。
"""

from __future__ import annotations

import itertools
from datetime import datetime

from common.exceptions import DuplicateError

NOW = datetime(2026, 6, 1, 10, 0, 0)


class FakeUserMapper:
    """内存版 UserMapper。"""

    def __init__(self) -> None:
        self._seq = itertools.count(1)
        self.users: list[dict] = []
        self.borrowing: dict[int, int] = {}

    # ---------- 便于测试准备的辅助方法 ----------
    def seed(
        self,
        username: str,
        password_hash: str = "hash",
        salt: str = "0" * 32,
        role: str = "reader",
        real_name: str | None = None,
    ) -> int:
        user = {
            "id": next(self._seq),
            "username": username,
            "password_hash": password_hash,
            "salt": salt,
            "role": role,
            "real_name": real_name,
            "created_at": NOW,
        }
        self.users.append(user)
        return user["id"]

    # ---------- 与真实 Mapper 同名的方法 ----------
    def get_by_username(self, username: str):
        for user in self.users:
            if user["username"] == username:
                return dict(user)
        return None

    def get_by_id(self, user_id: int):
        for user in self.users:
            if user["id"] == int(user_id):
                return {
                    "id": user["id"],
                    "username": user["username"],
                    "role": user["role"],
                    "real_name": user["real_name"],
                    "created_at": user["created_at"],
                }
        return None

    def exist_username(self, username: str) -> int:
        return 1 if self.get_by_username(username) else 0

    def insert(
        self,
        username: str,
        password_hash: str,
        salt: str,
        role: str = "reader",
        real_name: str | None = None,
    ) -> int:
        if self.get_by_username(username):
            raise DuplicateError("该账号已被注册")
        return self.seed(username, password_hash, salt, role, real_name)

    def update_profile(self, user_id: int, real_name: str, role: str) -> int:
        for user in self.users:
            if user["id"] == int(user_id):
                user["real_name"] = real_name
                user["role"] = role
                return 1
        return 0

    def update_password(self, user_id: int, password_hash: str, salt: str) -> int:
        for user in self.users:
            if user["id"] == int(user_id):
                user["password_hash"] = password_hash
                user["salt"] = salt
                return 1
        return 0

    def delete(self, user_id: int) -> int:
        before = len(self.users)
        self.users = [u for u in self.users if u["id"] != int(user_id)]
        return 1 if len(self.users) < before else 0

    def list_users(self, keyword: str = None, role: str = None) -> list:
        rows = []
        for user in self.users:
            real_name = user["real_name"] or ""
            if keyword and keyword not in user["username"] and keyword not in real_name:
                continue
            if role and user["role"] != role:
                continue
            rows.append(
                {
                    "id": user["id"],
                    "username": user["username"],
                    "role": user["role"],
                    "real_name": user["real_name"],
                    "created_at": user["created_at"],
                }
            )
        return rows

    def count_borrowing(self, user_id: int) -> int:
        return self.borrowing.get(int(user_id), 0)


class FakeBookMapper:
    """内存版 BookMapper。"""

    def __init__(self) -> None:
        self._seq = itertools.count(1)
        self._category_seq = itertools.count(3)
        self.categories: list[dict] = [
            {"id": 1, "name": "计算机", "parent_id": None},
            {"id": 2, "name": "文学", "parent_id": None},
        ]
        self.books: list[dict] = []
        self.active_borrow: dict[int, int] = {}

    # ---------- 测试准备 ----------
    def seed(
        self,
        isbn: str,
        title: str,
        author: str = "作者",
        category_id: int | None = 1,
        publisher: str | None = "出版社",
        total: int = 3,
        stock: int = 3,
    ) -> int:
        book = {
            "id": next(self._seq),
            "isbn": isbn,
            "title": title,
            "author": author,
            "category_id": category_id,
            "category_name": self._category_name(category_id),
            "publisher": publisher,
            "total": total,
            "stock": stock,
            "created_at": NOW,
        }
        self.books.append(book)
        return book["id"]

    def _category_name(self, category_id):
        for category in self.categories:
            if category["id"] == category_id:
                return category["name"]
        return None

    # ---------- 图书 ----------
    def get_by_id(self, book_id: int):
        for book in self.books:
            if book["id"] == int(book_id):
                return dict(book)
        return None

    def get_by_isbn(self, isbn: str):
        for book in self.books:
            if book["isbn"] == isbn:
                return dict(book)
        return None

    def insert(
        self,
        isbn: str,
        title: str,
        author: str,
        category_id: int | None,
        publisher: str | None,
        total: int,
        stock: int,
    ) -> int:
        if self.get_by_isbn(isbn):
            raise DuplicateError(f"ISBN {isbn} 已存在，请勿重复入库")
        return self.seed(isbn, title, author, category_id, publisher, total, stock)

    def update(
        self,
        book_id: int,
        isbn: str,
        title: str,
        author: str,
        category_id: int | None,
        publisher: str | None,
        total: int,
        stock: int,
    ) -> int:
        for book in self.books:
            if book["id"] == int(book_id):
                book.update(
                    {
                        "isbn": isbn,
                        "title": title,
                        "author": author,
                        "category_id": category_id,
                        "category_name": self._category_name(category_id),
                        "publisher": publisher,
                        "total": total,
                        "stock": stock,
                    }
                )
                return 1
        return 0

    def delete(self, book_id: int) -> int:
        before = len(self.books)
        self.books = [b for b in self.books if b["id"] != int(book_id)]
        return 1 if len(self.books) < before else 0

    def count_active_borrow(self, book_id: int) -> int:
        return self.active_borrow.get(int(book_id), 0)

    # ---------- 查询 ----------
    def _filter(self, keyword=None, category_id=None, only_available=False):
        rows = []
        for book in self.books:
            if keyword:
                lowered = keyword.lower()
                haystack = f"{book['title']}|{book['author']}|{book['isbn']}".lower()
                if lowered not in haystack:
                    continue
            if category_id not in (None, "") and int(category_id) != book["category_id"]:
                continue
            if only_available and int(book["stock"]) <= 0:
                continue
            rows.append(book)
        rows.sort(key=lambda b: b["id"], reverse=True)
        return rows

    def search(
        self,
        keyword: str = None,
        category_id=None,
        only_available: bool = False,
        limit: int = 10,
        offset: int = 0,
    ) -> list:
        rows = self._filter(keyword, category_id, only_available)
        return [dict(r) for r in rows[int(offset) : int(offset) + int(limit)]]

    def count(self, keyword: str = None, category_id=None, only_available: bool = False) -> int:
        return len(self._filter(keyword, category_id, only_available))

    def count_all(self) -> int:
        return len(self.books)

    # ---------- 分类 ----------
    def list_categories(self) -> list:
        return [dict(c) for c in self.categories]

    def get_category_by_name(self, name: str):
        for category in self.categories:
            if category["name"] == name:
                return {"id": category["id"], "name": category["name"]}
        return None

    def insert_category(self, name: str, parent_id: int | None = None) -> int:
        category = {"id": next(self._category_seq), "name": name, "parent_id": parent_id}
        self.categories.append(category)
        return category["id"]

    def count_by_category(self) -> list:
        rows = []
        for category in self.categories:
            books = [b for b in self.books if b["category_id"] == category["id"]]
            rows.append(
                {
                    "id": category["id"],
                    "name": category["name"],
                    "title_count": len(books),
                    "total_count": sum(int(b["total"]) for b in books),
                    "stock_count": sum(int(b["stock"]) for b in books),
                }
            )
        return rows

    def count_uncategorized(self):
        books = [b for b in self.books if b["category_id"] is None]
        if not books:
            return {"title_count": 0, "total_count": 0, "stock_count": 0}
        return {
            "title_count": len(books),
            "total_count": sum(int(b["total"]) for b in books),
            "stock_count": sum(int(b["stock"]) for b in books),
        }


class FakeBorrowMapper:
    """内存版 BorrowMapper。"""

    def __init__(self) -> None:
        self._seq = itertools.count(1)
        self.records: list[dict] = []

    def seed(
        self,
        user_id: int,
        book_id: int,
        status: str = "borrowing",
        borrow_at: datetime | None = None,
        due_at: datetime | None = None,
        return_at: datetime | None = None,
        username: str = "reader01",
        real_name: str | None = None,
        title: str = "测试图书",
        isbn: str = "9787115473898",
    ) -> int:
        record = {
            "id": next(self._seq),
            "user_id": user_id,
            "username": username,
            "real_name": real_name,
            "book_id": book_id,
            "title": title,
            "isbn": isbn,
            "borrow_at": borrow_at or NOW,
            "due_at": due_at or NOW,
            "return_at": return_at,
            "status": status,
        }
        self.records.append(record)
        return record["id"]

    def get_by_id(self, record_id: int):
        for record in self.records:
            if record["id"] == int(record_id):
                return dict(record)
        return None

    def _filter(self, keyword=None, status=None, user_id=None, overdue_only=False):
        rows = []
        for record in self.records:
            if user_id and int(user_id) != record["user_id"]:
                continue
            if status and record["status"] != status:
                continue
            if keyword:
                haystack = f"{record['title']}|{record['isbn']}|{record['username']}"
                if keyword not in haystack:
                    continue
            if overdue_only and (
                record["status"] == "returned" or record["due_at"] >= datetime.now()
            ):
                continue
            rows.append(record)
        rows.sort(key=lambda r: (r["borrow_at"], r["id"]), reverse=True)
        return rows

    def list_records(
        self,
        keyword: str = None,
        status: str = None,
        user_id: int = None,
        overdue_only: bool = False,
        limit: int = 10,
        offset: int = 0,
    ) -> list:
        rows = self._filter(keyword, status, user_id, overdue_only)
        return [dict(r) for r in rows[int(offset) : int(offset) + int(limit)]]

    def count(
        self,
        keyword: str = None,
        status: str = None,
        user_id: int = None,
        overdue_only: bool = False,
    ) -> int:
        return len(self._filter(keyword, status, user_id, overdue_only))

    def count_borrowing(self, user_id: int = None) -> int:
        return len(
            [
                r
                for r in self.records
                if r["status"] != "returned" and (not user_id or r["user_id"] == int(user_id))
            ]
        )

    def overdue_list(self, limit: int = 100) -> list:
        return self.list_records(overdue_only=True, limit=limit, offset=0)

    def count_by_month(self, months: int = 6) -> list:
        buckets: dict[str, int] = {}
        for record in self.records:
            key = record["borrow_at"].strftime("%Y-%m")
            buckets[key] = buckets.get(key, 0) + 1
        return [{"month": key, "borrow_count": buckets[key]} for key in sorted(buckets)]

    def top_books(self, limit: int = 5) -> list:
        counter: dict[int, int] = {}
        for record in self.records:
            counter[record["book_id"]] = counter.get(record["book_id"], 0) + 1
        rows = []
        for book_id, count in sorted(counter.items(), key=lambda item: (-item[1], item[0])):
            title = next((r["title"] for r in self.records if r["book_id"] == book_id), "")
            author = "作者"
            rows.append({"id": book_id, "title": title, "author": author, "borrow_count": count})
        return rows[: int(limit)]

    def reader_ranking(self, limit: int = 5) -> list:
        counter: dict[int, tuple[str, str, int]] = {}
        for record in self.records:
            _, username, real_name, count = counter.get(
                record["user_id"],
                (record["user_id"], record["username"], record["real_name"] or "", 0),
            )
            counter[record["user_id"]] = (record["user_id"], username, real_name, count + 1)
        rows = [
            {
                "id": user_id,
                "username": username,
                "real_name": real_name,
                "borrow_count": count,
            }
            for user_id, (_, username, real_name, count) in counter.items()
        ]
        rows.sort(key=lambda row: (-row["borrow_count"], row["id"]))
        return rows[: int(limit)]


class ScriptCursor:
    """按脚本顺序返回结果的游标，同时记录执行过的 SQL 与参数。"""

    def __init__(self, script: list[dict] | None = None) -> None:
        self._script = list(script or [])
        self.executed: list[tuple[str, tuple]] = []
        self._current: dict = {}
        self.rowcount = 0
        self.lastrowid = None
        self.closed = False

    def execute(self, sql: str, params=None) -> int:
        self.executed.append((sql, params))
        if not self._script:
            raise AssertionError(f"未预期的 SQL 执行：{sql}")
        step = self._script.pop(0)
        expect = step.get("expect")
        if expect and expect not in sql:
            raise AssertionError(f"SQL 不符合预期，期望包含 {expect!r}，实际为：{sql}")
        self._current = step
        self.rowcount = step.get("rowcount", 0)
        self.lastrowid = step.get("lastrowid")
        return self.rowcount

    def executemany(self, sql: str, seq) -> int:
        params = tuple(seq)
        self.executed.append((sql, params))
        self.rowcount = len(params)
        return self.rowcount

    def fetchone(self):
        return self._current.get("row")

    def fetchall(self) -> list:
        return list(self._current.get("rows", []))

    def close(self) -> None:
        self.closed = True


class FakeConnection:
    """伪数据库连接，用于验证事务提交 / 回滚 / 关闭时机。"""

    def __init__(self, script: list[dict] | None = None) -> None:
        self.cursor_obj = ScriptCursor(script)
        self.commits = 0
        self.rollbacks = 0
        self.closed = 0

    def cursor(self, *args, **kwargs) -> ScriptCursor:
        return self.cursor_obj

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closed += 1
