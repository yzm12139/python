"""登录与注册页面。"""

import streamlit as st

from common.exceptions import BizError
from config import APP_TITLE, PASSWORD_MIN_LEN, ROLE_READER
from service.auth_service import AuthService


def render_login():
    """未登录时的入口页面：登录 / 注册两个页签。"""
    st.title(f"📚 {APP_TITLE}")
    st.caption("Python 三层架构实践项目：UI 表现层 · Service 业务层 · Mapper 数据访问层")

    left, center, right = st.columns([1, 1.4, 1])
    with center:
        tab_login, tab_register = st.tabs(["登录", "注册"])

        with tab_login:
            with st.form("login_form"):
                username = st.text_input("账号", max_chars=20)
                password = st.text_input("密码", type="password")
                submitted = st.form_submit_button("登 录", use_container_width=True)
            if submitted:
                try:
                    user = AuthService().login(username, password)
                except BizError as exc:
                    st.error(exc.message)
                else:
                    st.session_state["user"] = user
                    st.rerun()

        with tab_register:
            with st.form("register_form"):
                new_username = st.text_input("账号", max_chars=20, key="reg_user")
                new_password = st.text_input(
                    "密码",
                    type="password",
                    help=f"长度不少于 {PASSWORD_MIN_LEN} 位",
                    key="reg_pwd",
                )
                confirm = st.text_input("确认密码", type="password", key="reg_confirm")
                real_name = st.text_input("真实姓名（选填）", max_chars=50, key="reg_name")
                reg_submitted = st.form_submit_button("注 册", use_container_width=True)
            if reg_submitted:
                try:
                    AuthService().register(
                        new_username,
                        new_password,
                        confirm,
                        ROLE_READER,
                        real_name,
                    )
                except BizError as exc:
                    st.error(exc.message)
                else:
                    st.success("注册成功，请在上方“登录”页签使用新账号登录")

        st.info("管理员账号由 sql/init_data.sql 初始化，默认账号 admin / 123456")
