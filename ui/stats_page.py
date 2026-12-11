"""统计分析页：馆藏结构、借阅趋势、借阅排行。"""

import pandas as pd
import streamlit as st

from common.exceptions import BizError
from service.book_service import BookService
from service.borrow_service import BorrowService


def render_stats_page(user: dict):
    """按分类统计馆藏、按月统计借阅次数、输出借阅排行。"""
    st.subheader("统计分析")
    book_service = BookService()
    borrow_service = BorrowService()

    try:
        categories = book_service.count_by_category()
        overview = borrow_service.statistics()
        total_titles = book_service.count_titles()
    except BizError as exc:
        st.error(exc.message)
        return

    total_copies = sum(int(r["total_count"]) for r in categories)
    available = sum(int(r["stock_count"]) for r in categories)

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("图书种数", total_titles)
    col2.metric("馆藏总量", total_copies)
    col3.metric("可借册数", available)
    col4.metric("在借记录", overview["borrowing"])
    col5.metric("逾期记录", overview["overdue"])

    st.divider()
    st.markdown("**一、按分类统计馆藏**")
    if categories:
        df_cat = pd.DataFrame(
            [
                {
                    "分类": r["name"],
                    "品种数": int(r["title_count"]),
                    "馆藏总量": int(r["total_count"]),
                    "可借册数": int(r["stock_count"]),
                }
                for r in categories
            ]
        )
        st.dataframe(df_cat, hide_index=True, use_container_width=True)
        st.bar_chart(df_cat.set_index("分类")[["馆藏总量"]])
    else:
        st.info("暂无分类与图书数据")

    st.divider()
    st.markdown("**二、按月统计借阅次数（近 6 个月）**")
    months = borrow_service.count_by_month(6)
    if months:
        df_month = pd.DataFrame(
            [
                {
                    "月份": r["month"],
                    "借阅次数": int(r["borrow_count"]),
                }
                for r in months
            ]
        )
        st.dataframe(df_month, hide_index=True, use_container_width=True)
        st.line_chart(df_month.set_index("月份")[["借阅次数"]])
    else:
        st.info("近 6 个月暂无借阅记录")

    st.divider()
    st.markdown("**三、借阅排行（TOP 5）**")
    top_books = borrow_service.top_books(5)
    if top_books:
        df_top = pd.DataFrame(
            [
                {
                    "排名": i,
                    "书名": r["title"],
                    "作者": r["author"],
                    "借阅次数": int(r["borrow_count"]),
                }
                for i, r in enumerate(top_books, start=1)
            ]
        )
        st.dataframe(df_top, hide_index=True, use_container_width=True)
    else:
        st.info("暂无借阅数据")

    st.markdown("**四、活跃读者（TOP 5）**")
    ranking = borrow_service.reader_ranking(5)
    if ranking:
        df_reader = pd.DataFrame(
            [
                {
                    "排名": i,
                    "账号": r["username"],
                    "姓名": r.get("real_name") or "",
                    "借阅次数": int(r["borrow_count"]),
                }
                for i, r in enumerate(ranking, start=1)
            ]
        )
        st.dataframe(df_reader, hide_index=True, use_container_width=True)
    else:
        st.info("暂无读者借阅数据")
