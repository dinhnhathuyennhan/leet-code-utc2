"""Quy tắc mật khẩu tạm dùng chung cho tạo tài khoản, import Excel và reset mật khẩu."""

from app.core.dependencies import Role
from app.core.security.passwords import temporary_password_for


def test_student_gets_student_code():
    assert temporary_password_for(
        Role.STUDENT, student_code="6751071001", email="6751071001@st.utc2.edu.vn"
    ) == "6751071001"


def test_student_without_code_gets_none():
    assert temporary_password_for(Role.STUDENT, student_code=None, email="x@st.utc2.edu.vn") is None


def test_teacher_and_admin_get_email():
    for role in (Role.TEACHER, Role.ADMIN):
        assert temporary_password_for(role, student_code=None, email="gv@st.utc2.edu.vn") == "gv@st.utc2.edu.vn"


def test_unknown_role_gets_none():
    assert temporary_password_for(99, student_code="6751071001", email="x@st.utc2.edu.vn") is None


def test_role_constants_match_dependencies():
    from app.core.security import passwords

    assert (passwords._ADMIN, passwords._TEACHER, passwords._STUDENT) == (
        Role.ADMIN,
        Role.TEACHER,
        Role.STUDENT,
    )
