"""Tạo dữ liệu test qua API thật của backend (chuyển từ ``frontend/e2e/student/_support/world.ts``).

Chỉ cần sẵn MỘT tài khoản admin (``E2E_ADMIN_EMAIL`` / ``E2E_ADMIN_PASSWORD``). Từ admin,
mỗi kịch bản tự tạo: giảng viên → sinh viên → lớp học phần → ghi danh → buổi học → bài tập.
Dữ liệu có nghĩa như thật (``support/data.py``) và tránh mọi giá trị đã có trong hệ thống; mọi
thứ tạo ra được ghi sổ trước (``support/ledger.py``) để dọn dẹp sau khi chạy.

API client dùng ``requests.Session`` riêng, không chung cookie với trình duyệt Selenium.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone

import requests

import config
from support import data, ledger

VN_TZ = timezone(timedelta(hours=7))
FINAL_EXCLUDED = {"pending", "processing"}


class ApiError(AssertionError):
    """API trả về status không như mong đợi (kèm body để dễ tìm lỗi)."""


class ApiClient:
    def __init__(self, token: str | None = None):
        self.token = token
        self.http = requests.Session()

    def call(self, method: str, path: str, json=None, params=None, files=None):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        response = self.http.request(
            method, f"{config.API_URL}{path}", json=json, params=params, files=files,
            headers=headers, timeout=60,
        )
        try:
            body = response.json()
        except ValueError:
            body = None
        return response.status_code, body

    def expect(self, method: str, path: str, json=None, accepted=(200,), params=None, files=None):
        status, body = self.call(method, path, json=json, params=params, files=files)
        if status not in accepted:
            raise ApiError(f"{method} {path} -> {status}: {body}")
        return body


@dataclass
class Account:
    """Tài khoản do test tạo. ``password`` là mật khẩu đang dùng được để đăng nhập."""

    user_id: str
    email: str
    full_name: str
    temporary_password: str
    password: str
    student_code: str | None = None


@dataclass
class World:
    """Toàn bộ dữ liệu của một kịch bản: giảng viên, sinh viên, lớp học phần, buổi, bài."""

    teacher: Account
    students: list[Account]
    course_id: str
    course_name: str
    lesson_id: int
    lesson_name: str
    problems: dict[str, dict] = field(default_factory=dict)


# ─── Đăng nhập ──────────────────────────────────────────────────────────────

def login(email: str, password: str) -> ApiClient:
    body = ApiClient().expect("POST", "/auth/login", {"email": email, "password": password})
    return ApiClient(body["access_token"])


def login_and_change_password(email: str, temporary: str, new_password: str = data.NEW_PASSWORD) -> ApiClient:
    """Đăng nhập bằng mật khẩu tạm rồi đổi mật khẩu (backend chặn mọi API khác cho tới khi đổi)."""
    first = login(email, temporary)
    body = first.expect(
        "POST",
        "/auth/change-password",
        {"current_password": temporary, "new_password": new_password, "confirm_password": new_password},
    )
    return ApiClient(body["access_token"])


def admin_client() -> ApiClient:
    return login(config.ADMIN_EMAIL, config.ADMIN_PASSWORD)


# ─── Tài khoản ──────────────────────────────────────────────────────────────

def ensure_class(admin: ApiClient) -> None:
    """Lớp hành chính chung của sinh viên test (``data.CLASS_ID``); tạo nếu môi trường chưa có."""
    status, body = admin.call("POST", "/classes", json=data.CLASS)
    # 409: lớp đã có (lớp thật trên production, hoặc từ lần chạy trước).
    if status not in (201, 409):
        raise ApiError(f"POST /classes -> {status}: {body}")


def _create_with_retry(create, attempts: int = 5):
    """Gọi ``create()`` tới khi không còn trùng (409: email/MSSV/mã vừa có người khác dùng)."""
    for _ in range(attempts - 1):
        result = create()
        if result is not None:
            return result
    result = create()
    if result is None:
        raise ApiError(f"Vẫn trùng dữ liệu sau {attempts} lần thử")
    return result


def create_teacher(admin: ApiClient, activate: bool = True) -> Account:
    """Giảng viên mới, họ tên Việt Nam ngẫu nhiên; mật khẩu tạm = email.
    ``activate`` thì đổi luôn sang NEW_PASSWORD."""
    def attempt() -> Account | None:
        person = data.random_person()
        email = data.teacher_email(person)
        ledger.record("user", email, person.full_name)
        status, body = admin.call("POST", "/teachers", json={"full_name": person.full_name, "email": email})
        if status == 409:
            ledger.forget("user", email)
            return None
        if status != 201:
            raise ApiError(f"POST /teachers -> {status}: {body}")
        return Account(body["user_id"], email, person.full_name, email, email)

    account = _create_with_retry(attempt)
    if activate:
        login_and_change_password(account.email, account.email)
        account.password = data.NEW_PASSWORD
    return account


def create_student(creator: ApiClient, activate: bool = False) -> Account:
    """Sinh viên mới của lớp ``data.CLASS_ID``, MSSV 6751071xxx; mật khẩu tạm = MSSV."""
    def attempt() -> Account | None:
        person = data.random_person()
        code = data.new_student_code()
        email = data.student_email(code)
        ledger.record("user", email, person.full_name)
        status, body = creator.call(
            "POST",
            "/students",
            json={"student_code": code, "full_name": person.full_name, "email": email, "class_id": data.CLASS_ID},
        )
        if status == 409:
            ledger.forget("user", email)
            return None
        if status != 201:
            raise ApiError(f"POST /students -> {status}: {body}")
        return Account(body["user_id"], email, person.full_name, code, code, student_code=code)

    account = _create_with_retry(attempt)
    if activate:
        login_and_change_password(account.email, account.student_code)
        account.password = data.NEW_PASSWORD
    return account


def find_user(admin: ApiClient, email: str, role_id: int | None = None, page_size: int = 20):
    """Tìm user theo email; trả về (user, số trang) theo đúng phân trang của trang quản lý tài khoản."""
    page = 1
    while True:
        params = {"page": page, "page_size": page_size}
        if role_id:
            params["role_id"] = role_id
        body = admin.expect("GET", "/users", params=params)
        for item in body["items"]:
            if item["email"].lower() == email.lower():
                return item, page
        if page * page_size >= body["total"]:
            raise ApiError(f"Không tìm thấy tài khoản {email}")
        page += 1


# ─── Lớp học phần, buổi học, bài tập ────────────────────────────────────────

def _iso_days(days: int) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).isoformat()


def vn_date(days: int) -> str:
    """Ngày theo giờ Việt Nam (backend tính lịch buổi theo +07:00)."""
    return (datetime.now(VN_TZ) + timedelta(days=days)).date().isoformat()


def create_course(teacher: ApiClient) -> data.CourseInfo:
    """Lớp học phần mới (vd "KTLT217 - Kỹ thuật lập trình - Nhóm 07"), mở từ hôm qua tới 60 ngày sau."""
    def attempt() -> data.CourseInfo | None:
        course = data.new_course()
        ledger.record("course", course.course_id, course.name)
        status, body = teacher.call(
            "POST",
            "/courses",
            json={
                "course_id": course.course_id,
                "course_name": course.name,
                "term": course.term,
                "start_date": _iso_days(-1),
                "end_date": _iso_days(60),
            },
        )
        if status == 409:
            ledger.forget("course", course.course_id)
            return None
        if status != 201:
            raise ApiError(f"POST /courses -> {status}: {body}")
        return course

    return _create_with_retry(attempt)


def enroll(teacher: ApiClient, course_id: str, student: Account) -> None:
    teacher.expect("POST", f"/courses/{course_id}/enrollments", {"student_id": student.user_id}, accepted=(200, 201))


def create_lesson(teacher: ApiClient, course_id: str, name: str, start_days: int = -1, end_days: int = 14) -> int:
    course = teacher.expect(
        "POST",
        f"/courses/{course_id}/lessons",
        {"lesson_name": name, "start_date": vn_date(start_days), "end_date": vn_date(end_days), "problem_ids": []},
        accepted=(201,),
    )
    lesson = next((item for item in course["sessions"] if item["title"] == name), None)
    if lesson is None:
        raise ApiError(f"Không thấy buổi học vừa tạo: {course}")
    return lesson["id"]


def move_lesson(teacher: ApiClient, course_id: str, lesson_id: int, start_days: int, end_days: int) -> None:
    """Đổi ngày mở/hạn nộp của buổi (hạn của các bài trong buổi đổi theo)."""
    teacher.expect(
        "PATCH",
        f"/courses/{course_id}/lessons/{lesson_id}",
        {"start_date": vn_date(start_days), "end_date": vn_date(end_days)},
    )


def create_problem(teacher: ApiClient, course_id: str, lesson_id: int, spec: dict) -> dict:
    # Lịch của bài theo buổi; start/end trong body bị bỏ qua nhưng vẫn bắt buộc.
    created = teacher.expect(
        "POST",
        f"/courses/{course_id}/lessons/{lesson_id}/problems/new",
        {
            "constraints": data.SUM_TWO_CONSTRAINTS,
            "level": "easy",
            "time_limit_seconds": 2,
            **spec,
            "start_datetime": _iso_days(-1),
            "end_datetime": _iso_days(14),
        },
        accepted=(201,),
    )
    return {"id": created["id"], "title": created["title"]}


def create_bank_problem(admin: ApiClient, spec: dict) -> dict:
    """Đề nguồn trong ngân hàng đề (chỉ admin). Ghi sổ theo id sau khi tạo."""
    created = admin.expect(
        "POST", "/problems", {**spec, "start_datetime": _iso_days(-1), "end_datetime": _iso_days(365)}, accepted=(201,),
    )
    ledger.record("bank_problem", created["id"], spec["title"])
    return created


def build_world(admin: ApiClient, student_count: int = 1, with_problem: bool = True,
                activate_students: bool = False) -> World:
    """Dựng trọn một "thế giới" cho kịch bản: giảng viên (đã đổi mật khẩu), sinh viên,
    một lớp học phần đang mở, buổi "Buổi 1: ..." đang mở chứa bài "Tổng hai số nguyên"."""
    ensure_class(admin)
    teacher_account = create_teacher(admin)
    teacher = login(teacher_account.email, teacher_account.password)

    students = [create_student(teacher, activate=activate_students) for _ in range(student_count)]
    course = create_course(teacher)
    for student in students:
        enroll(teacher, course.course_id, student)

    lesson_name = data.LESSONS[0]
    lesson_id = create_lesson(teacher, course.course_id, lesson_name)
    problems = {}
    if with_problem:
        problems["sum_two"] = create_problem(teacher, course.course_id, lesson_id, data.sum_two_problem())

    return World(teacher_account, students, course.course_id, course.name, lesson_id, lesson_name, problems)


# ─── Nộp bài ────────────────────────────────────────────────────────────────

def submit_and_wait(student: ApiClient, world: World, problem_id: int, code: str, language: str = "python") -> dict:
    """Nộp bài qua API rồi chờ chấm xong; trả về kết quả cuối (status, passed_count, ...)."""
    submitted = student.expect(
        "POST",
        f"/courses/{world.course_id}/lessons/{world.lesson_id}/problems/{problem_id}/submissions",
        {"language": language, "code": code},
        accepted=(202,),
    )
    return wait_for_result(student, submitted["submission_id"])


def wait_for_result(client: ApiClient, submission_id: int, timeout: float | None = None) -> dict:
    deadline = time.monotonic() + (timeout or config.JUDGE_TIMEOUT)
    while time.monotonic() < deadline:
        result = client.expect("GET", f"/submissions/{submission_id}/result")
        if result["status"] not in FINAL_EXCLUDED:
            return {**result, "submission_id": submission_id}
        time.sleep(1)
    raise ApiError(f"Bài nộp #{submission_id} chưa chấm xong sau {timeout or config.JUDGE_TIMEOUT}s")


def latest_submission_id(student: ApiClient, problem_id: int) -> int | None:
    body = student.expect("GET", "/submissions/mine", params={"problem_id": problem_id})
    ids = [item["id"] for item in body["items"]]
    return max(ids) if ids else None
