"""Dữ liệu test có nghĩa: họ tên Việt Nam, email, MSSV, lớp học phần, buổi học, đề bài, mã nguồn.

Dữ liệu trông như dữ liệu thật của một môn lập trình (không có tiền tố "test"/"SE"), nên bộ test
không nhận ra dữ liệu của mình qua tên được. Thay vào đó mọi thứ test tạo ra được ghi vào sổ
(``support/ledger.py``) và bước dọn dẹp chỉ đụng tới thứ có trong sổ.

Để không đụng hàng với dữ liệu có sẵn, ``load_taken(admin)`` nạp một lần danh sách email, MSSV,
mã lớp học phần và lớp hành chính đang có; các hàm sinh mã bên dưới bỏ qua những giá trị đó.
"""

from __future__ import annotations

import random
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime

# Mật khẩu mới sau khi đổi mật khẩu tạm: >= 8 ký tự, có chữ hoa, chữ số, ký tự đặc biệt
# (giống bộ Playwright để dữ liệu của hai bộ dùng lẫn được).
NEW_PASSWORD = "E2eNew@2026"

EMAIL_DOMAIN = "st.utc2.edu.vn"

# Lớp hành chính của sinh viên do test tạo (lớp thật khoá 67 ngành CNTT; tạo nếu chưa có).
CLASS = {"type": "CQ", "course_number": 67, "department": "CNTT"}
CLASS_ID = f"{CLASS['type']}.{CLASS['course_number']}.{CLASS['department']}"

# MSSV = khoá (67) + phần giữa cố định + 3 số định danh từng sinh viên: 6751071000 → 6751071999.
STUDENT_CODE_PREFIX = "6751071"

# Backend bắt buộc bài có ít nhất 3 testcase mẫu và 10 testcase tổng cộng.
MIN_SAMPLE_TESTCASES = 3


def random_digits(length: int) -> str:
    """Chuỗi số đủ khác nhau giữa các lần chạy (6 số cuối của thời gian + số ngẫu nhiên)."""
    digits = str(time.time_ns() // 1_000_000)[-6:]
    while len(digits) < length + 6:
        digits += str(random.randint(0, 9))
    return digits[-length:]


# ─── Giá trị đã có trong hệ thống ─────────────────────────────────────────────

@dataclass
class Taken:
    emails: set[str] = field(default_factory=set)
    student_codes: set[str] = field(default_factory=set)
    course_ids: set[str] = field(default_factory=set)
    class_ids: set[str] = field(default_factory=set)


TAKEN = Taken()


def load_taken(admin) -> None:
    """Nạp email/MSSV/mã lớp đang có (gọi một lần mỗi phiên, cần quyền admin)."""
    page = 1
    while True:
        body = admin.expect("GET", "/users", params={"page": page, "page_size": 100})
        for user in body["items"]:
            TAKEN.emails.add(user["email"].lower())
            if user.get("student_code"):
                TAKEN.student_codes.add(user["student_code"])
        if page * 100 >= body["total"]:
            break
        page += 1
    TAKEN.course_ids.update(course["course_id"].upper() for course in admin.expect("GET", "/courses"))
    TAKEN.class_ids.update(item["class_id"] for item in admin.expect("GET", "/classes"))


# ─── Họ tên Việt Nam ─────────────────────────────────────────────────────────

# Họ phổ biến, lặp lại theo tần suất gần đúng.
HO = ["Nguyễn"] * 8 + ["Trần"] * 4 + ["Lê"] * 3 + ["Phạm"] * 3 + [
    "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Trương", "Đinh",
]
DEM_NAM = ["Văn", "Minh", "Quốc", "Hoàng", "Đức", "Gia", "Thành", "Hữu", "Anh", "Tuấn", "Công", "Nhật", "Thanh", "Bảo"]
DEM_NU = ["Thị", "Ngọc", "Thu", "Thanh", "Phương", "Khánh", "Bảo", "Hoài", "Minh", "Thùy", "Mỹ", "Kim", "Diệu", "Gia"]
TEN_NAM = [
    "An", "Bình", "Cường", "Dũng", "Duy", "Đạt", "Hải", "Hiếu", "Hoàng", "Huy", "Khang", "Khoa", "Khôi", "Kiên",
    "Long", "Lộc", "Minh", "Nam", "Nghĩa", "Phát", "Phong", "Phúc", "Quân", "Sơn", "Tài", "Thắng", "Thịnh", "Tín",
    "Toàn", "Trí", "Trung", "Tuấn", "Việt", "Vinh",
]
TEN_NU = [
    "Anh", "Châu", "Chi", "Dung", "Giang", "Hà", "Hân", "Hằng", "Hiền", "Hoa", "Hương", "Lan", "Linh", "Loan",
    "Mai", "My", "Ngân", "Nhi", "Nhung", "Oanh", "Phương", "Quỳnh", "Tâm", "Thảo", "Trang", "Trâm", "Tuyết",
    "Uyên", "Vân", "Vy", "Yến",
]


@dataclass(frozen=True)
class Person:
    ho: str
    dem: str
    ten: str

    @property
    def ho_dem(self) -> str:
        return f"{self.ho} {self.dem}"

    @property
    def full_name(self) -> str:
        return f"{self.ho} {self.dem} {self.ten}"


def random_person() -> Person:
    if random.random() < 0.5:
        return Person(random.choice(HO), random.choice(DEM_NAM), random.choice(TEN_NAM))
    return Person(random.choice(HO), random.choice(DEM_NU), random.choice(TEN_NU))


def ascii_slug(text: str) -> str:
    """"Đặng Khôi" -> "dangkhoi" (bỏ dấu, chữ thường, bỏ khoảng trắng)."""
    text = text.replace("Đ", "D").replace("đ", "d")
    plain = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in plain if ch.isascii() and ch.isalnum()).lower()


def teacher_email(person: Person) -> str:
    """Email kiểu giảng viên trường: tên + chữ cái đầu họ, đệm ("khoitm"), thêm số nếu đã có người dùng."""
    base = ascii_slug(person.ten) + ascii_slug(person.ho)[:1] + ascii_slug(person.dem)[:1]
    for suffix in ["", *[str(number) for number in range(2, 100)]]:
        email = f"{base}{suffix}@{EMAIL_DOMAIN}"
        if email not in TAKEN.emails:
            TAKEN.emails.add(email)
            return email
    raise RuntimeError(f"Hết email trống cho {person.full_name}")


def personal_gmail(person: Person) -> str:
    """Email cá nhân ngoài trường (dùng cho kịch bản email sai tên miền)."""
    return f"{ascii_slug(person.ten)}.{ascii_slug(person.ho)}{random.randint(1990, 2006)}@gmail.com"


def new_student_code() -> str:
    """MSSV 10 chữ số dạng 6751071xxx, chưa có ai dùng."""
    free = [f"{STUDENT_CODE_PREFIX}{number:03d}" for number in range(1000)]
    free = [code for code in free if code not in TAKEN.student_codes]
    if not free:
        raise RuntimeError(f"Hết MSSV trống trong dải {STUDENT_CODE_PREFIX}000-999")
    code = random.choice(free)
    TAKEN.student_codes.add(code)
    TAKEN.emails.add(f"{code}@{EMAIL_DOMAIN}")
    return code


def student_email(code: str) -> str:
    return f"{code}@{EMAIL_DOMAIN}"


# ─── Lớp học phần, buổi học ──────────────────────────────────────────────────

SUBJECTS = [
    ("KTLT", "Kỹ thuật lập trình"),
    ("NMLT", "Nhập môn lập trình"),
    ("CTDL", "Cấu trúc dữ liệu và giải thuật"),
    ("LTHDT", "Lập trình hướng đối tượng"),
]

LESSONS = [
    "Buổi 1: Biến, kiểu dữ liệu và hàm",
    "Buổi 2: Câu lệnh rẽ nhánh",
    "Buổi 3: Vòng lặp",
    "Buổi 4: Mảng một chiều",
    "Buổi 5: Chuỗi ký tự",
]
REVIEW_LESSON = "Buổi ôn tập giữa kỳ"


@dataclass(frozen=True)
class CourseInfo:
    course_id: str
    name: str
    term: str


def current_term(today: datetime | None = None) -> str:
    """Học kỳ theo lịch năm học: tháng 8-12 là HK1, tháng 1-5 là HK2, tháng 6-7 là HK3."""
    today = today or datetime.now().astimezone()
    year, month = today.year, today.month
    if month >= 8:
        return f"HK1 {year}-{year + 1}"
    if month <= 5:
        return f"HK2 {year - 1}-{year}"
    return f"HK3 {year - 1}-{year}"


def new_course() -> CourseInfo:
    """Lớp học phần như "KTLT217 - Kỹ thuật lập trình - Nhóm 07", mã chưa có ai dùng."""
    code, subject = random.choice(SUBJECTS)
    for _ in range(200):
        course_id = f"{code}{random.randint(100, 999)}"
        if course_id not in TAKEN.course_ids:
            TAKEN.course_ids.add(course_id)
            return CourseInfo(course_id, f"{subject} - Nhóm {random.randint(1, 15):02d}", current_term())
    raise RuntimeError(f"Không tìm được mã lớp học phần trống cho {code}")


def new_administrative_class() -> tuple[str, int, str]:
    """Lớp hành chính chưa có (hệ, khoá, ngành), vd ("CQ", 68, "KTPM")."""
    for _ in range(200):
        parts = ("CQ", random.randint(68, 79), random.choice(["CNTT", "KTPM", "HTTT", "KHMT", "ATTT"]))
        class_id = f"{parts[0]}.{parts[1]}.{parts[2]}"
        if class_id not in TAKEN.class_ids:
            TAKEN.class_ids.add(class_id)
            return parts
    raise RuntimeError("Không tìm được lớp hành chính trống")


# ─── Đề bài ──────────────────────────────────────────────────────────────────

SUM_TWO_TITLE = "Tổng hai số nguyên"


def sum_two_problem() -> dict:
    """Bài "Tổng hai số nguyên": sum_two(a, b) -> int, chấm được mọi ngôn ngữ (payload API tạo bài)."""
    pairs = [
        (1, 2), (10, -4), (0, 0), (123456, 654321), (-5, -7),
        (999, 1), (42, 58), (-1000000, 1000000), (7, 8), (314, 159),
    ]
    return {
        "title": SUM_TWO_TITLE,
        "signature": {
            "function_name": "sum_two",
            "params": [{"name": "a", "type": "int"}, {"name": "b", "type": "int"}],
            "return_type": "int",
        },
        "tags": ["math"],
        "description": (
            "Cho hai số nguyên a và b. Viết hàm sum_two(a, b) trả về tổng a + b.\n\n"
            "Ví dụ: sum_two(1, 2) = 3; sum_two(10, -4) = 6."
        ),
        "hint": "Chú ý số âm: tổng của hai số âm vẫn là số âm.",
        "testcases": [
            {"input": [a, b], "expected_output": a + b, "is_sample": index < MIN_SAMPLE_TESTCASES}
            for index, (a, b) in enumerate(pairs)
        ],
    }


SUM_TWO_CONSTRAINTS = "-10^6 <= a, b <= 10^6"

# Bài giảng viên tự tạo trên giao diện (chữ ký mặc định solve(nums: int[]) -> int).
SUM_ARRAY_TITLE = "Tổng các phần tử của mảng"
SUM_ARRAY_DESCRIPTION = (
    "Cho mảng số nguyên nums. Viết hàm solve(nums) trả về tổng tất cả các phần tử của mảng; "
    "mảng rỗng có tổng bằng 0."
)
SUM_ARRAY_CONSTRAINTS = "0 <= len(nums) <= 10^5; -10^6 <= nums[i] <= 10^6"
SUM_ARRAY_TESTCASES = [
    ([1, 2, 3], 6),
    ([], 0),
    ([5], 5),
    ([-1, -2, -3], -6),
    ([10, 20, 30, 40], 100),
    ([0, 0, 0], 0),
    ([100, -50], 50),
    ([7, 7, 7, 7, 7], 35),
    ([1000000, 1000000], 2000000),
    ([3, -3, 4], 4),
]

# Bài trong ngân hàng đề do admin quản lý.
PRIME_TITLE = "Kiểm tra số nguyên tố"


def prime_problem() -> dict:
    """Đề nguồn "Kiểm tra số nguyên tố" cho ngân hàng đề; mã bài (report) dạng NT + 4 số."""
    numbers = [2, 1, 17, 0, 4, 97, 100, 7919, 25, 2147483647]
    return {
        "title": PRIME_TITLE,
        "report": f"NT{random_digits(4)}",
        "signature": {"function_name": "is_prime", "params": [{"name": "n", "type": "int"}], "return_type": "bool"},
        "tags": ["math"],
        "description": (
            "Cho số nguyên n. Viết hàm is_prime(n) trả về true nếu n là số nguyên tố, ngược lại trả về false.\n\n"
            "Số nguyên tố là số tự nhiên lớn hơn 1 chỉ chia hết cho 1 và chính nó."
        ),
        "constraints": "0 <= n <= 2^31 - 1",
        "level": "medium",
        "time_limit_seconds": 2,
        "hint": "Chỉ cần thử chia n cho các số từ 2 tới căn bậc hai của n.",
        "testcases": [
            {"input": [n], "expected_output": _is_prime(n), "is_sample": index < MIN_SAMPLE_TESTCASES}
            for index, n in enumerate(numbers)
        ],
    }


def _is_prime(n: int) -> bool:
    if n < 2:
        return False
    divisor = 2
    while divisor * divisor <= n:
        if n % divisor == 0:
            return False
        divisor += 1
    return True


# ─── Mã nguồn bài "Tổng hai số nguyên" ───────────────────────────────────────

SUM_TWO_CORRECT = "def sum_two(a, b):\n    return a + b\n"
SUM_TWO_WRONG = "def sum_two(a, b):\n    return a - b\n"
SUM_TWO_COMPILE_ERROR = "def sum_two(a, b)\n    return a + b\n"

# Lời giải đúng theo starter code của từng ngôn ngữ (backend sinh từ chữ ký hàm).
SUM_TWO_SOLUTIONS = {
    "cpp": "class Solution {\npublic:\n    int sum_two(int a, int b) {\n        return a + b;\n    }\n};\n",
    "java": "class Solution {\n    public int sum_two(int a, int b) {\n        return a + b;\n    }\n}\n",
    "javascript": "var sum_two = function(a, b) {\n    return a + b;\n};\n",
    "c": "int sum_two(int a, int b) {\n    return a + b;\n}\n",
}
# Dấu hiệu nhận ra starter code của ngôn ngữ đã được nạp vào editor sau khi đổi ngôn ngữ.
STARTER_MARKERS = {
    "python": "def sum_two",
    "cpp": "public:",
    "java": "public int sum_two",
    "javascript": "var sum_two",
    "c": "int sum_two(int a, int b)",
}
LANGUAGE_LABELS = {"python": "Python", "cpp": "C++", "java": "Java", "c": "C", "javascript": "JavaScript"}

# ─── Nhận xét của giảng viên ─────────────────────────────────────────────────

FEEDBACKS = [
    "Bài làm đúng và gọn. Em nên đặt tên biến rõ nghĩa hơn và thêm chú thích ngắn cho hàm.",
    "Lời giải chính xác. Lưu ý trình bày code thụt lề đều để dễ đọc hơn.",
    "Bài làm tốt, xử lý đúng cả trường hợp số âm. Cố gắng giữ phong độ ở các buổi sau.",
]


def feedback() -> str:
    return random.choice(FEEDBACKS)
