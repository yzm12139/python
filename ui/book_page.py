"""图书管理相关页面：图书查询、图书维护、读者管理、数据导入导出。"""

from datetime import datetime

import pandas as pd
import streamlit as st

from common.exceptions import BizError
from config import PAGE_SIZE, ROLE_LABELS, ROLE_READER
from service.auth_service import AuthService
from service.book_service import BookService
from service.excel_service import ExcelService


def _fmt_dt(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d %H:%M")
    return str(value)


def _pager(key: str, page: int, total_pages: int) -> int:
    """上一页 / 下一页控制，返回操作后的页码。"""
    col_prev, col_info, col_next = st.columns([1, 3, 1])
    if col_prev.button("上一页", key=f"{key}_prev", disabled=page <= 1):
        page -= 1
        st.session_state[key] = page
        st.rerun()
    col_info.markdown(
        f"<div style='text-align:center;padding-top:6px'>第 {page} / {total_pages} 页</div>",
        unsafe_allow_html=True,
    )
    if col_next.button("下一页", key=f"{key}_next", disabled=page >= total_pages):
        page += 1
        st.session_state[key] = page
        st.rerun()
    return page


def _get_page(key: str) -> int:
    return int(st.session_state.get(key, 1))


def _book_to_frame(rows) -> pd.DataFrame:
    data = [
        {
            "编号": r["id"],
            "ISBN": r["isbn"],
            "书名": r["title"],
            "作者": r["author"],
            "分类": r.get("category_name") or "未分类",
            "出版社": r.get("publisher") or "",
            "馆藏总量": r["total"],
            "可借数量": r["stock"],
            "在借数量": int(r["total"]) - int(r["stock"]),
            "入库时间": _fmt_dt(r.get("created_at")),
        }
        for r in rows
    ]
    return pd.DataFrame(
        data,
        columns=[
            "编号",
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


def _category_select(service: BookService, key: str, with_all: bool = True):
    options = service.categories()
    labels = [(None, "全部分类")] if with_all else [(None, "未指定分类")]
    labels += [(c["id"], c["name"]) for c in options]
    index = st.selectbox(
        "分类",
        range(len(labels)),
        format_func=lambda i: labels[i][1],
        key=key,
    )
    return labels[index][0]


def render_book_query_page(user: dict, allow_export: bool = False):
    """图书查询页：所有角色均可用。"""
    st.subheader("图书查询")
    service = BookService()
    excel = ExcelService(book_service=service)

    col1, col2, col3 = st.columns([2, 1, 1])
    keyword = col1.text_input("书名 / 作者 / ISBN 关键字", key="q_keyword")
    with col2:
        category_id = _category_select(service, "q_category")
    only_available = col3.checkbox("仅看有库存", key="q_available")

    try:
        page = _get_page("book_query_page")
        rows, total = service.search(
            keyword, category_id, only_available, page=page, page_size=PAGE_SIZE
        )
        total_pages = max((total + PAGE_SIZE - 1) // PAGE_SIZE, 1)
        if page > total_pages:
            st.session_state["book_query_page"] = total_pages
            page = total_pages
            rows, total = service.search(
                keyword, category_id, only_available, page=page, page_size=PAGE_SIZE
            )
    except BizError as exc:
        st.error(exc.message)
        return

    st.caption(f"共命中 {total} 条记录")
    if rows:
        st.dataframe(_book_to_frame(rows), hide_index=True, use_container_width=True)
        _pager("book_query_page", page, total_pages)
    else:
        st.warning("没有符合条件的图书，请调整查询条件后重试")

    if allow_export:
        try:
            data = excel.export_books(keyword, category_id, only_available)
        except BizError as exc:
            st.error(exc.message)
        else:
            st.download_button(
                "按当前条件导出 Excel",
                data=data,
                file_name=f"图书清单_{datetime.now():%Y%m%d_%H%M}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )


def render_book_admin_page(user: dict):
    """图书维护页：新增 / 修改 / 删除，仅管理员可用。"""
    st.subheader("图书维护")
    service = BookService()
    tab_add, tab_edit, tab_delete = st.tabs(["新增图书", "修改图书", "删除图书"])

    categories = service.categories()
    category_labels = [(None, "未指定分类")] + [(c["id"], c["name"]) for c in categories]

    with tab_add:
        with st.form("book_add_form"):
            col1, col2 = st.columns(2)
            isbn = col1.text_input("ISBN（10 或 13 位）", key="add_isbn")
            title = col2.text_input("书名", key="add_title")
            author = col1.text_input("作者", key="add_author")
            publisher = col2.text_input("出版社", key="add_publisher")
            cat_index = col1.selectbox(
                "分类",
                range(len(category_labels)),
                format_func=lambda i: category_labels[i][1],
                key="add_category",
            )
            total = col2.number_input(
                "馆藏总量", min_value=1, max_value=9999, value=1, step=1, key="add_total"
            )
            submitted = st.form_submit_button("保存")
        if submitted:
            try:
                book_id = service.add_book(
                    user,
                    isbn,
                    title,
                    author,
                    category_labels[cat_index][0],
                    publisher,
                    total,
                )
            except BizError as exc:
                st.error(exc.message)
            else:
                st.success(f"新增成功，图书编号 {book_id}")

    with tab_edit:
        try:
            keyword = st.text_input("输入书名关键字检索待修改图书", key="edit_keyword")
            rows, total = service.search(keyword, None, False, page=1, page_size=50)
        except BizError as exc:
            st.error(exc.message)
            rows = []
        if not rows:
            st.info("请先输入关键字检索到目标图书")
        else:
            options = {f"{r['id']} | {r['title']} | {r['isbn']}": r for r in rows}
            selected = st.selectbox("选择图书", list(options.keys()), key="edit_select")
            book = options[selected]
            with st.form("book_edit_form"):
                col1, col2 = st.columns(2)
                isbn = col1.text_input("ISBN", value=book["isbn"], key="edit_isbn")
                title = col2.text_input("书名", value=book["title"], key="edit_title")
                author = col1.text_input("作者", value=book["author"], key="edit_author")
                publisher = col2.text_input(
                    "出版社", value=book.get("publisher") or "", key="edit_publisher"
                )
                cat_ids = [c[0] for c in category_labels]
                current_index = (
                    cat_ids.index(book["category_id"]) if book["category_id"] in cat_ids else 0
                )
                cat_index = col1.selectbox(
                    "分类",
                    range(len(category_labels)),
                    index=current_index,
                    format_func=lambda i: category_labels[i][1],
                    key="edit_category",
                )
                total_value = col2.number_input(
                    "馆藏总量",
                    min_value=1,
                    max_value=9999,
                    value=int(book["total"]),
                    step=1,
                    key="edit_total",
                )
                stock_value = col1.number_input(
                    "可借数量",
                    min_value=0,
                    max_value=9999,
                    value=int(book["stock"]),
                    step=1,
                    key="edit_stock",
                )
                submitted = st.form_submit_button("保存修改")
            if submitted:
                try:
                    service.update_book(
                        user,
                        book["id"],
                        isbn,
                        title,
                        author,
                        category_labels[cat_index][0],
                        publisher,
                        total_value,
                        stock_value,
                    )
                except BizError as exc:
                    st.error(exc.message)
                else:
                    st.success("修改成功")

    with tab_delete:
        try:
            keyword = st.text_input("输入书名关键字检索待删除图书", key="del_keyword")
            rows, total = service.search(keyword, None, False, page=1, page_size=50)
        except BizError as exc:
            st.error(exc.message)
            rows = []
        if not rows:
            st.info("请先输入关键字检索到目标图书")
        else:
            options = {
                f"{r['id']} | {r['title']} | 在借 {int(r['total']) - int(r['stock'])} 册": r
                for r in rows
            }
            selected = st.selectbox("选择图书", list(options.keys()), key="del_select")
            book = options[selected]
            confirm = st.checkbox(
                f"确认删除《{book['title']}》（删除后不可恢复）", key="del_confirm"
            )
            if st.button("执行删除", disabled=not confirm):
                try:
                    service.delete_book(user, book["id"])
                except BizError as exc:
                    st.error(exc.message)
                else:
                    st.success("删除成功")


def render_reader_page(user: dict):
    """读者管理：仅管理员可用。"""
    st.subheader("读者管理")
    auth = AuthService()
    tab_list, tab_add, tab_edit, tab_delete = st.tabs(
        ["读者列表", "新增账号", "修改资料", "删除账号"]
    )

    with tab_list:
        keyword = st.text_input("按账号或姓名查询", key="reader_keyword")
        role = st.selectbox(
            "角色",
            [None, "admin", "reader"],
            format_func=lambda r: "全部角色" if r is None else ROLE_LABELS.get(r, r),
            key="reader_role",
        )
        try:
            rows = auth.list_users(keyword or None, role)
        except BizError as exc:
            st.error(exc.message)
        else:
            st.caption(f"共 {len(rows)} 个账号")
            df = pd.DataFrame(
                [
                    {
                        "编号": r["id"],
                        "账号": r["username"],
                        "角色": ROLE_LABELS.get(r["role"], r["role"]),
                        "真实姓名": r.get("real_name") or "",
                        "注册时间": _fmt_dt(r.get("created_at")),
                    }
                    for r in rows
                ],
                columns=["编号", "账号", "角色", "真实姓名", "注册时间"],
            )
            st.dataframe(df, hide_index=True, use_container_width=True)

    with tab_add:
        with st.form("reader_add_form"):
            username = st.text_input("账号", max_chars=20, key="reader_new_user")
            password = st.text_input("初始密码", type="password", key="reader_new_pwd")
            real_name = st.text_input("真实姓名", max_chars=50, key="reader_new_name")
            role = st.selectbox(
                "角色",
                ["reader", "admin"],
                format_func=lambda r: ROLE_LABELS.get(r, r),
                key="reader_new_role",
            )
            submitted = st.form_submit_button("创建账号")
        if submitted:
            try:
                auth.create_user(user, username, password, role, real_name)
            except BizError as exc:
                st.error(exc.message)
            else:
                st.success("账号创建成功")

    with tab_edit:
        try:
            rows = auth.list_users(None, None)
        except BizError as exc:
            st.error(exc.message)
            rows = []
        if rows:
            options = {f"{r['id']} | {r['username']}": r for r in rows}
            selected = st.selectbox("选择账号", list(options.keys()), key="reader_edit_select")
            target = options[selected]
            with st.form("reader_edit_form"):
                real_name = st.text_input(
                    "真实姓名", value=target.get("real_name") or "", key="reader_edit_name"
                )
                role = st.selectbox(
                    "角色",
                    ["reader", "admin"],
                    index=0 if target["role"] == "reader" else 1,
                    format_func=lambda r: ROLE_LABELS.get(r, r),
                    key="reader_edit_role",
                )
                new_password = st.text_input(
                    "重置密码（留空则不修改）", type="password", key="reader_edit_pwd"
                )
                submitted = st.form_submit_button("保存")
            if submitted:
                try:
                    auth.update_user(user, target["id"], real_name, role)
                    if new_password:
                        auth.reset_password(user, target["id"], new_password)
                except BizError as exc:
                    st.error(exc.message)
                else:
                    st.success("保存成功")

    with tab_delete:
        try:
            rows = list(auth.list_users(None, ROLE_READER))
        except BizError as exc:
            st.error(exc.message)
            rows = []
        if not rows:
            st.info("暂无可删除的读者账号")
        else:
            options = {
                f"{r['id']} | {r['username']} | {r.get('real_name') or '-'}": r for r in rows
            }
            selected = st.selectbox("选择读者", list(options.keys()), key="reader_del_select")
            target = options[selected]
            confirm = st.checkbox(
                f"确认删除账号 {target['username']}（该操作不可恢复）",
                key="reader_del_confirm",
            )
            if st.button("执行删除", disabled=not confirm, key="reader_del_btn"):
                try:
                    auth.delete_user(user, target["id"])
                except BizError as exc:
                    st.error(exc.message)
                else:
                    st.success("账号已删除")


def render_import_export_page(user: dict):
    """数据导入导出：仅管理员可用。"""
    st.subheader("数据导入导出")
    excel = ExcelService()
    xlsx_mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    tab_import, tab_export = st.tabs(["批量导入图书", "导出数据"])

    with tab_import:
        st.download_button(
            "下载导入模板",
            data=excel.template_bytes(),
            file_name="图书导入模板.xlsx",
            mime=xlsx_mime,
            key="btn_download_template",
        )
        uploaded = st.file_uploader("选择 .xlsx 文件", type=["xlsx"])
        auto_create = st.checkbox("分类不存在时自动创建", value=True, key="imp_auto_cat")
        if uploaded is not None and st.button("开始导入", key="imp_btn"):
            try:
                result = excel.import_books(
                    user, uploaded.getvalue(), auto_create_category=auto_create
                )
            except BizError as exc:
                st.error(exc.message)
            else:
                if result["errors"]:
                    st.error(f"导入未执行，发现 {len(result['errors'])} 处错误：")
                    for msg in result["errors"][:50]:
                        st.write("· " + msg)
                else:
                    st.success(f"导入成功，共写入 {result['imported']} 条图书数据")

    with tab_export:
        service = BookService()
        keyword = st.text_input("图书导出条件：书名 / 作者 / ISBN", key="exp_keyword")
        category_id = _category_select(service, "exp_category")
        only_available = st.checkbox("仅导出有库存图书", key="exp_available")
        if st.button("生成图书清单", key="exp_book_btn"):
            try:
                st.session_state["book_export_bytes"] = excel.export_books(
                    keyword, category_id, only_available
                )
            except BizError as exc:
                st.error(exc.message)
        if st.session_state.get("book_export_bytes"):
            st.download_button(
                "下载图书清单",
                data=st.session_state["book_export_bytes"],
                file_name=f"图书清单_{datetime.now():%Y%m%d_%H%M}.xlsx",
                mime=xlsx_mime,
                key="btn_download_books",
            )

        st.divider()
        overdue_only = st.checkbox("仅导出逾期记录", key="exp_overdue")
        if st.button("生成借阅记录清单", key="exp_borrow_btn"):
            try:
                st.session_state["borrow_all_bytes"] = excel.export_borrow_records(
                    user, overdue_only=overdue_only
                )
            except BizError as exc:
                st.error(exc.message)
        if st.session_state.get("borrow_all_bytes"):
            st.download_button(
                "下载借阅记录",
                data=st.session_state["borrow_all_bytes"],
                file_name=f"借阅记录_{datetime.now():%Y%m%d_%H%M}.xlsx",
                mime=xlsx_mime,
                key="btn_download_borrow_all",
            )
