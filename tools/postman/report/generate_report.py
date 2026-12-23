"""Sinh báo cáo test case API (Excel) từ collection Postman và log chạy thật.

Đầu vào:  postman/collections/LeetCode UTC2 API, data/run-console.txt, data/openapi.json
Đầu ra:   postman/report/Testcase API.xlsx
Cách chạy: xem README.md cùng thư mục.
"""

import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

import yaml
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

HERE = Path(__file__).resolve().parent
COLLECTION = HERE.parent / "collections" / "LeetCode UTC2 API"
OUTPUT = HERE / "Testcase API.xlsx"

PROJECT_NAME = "Chấm Code UTC2"
OWNER = ""  # Họ tên - MSSV; để trống thì điền ở ô vàng trong sheet "Report bug"

REPORT = "Report bug"
GROUPS = ("Validate", "Phân quyền", "Chức năng")

# ---------------------------------------------------------------- đọc dữ liệu

STATIC = {
    "admin_email": "QuanTri@st.utc2.edu.vn",
    "teacher_email": "NguyenVanAn@st.utc2.edu.vn",
    "teacher2_email": "TranThiBinh@st.utc2.edu.vn",
    "student_email": "6251071001@st.utc2.edu.vn",
    "student2_email": "6651071001@st.utc2.edu.vn",
    "seed_class": "CQ.62.CNTT",
    "seed_course_gv01": "CS101-2026A",
    "seed_course_gv02": "CS201-2026A",
}

ROLES = {
    "admin_token": "Đăng nhập với vai trò Admin",
    "teacher_token": "Đăng nhập với vai trò Teacher (GV01, chủ lớp CS101, CS102)",
    "teacher2_token": "Đăng nhập với vai trò Teacher khác (GV02, chủ lớp CS201, CS202)",
    "student_token": "Đăng nhập với vai trò Student (6251071001, học CS101, CS102, CS301)",
    "student2_token": "Đăng nhập với vai trò Student (6651071001, chưa học lớp nào)",
    "svpm_token": "Đăng nhập với vai trò Student (SV mới tạo khi chạy test)",
    "svpm_old_token": "Dùng access token cũ của SV, cấp trước khi đổi mật khẩu",
    "lk_token": "Dùng access token SV dùng thử, cấp trước khi tài khoản bị khoá",
    "logout_token": "Dùng access token cấp trước khi đăng xuất",
}

DATA_NEEDS = {
    "seed_problem_1": "Có đề 1 trong buổi Setup của CS101 (đã có bài nộp)",
    "seed_problem_2": "Có đề 2 trong buổi Setup của CS101",
    "seed_problem_gv02": "Có đề trong buổi Setup của CS201 (lớp của GV02)",
    "seed_submission_1": "Có bài nộp đề 1 của SV 6251071001",
    "seed_submission_2": "Có bài nộp đề 2 của SV 6251071001",
    "lesson_a": "Có buổi học A trong lớp PM (GV01 tạo)",
    "lesson_b": "Có buổi học B trong lớp PM (GV01 tạo)",
    "lesson_c": "Có buổi học C (rỗng) trong lớp PM",
    "p6_lesson": "Có buổi học đang mở trong lớp PB (GV01 tạo)",
    "p6_bank_id": "Có bài tập trong bank do Admin tạo",
    "p6_bank_del_id": "Có bài bank tạo riêng để thử xoá",
    "p6_bank_copy_id": "Có bản sao bài bank đã gắn vào buổi học",
    "p6_new_id": "Có bài tập do GV01 tạo trong buổi học",
    "p7_problem": "Có bài tập trong lớp PT (GV01 tạo) kèm bộ testcase",
    "p7_full": "Có bài tập đã đủ 50 testcase",
    "tc_new": "Có testcase vừa thêm vào bài tập",
    "closed_problem": "Có đề trong buổi học đã hết hạn",
    "future_problem": "Có đề trong buổi học chưa mở",
    "p10_sub": "Có bài nộp đang chờ chấm của SV 6251071001",
    "p10_problem": "Có đề mới trong buổi Setup đang mở",
    "lk_id": "Có tài khoản SV dùng thử",
    "lk_teacher_id": "Có tài khoản giáo viên dùng thử",
    "svpm_id": "Có tài khoản SV mới tạo khi chạy test",
    "gvpm_id": "Có tài khoản giáo viên mới tạo khi chạy test",
}

# Item của các case validate: (mẫu tìm trong tên test, trường). Khớp mẫu đầu tiên.
FIELD_RULES = [
    (r"xác nhận không khớp", "confirm_password"),
    (r"mật khẩu mới", "new_password"),
    (r"thiếu password", "password"),
    (r"Upload|Import file|import file", "file"),
    (r"role_id", "role_id"),
    (r"Sửa email|[Ee]mail", "email"),
    (r"MSSV|mã sinh viên", "student_code"),
    (r"Hệ đào tạo", "type"),
    (r"Khoá (bằng|là)|course_number", "course_number"),
    (r"Ngành", "department"),
    (r"class_id ghép", "class_id"),
    (r"PATCH term", "term"),
    (r"course_name", "course_name"),
    (r"course_id", "course_id"),
    (r"Tên buổi học", "lesson_name"),
    (r"Gắn danh sách bài", "problem_ids"),
    (r"Nhân bản với ngày", "new_start_date"),
    (r"Sắp xếp", "order"),
    (r"PATCH end_date", "end_date"),
    (r"end_datetime", "end_datetime"),
    (r"start_date", "start_date"),
    (r"Datetime thiếu", "start_datetime"),
    (r"function_name$", "function_name"),
    (r"starter_codes", "starter_codes"),
    (r"starter_code", "starter_code"),
    (r"[Tt]hêm testcase thiếu expected_output|expected_output", "expected_output"),
    (r"Thêm testcase|Sửa input", "input"),
    (r"Batch danh sách rỗng|Batch làm", "testcase_ids"),
    (r"Đổi testcase mẫu", "is_sample"),
    (r"Xoá testcase làm", "testcase_id"),
    (r"Tải testcase format", "format"),
    (r"^\[[^\]]*\] Chữ ký", "signature"),
    (r"[Tt]estcase|Preview danh sách", "testcases"),
    (r"[Cc]hữ ký|signature", "signature"),
    (r"level", "level"),
    (r"tag", "tags"),
    (r"Tag", "tags"),
    (r"time_limit", "time_limit_seconds"),
    (r"page_size", "page_size"),
    (r"page", "page"),
    (r"limit", "limit"),
    (r"Feedback", "feedback"),
    (r"Status", "status"),
    (r"Code", "code"),
    (r"Ngôn ngữ", "language"),
]

# Trạng thái dữ liệu phải có trước khi chạy: (mẫu tìm trong tên test, điều kiện).
STATE_RULES = [
    (r"^SV bị khoá|Token đang dùng của SV bị chặn", "Tài khoản SV đang bị khoá"),
    (r"sau khi mở khoá", "Tài khoản SV từng bị khoá và đã được mở khoá"),
    (r"ngay sau khi reset|bị thu hồi sau khi reset", "Mật khẩu của SV vừa được đặt lại"),
    (r"Login bằng mật khẩu mới|Token (mới|trước khi).*đổi mật khẩu", "SV đã đổi mật khẩu thành công"),
    (r"Login sai mật khẩu|Login trả token", "Có tài khoản Admin đang hoạt động"),
    (r"GV mới đăng nhập", "Có tài khoản giáo viên vừa tạo, chưa đổi mật khẩu"),
    (r"[Ss]ai (mật khẩu )?lần ([234])$", "Đã đăng nhập sai liên tiếp ở các lần trước với cùng email"),
    (r"lần thứ 5", "Đã đăng nhập sai 4 lần liên tiếp với cùng email"),
    (r"khi đang bị chặn|xoá luôn lượt chặn", "Email đang bị chặn đăng nhập do sai 5 lần"),
    (r"trùng (email|MSSV|course_id)|Tạo lớp đã tồn tại", "Giá trị gửi lên đã tồn tại trong hệ thống"),
    (r"Thêm sinh viên đã có trong lớp", "Sinh viên đã có trong lớp"),
    (r"Xoá lớp còn sinh viên", "Lớp đang có sinh viên"),
    (r"Xoá buổi học còn bài tập", "Buổi học đang có bài tập"),
    (r"khoá lại", "Tài khoản SV đã bị GV01 khoá"),
    (r"do Admin khoá|Admin mở khoá", "Tài khoản SV đang bị Admin khoá"),
    (r"do chính GV khoá", "Tài khoản SV đang bị GV01 khoá"),
    (r"Nộp lại khi bài trước", "Bài nộp trước của cùng đề vẫn đang chờ chấm"),
    (r"Refresh bằng cookie", "Có cookie refresh_token hợp lệ của Admin"),
    (r"Logout xoá cookie", "Đã đăng nhập, trình duyệt có cookie refresh_token"),
    (r"reset SV đang học khoá|GV01 (khoá|sửa họ tên) SV đang học", "SV đang học lớp CS101 của GV01"),
    (r"(Chủ lớp|Teacher khác) xoá SV khỏi lớp", "SV 6651071002 đang có trong lớp PM"),
    (r"trùng mật khẩu hiện tại", "SV đã đổi mật khẩu thành công ở bước trước"),
    (r"[Tt]ag không tồn tại", "Tag gửi lên không có trong hệ thống"),
    (r"^(?!.*[Tt]ag ).*không tồn tại", "Đối tượng được gọi không có trong hệ thống"),
    (r"đã xoá$", "Đối tượng đã bị xoá ở bước trước"),
]

# Thay đổi dữ liệu kỳ vọng của các case thành công (theo docs/ và service backend).
DB_EFFECTS = {
    ("POST", "/auth/logout"): "user.token_version tăng 1 (thu hồi mọi phiên)",
    ("POST", "/auth/change-password"): "user: đổi hashed_password, must_change_password = false, token_version tăng 1",
    ("POST", "/teachers"): "Thêm 1 user: role_id = 2, must_change_password = true",
    ("POST", "/students"): "Thêm 1 user: role_id = 3, must_change_password = true",
    ("POST", "/students/import"): "Thêm user cho MSSV hợp lệ chưa có; MSSV đã có thì bỏ qua",
    ("POST", "/users/{user_id}/reset-password"): "user: đổi hashed_password, must_change_password = true, token_version tăng 1; xoá bộ đếm login_attempt của email",
    ("POST", "/users/{user_id}/lock"): "user: is_active = false, locked_by = người khoá, token_version tăng 1",
    ("POST", "/users/{user_id}/unlock"): "user: is_active = true, locked_by = NULL; xoá bộ đếm login_attempt của email",
    ("PATCH", "/users/{user_id}"): "Cập nhật user theo trường gửi lên",
    ("POST", "/classes"): "Thêm 1 lớp hành chính",
    ("DELETE", "/classes/{class_id}"): "Xoá lớp hành chính",
    ("POST", "/courses"): "Thêm 1 lớp học phần, created_by = giáo viên gọi API",
    ("PATCH", "/courses/{course_id}"): "Cập nhật lớp học phần theo trường gửi lên",
    ("POST", "/courses/{course_id}/enrollments"): "Thêm 1 ghi danh; course.total_number_student được đếm lại",
    ("DELETE", "/courses/{course_id}/enrollments/{student_id}"): "Xoá ghi danh; course.total_number_student được đếm lại",
    ("POST", "/courses/{course_id}/lessons"): "Thêm 1 buổi học",
    ("PATCH", "/courses/{course_id}/lessons/{lesson_id}"): "Cập nhật buổi học theo trường gửi lên",
    ("DELETE", "/courses/{course_id}/lessons/{lesson_id}"): "Xoá buổi học",
    ("PATCH", "/courses/{course_id}/lessons/reorder"): "Cập nhật thứ tự các buổi học",
    ("POST", "/courses/{course_id}/lessons/{lesson_id}/duplicate"): "Thêm 1 buổi học là bản sao",
    ("POST", "/courses/{course_id}/lessons/{lesson_id}/problems"): "Thêm bản sao bài tập vào buổi học, bài gốc giữ nguyên",
    ("POST", "/courses/{course_id}/lessons/{lesson_id}/problems/new"): "Thêm 1 bài tập kèm testcase trong buổi học",
    ("PATCH", "/courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}"): "Cập nhật bài tập theo trường gửi lên",
    ("DELETE", "/courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}"): "Xoá bài tập khỏi buổi học",
    ("POST", "/problems"): "Thêm 1 bài tập vào bank kèm testcase",
    ("PATCH", "/problems/{problem_id}"): "Cập nhật bài bank theo trường gửi lên",
    ("DELETE", "/problems/{problem_id}"): "Xoá bài tập khỏi bank",
    ("POST", "/problems/import/preview"): "Không ghi dữ liệu (chỉ kiểm tra)",
    ("PATCH", "/submissions/{submission_id}"): "Cập nhật submission.feedback",
}
_P = "/courses/{course_id}/lessons/{lesson_id}/problems/{problem_id}"
DB_EFFECTS.update({
    ("POST", _P + "/submissions"): "Thêm 1 bài nộp, trạng thái pending",
    ("POST", _P + "/testcases"): "Thêm 1 testcase",
    ("PATCH", _P + "/testcases/{testcase_id}"): "Cập nhật testcase",
    ("DELETE", _P + "/testcases/{testcase_id}"): "Xoá testcase",
    ("PATCH", _P + "/testcases/batch"): "Cập nhật is_sample của các testcase được chọn",
    ("POST", _P + "/testcases/upload"): "Thay toàn bộ testcase của bài bằng nội dung file",
    ("POST", _P + "/testcases/preview"): "Không ghi dữ liệu (chỉ kiểm tra)",
})
# Case thành công nhưng không (hoặc chỉ một phần) đổi dữ liệu.
DB_OVERRIDES = [
    (r"Gửi lại nguyên time_limit", "Dữ liệu bài tập giữ nguyên"),
    (r"GV01 sửa họ tên SV", "Cập nhật user.full_name; role_id gửi kèm bị bỏ qua, giữ nguyên = 3"),
    (r"Feedback chỉ có khoảng trắng", "submission.feedback = NULL"),
    (r"Nhân bản buổi A", "Thêm 1 buổi học kèm bản sao các bài tập và testcase"),
    (r"body rỗng|gửi null bị bỏ qua|không sửa được created_by|Lịch gửi qua PATCH", "Dữ liệu tương ứng giữ nguyên"),
    (r"Mở khoá tài khoản đang hoạt động", "user giữ nguyên is_active = true"),
    (r"GV01 khoá lại lần nữa", "Giữ nguyên trạng thái khoá và người khoá, token_version không tăng thêm"),
    (r"Admin khoá lại tài khoản", "locked_by chuyển sang Admin, token_version không tăng thêm"),
    (r"Tạo buổi học B kèm bài", "Thêm 1 buổi học kèm bản sao bài tập"),
]


def load_requests():
    """Request theo đúng thứ tự Postman chạy: folder rồi `order`."""
    def order_of(path):
        return yaml.safe_load((path / ".resources" / "definition.yaml").read_text("utf-8")).get("order", 0)

    folders = sorted((p for p in COLLECTION.iterdir() if p.is_dir() and p.name != ".resources"), key=order_of)
    result = []
    for folder in folders:
        items = [(yaml.safe_load(f.read_text("utf-8")), f) for f in folder.glob("*.request.yaml")]
        for data, file in sorted(items, key=lambda x: x[0]["order"]):
            data["name"] = data.get("name") or file.name.removesuffix(".request.yaml")
            data["folder"] = folder.name
            result.append(data)
    return result


def load_run():
    """Mỗi request trong log: tên, method, đường dẫn đã thay biến, status, danh sách assertion."""
    text = (HERE / "data" / "run-console.txt").read_text("utf-8")
    runs = []
    for block in re.split(r"^Sub-folder ", text, flags=re.M)[1:]:
        lines = block.splitlines()
        hit = next((m for m in (re.match(r"  (GET|POST|PUT|PATCH|DELETE) https?://[^/]+(\S*) \[(.+?), ", x)
                                for x in lines) if m), None)
        checks = [(m[1] == "Pass", m[2]) for m in (re.match(r"  (\S+)  (.+)", x) for x in lines[1:]) if m
                  and not re.match(r"(GET|POST|PUT|PATCH|DELETE)$", m[1])]
        runs.append({"name": lines[0].strip(), "method": hit and hit[1], "path": hit and hit[2],
                     "status": hit and hit[3], "checks": checks})
    return runs


class Routes:
    def __init__(self):
        spec = json.loads((HERE / "data" / "openapi.json").read_text("utf-8"))
        self.items = []
        for path, methods in spec["paths"].items():
            for method, op in methods.items():
                name = re.sub(r"\s+Route$", "", op["summary"]).replace(" ", "")
                self.items.append((method.upper(), path, name))

    def match(self, method, path):
        path = path.split("?")[0]
        found = [r for r in self.items if r[0] == method
                 and re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", r[1]), path)]
        if not found:
            raise SystemExit(f"Không khớp route: {method} {path}")
        return min(found, key=lambda r: r[1].count("{"))


# --------------------------------------------------------- dựng nội dung case

def is_helper(req):
    return req["folder"].startswith("00") or "(chuẩn bị)" in req["name"] or "(dọn dẹp)" in req["name"]


def fill(text):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: STATIC.get(m[1], m[0]), text)


def mask(value, key=""):
    if isinstance(value, dict):
        return {k: mask(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v, key) for v in value]
    if isinstance(value, str) and re.search(r"password|token", key, re.I) and "{{" not in value:
        return "********"
    return value


def odd_testcase(tc):
    """Testcase khác dạng chuẩn {input: [int, int], expected_output: int} của bộ dữ liệu mẫu."""
    def is_int(x):
        return isinstance(x, int) and not isinstance(x, bool)
    given = tc.get("input") if isinstance(tc, dict) else None
    return not (isinstance(given, list) and len(given) == 2 and all(map(is_int, given))
                and is_int(tc.get("expected_output")))


def shorten(value, key=""):
    if isinstance(value, dict):
        return {k: shorten(v, k) for k, v in value.items()}
    if key == "testcases" and isinstance(value, list) and len(value) > 3:
        # Giữ lại testcase bất thường để thấy dữ liệu gây lỗi
        kept = value[:2] + [x for x in value[2:] if odd_testcase(x)][:3]
        samples = sum(bool(x.get("is_sample")) for x in value)
        return kept + [f"... (tổng {len(value)} testcase: {samples} mẫu, {len(value) - samples} ẩn)"]
    if isinstance(value, list) and len(value) > 3 and isinstance(value[0], (dict, str)):
        return value[:2] + [f"... (tổng {len(value)} phần tử)"]
    if isinstance(value, str) and len(value) > 300:
        return value[:80] + f"... (tổng {len(value)} ký tự)"
    return value


def dump(value):
    """JSON thụt dòng, nhưng gộp mỗi testcase/tham số trên một dòng cho dễ đọc."""
    if isinstance(value, dict):
        rows = []
        for k, v in value.items():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                inner = ",\n".join("    " + json.dumps(x, ensure_ascii=False) for x in v)
                rows.append(f'  "{k}": [\n{inner}\n  ]')
            else:
                rows.append(f'  "{k}": {json.dumps(v, ensure_ascii=False)}')
        return "{\n" + ",\n".join(rows) + "\n}"
    return json.dumps(value, ensure_ascii=False)


def parse_body(req):
    """Trả về (đối tượng JSON đã che mật khẩu hoặc None, chuỗi hiển thị)."""
    body = req.get("body") or {}
    content = body.get("content")
    if body.get("type") == "formdata":
        parts = [f"{x['key']}: {Path(x['src']).name if x.get('src') else x.get('value')}" for x in content]
        return None, "form-data\n" + "\n".join(parts)
    if not content:
        return None, ""
    # Biến Postman nằm ngoài dấu nháy (vd: số) phải bọc lại mới parse được JSON
    quoted = re.sub(r'"(?:\\.|[^"\\])*"|\{\{(\w+)\}\}',
                    lambda m: f'"@@{m[1]}@@"' if m[1] else m[0], content)
    data = mask(json.loads(fill(quoted)))
    text = re.sub(r'"@@(\w+)@@"', r"{{\1}}", dump(shorten(data)))
    return data, text


def error_code(name):
    m = re.match(r"\[\d{3}\s+([A-Z_]+)\]", name)
    return m[1] if m else ""


def classify(req, status):
    """(nhóm, item) của một test case."""
    name, code = req["name"], error_code(req["name"])
    if status in (400, 422):
        field = next((f for rx, f in FIELD_RULES if re.search(rx, name)), None)
        if not field:
            raise SystemExit(f"Chưa có Item cho: {name}")
        return "Validate", field
    if code == "INVALID_CREDENTIALS" or code == "WRONG_PASSWORD":
        return "Chức năng", "Sai thông tin đăng nhập" if code == "INVALID_CREDENTIALS" else "Sai mật khẩu hiện tại"
    if code == "SUBMISSION_CLOSED":
        return "Chức năng", "Hạn nộp bài"
    if code == "ACCOUNT_LOCKED":
        return "Phân quyền", "Tài khoản bị khoá"
    if status == 401:
        return "Phân quyền", "Xác thực"
    if status == 403:
        return "Phân quyền", "Quyền truy cập"
    if status == 404 and re.search(r"ngoài phạm vi|(Teacher|SV) khác", name):
        return "Phân quyền", "Phạm vi dữ liệu"
    if status == 404:
        return "Chức năng", "Dữ liệu không tồn tại"
    if status == 409:
        return "Chức năng", "Xung đột dữ liệu"
    if status == 429:
        return "Chức năng", "Giới hạn đăng nhập sai"
    if set(re.findall(r"[?&](\w+)=", req["url"])) - {"format"} or set(req.get("queryParams") or {}) - {"format"}:
        return "Chức năng", "Lọc và phân trang"
    return "Chức năng", "Luồng thành công"


def precondition(req, path_tpl):
    steps = []
    auth = req["auth"]
    if auth["type"] == "noauth":
        steps.append("Không gửi access token" if path_tpl == "/users/me" else "Không cần access token")
    else:
        token = str((auth.get("credentials") or {}).get("token", ""))
        var = re.fullmatch(r"\{\{(\w+)\}\}", token)
        if "Token cũ của SV" in req["name"]:
            steps.append("Dùng access token của SV cấp trước khi đặt lại mật khẩu")
        else:
            steps.append(ROLES[var[1]] if var else "Gửi access token không hợp lệ")
    blob = req["url"] + str(req.get("body") or "")
    used = re.findall(r"\{\{(\w+)\}\}", blob)
    for prefix, desc in (("PM-", "Có lớp học phần PM do GV01 tạo"), ("PB-", "Có lớp học phần PB do GV01 tạo"),
                         ("PT-", "Có lớp học phần PT do GV01 tạo")):
        if f"/courses/{prefix}{{{{run}}}}" in req["url"]:
            steps.append(desc)
    needs = [v for v in dict.fromkeys(used) if v in DATA_NEEDS]
    if req["name"].endswith("đã xoá"):  # đối tượng cuối trong URL không còn nữa
        needs = needs[:-1]
    steps += [DATA_NEEDS[v] for v in needs]
    bare = re.sub(r"^\[[^\]]*\]\s*(\(kiểm tra\)\s*)?", "", req["name"])
    steps += [text for rx, text in STATE_RULES if re.search(rx, bare)]
    return "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))


def params_text(tpl, actual, headers):
    path, _, query = actual.partition("?")
    lines = [f"{k[1:-1]}: {v}" for k, v in zip(tpl.split("/"), path.split("/")) if k.startswith("{")]
    lines += [f"?{q.replace('%20', ' ')}" for q in query.split("&") if q]
    if headers.get("Cookie"):
        lines.append("Cookie: " + headers["Cookie"])
    return "\n".join(lines)


def test_data(item, group, body, body_text, query, raw_password, params):
    if group != "Validate":
        return ""
    if item == "file":
        return body_text.replace("form-data\n", "")
    if item in query:
        return f"{item} = {query[item]}"
    if item == "testcase_id":
        return next(x for x in params.split("\n") if x.startswith("testcase_id"))
    if item == "tags" and "tag" in query:
        return f"tag = {query['tag']}"
    if body is None:
        return ""
    if item == "class_id":  # server ghép từ 3 trường này
        return "\n".join(f'"{k}": {json.dumps(v, ensure_ascii=False)}' for k, v in body.items())
    if item == "expected_output" and "testcases" in body:
        item = "testcases"
    if item not in body:
        return f'Không gửi "{item}"'
    text = json.dumps(shorten(body[item], item), ensure_ascii=False)
    if item == "new_password" and raw_password and body[item] == "********":
        text += " (trùng current_password)" if body["current_password"] == body[item] else f" ({len(raw_password)} ký tự)"
    if item == "confirm_password":
        text += " (khác new_password)"
    pair = {"start_date": "end_date", "new_start_date": "new_end_date", "end_datetime": "start_datetime"}.get(item)
    if pair in body:
        text += f'\n"{pair}": {json.dumps(body[pair])}'
    return f'"{item}": ' + re.sub(r'"@@(\w+)@@"', r"{{\1}}", text)


def login_db(name, status):
    """Bộ đếm đăng nhập sai (login_throttle.py): mỗi lượt sai đều được lưu."""
    if status == 200:
        return "Xoá bộ đếm login_attempt của email"
    if status == 422:
        return ""
    if "khi đang bị chặn" in name:
        return "login_attempt giữ nguyên (không tính thêm lượt)"
    if status == 429:
        return "login_attempt: failed_count = 5, đặt locked_until"
    return "login_attempt: failed_count tăng 1"


def expected_db(method, tpl, name, status):
    if tpl == "/auth/login":
        return login_db(name, status)
    if status >= 300:
        return ""
    for rx, text in DB_OVERRIDES:
        if re.search(rx, name):
            return text
    return DB_EFFECTS.get((method, tpl), "")


def norm(text):
    """Tên file không chứa được / : \" nên chỉ so chữ và số."""
    return re.sub(r"\W+", "", text)


def build_cases():
    requests, runs, routes = load_requests(), load_run(), Routes()
    if len(requests) != len(runs):
        print(f"CẢNH BÁO: {len(requests)} request nhưng log có {len(runs)}", file=sys.stderr)
    apis = OrderedDict()
    helpers = 0
    for i, req in enumerate(requests):
        run = runs[i] if i < len(runs) else None
        if run and norm(run["name"]) != norm(req["name"]):
            raise SystemExit(f"Lệch thứ tự log: {req['name']} <> {run['name']}")
        if is_helper(req):
            helpers += 1
            continue
        name = run["name"] if run else req["name"]
        status = int(re.match(r"\[(\d{3})", name)[1])
        path = run["path"] if run and run["path"] else re.sub(r"\{\{base_url\}\}", "", req["url"])
        route = routes.match(req["method"], path)
        group, item = classify(req, status)
        body, body_text = parse_body(req)
        params = params_text(route[1], path, req.get("headers") or {})
        hit = re.search(r'"new_password": "([^"]*)"', str((req.get("body") or {}).get("content")))
        raw_password = hit[1] if hit else ""
        failed = [c for ok, c in run["checks"] if not ok] if run else []
        if not run or not run["checks"]:
            result, note = "Not run", ""
        elif failed:
            result, note = "Failed", f"Thực tế: {run['status']}\nKhông đạt: " + "; ".join(failed)
        else:
            result, note = "Passed", ""
        checks = [c for _, c in run["checks"] if not c.startswith("Status ")] if run else []
        query = {k: str(v) for k, v in (req.get("queryParams") or {}).items()}
        apis.setdefault(route, []).append({
            "group": group, "item": item,
            "name": re.sub(r"^\[[^\]]*\]\s*(\(kiểm tra\)\s*)?", "", name),
            "pre": precondition(req, route[1]),
            "data": test_data(item, group, body, body_text, query, raw_password, params),
            "params": params, "body": body_text,
            "status": HTTP.get(status, str(status)),
            "expect": "\n".join("- " + c for c in checks),
            "db": expected_db(route[0], route[1], name, status),
            "result": result, "exec": "Automation", "note": note,
        })
    missing = [r for r in routes.items if r not in apis]
    return apis, missing, helpers


HTTP = {200: "200 OK", 201: "201 Created", 202: "202 Accepted", 204: "204 No Content", 400: "400 Bad Request",
        401: "401 Unauthorized", 403: "403 Forbidden", 404: "404 Not Found", 409: "409 Conflict",
        422: "422 Unprocessable Entity", 429: "429 Too Many Requests"}

# ------------------------------------------------------------------ ghi Excel

FONT = "Times New Roman"
GREEN, REPORT_GREEN = PatternFill("solid", fgColor="D9EAD3"), PatternFill("solid", fgColor="C6E0C4")
ORANGE, INPUT = PatternFill("solid", fgColor="FFF2CC"), PatternFill("solid", fgColor="FFFF00")
YELLOW, TAN = PatternFill("solid", fgColor="EAE4BC"), PatternFill("solid", fgColor="E6D5BC")
_s = Side(style="thin", color="000000")
BORDER = Border(left=_s, right=_s, top=_s, bottom=_s)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


def put(ws, ref, value=None, bold=False, fill=None, align=LEFT, border=True, color="000000", size=11, underline=None):
    cell = ws[ref]
    if value is not None:
        cell.value = value
        if isinstance(value, str) and not value.startswith("=") and value[:1] in "+-@":
            cell.data_type = "s"
    cell.font = Font(name=FONT, size=size, bold=bold, color=color, underline=underline)
    cell.alignment = align
    if fill:
        cell.fill = fill
    if border:
        cell.border = BORDER
    return cell


def merged(ws, area, value, **kw):
    for row in ws[area]:
        for c in row:
            put(ws, c.coordinate, **{**kw, "value": None})
    ws.merge_cells(area)
    put(ws, area.split(":")[0], value, **kw)


def lines_needed(text, width):
    return sum(max(1, -(-len(x) // max(1, int(width * 1.05)))) for x in str(text).split("\n")) if text else 1


COLS = [("ID", 9), ("Item", 19), ("Testcase Name", 32), ("Precondition Test Case", 34), ("Test data", 28),
        ("params", 26), ("body", 46), ("Status code", 16), ("Body", 40), ("Expected Database", 28),
        ("Result", 11), ("Execution", 13), ("Note", 28)]
KEYS = ["id", "item", "name", "pre", "data", "params", "body", "status", "expect", "db", "result", "exec", "note"]
FIRST = 15


def write_api(ws, route, cases):
    method, path, name = route
    for i, (_, w) in enumerate(COLS, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    order = [c for g in GROUPS for c in cases if c["group"] == g]
    last = FIRST - 1 + len(order) + len({c["group"] for c in order})

    for r, (label, value) in enumerate([("Project Name", f"='{REPORT}'!$M$1"), ("API Name", f"{name}  -  {method} {path}"),
                                        ("Owner", f"=IF('{REPORT}'!$M$2=\"\",\"\",'{REPORT}'!$M$2)")], 1):
        put(ws, f"A{r}", label, bold=True, fill=GREEN)
        merged(ws, f"B{r}:F{r}", value)
    link = put(ws, "H1", "← Về Report bug", border=False, color="0000FF", underline="single")
    link.hyperlink = f"#'{REPORT}'!A1"
    ws.row_dimensions[1].height = ws.row_dimensions[2].height = ws.row_dimensions[3].height = 30

    res, exe, ids = f"$K${FIRST}:$K${last}", f"$L${FIRST}:$L${last}", f"$A${FIRST}:$A${last}"
    stats = [("PASSED", f'=COUNTIF({res},"Passed")'), ("FAILED", f'=COUNTIF({res},"Failed")'),
             ("PENDING", f'=COUNTIF({res},"Blocked")'), ("NOT RUN", f'=COUNTIF({res},"Not run")'),
             ("AUTOMATION", f'=COUNTIF({exe},"Automation")'), ("MANUAL", f'=COUNTIF({exe},"Manual")'),
             ("Number of Testcase", f'=COUNTIF({ids},"ID-*")')]
    for r, (label, formula) in enumerate(stats, 5):
        merged(ws, f"A{r}:B{r}", label, bold=True, fill=GREEN)
        put(ws, f"C{r}", formula, align=CENTER)

    head = dict(bold=True, fill=GREEN, align=CENTER)
    for i, (label, _) in enumerate(COLS, 1):
        L = get_column_letter(i)
        if L in "FGHI":
            put(ws, f"{L}14", label, **head)
        else:
            merged(ws, f"{L}13:{L}14", label, **head)
    merged(ws, "F13:G13", "Request", **head)
    merged(ws, "H13:I13", "Expected Response", **head)

    row, number = FIRST, 0
    for group in GROUPS:
        members = [c for c in order if c["group"] == group]
        if not members:
            continue
        seen = list(dict.fromkeys(c["item"] for c in members))
        members.sort(key=lambda c: seen.index(c["item"]))
        for i in range(1, 14):
            put(ws, f"{get_column_letter(i)}{row}", group if i == 1 else None, bold=True, fill=ORANGE,
                align=Alignment(horizontal="left", vertical="center"))
        row, previous = row + 1, None
        for case in members:
            number += 1
            case = {**case, "id": f"ID-{number:03d}"}
            for i, key in enumerate(KEYS, 1):
                gray = key == "item" and case["item"] == previous
                put(ws, f"{get_column_letter(i)}{row}", case[key] or None, color="999999" if gray else "000000",
                    align=CENTER if key in ("id", "result", "exec") else LEFT)
            previous = case["item"]
            need = max(lines_needed(case[k], COLS[i][1]) for i, k in enumerate(KEYS))
            ws.row_dimensions[row].height = min(409, max(48, need * 15 + 8))
            ws.row_dimensions[row].outlineLevel = 1
            row += 1
    assert row - 1 == last

    for area, options in ((res, "Passed,Failed,Blocked,Not run"), (exe, "Automation,Manual,N/A")):
        dv = DataValidation(type="list", formula1=f'"{options}"', allow_blank=True)
        ws.add_data_validation(dv)
        dv.add(area.replace("$", ""))
    color_results(ws, res.replace("$", ""))
    ws.sheet_properties.outlinePr.summaryBelow = False
    ws.freeze_panes = f"D{FIRST}"
    page_setup(ws, "13:14")
    return last


def color_results(ws, area):
    for word, color in (("Passed", "006100"), ("Failed", "C00000"), ("Blocked", "9C5700")):
        ws.conditional_formatting.add(area, CellIsRule(operator="equal", formula=[f'"{word}"'], font=Font(color=color, bold=word == "Failed")))


def page_setup(ws, titles):
    ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 9
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = titles


def write_report(ws, sheets, missing, helpers):
    for L, w in zip("ABCDEFGHIJKLMN", (6, 62, 28, 11, 10, 10, 10, 10, 13, 10, 8, 15, 14, 30)):
        ws.column_dimensions[L].width = w
    put(ws, "A1", "TEST REPORT", bold=True, border=False, size=14, align=Alignment(vertical="center"))
    for r, label, value in ((1, "Project Name", PROJECT_NAME), (2, "Owner", OWNER or None)):
        put(ws, f"L{r}", label, bold=True, fill=REPORT_GREEN)
        merged(ws, f"M{r}:N{r}", value, fill=INPUT)
        ws.row_dimensions[r].height = 24
    head = dict(bold=True, fill=REPORT_GREEN, align=CENTER)
    for L, label in (("A", "No."), ("B", "Sheet name"), ("C", "API name"), ("D", "Total Testcase"),
                     ("L", "Status Testing"), ("M", "Progress"), ("N", "Remarks")):
        merged(ws, f"{L}3:{L}4", label, **head)
    merged(ws, "E3:H3", "Result", **head)
    merged(ws, "I3:K3", "Execution", **head)
    for L, label in zip("EFGHIJK", ("Passed", "Failed", "Blocked", "Not run", "Automation", "Manual", "N/A")):
        put(ws, f"{L}4", label, **head)
    ws.row_dimensions[3].height = ws.row_dimensions[4].height = 22

    for i, (title, (method, path, name), last) in enumerate(sheets, 1):
        r, q = i + 4, f"'{title}'"
        put(ws, f"A{r}", i, align=CENTER)
        cell = put(ws, f"B{r}", f"[API{i:03d}] {method} {path}", color="0000FF", underline="single")
        cell.hyperlink = f"#{q}!A1"
        put(ws, f"C{r}", name)
        for L, ref in zip("DEFGHIJ", ("C11", "C5", "C6", "C7", "C8", "C9", "C10")):
            put(ws, f"{L}{r}", f"={q}!{ref}", align=CENTER)
        put(ws, f"K{r}", f'=COUNTIF({q}!$L${FIRST}:$L${last},"N/A")', align=CENTER)
        put(ws, f"L{r}", f'=IF(H{r}=D{r},"Pending",IF(H{r}>0,"In progress","Test Done"))', align=CENTER)
        put(ws, f"M{r}", f"=IF(D{r}=0,0,E{r}/D{r})", align=CENTER).number_format = "0%"
        put(ws, f"N{r}")
        ws.row_dimensions[r].height = 15 * lines_needed(path, 48) + 9
    end, t = len(sheets) + 4, len(sheets) + 5
    for L in "ABCDEFGHIJKLMN":
        put(ws, f"{L}{t}", bold=True, align=CENTER, fill=YELLOW if L in "EFGH" else TAN if L in "IJK" else None)
        if L in "DEFGHIJK":
            ws[f"{L}{t}"] = f"=SUM({L}5:{L}{end})"
    ws[f"C{t}"] = "Total"
    ws[f"M{t}"] = f"=IF(D{t}=0,0,E{t}/D{t})"
    ws[f"M{t}"].number_format = "0%"
    ws.row_dimensions[t].height = 24

    when = (HERE / "data" / "run-started-at.txt").read_text("utf-8").strip().replace("T", " ")
    notes = [
        "GHI CHÚ",
        f"• Kết quả lấy từ lần chạy toàn bộ collection \"LeetCode UTC2 API\" bằng Postman CLI trên môi trường local, bắt đầu lúc {when}.",
        f"• Không tính {helpers} request chỉ dùng để chuẩn bị (đăng nhập, tạo dữ liệu) hoặc dọn dẹp dữ liệu.",
        "• Progress = Passed / Total Testcase. Sửa cột Result, Execution ở từng sheet thì bảng này tự cập nhật. Điền Owner ở ô vàng M2.",
        "• {{...}} trong body là biến Postman, có giá trị khi chạy; mật khẩu trong body được che bằng ********.",
        "• Expected Database là kết quả mong đợi theo tài liệu và mã nguồn. Collection chỉ kiểm tra qua API, không truy vấn trực tiếp database.",
        "• Chưa kiểm thử kết quả chấm bài thật qua Judge0 (accepted, wrong_answer...); collection chỉ kiểm tra tới trạng thái chờ chấm.",
        f"• {len(missing)} route backend chưa có test case trong Postman: " + ", ".join(f"{m} {p}" for m, p, _ in missing) + ".",
    ]
    for i, text in enumerate(notes):
        r = t + 2 + i
        merged(ws, f"A{r}:N{r}", text, border=False, bold=i == 0)
        ws.row_dimensions[r].height = 15 * lines_needed(text, 215) + 5
    ws.freeze_panes = "D5"
    page_setup(ws, "3:4")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    apis, missing, helpers = build_cases()
    wb = Workbook()
    report = wb.active
    report.title = REPORT
    sheets = []
    for i, (route, cases) in enumerate(apis.items(), 1):
        title = f"API{i:03d} {route[0]} {route[2]}"[:31]
        sheets.append((title, route, write_api(wb.create_sheet(title), route, cases)))
    write_report(report, sheets, missing, helpers)
    wb.save(OUTPUT)
    total = sum(map(len, apis.values()))
    print(f"{OUTPUT}: {len(apis)} API, {total} test case, bỏ {helpers} request phụ trợ, {len(missing)} route chưa có test")


if __name__ == "__main__":
    main()
