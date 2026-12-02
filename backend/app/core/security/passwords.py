import bcrypt


def hash_password(password: str) -> str:
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt())
    return hashed.decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))


# Vai trò (khớp core/dependencies.Role; không import để tránh vòng import).
_ADMIN, _TEACHER, _STUDENT = 1, 2, 3


def temporary_password_for(role_id: int, *, student_code: str | None, email: str) -> str | None:
    """Mật khẩu tạm khi cấp hoặc reset tài khoản. Đây là nơi DUY NHẤT định nghĩa quy tắc này.

    - Sinh viên: MSSV (student_code). Trả None nếu chưa có MSSV.
    - Giảng viên, Admin: email.
    - Vai trò khác: None (không cấp mật khẩu tạm).

    Mật khẩu tạm đoán được (MSSV thường công khai); bù lại tài khoản luôn có
    must_change_password=True và backend chặn mọi API cho tới khi đổi mật khẩu.
    """
    if role_id == _STUDENT:
        return student_code or None
    if role_id in (_TEACHER, _ADMIN):
        return email
    return None
