"""借阅业务：借出、归还、逾期识别与借阅记录查询。

借出与归还均涉及“图书库存 + 借阅记录”两张表的写操作，
统一放在同一个 get_cursor(commit=True) 上下文内，构成单事务。
"""

from datetime import datetime, timedelta

from common.db import get_cursor
from common.exceptions import BizError, NotFoundError, ParamError
from config import LOAN_DAYS, PAGE_SIZE, STATUS_BORROWING
from mapper.borrow_mapper import BorrowMapper
from mapper.user_mapper import UserMapper
from service.auth_service import require_admin


class BorrowService:
    """借阅流程与统计。"""

    def __init__(self, borrow_mapper: BorrowMapper = None, user_mapper: UserMapper = None):
        self.borrow_mapper = borrow_mapper or BorrowMapper()
        self.user_mapper = user_mapper or UserMapper()

    # ---------- 借出 ----------
    def borrow(self, operator, user_id: int, book_id: int) -> int:
        """借出图书：校验库存与重复借阅，扣减库存并写入记录，全程单事务。"""
        require_admin(operator)
        if not user_id or not book_id:
            raise ParamError("请选择借阅人与图书")
        user_id, book_id = int(user_id), int(book_id)

        with get_cursor(commit=True) as cur:
            # 0. 借阅人必须存在
            cur.execute("SELECT id, username FROM `user` WHERE id=%s", (user_id,))
            if not cur.fetchone():
                raise BizError("借阅人不存在")

            # 1. 加行锁查询库存，避免并发超借
            cur.execute("SELECT title, stock FROM book WHERE id=%s FOR UPDATE", (book_id,))
            book = cur.fetchone()
            if not book:
                raise BizError("图书不存在")
            if book["stock"] <= 0:
                raise BizError(f"《{book['title']}》已无可借库存")

            # 2. 校验是否存在未归还的同书借阅
            cur.execute(
                "SELECT id FROM borrow_record "
                "WHERE user_id=%s AND book_id=%s AND status IN (%s, 'overdue')",
                (user_id, book_id, STATUS_BORROWING),
            )
            if cur.fetchone():
                raise BizError("该读者已借阅此书且尚未归还")

            # 3. 扣减库存（带条件防止负数）
            cur.execute("UPDATE book SET stock=stock-1 WHERE id=%s AND stock>0", (book_id,))
            if cur.rowcount != 1:
                raise BizError("库存更新失败，请重试")

            # 4. 写入借阅记录
            now = datetime.now()
            cur.execute(
                "INSERT INTO borrow_record(user_id, book_id, borrow_at, due_at, status) "
                "VALUES (%s, %s, %s, %s, %s)",
                (user_id, book_id, now, now + timedelta(days=LOAN_DAYS), STATUS_BORROWING),
            )
            return cur.lastrowid

    # ---------- 归还 ----------
    def give_back(self, operator, record_id: int) -> bool:
        """归还图书：状态置为已归还、记录归还时间、库存加回。"""
        require_admin(operator)
        with get_cursor(commit=True) as cur:
            cur.execute(
                "SELECT book_id, status FROM borrow_record WHERE id=%s FOR UPDATE",
                (record_id,),
            )
            rec = cur.fetchone()
            if not rec:
                raise NotFoundError("借阅记录不存在")
            if rec["status"] == "returned":
                raise BizError("该记录已归还，请勿重复操作")

            cur.execute(
                "UPDATE borrow_record SET status='returned', return_at=NOW() WHERE id=%s",
                (record_id,),
            )
            cur.execute(
                "UPDATE book SET stock=stock+1 WHERE id=%s " "AND stock < total",
                (rec["book_id"],),
            )
            return True

    # ---------- 逾期识别 ----------
    @staticmethod
    def mark_overdue() -> int:
        """把未归还且已超应还日期的记录标记为 overdue，返回受影响行数。"""
        with get_cursor(commit=True) as cur:
            cur.execute(
                "UPDATE borrow_record SET status='overdue' "
                "WHERE status='borrowing' AND due_at < NOW()"
            )
            return cur.rowcount

    # ---------- 查询 ----------
    def my_records(self, user: dict, status: str = None, page: int = 1, page_size: int = PAGE_SIZE):
        if not user:
            raise BizError("请先登录")
        return self._page(
            keyword=None,
            status=status,
            user_id=user["id"],
            overdue_only=False,
            page=page,
            page_size=page_size,
        )

    def all_records(
        self,
        operator,
        keyword: str = None,
        status: str = None,
        overdue_only: bool = False,
        page: int = 1,
        page_size: int = PAGE_SIZE,
    ):
        require_admin(operator)
        return self._page(
            keyword=(keyword or "").strip() or None,
            status=status,
            user_id=None,
            overdue_only=overdue_only,
            page=page,
            page_size=page_size,
        )

    def _page(self, keyword, status, user_id, overdue_only, page, page_size):
        page = max(int(page), 1)
        page_size = max(int(page_size), 1)
        rows = self.borrow_mapper.list_records(
            keyword=keyword,
            status=status,
            user_id=user_id,
            overdue_only=overdue_only,
            limit=page_size,
            offset=(page - 1) * page_size,
        )
        total = self.borrow_mapper.count(
            keyword=keyword,
            status=status,
            user_id=user_id,
            overdue_only=overdue_only,
        )
        return rows, total

    def get_record(self, record_id: int) -> dict:
        rec = self.borrow_mapper.get_by_id(record_id)
        if not rec:
            raise NotFoundError("借阅记录不存在")
        return rec

    # ---------- 统计 ----------
    def statistics(self) -> dict:
        return {
            "borrowing": self.borrow_mapper.count(status=STATUS_BORROWING),
            "overdue": self.borrow_mapper.count(overdue_only=True),
            "total": self.borrow_mapper.count(),
        }

    def my_statistics(self, user_id: int) -> dict:
        """单个读者的借阅概况：累计借阅、当前在借、已逾期。"""
        if not user_id:
            raise ParamError("读者编号不能为空")
        return {
            "borrowing": self.borrow_mapper.count_borrowing(int(user_id)),
            "overdue": self.borrow_mapper.count(user_id=int(user_id), overdue_only=True),
            "total": self.borrow_mapper.count(user_id=int(user_id)),
        }

    def count_by_month(self, months: int = 6) -> list:
        return self.borrow_mapper.count_by_month(months)

    def top_books(self, limit: int = 5) -> list:
        return self.borrow_mapper.top_books(limit)

    def reader_ranking(self, limit: int = 5) -> list:
        return self.borrow_mapper.reader_ranking(limit)
