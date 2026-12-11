"""user 表数据访问。

只负责参数化 SQL 的执行，账号是否重复、角色是否合法等判断留在 Service 层。
"""

from common.db import get_cursor, query_all, query_one, query_value


class UserMapper:
    """用户（管理员与读者）的增删改查。"""

    def get_by_username(self, username: str):
        return query_one(
            "SELECT id, username, password_hash, salt, role, real_name, created_at "
            "FROM `user` WHERE username=%s",
            (username,),
        )

    def get_by_id(self, user_id: int):
        return query_one(
            "SELECT id, username, role, real_name, created_at "
            "FROM `user` WHERE id=%s",
            (user_id,),
        )

    def exist_username(self, username: str) -> bool:
        return bool(
            query_value("SELECT COUNT(*) AS c FROM `user` WHERE username=%s", (username,))
        )

    def insert(self, username: str, password_hash: str, salt: str,
               role: str = "reader", real_name: str = None) -> int:
        with get_cursor(commit=True) as cur:
            cur.execute(
                "INSERT INTO `user`(username, password_hash, salt, role, real_name) "
                "VALUES (%s, %s, %s, %s, %s)",
                (username, password_hash, salt, role, real_name),
            )
            return cur.lastrowid

    def update_profile(self, user_id: int, real_name: str, role: str) -> int:
        with get_cursor(commit=True) as cur:
            cur.execute(
                "UPDATE `user` SET real_name=%s, role=%s WHERE id=%s",
                (real_name, role, user_id),
            )
            return cur.rowcount

    def update_password(self, user_id: int, password_hash: str, salt: str) -> int:
        with get_cursor(commit=True) as cur:
            cur.execute(
                "UPDATE `user` SET password_hash=%s, salt=%s WHERE id=%s",
                (password_hash, salt, user_id),
            )
            return cur.rowcount

    def delete(self, user_id: int) -> int:
        with get_cursor(commit=True) as cur:
            cur.execute("DELETE FROM `user` WHERE id=%s", (user_id,))
            return cur.rowcount

    def list_users(self, keyword: str = None, role: str = None) -> list:
        """按账号或姓名模糊查询，可按角色过滤。"""
        sql = (
            "SELECT id, username, role, real_name, created_at FROM `user` WHERE 1=1"
        )
        params = []
        if keyword:
            sql += " AND (username LIKE %s OR IFNULL(real_name,'') LIKE %s)"
            like = f"%{keyword}%"
            params += [like, like]
        if role:
            sql += " AND role=%s"
            params.append(role)
        sql += " ORDER BY id ASC"
        return query_all(sql, tuple(params))

    def count_borrowing(self, user_id: int) -> int:
        """统计某用户当前未归还的记录数，用于删除前的引用检查。"""
        return int(
            query_value(
                "SELECT COUNT(*) AS c FROM borrow_record "
                "WHERE user_id=%s AND status<>'returned'",
                (user_id,),
            )
        )
