"""
Tài khoản còn mật khẩu tạm (must_change_password=True) chỉ được đổi mật khẩu, xem hồ sơ,
refresh và đăng xuất; mọi API khác trả 403 PASSWORD_CHANGE_REQUIRED. Access token mang claim
`mcp` để frontend dựng lại trạng thái sau khi tải lại trang (không dựa vào cache).
Kèm test đăng xuất thu hồi refresh token.
"""

import pytest

from app.core.security import tokens as token_mod
from app.core.security.passwords import hash_password
from app.core.security.tokens import create_access_token, create_refresh_token, decode_token
from app.models import User

pytest_plugins = ("tests.support.fixtures.api_fixtures",)

TEMP_PASSWORD = "6751071001"
NEW_PASSWORD = "New-Password-123!"
REQUIRED_BODY = {
    "error_code": "PASSWORD_CHANGE_REQUIRED",
    "message": "Bạn cần đổi mật khẩu trước khi tiếp tục",
}


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setattr(token_mod, "JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long!!")


def _make_user(session, *, must_change: bool) -> User:
    user = User(
        full_name="Sinh Viên Mới",
        email="6751071001@st.utc2.edu.vn",
        student_code="6751071001",
        hashed_password=hash_password(TEMP_PASSWORD),
        role_id=3,
        must_change_password=must_change,
        token_version=0,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _login(client) -> str:
    response = client.post(
        "/auth/login", json={"email": "6751071001@st.utc2.edu.vn", "password": TEMP_PASSWORD}
    )
    assert response.status_code == 200
    return response.json()["access_token"]


# ------------------------------------------------------------ must_change_password
def test_login_access_token_carries_mcp_claim(client, session):
    _make_user(session, must_change=True)
    assert decode_token(_login(client), "access")["mcp"] is True


def test_refresh_access_token_carries_mcp_claim(client, session):
    user = _make_user(session, must_change=True)
    client.cookies.set(
        "refresh_token", create_refresh_token(user_id=user.user_id, token_version=0)
    )

    response = client.post("/auth/refresh-access-token")

    assert response.status_code == 200
    assert decode_token(response.json()["access_token"], "access")["mcp"] is True


def test_other_api_is_blocked_until_password_changed(client, session):
    _make_user(session, must_change=True)
    access = _login(client)

    response = client.get("/courses", headers=_auth(access))

    assert response.status_code == 403
    assert response.json() == REQUIRED_BODY


def test_block_reads_db_not_token_claim(client, session):
    """Token cũ không có claim mcp (hoặc mcp=false) vẫn bị chặn nếu DB còn cờ."""
    user = _make_user(session, must_change=True)
    access = create_access_token(user_id=user.user_id, role_id=3, token_version=0)

    assert client.get("/courses", headers=_auth(access)).status_code == 403


def test_profile_is_allowed_while_password_change_required(client, session):
    _make_user(session, must_change=True)
    access = _login(client)

    response = client.get("/users/me", headers=_auth(access))

    assert response.status_code == 200


def test_change_password_unblocks_other_apis(client, session):
    _make_user(session, must_change=True)
    access = _login(client)

    changed = client.post(
        "/auth/change-password",
        headers=_auth(access),
        json={
            "current_password": TEMP_PASSWORD,
            "new_password": NEW_PASSWORD,
            "confirm_password": NEW_PASSWORD,
        },
    )
    assert changed.status_code == 200
    new_access = changed.json()["access_token"]
    assert decode_token(new_access, "access")["mcp"] is False

    assert client.get("/courses", headers=_auth(new_access)).status_code == 200


def test_user_without_flag_is_not_blocked(client, session):
    _make_user(session, must_change=False)
    access = _login(client)

    assert client.get("/courses", headers=_auth(access)).status_code == 200


# ------------------------------------------------------------ logout
def test_logout_revokes_refresh_token(client, session):
    _make_user(session, must_change=False)
    _login(client)
    old_refresh = client.cookies.get("refresh_token")
    assert old_refresh
    # Cookie là Secure, TestClient (http) không tự gửi lại: đặt thủ công như trình duyệt.
    client.cookies.set("refresh_token", old_refresh)

    logout = client.post("/auth/logout")
    assert logout.status_code == 204
    assert "max-age=0" in logout.headers["set-cookie"].lower()

    client.cookies.set("refresh_token", old_refresh)
    refreshed = client.post("/auth/refresh-access-token")
    assert refreshed.status_code == 401
    assert refreshed.json()["error_code"] == "SESSION_REVOKED"


def test_logout_revokes_access_token(client, session):
    _make_user(session, must_change=False)
    access = _login(client)
    client.cookies.set("refresh_token", client.cookies.get("refresh_token"))

    client.post("/auth/logout")

    assert client.get("/users/me", headers=_auth(access)).status_code == 401


@pytest.mark.parametrize("cookie", [None, "garbage"])
def test_logout_without_valid_cookie_still_succeeds(client, session, cookie):
    user = _make_user(session, must_change=False)
    if cookie:
        client.cookies.set("refresh_token", cookie)

    response = client.post("/auth/logout")

    assert response.status_code == 204
    session.refresh(user)
    assert user.token_version == 0


def test_logout_with_stale_refresh_does_not_bump_version(client, session):
    """Refresh đã bị thu hồi (tv cũ) không được dùng để đăng xuất phiên mới hơn."""
    user = _make_user(session, must_change=False)
    user.token_version = 3
    session.add(user)
    session.commit()
    client.cookies.set(
        "refresh_token", create_refresh_token(user_id=user.user_id, token_version=2)
    )

    assert client.post("/auth/logout").status_code == 204
    session.refresh(user)
    assert user.token_version == 3
