"""借阅相关页面：借出登记、归还登记、借阅记录、逾期清单、我的借阅。"""

from datetime import datetime

import pandas as pd
import streamlit as st

from common.exceptions import BizError
from config import LOAN_DAYS, PAGE_SIZE, STATUS_LABELS
from service.auth_service import AuthService
from service.book_service import BookService
from service.borrow_service import BorrowService
from service.excel_service import ExcelService


def _fmt_dt(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)


def _overdue_days(row) -> int:
    due = row.get("due_at")
    if not due or row.get("status") == "returned":
        return 0
    if not hasattr(due, "date"):
        return 0
    days = (datetime.now() - due).days
    return max(days, 0)


def _get_page(key: str) -> int:
    return int(st.session_state.get(key, 1))


def _pager(key: str, page: int, total_pages: int):
    col_prev, col_info, col_next = st.columns([1, 3, 1])
    if col_prev.button("上一页", key=f"{key}_prev", disabled=page <= 1):
        st.session_state[key] = page - 1
        st.rerun()
    col_info.markdown(
        f"<div style='text-align:center;padding-top:6px'>第 {page} / {total_pages} 页</div>",
        unsafe_allow_html=True,
    )
    if col_next.button("下一页", key=f"{key}_next", disabled=page >= total_pages):
        st.session_state[key] = page + 1
        st.rerun()


def _record_frame(rows, with_user: bool = True) -> pd.DataFrame:
    data = []
    for r in rows:
        item = {
            "记录编号": r["id"],
            "书名": r["title"],
            "ISBN": r["isbn"],
        }
        if with_user:
            item["借阅人"] = f"{r['username']}" + (
                f"（{r['real_name']}）" if r.get("real_name") else ""
            )
        item.update({
            "借出日期": _fmt_dt(r["borrow_at"]),
            "应还日期": _fmt_dt(r["due_at"]),
            "归还日期": _fmt_dt(r["return_at"]),
            "状态": STATUS_LABELS.get(r["status"], r["status"]),
            "逾期天数": _overdue_days(r),
        })
        data.append(item)
    columns = ["记录编号", "书名", "ISBN"]
    if with_user:
        columns.append("借阅人")
    columns += ["借出日期", "应还日期", "归还日期", "状态", "逾期天数"]
    return pd.DataFrame(data, columns=columns)


def render_borrow_admin_page(user: dict):
    """借阅管理页，仅管理员可用。"""
    st.subheader("借阅管理")
    borrow_service = BorrowService()
    book_service = BookService()
    auth = AuthService()
    excel = ExcelService(book_service=book_service)

    tab_borrow, tab_return, tab_list, tab_overdue = st.tabs(
        ["借出登记", "归还登记", "借阅记录", "逾期清单"]
    )

    # ---------- 借出登记 ----------
    with tab_borrow:
        st.caption(f"应还日期默认按借出日起 {LOAN_DAYS} 天计算，库存同步扣减")
        try:
            readers = auth.list_users(None, None)
        except BizError as exc:
            st.error(exc.message)
            readers = []
        if not readers:
            st.warning("暂无可用账号，请先在“读者管理”中创建")
        else:
            reader_options = {
                f"{r['id']} | {r['username']}"
                + (f" | {r['real_name']}" if r.get("real_name") else ""): r
                for r in readers
            }
            selected_reader = st.selectbox(
                "借阅人", list(reader_options.keys()), key="borrow_reader"
            )
            keyword = st.text_input("图书关键字（书名 / 作者 / ISBN）", key="borrow_keyword")
            try:
                books, total = book_service.search(
                    keyword, None, True, page=1, page_size=50
                )
            except BizError as exc:
                st.error(exc.message)
                books = []
            if not books:
                st.info("未检索到有库存的图书")
            else:
                book_options = {
                    f"{b['id']} | {b['title']} | 可借 {b['stock']} 册": b for b in books
                }
                selected_book = st.selectbox(
                    "图书", list(book_options.keys()), key="borrow_book"
                )
                if st.button("确认借出", key="borrow_submit"):
                    try:
                        record_id = borrow_service.borrow(
                            user,
                            reader_options[selected_reader]["id"],
                            book_options[selected_book]["id"],
                        )
                    except BizError as exc:
                        st.error(exc.message)
                    else:
                        st.success(f"借出成功，借阅记录编号 {record_id}")

    # ---------- 归还登记 ----------
    with tab_return:
        try:
            pending = (
                borrow_service.all_records(user, status="borrowing", page_size=200)[0]
                + borrow_service.all_records(user, status="overdue", page_size=200)[0]
            )
        except BizError as exc:
            st.error(exc.message)
            pending = []
        if not pending:
            st.info("当前没有待归还的借阅记录")
        else:
            options = {
                f"{r['id']} | {r['title']} | {r['username']}"
                f" | 应还 {_fmt_dt(r['due_at'])}": r
                for r in pending
            }
            selected = st.selectbox("待归还记录", list(options.keys()), key="return_select")
            record = options[selected]
            days = _overdue_days(record)
            if days > 0:
                st.warning(f"该记录已逾期 {days} 天")
            if st.button("确认归还", key="return_submit"):
                try:
                    borrow_service.give_back(user, record["id"])
                except BizError as exc:
                    st.error(exc.message)
                else:
                    st.success("归还成功，库存已恢复")

    # ---------- 借阅记录 ----------
    with tab_list:
        col1, col2, col3 = st.columns([2, 1, 1])
        keyword = col1.text_input("书名 / ISBN / 借阅人账号", key="rec_keyword")
        status_labels = [None, "borrowing", "overdue", "returned"]
        status = col2.selectbox(
            "状态", status_labels,
            format_func=lambda s: "全部状态" if s is None else STATUS_LABELS.get(s, s),
            key="rec_status",
        )
        overdue_only = col3.checkbox("仅逾期", key="rec_overdue")
        try:
            page = _get_page("borrow_list_page")
            rows, total = borrow_service.all_records(
                user, keyword, status, overdue_only, page=page, page_size=PAGE_SIZE
            )
            total_pages = max((total + PAGE_SIZE - 1) // PAGE_SIZE, 1)
            if page > total_pages:
                st.session_state["borrow_list_page"] = total_pages
                page = total_pages
                rows, total = borrow_service.all_records(
                    user, keyword, status, overdue_only,
                    page=page, page_size=PAGE_SIZE,
                )
        except BizError as exc:
            st.error(exc.message)
        else:
            st.caption(f"共 {total} 条记录")
            if rows:
                st.dataframe(_record_frame(rows), hide_index=True,
                             use_container_width=True)
                _pager("borrow_list_page", page, total_pages)
            else:
                st.warning("没有符合条件的借阅记录")
            if st.button("按当前条件导出借阅记录", key="rec_export_btn"):
                try:
                    data = excel.export_borrow_records(
                        user, keyword, status, overdue_only
                    )
                except BizError as exc:
                    st.error(exc.message)
                else:
                    st.session_state["borrow_export_bytes"] = data
        if st.session_state.get("borrow_export_bytes"):
            st.download_button(
                "下载借阅记录 Excel",
                data=st.session_state["borrow_export_bytes"],
                file_name=f"借阅记录_{datetime.now():%Y%m%d_%H%M}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

    # ---------- 逾期清单 ----------
    with tab_overdue:
        try:
            rows, total = borrow_service.all_records(
                user, overdue_only=True, page=1, page_size=100
            )
        except BizError as exc:
            st.error(exc.message)
        else:
            st.caption(f"当前逾期 {total} 条（未归还且已超过应还日期）")
            if rows:
                st.dataframe(_record_frame(rows), hide_index=True,
                             use_container_width=True)
            else:
                st.success("暂无逾期记录")


def render_my_borrow_page(user: dict):
    """读者“我的借阅”页：仅能查看本人记录。"""
    st.subheader("我的借阅")
    borrow_service = BorrowService()

    try:
        stats = borrow_service.my_statistics(user["id"])
    except BizError as exc:
        st.error(exc.message)
        return
    borrowing, overdue, total = stats["borrowing"], stats["overdue"], stats["total"]

    col1, col2, col3 = st.columns(3)
    col1.metric("累计借阅", total)
    col2.metric("当前在借", borrowing)
    col3.metric("已逾期", overdue)
    if overdue:
        st.warning(f"您有 {overdue} 条记录已逾期，请尽快归还，以免影响后续借阅")

    status_labels = [None, "borrowing", "overdue", "returned"]
    status = st.selectbox(
        "状态筛选", status_labels,
        format_func=lambda s: "全部状态" if s is None else STATUS_LABELS.get(s, s),
        key="my_status",
    )
    try:
        page = _get_page("my_borrow_page")
        rows, count = borrow_service.my_records(
            user, status, page=page, page_size=PAGE_SIZE
        )
        total_pages = max((count + PAGE_SIZE - 1) // PAGE_SIZE, 1)
        if page > total_pages:
            st.session_state["my_borrow_page"] = total_pages
            page = total_pages
            rows, count = borrow_service.my_records(
                user, status, page=page, page_size=PAGE_SIZE
            )
    except BizError as exc:
        st.error(exc.message)
        return

    if rows:
        st.dataframe(_record_frame(rows, with_user=False), hide_index=True,
                     use_container_width=True)
        _pager("my_borrow_page", page, total_pages)
    else:
        st.info("暂无借阅记录")
