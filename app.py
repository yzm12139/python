"""图书借阅管理系统入口（表现层装配与页面路由）。

运行方式：
    streamlit run app.py
"""

import streamlit as st

from common.db import ping
from common.exceptions import BizError
from config import APP_ICON, APP_TITLE, ROLE_ADMIN, ROLE_LABELS
from service.auth_service import AuthService
from service.borrow_service import BorrowService
from ui.book_page import (
    render_book_admin_page,
    render_book_query_page,
    render_import_export_page,
    render_reader_page,
)
from ui.borrow_page import render_borrow_admin_page, render_my_borrow_page
from ui.login_page import render_login
from ui.stats_page import render_stats_page

ADMIN_MENUS = ["图书查询", "图书维护", "读者管理", "借阅管理", "数据导入导出", "统计分析"]
READER_MENUS = ["图书查询", "我的借阅", "个人中心"]


def _render_profile(user: dict):
    """个人中心：查看资料与修改密码。"""
    st.subheader("个人中心")
    st.write(f"**账号**：{user['username']}")
    st.write(f"**角色**：{ROLE_LABELS.get(user['role'], user['role'])}")
    st.write(f"**姓名**：{user.get('real_name') or '未填写'}")

    st.divider()
    st.markdown("**修改密码**")
    with st.form("change_pwd_form"):
        old_password = st.text_input("原密码", type="password")
        new_password = st.text_input("新密码", type="password")
        confirm = st.text_input("确认新密码", type="password")
        submitted = st.form_submit_button("保存")
    if submitted:
        try:
            AuthService().change_password(user["id"], old_password, new_password, confirm)
        except BizError as exc:
            st.error(exc.message)
        else:
            st.success("密码修改成功，请重新登录")
            st.session_state.pop("user", None)
            st.rerun()


def _dispatch(menu: str, user: dict):
    """根据菜单点击调用对应页面渲染函数。"""
    is_admin = user.get("role") == ROLE_ADMIN
    if menu == "图书查询":
        render_book_query_page(user, allow_export=is_admin)
    elif menu == "图书维护":
        render_book_admin_page(user)
    elif menu == "读者管理":
        render_reader_page(user)
    elif menu == "借阅管理":
        render_borrow_admin_page(user)
    elif menu == "数据导入导出":
        render_import_export_page(user)
    elif menu == "统计分析":
        render_stats_page(user)
    elif menu == "我的借阅":
        render_my_borrow_page(user)
    elif menu == "个人中心":
        _render_profile(user)


def main():
    st.set_page_config(
        page_title=APP_TITLE,
        page_icon=APP_ICON,
        layout="wide",
        initial_sidebar_state="expanded",
    )

    if "user" not in st.session_state:
        st.session_state["user"] = None

    # 启动自检：数据库不可用时给出明确提示，而不是抛出堆栈
    try:
        ping()
    except BizError as exc:
        st.error(exc.message)
        st.info("请先执行 sql/schema.sql 与 sql/init_data.sql 完成数据库初始化")
        st.stop()

    user = st.session_state.get("user")
    if not user:
        render_login()
        return

    # 每次进入主界面时刷新一次逾期状态，保证清单与统计口径一致
    try:
        BorrowService.mark_overdue()
    except BizError as exc:
        st.warning(f"逾期状态刷新失败：{exc.message}")

    menus = ADMIN_MENUS if user.get("role") == ROLE_ADMIN else READER_MENUS
    with st.sidebar:
        st.title(f"{APP_ICON} {APP_TITLE}")
        st.caption(
            f"当前用户：{user['username']}（{ROLE_LABELS.get(user['role'], user['role'])}）"
        )
        menu = st.radio("功能菜单", menus, index=0)
        st.divider()
        if st.button("退出登录", use_container_width=True):
            st.session_state.pop("user", None)
            st.rerun()

    _dispatch(menu, user)


if __name__ == "__main__":
    main()
