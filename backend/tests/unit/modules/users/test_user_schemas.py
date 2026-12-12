"""Test schema UpdateUserRequest.

Validator raise ``AppError`` nên lỗi giữ nguyên ``error_code`` (không bị pydantic
gói thành ``ValidationError``).
"""

import pytest

from app.core.exceptions import EmptyFieldError, InvalidFormatError
from app.modules.users.schemas import UpdateUserRequest, student_email


@pytest.mark.parametrize(
    ("kwargs", "error", "message"),
    [
        ({"student_code": "123"}, InvalidFormatError, None),
        ({"student_code": "68510710011"}, InvalidFormatError, None),
        ({"student_code": "68510710a1"}, InvalidFormatError, None),
        ({"student_code": "  "}, EmptyFieldError, None),
        ({"email": "a@example.com"}, InvalidFormatError, r"st\.utc2\.edu\.vn"),
        ({"full_name": "   "}, EmptyFieldError, None),
        ({"full_name": 123}, InvalidFormatError, None),
        ({"class_id": 123}, InvalidFormatError, None),
        ({"class_id": "  "}, EmptyFieldError, None),
    ],
)
def test_update_request_rejects_invalid_data(kwargs, error, message):
    with pytest.raises(error, match=message):
        UpdateUserRequest(**kwargs)


def test_update_request_collapses_full_name_spaces():
    assert UpdateUserRequest(full_name="  Nguyễn   Văn \t A ").full_name == "Nguyễn Văn A"


def test_update_request_allows_all_none():
    data = UpdateUserRequest(full_name=None, email=None, student_code=None, class_id=None)

    assert data.model_dump() == {
        "full_name": None,
        "email": None,
        "student_code": None,
        "class_id": None,
    }


def test_update_request_ignores_unknown_fields():
    data = UpdateUserRequest(**{"role_id": 1, "is_active": False, "full_name": "A"})

    assert not hasattr(data, "role_id")
    assert data.model_dump(exclude_unset=True) == {"full_name": "A"}


def test_student_email_uses_student_domain():
    assert student_email("6851071001") == "6851071001@st.utc2.edu.vn"
