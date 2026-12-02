from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlmodel import Session
from starlette import status

from app.core.database import get_session
from app.core.dependencies import (
    Role,
    get_current_user,
    get_current_user_allow_password_change,
    require_role,
)
from app.modules.students.schemas import StudentImportResponse
from app.modules.students.service import MAX_IMPORT_FILE_BYTES, import_students
from app.modules.users.schemas import (
    CreateStudentRequest,
    CreateTeacherRequest,
    UpdateUserRequest,
    UserResetPasswordResponse,
    UserResponse, UserListResponse,
)
from app.modules.users.service import (
    create_student,
    create_teacher,
    lock_user,
    reset_password,
    unlock_user,
    update_user,
    user_response, list_users,
)
from app.models import User

router = APIRouter(tags=["user"])


@router.post(
    "/teachers",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_teacher_route(
    data: CreateTeacherRequest,
    session: Session = Depends(get_session),
    current_user=Depends(require_role(1)),
):
    teacher = create_teacher(session, data)
    return user_response(teacher)


@router.post(
    "/students",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_student_route(
    data: CreateStudentRequest,
    session: Session = Depends(get_session),
    current_user=Depends(require_role(1, 2)),
):
    student = create_student(session, data)
    return user_response(student)


@router.post(
    "/users/{user_id}/reset-password", response_model=UserResetPasswordResponse
)
def reset_password_route(
    user_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    target_user_id, temporary_password = reset_password(
        session, current_user, user_id
    )
    return UserResetPasswordResponse(
        user_id=target_user_id, temporary_password=temporary_password
    )


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user_route(
    user_id: str,
    data: UpdateUserRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
):
    return user_response(update_user(session, current_user, user_id, data))


@router.post("/users/{user_id}/lock", response_model=UserResponse)
def lock_user_route(
    user_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
):
    return user_response(lock_user(session, current_user, user_id))


@router.post("/users/{user_id}/unlock", response_model=UserResponse)
def unlock_user_route(
    user_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
):
    return user_response(unlock_user(session, current_user, user_id))


@router.get("/users/me", response_model=UserResponse)
def get_me_route(current_user: User = Depends(get_current_user_allow_password_change)):
    return user_response(current_user)


@router.get("/users", response_model=UserListResponse)
def list_users_route(
    role_id: int | None = Query(default=None),
    class_id: str | None = Query(default=None, min_length=1, max_length=50),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
):
    return list_users(session, current_user, role_id, class_id, page, page_size)


@router.post(
    "/students/import",
    response_model=StudentImportResponse,
    status_code=201,
)
def import_students_route(
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
):
    # Đọc tối đa giới hạn + 1 byte: đủ để service biết file vượt giới hạn
    # mà không phải nạp cả file quá lớn vào bộ nhớ
    contents = file.file.read(MAX_IMPORT_FILE_BYTES + 1)
    return import_students(session, contents, file.filename or "")
