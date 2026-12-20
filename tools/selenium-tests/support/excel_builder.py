"""Dựng file Excel "Danh sách lớp học phần" để test chức năng import sinh viên.

Bố cục giống file thật của phòng đào tạo và giống ``build_class_list_xlsx`` trong
``backend/tests/conftest.py``: 10 hàng đầu là phần đầu trang, tiêu đề ở hàng 11
(ô "Họ và tên" gộp 2 cột), dữ liệu từ hàng 12, cuối sheet là chân trang.
"""

from pathlib import Path

from openpyxl import Workbook

PREAMBLE = [
    ["TRƯỜNG ĐH GIAO THÔNG VẬN TẢI", None, None, None, None, None, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"],
    ["PHÂN HIỆU TẠI TP. HỒ CHÍ MINH", None, None, None, None, None, "Độc lập - Tự do - Hạnh phúc"],
    [],
    [".", ".", ".", ".", "."],
    ["DANH SÁCH ĐIỂM DANH SINH VIÊN"],
    ["Lớp học phần:", None, "Kỹ thuật lập trình-1-26-CQ.67.CNTT"],
    ["Mã học phần:", None, "Kỹ thuật lập trình-KTLT.001.3"],
    ["Học kỳ: ", None, "Học kỳ: 1 - Năm học: 2026_2027"],
    ["Thời khóa biểu:", None, "Thời gian học: 14/09/2026->14/11/2026;GV: Giảng viên Selenium"],
    [],
]
HEADER = ["STT", "Mã sinh viên", "Họ và tên", None, "Lớp", None, "Ghi chú"]


def build_class_list(path: Path, students: list[tuple[str, str, str, str]]) -> Path:
    """Ghi file .xlsx; ``students`` là danh sách (MSSV, họ đệm, tên, lớp hành chính)."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "DSSV"
    for line in PREAMBLE:
        sheet.append(line)
    sheet.append(HEADER)
    sheet.merge_cells("C11:D11")
    for index, student in enumerate(students, start=1):
        sheet.append([index, *student])
    sheet.append([])
    sheet.append([None, None, None, None, None, None, "TP Hồ Chí Minh, ngày 5 tháng 10 năm 2026"])
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)
    return path
