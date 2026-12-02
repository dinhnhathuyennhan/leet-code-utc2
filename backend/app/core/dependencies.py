import uuid

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session

from app.core.exceptions import (
    AccountLockedError,
    ForbiddenError,
    PasswordChangeRequiredError,
    UnauthorizedError,
)
from app.core.security.tokens import decode_token
from app.core.database import get_session
from app.models import User

bearer_scheme = HTTPBearer()


class Role:
    ADMIN = 1
    TEACHER = 2
    STUDENT = 3


def get_current_user_allow_password_change(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    session: Session = Depends(get_session),
) -> User:
    """Xác thực access token nhưng KHÔNG chặn tài khoản còn mật khẩu tạm.

    Chỉ dùng cho các endpoint người dùng cần trong lúc bắt buộc đổi mật khẩu:
    đổi mật khẩu và xem hồ sơ của chính mình.
    """
    try:
        payload = decode_token(credentials.credentials, "access")
    except Exception:
        raise UnauthorizedError("Token không hợp lệ") from None

    if payload.get("type") != "access":
        raise UnauthorizedError("Token không hợp lệ")

    try:
        user_id = uuid.UUID(payload.get("sub"))
    except (TypeError, ValueError, AttributeError):
        raise UnauthorizedError("Token không hợp lệ") from None

    user = session.get(User, user_id)
    if user is None:
        raise UnauthorizedError("Token không hợp lệ")

    # Kiểm tra khoá trước token_version: khoá luôn tăng token_version, nên nếu
    # kiểm tra version trước thì người đang đăng nhập bị khoá chỉ nhận 401 chung.
    if not user.is_active:
        raise AccountLockedError("Tài khoản đã bị khoá")

    if payload.get("tv") != user.token_version:
        raise UnauthorizedError("Phiên đăng nhập đã hết hạn")

    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    session: Session = Depends(get_session),
) -> User:
    user = get_current_user_allow_password_change(credentials, session)
    # Mật khẩu tạm (MSSV/email) đoán được, nên chặn ở backend chứ không chỉ ở frontend.
    # Đọc cờ từ DB, không tin claim `mcp` trong token.
    if user.must_change_password:
        raise PasswordChangeRequiredError("Bạn cần đổi mật khẩu trước khi tiếp tục")
    return user


def require_role(*allowed_role_ids: int):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role_id not in allowed_role_ids:
            raise ForbiddenError("Bạn không có quyền thực hiện hành động này")
        return user

    return dependency
