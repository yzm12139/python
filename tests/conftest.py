"""pytest 全局配置：路径注入与通用 fixture。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
for _path in (PROJECT_ROOT, TESTS_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from fakes import FakeBookMapper, FakeBorrowMapper, FakeUserMapper  # noqa: E402


@pytest.fixture
def admin() -> dict:
    """管理员会话对象。"""
    return {"id": 1, "username": "admin", "role": "admin", "real_name": "管理员"}


@pytest.fixture
def reader() -> dict:
    """读者会话对象。"""
    return {"id": 2, "username": "reader01", "role": "reader", "real_name": "读者一"}


@pytest.fixture
def user_mapper() -> FakeUserMapper:
    return FakeUserMapper()


@pytest.fixture
def book_mapper() -> FakeBookMapper:
    return FakeBookMapper()


@pytest.fixture
def borrow_mapper() -> FakeBorrowMapper:
    return FakeBorrowMapper()
