"""认证与用户（读者）管理业务。

密码采用“随机盐 + SHA-256”存储，登录失败统一提示，
不区分“账号不存在”与“密码错误”，避免账号被枚举。
"""

import hashlib
import os
import re

from common.exceptions import (
    BizError,
    DuplicateError,
    NotFoundError,
    ParamError,
    PermissionDenied,
)
from config import PASSWORD_MIN_LEN, ROLE_ADMIN, ROLE_LABELS, ROLE_READER
from mapper.user_mapper import UserMapper

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,20}$")


def make_hash(password: str, salt: str) -> str:
    """密码加盐哈希：sha256(salt + password)。"""
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


def new_salt() -> str:
    """生成 16 字节随机盐的十六进制串（32 位）。"""
    return os.urandom(16).hex()


def require_admin(operator) -> None:
    """权限守卫：各 Service 的写操作入口统一调用。"""
    if not operator or operator.get("role") != ROLE_ADMIN:
        raise PermissionDenied("仅管理员可执行该操作")


class AuthService:
    """注册、登录、密码修改与读者账号维护。"""

    def __init__(self, mapper: UserMapper = None):
        self.mapper = mapper or UserMapper()

    # ---------- 参数校验 ----------
    @staticmethod
    def _check_username(username: str) -> str:
        username = (username or "").strip()
        if not username:
            raise ParamError("账号不能为空")
        if not USERNAME_PATTERN.fullmatch(username):
            raise ParamError("账号须为 3-20 位字母、数字或下划线")
        return username

    @staticmethod
    def _check_password(password: str, confirm: str = None) -> str:
        password = password or ""
        if len(password) < PASSWORD_MIN_LEN:
            raise ParamError(f"密码长度不得少于 {PASSWORD_MIN_LEN} 位")
        if len(password) > 64:
            raise ParamError("密码长度不得超过 64 位")
        if confirm is not None and password != confirm:
            raise ParamError("两次输入的密码不一致")
        return password

    # ---------- 注册与登录 ----------
    def register(
        self,
        username: str,
        password: str,
        confirm: str = None,
        role: str = ROLE_READER,
        real_name: str = None,
    ) -> int:
        """注册账号，默认注册为读者角色。"""
        username = self._check_username(username)
        password = self._check_password(password, confirm)
        if role not in ROLE_LABELS:
            raise ParamError("角色只能为 admin 或 reader")
        if self.mapper.get_by_username(username):
            raise DuplicateError("该账号已被注册")
        salt = new_salt()
        return self.mapper.insert(
            username,
            make_hash(password, salt),
            salt,
            role,
            (real_name or "").strip() or None,
        )

    def login(self, username: str, password: str) -> dict:
        """登录成功后返回可放入会话的用户信息字典。"""
        username = (username or "").strip()
        if not username or not password:
            raise ParamError("请输入账号与密码")
        user = self.mapper.get_by_username(username)
        if not user:
            raise BizError("账号或密码错误")
        if make_hash(password, user["salt"]) != user["password_hash"]:
            raise BizError("账号或密码错误")
        return {
            "id": user["id"],
            "username": user["username"],
            "role": user["role"],
            "real_name": user["real_name"],
        }

    def change_password(
        self, user_id: int, old_password: str, new_password: str, confirm: str = None
    ) -> bool:
        """本人修改密码，需校验原密码。"""
        user = self.mapper.get_by_username(self._username_of(user_id))
        if not user:
            raise NotFoundError("账号不存在")
        if make_hash(old_password or "", user["salt"]) != user["password_hash"]:
            raise BizError("原密码不正确")
        new_password = self._check_password(new_password, confirm)
        salt = new_salt()
        self.mapper.update_password(user_id, make_hash(new_password, salt), salt)
        return True

    def _username_of(self, user_id: int) -> str:
        row = self.mapper.get_by_id(user_id)
        if not row:
            raise NotFoundError("账号不存在")
        return row["username"]

    # ---------- 读者管理（管理员） ----------
    def list_users(self, keyword: str = None, role: str = None) -> list:
        return self.mapper.list_users(keyword, role)

    def create_user(
        self, operator, username: str, password: str, role: str = ROLE_READER, real_name: str = None
    ) -> int:
        require_admin(operator)
        return self.register(username, password, None, role, real_name)

    def update_user(self, operator, user_id: int, real_name: str, role: str) -> bool:
        require_admin(operator)
        user = self.mapper.get_by_id(user_id)
        if not user:
            raise NotFoundError("账号不存在")
        if role not in ROLE_LABELS:
            raise ParamError("角色只能为 admin 或 reader")
        if user_id == operator.get("id") and role != ROLE_ADMIN:
            raise BizError("不能取消自己的管理员身份")
        self.mapper.update_profile(user_id, (real_name or "").strip() or None, role)
        return True

    def reset_password(self, operator, user_id: int, new_password: str) -> bool:
        """管理员重置他人密码。"""
        require_admin(operator)
        if not self.mapper.get_by_id(user_id):
            raise NotFoundError("账号不存在")
        new_password = self._check_password(new_password)
        salt = new_salt()
        self.mapper.update_password(user_id, make_hash(new_password, salt), salt)
        return True

    def delete_user(self, operator, user_id: int) -> bool:
        require_admin(operator)
        if user_id == operator.get("id"):
            raise BizError("不能删除当前登录的账号")
        if not self.mapper.get_by_id(user_id):
            raise NotFoundError("账号不存在")
        active = self.mapper.count_borrowing(user_id)
        if active:
            raise BizError(f"该读者尚有 {active} 条未归还记录，请先办理归还")
        self.mapper.delete(user_id)
        return True
