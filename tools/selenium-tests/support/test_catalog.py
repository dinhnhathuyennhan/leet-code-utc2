"""Danh mục test case: nguồn dữ liệu cho file báo cáo ``reports/TestReport_<ngày-giờ>.xlsx``.

Mỗi test trong ``tests/`` gắn ``@pytest.mark.tc("<ID>")`` trỏ tới một mục ở đây;
``conftest.py`` dừng ngay khi có test thiếu mã hoặc mã không có trong danh mục.
Khi thêm test mới: thêm mục vào đây trước, rồi gắn marker vào test.

Tiền tố của ID (``TC_AUTH``, ``TC_SV``...) quyết định test case thuộc màn hình nào trong
``SCREENS``; mỗi màn hình là một sheet trong file Excel.
"""

from dataclasses import dataclass

KINDS = ("UI", "Function", "Validate")


@dataclass(frozen=True)
class Screen:
    code: str  # tên sheet, vd "SR_001"
    name: str
    prefix: str  # tiền tố ID test case, vd "TC_AUTH_"


SCREENS: tuple[Screen, ...] = (
    Screen("SR_001", "Đăng nhập, đổi mật khẩu, đăng xuất", "TC_AUTH_"),
    Screen("SR_002", "Phân quyền truy cập", "TC_ACC_"),
    Screen("SR_003", "Sinh viên: lớp học, làm bài, nộp bài", "TC_SV_"),
    Screen("SR_004", "Giảng viên: lớp học phần, bài tập, chấm điểm", "TC_GV_"),
    Screen("SR_005", "Admin: tài khoản, lớp hành chính, ngân hàng đề", "TC_AD_"),
)


@dataclass(frozen=True)
class TestCase:
    id: str
    category: str  # Main Category
    sub_category: str
    kind: str  # Type: một trong KINDS
    title: str  # Test Description
    precondition: str
    steps: tuple[str, ...]
    data: str
    expected: str

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"{self.id}: kind phải là một trong {KINDS}")


ADMIN_PRE = "Có tài khoản admin (E2E_ADMIN_EMAIL). Backend, frontend đang chạy."
STUDENT_PRE = (
    "Admin tạo sẵn qua API: giảng viên, sinh viên lớp CQ.67.CNTT, lớp học phần (vd KTLT217 - Kỹ thuật lập trình), "
    "\"Buổi 1: Biến, kiểu dữ liệu và hàm\" với bài \"Tổng hai số nguyên\" sum_two(a, b) (10 testcase, 3 mẫu)."
)

CASES: tuple[TestCase, ...] = (
    # ─── Đăng nhập / đổi mật khẩu / đăng xuất ───────────────────────────────
    TestCase(
        "TC_AUTH_01", "Đăng nhập", "Đăng nhập thành công", "Function",
        "Đăng nhập thành công bằng tài khoản admin",
        ADMIN_PRE,
        ("Mở /login", "Nhập email và mật khẩu admin", "Bấm Đăng nhập"),
        "Email/mật khẩu admin hợp lệ",
        "Chuyển tới trang /admin; không còn ở /login",
    ),
    TestCase(
        "TC_AUTH_02", "Đăng nhập", "Sai mật khẩu", "Validate",
        "Đăng nhập sai mật khẩu",
        "Sinh viên mới do test tạo",
        ("Mở /login", "Nhập email đúng, mật khẩu sai", "Bấm Đăng nhập"),
        "Mật khẩu: SaiMatKhau@1",
        "Ở lại /login; hiện lỗi \"Email hoặc mật khẩu không đúng\" dưới ô mật khẩu",
    ),
    TestCase(
        "TC_AUTH_03", "Đăng nhập", "Bỏ trống trường bắt buộc", "Validate",
        "Bỏ trống email và mật khẩu",
        "Không",
        ("Mở /login", "Không nhập gì", "Bấm Đăng nhập"),
        "Email và mật khẩu rỗng",
        "Hiện \"Vui lòng nhập Email UTC2\" và \"Vui lòng nhập mật khẩu\"; không gửi yêu cầu đăng nhập",
    ),
    TestCase(
        "TC_AUTH_04", "Đăng nhập", "Định dạng email", "Validate",
        "Email không thuộc tên miền trường",
        "Không",
        ("Mở /login", "Nhập email @gmail.com và mật khẩu bất kỳ", "Bấm Đăng nhập"),
        "abc@gmail.com / Abc@12345",
        "Hiện \"Vui lòng sử dụng Email trường .utc2.edu.vn\"; ở lại /login",
    ),
    TestCase(
        "TC_AUTH_05", "Đổi mật khẩu", "Bắt buộc đổi mật khẩu tạm", "Function",
        "Đăng nhập lần đầu bằng mật khẩu tạm bị buộc đổi mật khẩu",
        "Sinh viên mới, chưa đăng nhập lần nào",
        ("Đăng nhập bằng MSSV làm mật khẩu tạm", "Thử mở /student/classes"),
        "Mật khẩu tạm = MSSV",
        "Bị chuyển tới /change-password; mở trang khác vẫn bị đưa về /change-password",
    ),
    TestCase(
        "TC_AUTH_06", "Đổi mật khẩu", "Xác nhận mật khẩu", "Validate",
        "Xác nhận mật khẩu không khớp",
        "Sinh viên đang ở trang đổi mật khẩu",
        ("Nhập mật khẩu hiện tại", "Nhập mật khẩu mới hợp lệ", "Nhập xác nhận khác", "Bấm Đổi mật khẩu"),
        "Mới: E2eNew@2026, xác nhận: E2eNew@2027",
        "Hiện \"Mật khẩu xác nhận không trùng khớp\"; vẫn ở /change-password",
    ),
    TestCase(
        "TC_AUTH_07", "Đổi mật khẩu", "Độ mạnh mật khẩu", "Validate",
        "Mật khẩu mới quá yếu",
        "Sinh viên đang ở trang đổi mật khẩu",
        ("Nhập mật khẩu hiện tại", "Nhập mật khẩu mới ngắn, không chữ hoa", "Bấm Đổi mật khẩu"),
        "Mới: abc",
        "Hiện \"Mật khẩu mới phải có ít nhất 8 ký tự\"; vẫn ở /change-password",
    ),
    TestCase(
        "TC_AUTH_08", "Đổi mật khẩu", "Mật khẩu hiện tại", "Validate",
        "Nhập sai mật khẩu hiện tại",
        "Sinh viên đang ở trang đổi mật khẩu",
        ("Nhập sai mật khẩu hiện tại", "Nhập mật khẩu mới hợp lệ 2 lần", "Bấm Đổi mật khẩu"),
        "Hiện tại: SaiMatKhau@1",
        "Hiện \"Mật khẩu hiện tại không chính xác\"; vẫn ở /change-password",
    ),
    TestCase(
        "TC_AUTH_09", "Đổi mật khẩu", "Đổi mật khẩu thành công", "Function",
        "Đổi mật khẩu thành công rồi đăng nhập lại bằng mật khẩu mới",
        "Sinh viên mới, chưa đăng nhập lần nào",
        ("Đăng nhập bằng mật khẩu tạm", "Đổi sang mật khẩu mới", "Đăng xuất", "Đăng nhập bằng mật khẩu mới"),
        "Mới: E2eNew@2026",
        "Báo \"Đổi mật khẩu thành công!\", vào /student; đăng nhập lại bằng mật khẩu mới thành công; mật khẩu tạm không dùng được nữa",
    ),
    TestCase(
        "TC_AUTH_10", "Đăng xuất", "Thu hồi phiên", "Function",
        "Đăng xuất rồi truy cập lại trang cần đăng nhập",
        "Sinh viên đã kích hoạt tài khoản",
        ("Đăng nhập", "Bấm Đăng xuất", "Mở /student/classes"),
        "",
        "Về /login sau khi đăng xuất; mở trang sinh viên bị chuyển về /login",
    ),
    TestCase(
        "TC_AUTH_11", "Đăng nhập", "Tài khoản bị khoá", "Function",
        "Tài khoản bị khoá không đăng nhập được",
        "Sinh viên đã kích hoạt, bị admin khoá qua API",
        ("Mở /login", "Nhập đúng email và mật khẩu", "Bấm Đăng nhập"),
        "",
        "Hiện cảnh báo \"Tài khoản đã bị khoá\"; ở lại /login",
    ),
    TestCase(
        "TC_AUTH_12", "Đăng nhập", "Giới hạn số lần sai", "Function",
        "Chặn đăng nhập sau nhiều lần sai mật khẩu",
        "Sinh viên mới; LOGIN_MAX_FAILED_ATTEMPTS = 5 (mặc định)",
        ("Đăng nhập sai mật khẩu 5 lần", "Đăng nhập lần nữa bằng mật khẩu ĐÚNG"),
        "Mật khẩu sai: SaiMatKhau@1",
        "Hiện \"Bạn đã đăng nhập sai quá nhiều lần\"; kể cả mật khẩu đúng cũng bị chặn",
    ),
    # ─── Phân quyền ──────────────────────────────────────────────────────────
    TestCase(
        "TC_ACC_01", "Phân quyền", "Chưa đăng nhập", "Function",
        "Chưa đăng nhập không vào được trang dashboard",
        "Trình duyệt chưa đăng nhập",
        ("Mở /student/classes", "Mở /teacher/courses", "Mở /admin/accounts"),
        "",
        "Cả ba trang đều chuyển về /login",
    ),
    TestCase(
        "TC_ACC_02", "Phân quyền", "Vai trò sinh viên", "Function",
        "Sinh viên không vào được trang admin và giảng viên",
        "Sinh viên đã kích hoạt",
        ("Đăng nhập sinh viên", "Mở /admin/accounts", "Mở /teacher/courses"),
        "",
        "Hiện màn hình 403 \"Bạn không có quyền truy cập trang này.\"",
    ),
    TestCase(
        "TC_ACC_03", "Phân quyền", "Vai trò giảng viên", "Function",
        "Giảng viên không vào được trang admin và sinh viên",
        "Giảng viên đã kích hoạt",
        ("Đăng nhập giảng viên", "Mở /admin/accounts", "Mở /student/classes"),
        "",
        "Hiện màn hình 403",
    ),
    TestCase(
        "TC_ACC_04", "Phân quyền", "Dữ liệu của người khác", "Function",
        "Sinh viên không xem được bài nộp của sinh viên khác",
        STUDENT_PRE + " Sinh viên A đã nộp bài.",
        ("Đăng nhập sinh viên B", "Mở /student/submissions/<id bài của A>"),
        "",
        "Hiện thông báo lỗi; không hiện mã nguồn của sinh viên A",
    ),
    # ─── Sinh viên ───────────────────────────────────────────────────────────
    TestCase(
        "TC_SV_01", "Lớp học", "Danh sách lớp và bài", "UI",
        "Xem lớp học phần đã ghi danh và danh sách bài",
        STUDENT_PRE,
        ("Đăng nhập sinh viên", "Mở Lớp học", "Chọn lớp vừa ghi danh"),
        "",
        "Thấy tên lớp; trong lớp thấy bài \"Tổng hai số nguyên\"",
    ),
    TestCase(
        "TC_SV_02", "Bài tập", "Xem đề bài", "UI",
        "Mở bài tập xem đề và mã khởi tạo",
        STUDENT_PRE,
        ("Đăng nhập sinh viên", "Mở bài \"Tổng hai số nguyên\""),
        "",
        "Thấy mô tả \"Viết hàm sum_two(a, b) trả về tổng a + b.\", mục \"Testcase mẫu\"; editor có sẵn \"def sum_two\"",
    ),
    TestCase(
        "TC_SV_03", "Bài tập", "Chạy thử", "Function",
        "Chạy thử code với testcase mẫu",
        STUDENT_PRE + " Judge0 đang chạy.",
        ("Mở bài sum_two", "Nhập code đúng", "Bấm Chạy thử"),
        "def sum_two(a, b): return a + b",
        "Hiện \"3/3 testcase mẫu đạt\"; không tạo bài nộp",
    ),
    TestCase(
        "TC_SV_04", "Nộp bài", "Sai kết quả", "Function",
        "Nộp bài sai kết quả",
        STUDENT_PRE + " Judge0 đang chạy.",
        ("Mở bài sum_two", "Nhập code sai", "Bấm Nộp bài", "Chờ chấm"),
        "return a - b",
        "Kết quả \"Sai kết quả\", không đạt 10/10",
    ),
    TestCase(
        "TC_SV_05", "Nộp bài", "Lỗi biên dịch", "Function",
        "Nộp bài lỗi cú pháp",
        STUDENT_PRE + " Judge0 đang chạy.",
        ("Mở bài sum_two", "Nhập code thiếu dấu ':'", "Bấm Nộp bài", "Chờ chấm"),
        "def sum_two(a, b)",
        "Kết quả \"Lỗi biên dịch\"",
    ),
    TestCase(
        "TC_SV_06", "Nộp bài", "Đạt", "Function",
        "Nộp bài đúng đạt điểm tối đa",
        STUDENT_PRE + " Judge0 đang chạy.",
        ("Mở bài sum_two", "Nhập code đúng", "Bấm Nộp bài", "Chờ chấm"),
        "return a + b",
        "Kết quả \"Đạt\", qua 10/10 testcase",
    ),
    TestCase(
        "TC_SV_07", "Lịch sử nộp bài", "Trạng thái bài nộp", "UI",
        "Lịch sử nộp bài hiển thị đúng trạng thái",
        STUDENT_PRE + " Sinh viên đã nộp 1 bài sai và 1 bài đúng (qua API).",
        ("Đăng nhập sinh viên", "Mở Lịch sử nộp bài"),
        "",
        "Có 2 dòng của bài sum_two với trạng thái \"Sai kết quả\" và \"Đạt\"",
    ),
    TestCase(
        "TC_SV_08", "Nộp bài", "Ngôn ngữ C++", "Function",
        "Nộp bài bằng C++ đạt điểm tối đa",
        STUDENT_PRE + " Judge0 đang chạy.",
        ("Mở bài \"Tổng hai số nguyên\"", "Chọn ngôn ngữ C++ (editor nạp mã khởi tạo class Solution)", "Nhập lời giải", "Bấm Nộp bài"),
        "class Solution { public: int sum_two(int a, int b) { return a + b; } };",
        "Kết quả \"Đạt\", qua 10/10 testcase; bài nộp lưu ngôn ngữ cpp",
    ),
    TestCase(
        "TC_SV_09", "Nộp bài", "Ngôn ngữ Java", "Function",
        "Nộp bài bằng Java đạt điểm tối đa",
        STUDENT_PRE + " Judge0 đang chạy.",
        ("Mở bài \"Tổng hai số nguyên\"", "Chọn ngôn ngữ Java", "Nhập lời giải", "Bấm Nộp bài"),
        "class Solution { public int sum_two(int a, int b) { return a + b; } }",
        "Kết quả \"Đạt\", qua 10/10 testcase; bài nộp lưu ngôn ngữ java",
    ),
    TestCase(
        "TC_SV_10", "Nộp bài", "Ngôn ngữ JavaScript", "Function",
        "Nộp bài bằng JavaScript đạt điểm tối đa",
        STUDENT_PRE + " Judge0 đang chạy.",
        ("Mở bài \"Tổng hai số nguyên\"", "Chọn ngôn ngữ JavaScript", "Nhập lời giải", "Bấm Nộp bài"),
        "var sum_two = function(a, b) { return a + b; };",
        "Kết quả \"Đạt\", qua 10/10 testcase; bài nộp lưu ngôn ngữ javascript",
    ),
    TestCase(
        "TC_SV_11", "Nộp bài", "Ngôn ngữ C", "Function",
        "Nộp bài bằng C đạt điểm tối đa",
        STUDENT_PRE + " Judge0 đang chạy.",
        ("Mở bài \"Tổng hai số nguyên\"", "Chọn ngôn ngữ C", "Nhập lời giải", "Bấm Nộp bài"),
        "int sum_two(int a, int b) { return a + b; }",
        "Kết quả \"Đạt\", qua 10/10 testcase; bài nộp lưu ngôn ngữ c",
    ),
    TestCase(
        "TC_SV_12", "Tổng quan", "Thống kê và lớp đang học", "UI",
        "Trang tổng quan hiện số lớp, tiến độ làm bài và lớp đã ghi danh",
        STUDENT_PRE + " Buổi 1 có thêm bài \"Kiểm tra số nguyên tố\" (2 bài). Sinh viên chưa nộp bài nào.",
        ("Đăng nhập sinh viên", "Mở Tổng quan", "Tìm lớp theo mã lớp học phần"),
        "Mã lớp học phần của lớp đã ghi danh",
        "\"Lớp đang ký\" = 1; \"Bài hoàn thành\" = 0/2; thẻ lớp hiện tên lớp và dẫn tới trang lớp",
    ),
    TestCase(
        "TC_SV_13", "Bài tập", "Danh sách và tìm kiếm", "Function",
        "Trang Bài tập liệt kê bài của mọi lớp và tìm được theo tên bài",
        STUDENT_PRE + " Buổi 1 có thêm bài \"Kiểm tra số nguyên tố\".",
        ("Mở Bài tập", "Gõ \"nguyên tố\" vào ô tìm kiếm", "Gõ \"quy hoạch động\""),
        "\"nguyên tố\"; \"quy hoạch động\"",
        "Ban đầu có cả 2 bài; tìm \"nguyên tố\" chỉ còn bài Kiểm tra số nguyên tố; "
        "tìm \"quy hoạch động\" báo \"Không tìm thấy bài tập\"",
    ),
    TestCase(
        "TC_SV_14", "Nộp bài", "Hết hạn nộp", "Validate",
        "Không nộp được bài sau hạn nộp",
        STUDENT_PRE + " Giảng viên đã dời buổi học sang tuần trước (hạn nộp là hôm qua).",
        ("Mở bài \"Tổng hai số nguyên\"", "Nhập code đúng", "Bấm Nộp bài"),
        "def sum_two(a, b): return a + b",
        "Báo \"Bài tập đã hết hạn nộp\"; không có bài nộp nào được tạo",
    ),
    # ─── Giảng viên ──────────────────────────────────────────────────────────
    TestCase(
        "TC_GV_01", "Lớp học phần", "Tạo lớp", "Function",
        "Tạo lớp học phần",
        "Giảng viên đã kích hoạt",
        ("Mở Lớp học phần", "Bấm Tạo khóa học", "Nhập mã, tên, học kỳ, ngày bắt đầu/kết thúc", "Bấm Tạo khóa học"),
        "Mã KTLT217, \"Kỹ thuật lập trình - Nhóm 07\", HK1 2026-2027, 60 ngày (mã, nhóm chọn ngẫu nhiên, chưa có trong hệ thống)",
        "Báo \"Đã tạo khóa học.\"; lớp xuất hiện trong danh sách và mở được trang chi tiết",
    ),
    TestCase(
        "TC_GV_02", "Lớp học phần", "Ngày bắt đầu/kết thúc", "Validate",
        "Tạo lớp học phần với ngày kết thúc trước ngày bắt đầu",
        "Giảng viên đã kích hoạt",
        ("Mở hộp thoại Tạo khóa học", "Nhập ngày kết thúc sớm hơn ngày bắt đầu", "Bấm Tạo khóa học"),
        "Lớp \"Nhập môn lập trình - Nhóm 03\"; bắt đầu hôm nay, kết thúc hôm qua",
        "Hiện \"Ngày kết thúc phải sau ngày bắt đầu.\"; lớp không được tạo",
    ),
    TestCase(
        "TC_GV_03", "Lớp học phần", "Thêm sinh viên", "Function",
        "Thêm sinh viên vào lớp theo MSSV",
        "Giảng viên có lớp học phần; có sinh viên chưa ghi danh",
        ("Mở lớp", "Tab Sinh viên", "Thêm sinh viên → Nhập MSSV", "Bấm Thêm"),
        "MSSV 6751071xxx (sinh viên lớp CQ.67.CNTT)",
        "Báo đã thêm; sinh viên xuất hiện trong danh sách lớp",
    ),
    TestCase(
        "TC_GV_04", "Buổi học", "Tạo buổi học", "Function",
        "Tạo buổi học",
        "Giảng viên có lớp học phần",
        ("Mở lớp", "Bấm Tạo buổi học", "Nhập tiêu đề, thời gian mở, hạn nộp", "Bấm Công bố buổi học"),
        "\"Buổi 2: Câu lệnh rẽ nhánh\", mở hôm nay, hạn 14 ngày",
        "Báo \"Đã tạo buổi học.\"; buổi xuất hiện trong danh sách",
    ),
    TestCase(
        "TC_GV_05", "Bài tập", "Tạo bài tập", "Function",
        "Tạo bài tập mới trong buổi học (chấm theo chữ ký hàm)",
        "Giảng viên có buổi học",
        ("Mở buổi học (chế độ sửa)", "Bấm Thêm bài tập mới", "Nhập tên, đề, ràng buộc", "Nhập 10 testcase, 3 mẫu", "Bấm Tạo bài tập nguồn"),
        "\"Tổng các phần tử của mảng\", solve(nums: int[]) -> int",
        "Báo \"Đã tạo bài tập mới.\"; bài có trong buổi học với 10 testcase",
    ),
    TestCase(
        "TC_GV_06", "Chấm bài", "Điểm và nhận xét", "Function",
        "Chấm điểm và gửi nhận xét cho bài nộp",
        STUDENT_PRE + " Sinh viên đã nộp bài. Judge0 đang chạy.",
        ("Mở bài nộp của sinh viên", "Nhập điểm 8.5 và nhận xét", "Bấm Lưu nhận xét", "Sinh viên mở bài nộp"),
        "Điểm 8.5, nhận xét \"Lời giải chính xác. Lưu ý trình bày code thụt lề đều để dễ đọc hơn.\"",
        "Báo đã lưu; sinh viên thấy \"Nhận xét của giảng viên\" với nội dung vừa nhập",
    ),
    TestCase(
        "TC_GV_07", "Chấm bài", "Thang điểm", "Validate",
        "Nhập điểm ngoài thang 0–10",
        STUDENT_PRE + " Sinh viên đã nộp bài.",
        ("Mở bài nộp", "Nhập điểm 11", "Bấm Lưu nhận xét"),
        "Điểm 11",
        "Hiện \"Điểm phải nằm trong khoảng 0 đến 10.\"; điểm không được lưu",
    ),
    TestCase(
        "TC_GV_08", "Bảng điểm", "Xuất Excel", "Function",
        "Xem và xuất bảng điểm Excel",
        STUDENT_PRE + " Sinh viên đã nộp bài đúng. Judge0 đang chạy.",
        ("Mở lớp", "Tab Bảng điểm", "Bấm Xuất bảng điểm"),
        "",
        "Bảng điểm có dòng của sinh viên; tải về bang-diem-<mã lớp>.xlsx có MSSV",
    ),
    TestCase(
        "TC_GV_09", "Lớp học phần", "Sửa thông tin lớp", "Function",
        "Sửa tên, học kỳ và ngày kết thúc của lớp học phần",
        "Giảng viên có lớp học phần",
        ("Mở lớp", "Bấm Chỉnh sửa lớp", "Đổi tên nhóm, học kỳ, ngày kết thúc", "Bấm Lưu thay đổi"),
        "Tên \"<môn> - Nhóm <số khác>\", học kỳ kế tiếp, kết thúc sau 90 ngày",
        "Báo \"Đã cập nhật khóa học.\"; trang lớp hiện tên mới; API trả về tên, học kỳ mới",
    ),
    TestCase(
        "TC_GV_10", "Lớp học phần", "Xoá sinh viên khỏi lớp", "Function",
        "Xoá một sinh viên khỏi lớp học phần",
        "Lớp có 2 sinh viên đã ghi danh",
        ("Mở lớp", "Tab Sinh viên", "Bấm Xoá khỏi lớp ở dòng sinh viên", "Bấm Xác nhận xóa"),
        "",
        "Báo \"Đã xóa sinh viên.\"; sinh viên biến mất khỏi danh sách; sinh viên còn lại vẫn trong lớp",
    ),
    TestCase(
        "TC_GV_11", "Buổi học", "Xoá buổi học", "Function",
        "Xoá buổi học chưa có bài tập",
        "Lớp có \"Buổi 1: Biến, kiểu dữ liệu và hàm\" chưa có bài",
        ("Mở buổi học", "Bấm Thao tác khác → Xóa buổi học", "Bấm Xóa buổi học trong hộp thoại xác nhận"),
        "",
        "Quay về trang lớp; buổi học không còn trong lớp",
    ),
    TestCase(
        "TC_GV_12", "Lớp học phần", "Xoá lớp", "Function",
        "Xoá lớp học phần chưa có bài nộp",
        "Giảng viên có lớp học phần có buổi học, chưa có bài nộp",
        ("Mở lớp", "Bấm Xoá lớp", "Bấm Xoá lớp trong hộp thoại xác nhận"),
        "",
        "Báo \"Đã xoá lớp học phần.\"; quay về danh sách lớp; lớp không còn tồn tại",
    ),
    TestCase(
        "TC_GV_13", "Chấm bài", "Danh sách bài nộp cần xử lý", "Function",
        "Lọc bài nộp cần xử lý theo trạng thái",
        STUDENT_PRE + " Sinh viên đã nộp 1 bài sai kết quả và 1 bài lỗi biên dịch. Judge0 đang chạy.",
        ("Mở Bài nộp", "Xem số đếm trên các nút lọc", "Bấm lọc Sai kết quả", "Bấm lọc Lỗi biên dịch"),
        "",
        "Tất cả (2), Sai kết quả (1), Lỗi biên dịch (1); mỗi bộ lọc chỉ hiện đúng bài nộp của trạng thái đó",
    ),
    # ─── Admin ───────────────────────────────────────────────────────────────
    TestCase(
        "TC_AD_01", "Cấp tài khoản", "Giảng viên", "Function",
        "Cấp tài khoản giảng viên",
        ADMIN_PRE,
        ("Mở Quản lý tài khoản", "Bấm Cấp tài khoản → Giảng viên", "Nhập họ tên, email", "Bấm Cấp phát tài khoản"),
        "Họ tên ngẫu nhiên (vd Trần Minh Khôi), email khoitm@st.utc2.edu.vn",
        "Hiện mật khẩu tạm = email; giảng viên đăng nhập được và bị yêu cầu đổi mật khẩu",
    ),
    TestCase(
        "TC_AD_02", "Cấp tài khoản", "Sinh viên", "Function",
        "Cấp tài khoản sinh viên",
        ADMIN_PRE,
        ("Bấm Cấp tài khoản → Sinh viên", "Nhập MSSV, họ tên, email, lớp", "Bấm Cấp phát tài khoản"),
        "MSSV 6751071xxx, họ tên ngẫu nhiên, email <MSSV>@st.utc2.edu.vn, lớp CQ.67.CNTT",
        "Hiện mật khẩu tạm = MSSV; sinh viên đăng nhập được bằng MSSV",
    ),
    TestCase(
        "TC_AD_03", "Cấp tài khoản", "Định dạng email", "Validate",
        "Cấp tài khoản với email sai tên miền",
        ADMIN_PRE,
        ("Bấm Cấp tài khoản → Giảng viên", "Nhập email @gmail.com", "Bấm Cấp phát tài khoản"),
        "Email cá nhân, vd khoi.tran2001@gmail.com",
        "Hiện \"Email phải có đuôi @st.utc2.edu.vn.\"; không tạo tài khoản",
    ),
    TestCase(
        "TC_AD_04", "Quản lý tài khoản", "Đặt lại mật khẩu", "Function",
        "Đặt lại mật khẩu tài khoản",
        ADMIN_PRE + " Sinh viên đã đổi mật khẩu.",
        ("Tìm sinh viên trong bảng", "Bấm Đặt lại MK → Xác nhận đặt lại"),
        "",
        "Hiện mật khẩu tạm mới; mật khẩu cũ không dùng được; mật khẩu tạm đăng nhập được",
    ),
    TestCase(
        "TC_AD_05", "Quản lý tài khoản", "Khoá tài khoản", "Function",
        "Khoá tài khoản thu hồi phiên đang đăng nhập",
        ADMIN_PRE + " Sinh viên đang đăng nhập ở trình duyệt khác.",
        ("Admin tìm sinh viên", "Bấm Khoá → Xác nhận khoá", "Sinh viên tải lại trang"),
        "",
        "Báo đã khoá; sinh viên bị đưa về /login với cảnh báo tài khoản bị khoá",
    ),
    TestCase(
        "TC_AD_06", "Nhập sinh viên", "Import Excel", "Function",
        "Nhập danh sách sinh viên từ file Excel",
        ADMIN_PRE,
        ("Mở Nhập danh sách từ Excel", "Chọn file danh sách lớp học phần", "Bấm Tải lên và tạo tài khoản"),
        "File \"Danh sách lớp học phần\" .xlsx, 2 sinh viên mới (MSSV 6751071xxx, họ tên ngẫu nhiên), lớp CQ.67.CNTT",
        "Báo đã tạo 2 tài khoản; bảng kết quả có 2 MSSV; sinh viên đăng nhập được bằng MSSV",
    ),
    TestCase(
        "TC_AD_07", "Lớp hành chính", "Tạo và xoá lớp", "Function",
        "Tạo và xoá lớp hành chính",
        ADMIN_PRE,
        ("Mở Lớp hành chính", "Bấm Tạo lớp hành chính", "Nhập hệ, khoá, ngành", "Bấm Tạo lớp", "Bấm Xóa lớp → Xác nhận"),
        "Lớp chưa có, vd CQ.71.KTPM (khoá 68-79, ngành CNTT/KTPM/HTTT/KHMT/ATTT)",
        "Lớp xuất hiện trong bảng sau khi tạo và biến mất sau khi xoá",
    ),
    TestCase(
        "TC_AD_08", "Quản lý tài khoản", "Lọc và tìm kiếm", "Function",
        "Lọc theo vai trò và tìm tài khoản",
        ADMIN_PRE,
        ("Lọc vai trò Giảng viên", "Tới trang chứa giảng viên", "Tìm theo email"),
        "",
        "Bảng chỉ còn đúng 1 dòng là giảng viên cần tìm, vai trò \"Giảng viên\"",
    ),
    TestCase(
        "TC_AD_09", "Quản lý tài khoản", "Mở khoá tài khoản", "Function",
        "Mở khoá tài khoản đang bị khoá",
        ADMIN_PRE + " Sinh viên đã đổi mật khẩu và đang bị khoá.",
        ("Admin tìm sinh viên", "Bấm Mở khoá → Xác nhận mở khoá", "Sinh viên đăng nhập lại"),
        "",
        "Báo \"Đã mở khoá tài khoản <họ tên>\"; sinh viên đăng nhập lại được bằng mật khẩu cũ",
    ),
    TestCase(
        "TC_AD_10", "Ngân hàng đề", "Tìm và xem đề nguồn", "Function",
        "Tìm đề nguồn theo mã bài và xem chi tiết",
        ADMIN_PRE + " Có đề nguồn \"Kiểm tra số nguyên tố\" (tạo qua API).",
        ("Mở Ngân hàng đề", "Tìm theo mã bài", "Bấm Xem chi tiết"),
        "Mã bài NT<4 số>",
        "Thẻ đề hiện mã bài và tên đề; trang chi tiết hiện tên và mô tả đề",
    ),
    TestCase(
        "TC_AD_11", "Ngân hàng đề", "Xoá đề nguồn", "Function",
        "Xoá đề nguồn chưa gắn vào buổi học",
        ADMIN_PRE + " Có đề nguồn \"Kiểm tra số nguyên tố\" chưa gắn vào buổi học nào.",
        ("Mở chi tiết đề nguồn", "Bấm Xóa đề", "Bấm Xác nhận"),
        "",
        "Báo \"Đã xóa bài tập.\"; quay về Ngân hàng đề; đề không còn tồn tại",
    ),
)

BY_ID = {case.id: case for case in CASES}


def screen_of(case: TestCase) -> Screen:
    for screen in SCREENS:
        if case.id.startswith(screen.prefix):
            return screen
    raise ValueError(f"{case.id}: không thuộc màn hình nào trong SCREENS")


for _case in CASES:  # bắt lỗi khai báo ngay khi import
    screen_of(_case)
