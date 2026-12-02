import uuid

from sqlalchemy import update
from sqlmodel import Session, select

from app.core.exceptions import AccountLockedError, AppError, WeakPasswordError
from app.core.security.passwords import hash_password, verify_password
from app.core.security.tokens import create_access_token, create_refresh_token, decode_token, TokenError
from app.modules.auth import login_throttle
from app.modules.auth.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    UserResponse,
)
from app.models import User


_DUMMY_HASH = hash_password("dummy-password-for-timing-only")

# Định nghĩa một số Exception riêng cho domain auth
class InvalidCredentialsError(AppError):
    status_code = 401
    error_code = "INVALID_CREDENTIALS"


class WrongCurrentPasswordError(AppError):
    status_code = 401
    error_code = "WRONG_PASSWORD"


class SamePasswordError(AppError):
    status_code = 400
    error_code = "SAME_PASSWORD"

class SessionExpiredError(AppError):
    status_code = 401
    error_code = "SESSION_EXPIRED"


class SessionRevokedError(AppError):
    status_code = 401
    error_code = "SESSION_REVOKED"

def _build_login_response(user: User) -> tuple[LoginResponse, str]:
    access_token = create_access_token(
        user_id=user.user_id,
        role_id=user.role_id,
        token_version=user.token_version,
        must_change_password=user.must_change_password,
    )
    refresh_token = create_refresh_token(
        user_id=user.user_id, token_version=user.token_version
    )
    response = LoginResponse(
        access_token=access_token,
        user=UserResponse(
            user_id=str(user.user_id),
            full_name=user.full_name,
            email=user.email,
            role_id=user.role_id,
            must_change_password=user.must_change_password,
            student_code=user.student_code,
        ),
    )
    return response, refresh_token


def login(session: Session, data: LoginRequest) -> tuple[LoginResponse, str]:
    # Giữ chỗ một lượt thử TRƯỚC bcrypt, để request song song không cùng lọt qua ngưỡng.
    # Email đang bị tạm chặn vì sai quá nhiều lần: từ chối ngay, không kiểm tra mật khẩu
    slot = login_throttle.reserve_attempt(session, data.email)

    existing = session.exec(select(User).where(User.email == data.email.strip())).first()

    # existing null (email không tồn tại sẽ không verify password
    # kẻ tấn công có thể dò ra được email nào tồn tại và không
    # luôn verify với DUMMY_HASH khi email không tồn tại
    hashed = existing.hashed_password if existing else _DUMMY_HASH
    password_ok = _safe_verify(data.password, hashed)

    if existing is None or not password_ok:
        # Lượt này đã được tính lúc giữ chỗ; lượt cuối thì raise LOGIN_RATE_LIMITED thay cho lỗi chung
        slot.fail()
        raise InvalidCredentialsError("Email hoặc mật khẩu không đúng")

    # Chỉ báo khoá sau khi mật khẩu đúng, tránh lộ trạng thái tài khoản cho người lạ.
    # Chủ ý giữ 403 để chủ tài khoản hiểu vì sao không vào được, chấp nhận việc 403 cho
    # biết mật khẩu đúng (kẻ dò vẫn bị giới hạn số lượt và không đăng nhập được).
    # Tài khoản bị khoá không đăng nhập được nên lượt này vẫn tính như lượt sai: không
    # xoá bộ đếm (nếu không, đoán trúng là mở ra cửa sổ thử mới), lượt cuối thì trả 429.
    if not existing.is_active:
        slot.fail()
        raise AccountLockedError("Tài khoản đã bị khoá")

    login_throttle.clear_failures(session, data.email)

    return _build_login_response(existing)


def change_password(
    session: Session, user: User, data: ChangePasswordRequest
) -> tuple[LoginResponse, str]:
    if not verify_password(
        password=data.current_password, hashed_password=user.hashed_password
    ):
        raise WrongCurrentPasswordError("Mật khẩu hiện tại không đúng")

    if data.current_password == data.new_password:
        raise SamePasswordError("Mật khẩu mới phải khác mật khẩu hiện tại")

    _ensure_not_personal(user, data.new_password)

    session.exec(
        update(User)
        .where(User.user_id == user.user_id)
        .values(
            hashed_password=hash_password(data.new_password),
            must_change_password=False,
            token_version=User.token_version + 1,
        )
    )

    session.commit()
    session.refresh(user)

    return _build_login_response(user)

def refresh_access_token(session: Session, refresh_token: str | None) -> str:
    if not refresh_token:
        raise SessionExpiredError("Phiên đăng nhập đã hết hạn")

    try:
        payload = decode_token(refresh_token, "refresh")
    except TokenError as err:
        raise SessionExpiredError("Phiên đăng nhập đã hết hạn") from err

    sub, tv = payload.get("sub"), payload.get("tv")
    if payload.get("type") != "refresh" or sub is None or tv is None:
        raise SessionExpiredError("Phiên đăng nhập đã hết hạn")

    try:
        user_id = uuid.UUID(sub)
    except (TypeError, ValueError, AttributeError):
        raise SessionExpiredError("Phiên đăng nhập đã hết hạn") from None

    user = session.get(User, user_id)
    if user is None:
        raise SessionRevokedError("Phiên đăng nhập không còn hợp lệ")

    # Kiểm tra khoá trước token_version (khoá luôn tăng token_version), để người
    # đang đăng nhập bị khoá nhận ACCOUNT_LOCKED thay vì SESSION_REVOKED.
    if not user.is_active:
        raise AccountLockedError("Tài khoản đã bị khoá")

    if user.token_version != tv:
        raise SessionRevokedError("Phiên đăng nhập không còn hợp lệ")

    return create_access_token(
        user.user_id, user.role_id, user.token_version, user.must_change_password
    )

def logout(session: Session, refresh_token: str | None) -> None:
    """Thu hồi mọi phiên của tài khoản bằng cách tăng token_version.

    Không có bảng token nên không thu hồi riêng một thiết bị được: đăng xuất ở một nơi
    là đăng xuất mọi nơi. Cookie thiếu, hỏng hoặc đã bị thu hồi thì bỏ qua (đăng xuất
    luôn thành công, route vẫn xoá cookie).
    """
    if not refresh_token:
        return
    try:
        payload = decode_token(refresh_token, "refresh")
        user_id = uuid.UUID(payload["sub"])
    except (TokenError, TypeError, ValueError, AttributeError):
        return

    # Chỉ tăng khi tv còn khớp: refresh đã bị thu hồi không được đăng xuất phiên mới hơn.
    session.exec(
        update(User)
        .where(User.user_id == user_id, User.token_version == payload["tv"])
        .values(token_version=User.token_version + 1)
    )
    session.commit()


def _safe_verify(password: str, hashed_password: str) -> bool:
    try:
        return verify_password(password=password, hashed_password=hashed_password)
    except ValueError:
        return False


def _ensure_not_personal(user: User, password: str) -> None:
    """Mật khẩu không được chứa MSSV hoặc phần trước @ của email.

    Mật khẩu tạm của Sinh viên chính là MSSV, ai biết MSSV cũng đoán được.
    """
    lowered = password.lower()
    personal = [user.student_code, user.email.split("@")[0]]
    if any(item and len(item) >= 4 and item.lower() in lowered for item in personal):
        raise WeakPasswordError("Mật khẩu mới không được chứa mã sinh viên hoặc email")
