"""AuthService 单元测试：参数校验、权限守卫、重复数据拦截、账号安全。"""

from __future__ import annotations

import hashlib

import pytest

from common.exceptions import (
    BizError,
    DuplicateError,
    NotFoundError,
    ParamError,
    PermissionDenied,
)
from config import PASSWORD_MIN_LEN, ROLE_ADMIN, ROLE_READER
from service.auth_service import AuthService, make_hash, new_salt, require_admin

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------- 基础函数
def describe_hash_and_salt():
    pass


def test_make_hash_is_sha256_of_salt_plus_password():
    salt = "a" * 32
    expected = hashlib.sha256((salt + "123456").encode("utf-8")).hexdigest()
    assert make_hash("123456", salt) == expected
    assert make_hash("123456", salt) != make_hash("123456", "b" * 32)


def test_new_salt_returns_32_hex_chars_and_is_random():
    salt_a, salt_b = new_salt(), new_salt()
    assert len(salt_a) == 32
    int(salt_a, 16)
    assert salt_a != salt_b


def test_require_admin_accepts_admin(admin):
    require_admin(admin)


@pytest.mark.parametrize("operator", [None, {}, {"role": ROLE_READER}])
def test_require_admin_rejects_non_admin(operator):
    with pytest.raises(PermissionDenied) as excinfo:
        require_admin(operator)
    assert excinfo.value.message == "仅管理员可执行该操作"


# ---------------------------------------------------------------- register
@pytest.fixture
def service(user_mapper):
    return AuthService(mapper=user_mapper)


def test_register_creates_reader_with_hashed_password(service, user_mapper):
    user_id = service.register("reader09", "abc123")
    assert user_id > 0
    stored = user_mapper.get_by_username("reader09")
    assert stored["role"] == ROLE_READER
    assert stored["password_hash"] == make_hash("abc123", stored["salt"])
    assert stored["password_hash"] != "abc123"
    assert stored["real_name"] is None


def test_register_strips_username_and_real_name(service, user_mapper):
    service.register("  reader09  ", "abc123", real_name="  张三  ")
    stored = user_mapper.get_by_username("reader09")
    assert stored["real_name"] == "张三"


@pytest.mark.parametrize("username", ["", "   ", None])
def test_register_rejects_empty_username(service, username):
    with pytest.raises(ParamError) as excinfo:
        service.register(username, "abc123")
    assert excinfo.value.message == "账号不能为空"


@pytest.mark.parametrize("username", ["ab", "1", "用户账号", "a" * 21, "user name"])
def test_register_rejects_bad_username(service, username):
    with pytest.raises(ParamError) as excinfo:
        service.register(username, "abc123")
    assert excinfo.value.message == "账号须为 3-20 位字母、数字或下划线"


def test_register_rejects_short_password(service):
    with pytest.raises(ParamError) as excinfo:
        service.register("reader09", "a" * (PASSWORD_MIN_LEN - 1))
    assert excinfo.value.message == f"密码长度不得少于 {PASSWORD_MIN_LEN} 位"


def test_register_rejects_too_long_password(service):
    with pytest.raises(ParamError) as excinfo:
        service.register("reader09", "a" * 65)
    assert excinfo.value.message == "密码长度不得超过 64 位"


def test_register_rejects_mismatched_confirm(service):
    with pytest.raises(ParamError) as excinfo:
        service.register("reader09", "abc123", "abc124")
    assert excinfo.value.message == "两次输入的密码不一致"


def test_register_rejects_unknown_role(service):
    with pytest.raises(ParamError) as excinfo:
        service.register("reader09", "abc123", role="guest")
    assert excinfo.value.message == "角色只能为 admin 或 reader"


def test_register_rejects_duplicate_username(service, user_mapper):
    user_mapper.seed("reader09")
    with pytest.raises(DuplicateError) as excinfo:
        service.register("reader09", "abc123")
    assert excinfo.value.message == "该账号已被注册"


# ---------------------------------------------------------------- login
def test_login_returns_session_dict_without_secrets(service, user_mapper):
    user_mapper.seed("reader09", make_hash("abc123", "c" * 32), "c" * 32, ROLE_READER, "张三")
    session = service.login("reader09", "abc123")
    assert set(session) == {"id", "username", "role", "real_name"}
    assert session["username"] == "reader09"
    assert session["role"] == ROLE_READER


@pytest.mark.parametrize("username,password", [("", "abc123"), ("reader09", "")])
def test_login_requires_both_fields(service, username, password):
    with pytest.raises(ParamError) as excinfo:
        service.login(username, password)
    assert excinfo.value.message == "请输入账号与密码"


def test_login_unknown_user_and_wrong_password_share_same_message(service, user_mapper):
    user_mapper.seed("reader09", make_hash("abc123", "c" * 32), "c" * 32)
    with pytest.raises(BizError) as unknown:
        service.login("nobody", "abc123")
    with pytest.raises(BizError) as wrong:
        service.login("reader09", "abc124")
    assert unknown.value.message == wrong.value.message == "账号或密码错误"


def test_login_rejects_password_case_variation(service, user_mapper):
    user_mapper.seed("reader09", make_hash("abc123", "c" * 32), "c" * 32)
    with pytest.raises(BizError):
        service.login("reader09", "ABC123")


# ---------------------------------------------------------------- change_password
def test_change_password_updates_hash_and_invalidates_old(service, user_mapper):
    user_mapper.seed("reader09", make_hash("abc123", "c" * 32), "c" * 32)
    assert service.change_password(1, "abc123", "newpass", "newpass") is True
    with pytest.raises(BizError):
        service.login("reader09", "abc123")
    assert service.login("reader09", "newpass")["username"] == "reader09"


def test_change_password_rejects_wrong_old_password(service, user_mapper):
    user_mapper.seed("reader09", make_hash("abc123", "c" * 32), "c" * 32)
    with pytest.raises(BizError) as excinfo:
        service.change_password(1, "wrong", "newpass")
    assert excinfo.value.message == "原密码不正确"


def test_change_password_rejects_unknown_user(service):
    with pytest.raises(NotFoundError) as excinfo:
        service.change_password(404, "abc123", "newpass")
    assert excinfo.value.message == "账号不存在"


def test_change_password_validates_new_password(service, user_mapper):
    user_mapper.seed("reader09", make_hash("abc123", "c" * 32), "c" * 32)
    with pytest.raises(ParamError):
        service.change_password(1, "abc123", "abc")


# ---------------------------------------------------------------- create_user
def test_create_user_requires_admin(service, reader):
    with pytest.raises(PermissionDenied):
        service.create_user(reader, "reader09", "abc123")


def test_create_user_by_admin_succeeds(service, admin, user_mapper):
    user_id = service.create_user(admin, "reader09", "abc123", ROLE_ADMIN, "李四")
    assert user_mapper.get_by_id(user_id)["role"] == ROLE_ADMIN


# ---------------------------------------------------------------- update_user
def test_update_user_requires_admin(service, reader, user_mapper):
    user_mapper.seed("reader09")
    with pytest.raises(PermissionDenied):
        service.update_user(reader, 1, "张三", ROLE_READER)


def test_update_user_rejects_unknown_user(service, admin):
    with pytest.raises(NotFoundError) as excinfo:
        service.update_user(admin, 404, "张三", ROLE_READER)
    assert excinfo.value.message == "账号不存在"


def test_update_user_rejects_unknown_role(service, admin, user_mapper):
    user_mapper.seed("reader09")
    with pytest.raises(ParamError) as excinfo:
        service.update_user(admin, 1, "张三", "guest")
    assert excinfo.value.message == "角色只能为 admin 或 reader"


def test_update_user_blocks_self_demotion(service, admin, user_mapper):
    user_mapper.seed("admin", role=ROLE_ADMIN)
    with pytest.raises(BizError) as excinfo:
        service.update_user(admin, admin["id"], "管理员", ROLE_READER)
    assert excinfo.value.message == "不能取消自己的管理员身份"


def test_update_user_persists_profile(service, admin, user_mapper):
    user_mapper.seed("reader09")
    assert service.update_user(admin, 1, "  王五  ", ROLE_ADMIN) is True
    stored = user_mapper.get_by_id(1)
    assert stored["real_name"] == "王五"
    assert stored["role"] == ROLE_ADMIN


# ---------------------------------------------------------------- reset_password
def test_reset_password_requires_admin(service, reader, user_mapper):
    user_mapper.seed("reader09")
    with pytest.raises(PermissionDenied):
        service.reset_password(reader, 1, "newpass")


def test_reset_password_requires_existing_user(service, admin):
    with pytest.raises(NotFoundError):
        service.reset_password(admin, 404, "newpass")


def test_reset_password_makes_new_password_effective(service, admin, user_mapper):
    user_mapper.seed("reader09", make_hash("abc123", "c" * 32), "c" * 32)
    assert service.reset_password(admin, 1, "newpass") is True
    assert service.login("reader09", "newpass")["id"] == 1


# ---------------------------------------------------------------- delete_user
def test_delete_user_requires_admin(service, reader, user_mapper):
    user_mapper.seed("reader09")
    with pytest.raises(PermissionDenied):
        service.delete_user(reader, 1)


def test_delete_user_blocks_self(service, admin, user_mapper):
    user_mapper.seed("admin", role=ROLE_ADMIN)
    with pytest.raises(BizError) as excinfo:
        service.delete_user(admin, admin["id"])
    assert excinfo.value.message == "不能删除当前登录的账号"


def test_delete_user_requires_existing_user(service, admin):
    with pytest.raises(NotFoundError):
        service.delete_user(admin, 404)


def test_delete_user_blocks_when_active_borrow_exists(service, admin, user_mapper):
    user_mapper.seed("placeholder")  # 占位，避免被删账号 id 与管理员 id 相同
    user_id = user_mapper.seed("reader09")
    user_mapper.borrowing[user_id] = 2
    with pytest.raises(BizError) as excinfo:
        service.delete_user(admin, user_id)
    assert "2 条未归还记录" in excinfo.value.message
    assert user_mapper.get_by_id(user_id) is not None


def test_delete_user_removes_account(service, admin, user_mapper):
    user_mapper.seed("placeholder")
    user_id = user_mapper.seed("reader09")
    assert service.delete_user(admin, user_id) is True
    assert user_mapper.get_by_id(user_id) is None


# ---------------------------------------------------------------- list_users
def test_list_users_forwards_filters(service, user_mapper):
    user_mapper.seed("admin", role=ROLE_ADMIN)
    user_mapper.seed("reader09", real_name="张三")
    rows = service.list_users(keyword="张三")
    assert [row["username"] for row in rows] == ["reader09"]
    assert [row["username"] for row in service.list_users(role=ROLE_ADMIN)] == ["admin"]
