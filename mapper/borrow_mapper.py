"""borrow_record 表数据访问。

借出与归还涉及“库存扣减 / 加回 + 记录写入”的多步写操作，
事务由 Service 层用 common.db.get_cursor(commit=True) 统一控制，
本层提供列表与统计类查询。
"""

from common.db import query_all, query_one, query_value

RECORD_COLUMNS = (
    "r.id, r.user_id, u.username, u.real_name, r.book_id, b.title, b.isbn, "
    "r.borrow_at, r.due_at, r.return_at, r.status"
)

RECORD_FROM = (
    "FROM borrow_record r " "JOIN `user` u ON r.user_id = u.id " "JOIN book b ON r.book_id = b.id"
)


class BorrowMapper:
    """借阅记录的查询与统计。"""

    def get_by_id(self, record_id: int):
        return query_one(f"SELECT {RECORD_COLUMNS} {RECORD_FROM} WHERE r.id=%s", (record_id,))

    def _build_where(
        self,
        keyword: str = None,
        status: str = None,
        user_id: int = None,
        overdue_only: bool = False,
    ):
        sql = " WHERE 1=1"
        params = []
        if user_id:
            sql += " AND r.user_id=%s"
            params.append(user_id)
        if status:
            sql += " AND r.status=%s"
            params.append(status)
        if keyword:
            sql += " AND (b.title LIKE %s OR b.isbn LIKE %s OR u.username LIKE %s)"
            like = f"%{keyword}%"
            params += [like, like, like]
        if overdue_only:
            # 未归还且已过应还日期即为逾期，不依赖 status 字段是否已被巡检更新
            sql += " AND r.status<>'returned' AND r.due_at < NOW()"
        return sql, params

    def list_records(
        self,
        keyword: str = None,
        status: str = None,
        user_id: int = None,
        overdue_only: bool = False,
        limit: int = 10,
        offset: int = 0,
    ) -> list:
        where, params = self._build_where(keyword, status, user_id, overdue_only)
        sql = (
            f"SELECT {RECORD_COLUMNS} {RECORD_FROM}{where} "
            "ORDER BY r.borrow_at DESC, r.id DESC LIMIT %s OFFSET %s"
        )
        return query_all(sql, tuple(params + [int(limit), int(offset)]))

    def count(
        self,
        keyword: str = None,
        status: str = None,
        user_id: int = None,
        overdue_only: bool = False,
    ) -> int:
        where, params = self._build_where(keyword, status, user_id, overdue_only)
        return int(query_value(f"SELECT COUNT(*) AS c {RECORD_FROM}{where}", tuple(params)))

    def count_borrowing(self, user_id: int = None) -> int:
        sql = "SELECT COUNT(*) AS c FROM borrow_record WHERE status<>'returned'"
        params = ()
        if user_id:
            sql += " AND user_id=%s"
            params = (user_id,)
        return int(query_value(sql, params))

    def overdue_list(self, limit: int = 100) -> list:
        return self.list_records(overdue_only=True, limit=limit, offset=0)

    def count_by_month(self, months: int = 6) -> list:
        """按月统计借阅次数，含当月在内的最近 months 个月。"""
        offset = max(int(months) - 1, 0)
        return query_all(
            "SELECT DATE_FORMAT(borrow_at, '%%Y-%%m') AS month, COUNT(*) AS borrow_count "
            "FROM borrow_record "
            "WHERE borrow_at >= DATE_SUB(DATE_FORMAT(CURDATE(), '%%Y-%%m-01'), "
            "INTERVAL %s MONTH) "
            "GROUP BY month ORDER BY month ASC",
            (offset,),
        )

    def top_books(self, limit: int = 5) -> list:
        """借阅次数排行。"""
        return query_all(
            "SELECT b.id, b.title, b.author, COUNT(r.id) AS borrow_count "
            "FROM borrow_record r JOIN book b ON r.book_id = b.id "
            "GROUP BY b.id, b.title, b.author "
            "ORDER BY borrow_count DESC, b.id ASC LIMIT %s",
            (int(limit),),
        )

    def reader_ranking(self, limit: int = 5) -> list:
        """按借阅次数统计活跃读者。"""
        return query_all(
            "SELECT u.id, u.username, IFNULL(u.real_name,'') AS real_name, "
            "COUNT(r.id) AS borrow_count "
            "FROM borrow_record r JOIN `user` u ON r.user_id = u.id "
            "GROUP BY u.id, u.username, u.real_name "
            "ORDER BY borrow_count DESC, u.id ASC LIMIT %s",
            (int(limit),),
        )
