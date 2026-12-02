import os
from uuid import UUID
from datetime import UTC, datetime, timedelta

import jwt

from app.core.exceptions import TokenError

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")

JWT_ALGORITHM = "HS256"
# HS256 cần khoá ít nhất 256 bit; secret ngắn có thể bị dò offline từ một token bất kỳ
JWT_SECRET_MIN_LENGTH = 32
ACCESS_TOKEN_EXPIRE_MINUTES = 15
REFRESH_TOKEN_EXPIRE_DAYS = 7


def validate_jwt_secret() -> None:
    """Dừng khởi động nếu ``JWT_SECRET_KEY`` thiếu hoặc ngắn hơn ``JWT_SECRET_MIN_LENGTH``."""
    secret = (JWT_SECRET_KEY or "").strip()
    if len(secret) < JWT_SECRET_MIN_LENGTH:
        raise RuntimeError(
            f"JWT_SECRET_KEY phải dài ít nhất {JWT_SECRET_MIN_LENGTH} ký tự ngẫu nhiên. Sinh mới bằng: "
            "python -c \"import secrets; print(secrets.token_urlsafe(48))\""
        )


def create_access_token(
    user_id: str | UUID,
    role_id: int,
    token_version: int,
    must_change_password: bool = False,
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role_id,
        "tv": token_version,
        # Frontend đọc claim này để dựng lại trạng thái "phải đổi mật khẩu" sau khi tải lại
        # trang. Chỉ để hiển thị: backend luôn kiểm tra cờ trong DB (get_current_user).
        "mcp": must_change_password,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def create_refresh_token(user_id: str | UUID, token_version: int) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "tv": token_version,
        "type": "refresh",
        "iat": now,
        "exp": now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_token(token: str, expected_type: str) -> dict:
    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub", "tv", "type"]},
        )
    except jwt.InvalidTokenError as err:  # hết hạn, sai chữ ký, sai alg, thiếu claim, rác
        raise TokenError("Token không hợp lệ") from err

    if payload["type"] != expected_type:
        raise TokenError("Sai loại token")

    return payload
