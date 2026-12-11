"""Excel 批量导入与导出。

导入采用“两阶段”策略：先全量校验并暂存合法行，任一行有错则整体不写入，
避免出现“前 7 行入库、第 8 行报错”的半成品数据；全部合法后再统一批量插入。
"""

import io

import pandas as pd

from common.db import get_cursor
from common.exceptions import BizError, ParamError
from config import EXCEL_TEMPLATE_COLUMNS
from mapper.book_mapper import BookMapper
from mapper.borrow_mapper import BorrowMapper
from service.auth_service import require_admin
from service.book_service import BookService

REQUIRED_COLUMNS = ["isbn", "title", "author", "total"]
EXPORT_LIMIT = 50000


def _fmt(value) -> str:
    """时间等字段统一转成可读字符串，None 输出空串。"""
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def _to_excel_bytes(df: pd.DataFrame, sheet_name: str) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    buffer.seek(0)
    return buffer.getvalue()


class ExcelService:
    """图书与借阅记录的 Excel 处理。"""

    def __init__(
        self,
        book_service: BookService = None,
        book_mapper: BookMapper = None,
        borrow_mapper: BorrowMapper = None,
    ):
        self.book_service = book_service or BookService()
        self.book_mapper = book_mapper or self.book_service.mapper
        self.borrow_mapper = borrow_mapper or BorrowMapper()

    # ---------- 导入 ----------
    def import_books(self, operator, file_bytes: bytes, auto_create_category: bool = True) -> dict:
        """导入图书，返回 {"imported": 数量, "errors": [错误描述...]}。"""
        require_admin(operator)
        if not file_bytes:
            raise ParamError("请先选择要导入的 Excel 文件")

        try:
            df = pd.read_excel(io.BytesIO(file_bytes), dtype=str)
        except Exception:
            raise BizError("文件解析失败，请上传 .xlsx 格式且首行为表头的文件") from None

        if df.empty:
            raise BizError("文件中没有数据行")

        # 表头归一化：去空格、转小写
        df.columns = [str(c).strip().lower() for c in df.columns]
        missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
        if missing:
            raise BizError("缺少必要列：" + "、".join(missing))

        errors, valid_rows = [], []
        seen_isbn = set()
        category_cache = {c["name"]: c["id"] for c in self.book_mapper.list_categories()}

        for idx, row in df.iterrows():
            line = idx + 2  # Excel 行号：第 1 行为表头
            isbn = str(row.get("isbn") or "").strip().replace("-", "").upper()
            title = str(row.get("title") or "").strip()
            author = str(row.get("author") or "").strip()
            total_raw = str(row.get("total") or "").strip()
            category_name = str(row.get("category") or "").strip()
            publisher = str(row.get("publisher") or "").strip() or None

            if isbn.lower() in ("nan", ""):
                isbn = ""
            if title.lower() == "nan":
                title = ""
            if author.lower() == "nan":
                author = ""

            if not isbn or not title or not author:
                errors.append(f"第{line}行：ISBN、书名与作者均不能为空")
                continue
            if not total_raw.isdigit() or int(total_raw) <= 0:
                errors.append(f"第{line}行：馆藏数量须为正整数")
                continue
            if isbn in seen_isbn:
                errors.append(f"第{line}行：文件内 ISBN {isbn} 重复")
                continue
            if self.book_mapper.get_by_isbn(isbn):
                errors.append(f"第{line}行：ISBN {isbn} 已存在于图书库中")
                continue

            category_id = None
            if category_name:
                if category_name not in category_cache:
                    if not auto_create_category:
                        errors.append(f"第{line}行：分类“{category_name}”不存在")
                        continue
                    category_cache[category_name] = self.book_mapper.insert_category(category_name)
                category_id = category_cache[category_name]

            seen_isbn.add(isbn)
            valid_rows.append((isbn, title, author, category_id, publisher, int(total_raw)))

        if errors:
            return {"imported": 0, "errors": errors}

        with get_cursor(commit=True) as cur:
            cur.executemany(
                "INSERT INTO book(isbn, title, author, category_id, publisher, total, stock) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [(i, t, a, c, p, n, n) for i, t, a, c, p, n in valid_rows],
            )
        return {"imported": len(valid_rows), "errors": []}

    # ---------- 导出 ----------
    def export_books(
        self, keyword: str = None, category_id=None, only_available: bool = False
    ) -> bytes:
        """按当前查询条件导出图书清单。"""
        rows = self.book_mapper.search(
            (keyword or "").strip() or None,
            None if category_id in ("", 0, "0") else category_id,
            only_available,
            limit=EXPORT_LIMIT,
            offset=0,
        )
        data = [
            {
                "序号": i,
                "ISBN": r["isbn"],
                "书名": r["title"],
                "作者": r["author"],
                "分类": r.get("category_name") or "未分类",
                "出版社": r.get("publisher") or "",
                "馆藏总量": r["total"],
                "可借数量": r["stock"],
                "在借数量": int(r["total"]) - int(r["stock"]),
                "入库时间": _fmt(r.get("created_at")),
            }
            for i, r in enumerate(rows, start=1)
        ]
        df = pd.DataFrame(
            data,
            columns=[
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
            ],
        )
        return _to_excel_bytes(df, "图书清单")

    def export_borrow_records(
        self, operator, keyword: str = None, status: str = None, overdue_only: bool = False
    ) -> bytes:
        """按当前查询条件导出借阅记录。"""
        require_admin(operator)
        rows = self.borrow_mapper.list_records(
            keyword=(keyword or "").strip() or None,
            status=status or None,
            overdue_only=overdue_only,
            limit=EXPORT_LIMIT,
            offset=0,
        )
        status_map = {"borrowing": "借阅中", "returned": "已归还", "overdue": "已逾期"}
        data = [
            {
                "记录编号": r["id"],
                "借阅人账号": r["username"],
                "借阅人姓名": r.get("real_name") or "",
                "书名": r["title"],
                "ISBN": r["isbn"],
                "借出时间": _fmt(r["borrow_at"]),
                "应还时间": _fmt(r["due_at"]),
                "归还时间": _fmt(r["return_at"]),
                "状态": status_map.get(r["status"], r["status"]),
            }
            for r in rows
        ]
        df = pd.DataFrame(
            data,
            columns=[
                "记录编号",
                "借阅人账号",
                "借阅人姓名",
                "书名",
                "ISBN",
                "借出时间",
                "应还时间",
                "归还时间",
                "状态",
            ],
        )
        return _to_excel_bytes(df, "借阅记录")

    def template_bytes(self) -> bytes:
        """生成导入模板：仅表头 + 一行示例，示例行数值留空避免误导入。"""
        df = pd.DataFrame(columns=EXCEL_TEMPLATE_COLUMNS)
        df.loc[0] = [
            "9787115473898",
            "Python编程从入门到实践",
            "Eric Matthes",
            "3",
            "计算机",
            "人民邮电出版社",
        ]
        return _to_excel_bytes(df, "图书导入模板")
