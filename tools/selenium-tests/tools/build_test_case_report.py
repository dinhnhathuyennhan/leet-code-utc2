"""Sinh file báo cáo kiểm thử Excel từ danh mục test case và kết quả một lần chạy pytest.

Tự chạy sau mỗi lần ``pytest``; chạy tay được (vd để sinh lại từ một results.json cũ):
    python tools/build_test_case_report.py [results.json] [thư mục hoặc file .xlsx đầu ra]

Tên file mặc định là thời điểm chạy test, ``reports/TestReport_2026-12-19_14-30-05.xlsx``,
nên các lần chạy sau không ghi đè lên nhau.

Bố cục:
- Sheet "Test Report": mỗi màn hình (``SCREENS`` trong test_catalog) một dòng, gồm tổng số
  test case, Passed/Failed/Blocked/Not run, Automation/Manual/N/A, UI/Function/Validate và
  trạng thái. Cột "Sheet name" là liên kết tới sheet chi tiết.
- Mỗi màn hình một sheet (SR_001...): khối tổng hợp ở đầu, bảng test case bên dưới.

Các ô tổng hợp là công thức COUNTIF/SUM, nên khi sửa tay kết quả một test case trong Excel
(chọn ở danh sách thả xuống) thì số liệu tự cập nhật.

Quy đổi kết quả pytest: passed → Passed; failed/error → Failed; skipped → Blocked;
test case không chạy ở lần này (vd lọc bằng -m) → Not run.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
from support.test_catalog import CASES, KINDS, SCREENS, Screen, TestCase, screen_of

PROJECT_NAME = "ChamCode (UTC2)"
SUMMARY_SHEET = "Test Report"

STATUSES = ("Passed", "Failed", "Blocked", "Not run")
EXECUTIONS = ("Automation", "Manual", "N/A")
OUTCOME_STATUS = {"passed": "Passed", "failed": "Failed", "error": "Failed", "skipped": "Blocked"}
BROWSER_LABEL = {"chrome": "Chrome", "firefox": "Firefox", "edge": "Edge"}

# ─── Định dạng ───────────────────────────────────────────────────────────────
FONT_NAME = "Times New Roman"
HEADER_FILL = PatternFill("solid", fgColor="DCE6F1")
TOTAL_FILLS = {  # màu dòng Total ở sheet tổng hợp, theo nhóm cột
    "result": PatternFill("solid", fgColor="D8E4BC"),
    "execution": PatternFill("solid", fgColor="FCE4D6"),
    "type": PatternFill("solid", fgColor="FFF2CC"),
}
STATUS_COLORS = {"Passed": "C6EFCE", "Failed": "FFC7CE", "Blocked": "FFEB9C", "Not run": "EDEDED"}
THIN = Side(style="thin", color="000000")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _font(size: int = 12, bold: bool = False, **kwargs) -> Font:
    return Font(name=FONT_NAME, size=size, bold=bold, **kwargs)


def _cell(sheet, ref: str, value=None, *, bold=False, fill=None, align=CENTER, border=True, size=12):
    cell = sheet[ref]
    if value is not None:
        cell.value = value
    cell.font = _font(size, bold)
    cell.alignment = align
    if fill is not None:
        cell.fill = fill
    if border:
        cell.border = BORDER
    return cell


def _box(sheet, cell_range: str, value=None, **style) -> None:
    """Gộp vùng ô (vd "A4:A7"), kẻ viền cho mọi ô trong vùng, ghi giá trị vào ô đầu."""
    first = cell_range.split(":")[0]
    sheet.merge_cells(cell_range)
    for row in sheet[cell_range]:
        for cell in row:
            _cell(sheet, cell.coordinate, **{k: v for k, v in style.items() if k != "bold"})
    _cell(sheet, first, value, **style)


def _sheet_ref(name: str, ref: str) -> str:
    return f"'{name}'!{ref}"


# ─── Nội dung một test case ──────────────────────────────────────────────────
def _numbered(items: list[str] | tuple[str, ...]) -> str:
    return "\n".join(f"{index}. {item}" for index, item in enumerate(items, start=1))


def _steps(case: TestCase) -> str:
    text = _numbered(case.steps)
    return f"{text}\nDữ liệu: {case.data}" if case.data else text


def _expected(case: TestCase) -> str:
    parts = [part.strip() for part in case.expected.split(";") if part.strip()]
    return f"Tại bước {len(case.steps)}:\n" + "\n".join(f"- {part[:1].upper()}{part[1:]}" for part in parts)


def _status(result: dict | None) -> str:
    return OUTCOME_STATUS.get(result["outcome"], "Failed") if result else "Not run"


def _execution(status: str) -> str:
    return "Automation" if status in ("Passed", "Failed") else "N/A"


def _remarks(result: dict | None) -> str:
    if not result:
        return "Không chạy ở lần này"
    lines = [f"{result['nodeid']} ({result['duration']:.1f}s)"]
    if result.get("message"):
        lines.append(result["message"])
    return "\n".join(lines)


# ─── Sheet chi tiết một màn hình ────────────────────────────────────────────
DETAIL_COLUMNS = (  # (tiêu đề, độ rộng)
    ("No.", 14), ("Main Category", 18), ("Sub Category", 20), ("Type", 11),
    ("Pre-Conditions", 32), ("Test Descriptions", 34), ("Steps", 40), ("Expected Result", 42),
    (None, 15), ("Execution", 15), ("Remarks", 40),
)
FIRST_DATA_ROW = 15


def _write_screen_sheet(workbook: Workbook, screen: Screen, cases: list[TestCase],
                        results: dict[str, dict], browser: str) -> None:
    sheet = workbook.create_sheet(screen.code)
    sheet.sheet_view.showGridLines = True
    for column, (_, width) in enumerate(DETAIL_COLUMNS, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width

    title = sheet["A2"]
    title.value = f"{screen.code}/{screen.name}"
    title.hyperlink = f"#{_sheet_ref(SUMMARY_SHEET, 'A1')}"
    title.font = _font(18, True, color="0000FF", underline="single")

    last = FIRST_DATA_ROW + max(len(cases), 1) - 1
    status_col = f"$I${FIRST_DATA_ROW}:$I${last}"
    execution_col = f"$J${FIRST_DATA_ROW}:$J${last}"
    type_col = f"$D${FIRST_DATA_ROW}:$D${last}"

    # Khối tổng hợp: RESULT (dòng 4-7), EXECUTION (8-10), Number of Testcase (11)
    _box(sheet, "A4:A7", "RESULT", bold=True, fill=HEADER_FILL, align=LEFT)
    for row, status in enumerate(STATUSES, start=4):
        _cell(sheet, f"B{row}", status.upper(), bold=True, fill=HEADER_FILL, align=LEFT)
        _box(sheet, f"C{row}:D{row}", f'=COUNTIF({status_col},"{status}")')
    _box(sheet, "A8:A10", "EXECUTION", bold=True, fill=HEADER_FILL, align=LEFT)
    for row, execution in enumerate(EXECUTIONS, start=8):
        _cell(sheet, f"B{row}", execution.upper(), bold=True, fill=HEADER_FILL, align=LEFT)
        _box(sheet, f"C{row}:D{row}", f'=COUNTIF({execution_col},"{execution}")')
    _box(sheet, "A11:B11", "Number of Testcase", bold=True, fill=HEADER_FILL, align=LEFT)
    _box(sheet, "C11:D11", f"=COUNTA($A${FIRST_DATA_ROW}:$A${last})")

    # Khối loại test: UI / FUNCTION / VALIDATE / TOTAL (dòng 8-11, cột F-G)
    for row, kind in enumerate(KINDS, start=8):
        _cell(sheet, f"F{row}", kind.upper(), bold=True, fill=HEADER_FILL, align=LEFT)
        _cell(sheet, f"G{row}", f'=COUNTIF({type_col},"{kind}")')
    _cell(sheet, "F11", "TOTAL", bold=True, fill=HEADER_FILL, align=LEFT)
    _cell(sheet, "G11", "=SUM(G8:G10)")

    # Tiêu đề bảng (dòng 13-14)
    for column, (header, _) in enumerate(DETAIL_COLUMNS, start=1):
        letter = get_column_letter(column)
        if letter in ("I", "J"):
            continue
        _box(sheet, f"{letter}13:{letter}14", header, bold=True, fill=HEADER_FILL)
    _box(sheet, "I13:J13", "Testing result", bold=True, fill=HEADER_FILL)
    _cell(sheet, "I14", browser, bold=True, fill=HEADER_FILL)
    _cell(sheet, "J14", "Execution", bold=True, fill=HEADER_FILL)
    sheet.row_dimensions[13].height = 24
    sheet.row_dimensions[14].height = 24

    # Các dòng test case
    for row, case in enumerate(cases, start=FIRST_DATA_ROW):
        result = results.get(case.id)
        status = _status(result)
        values = (
            (case.id, CENTER), (case.category, LEFT), (case.sub_category, LEFT), (case.kind, CENTER),
            (_numbered([case.precondition]), LEFT), (case.title, LEFT), (_steps(case), LEFT),
            (_expected(case), LEFT), (status, CENTER), (_execution(status), CENTER),
            (_remarks(result), LEFT),
        )
        for column, (value, align) in enumerate(values, start=1):
            _cell(sheet, f"{get_column_letter(column)}{row}", value, align=align)

    # Danh sách thả xuống để sửa tay kết quả, và tô màu theo trạng thái
    for column, options in (("I", STATUSES), ("J", EXECUTIONS), ("D", KINDS)):
        validation = DataValidation(type="list", formula1=f'"{",".join(options)}"', allow_blank=True)
        sheet.add_data_validation(validation)
        validation.add(f"{column}{FIRST_DATA_ROW}:{column}{last}")
    for status, color in STATUS_COLORS.items():
        sheet.conditional_formatting.add(
            f"I{FIRST_DATA_ROW}:I{last}",
            FormulaRule(formula=[f'$I{FIRST_DATA_ROW}="{status}"'],
                        fill=PatternFill("solid", fgColor=color, bgColor=color)),
        )
    sheet.auto_filter.ref = f"A14:K{last}"
    sheet.freeze_panes = f"A{FIRST_DATA_ROW}"


# ─── Sheet tổng hợp ─────────────────────────────────────────────────────────
SUMMARY_WIDTHS = {"A": 7, "B": 17, "C": 42, "D": 12, "E": 11, "F": 11, "G": 11, "H": 11,
                  "I": 13, "J": 11, "K": 11, "L": 10, "M": 11, "N": 11, "O": 16}
# Cột trên sheet tổng hợp → ô tương ứng trên sheet chi tiết
SUMMARY_LINKS = {
    "D": "C11",
    "E": "C4", "F": "C5", "G": "C6", "H": "C7",
    "I": "C8", "J": "C9", "K": "C10",
    "L": "G8", "M": "G9", "N": "G10",
}


def _write_summary_sheet(sheet, screens: list[Screen], browser: str, run: dict) -> None:
    sheet.title = SUMMARY_SHEET
    for letter, width in SUMMARY_WIDTHS.items():
        sheet.column_dimensions[letter].width = width
    sheet["A1"].value = "TEST REPORT"
    sheet["A1"].font = _font(20, True)

    _box(sheet, "A3:A5", "No.", bold=True, fill=HEADER_FILL)
    _box(sheet, "B3:B5", "Sheet name", bold=True, fill=HEADER_FILL)
    _box(sheet, "C3:C5", "Screen", bold=True, fill=HEADER_FILL)
    _box(sheet, "D3:D5", "Total Testcase", bold=True, fill=HEADER_FILL)
    _box(sheet, "E3:H3", "Testing Result", bold=True, fill=HEADER_FILL)
    _box(sheet, "E4:H4", browser, bold=True, fill=HEADER_FILL)
    _box(sheet, "I3:K4", "Execution", bold=True, fill=HEADER_FILL)
    _box(sheet, "L3:N4", "Type", bold=True, fill=HEADER_FILL)
    _box(sheet, "O3:O5", "Status Testing", bold=True, fill=HEADER_FILL)
    for letter, label in zip("EFGHIJKLMN", (*STATUSES, *EXECUTIONS, *KINDS), strict=True):
        _cell(sheet, f"{letter}5", label, bold=True, fill=HEADER_FILL)

    first = 6
    for index, screen in enumerate(screens, start=1):
        row = first + index - 1
        _cell(sheet, f"A{row}", index)
        link = _cell(sheet, f"B{row}", screen.code)
        link.hyperlink = f"#{_sheet_ref(screen.code, 'A1')}"
        link.font = _font(12, color="0000FF", underline="single")
        _cell(sheet, f"C{row}", screen.name, align=LEFT)
        for letter, ref in SUMMARY_LINKS.items():
            _cell(sheet, f"{letter}{row}", f"={_sheet_ref(screen.code, ref)}")
        _cell(sheet, f"O{row}", f'=IF(D{row}=0,"",IF(H{row}=0,"Test Done","In Progress"))', align=LEFT)
        sheet.row_dimensions[row].height = 32
    last = first + len(screens) - 1

    blank = last + 1
    for letter in SUMMARY_WIDTHS:
        _cell(sheet, f"{letter}{blank}")
    total = blank + 1
    for letter in SUMMARY_WIDTHS:
        _cell(sheet, f"{letter}{total}")
    _cell(sheet, f"C{total}", "Total", bold=True, align=LEFT)
    for letter in SUMMARY_LINKS:
        group = "result" if letter in "EFGH" else "execution" if letter in "IJK" else "type" if letter in "LMN" else None
        _cell(sheet, f"{letter}{total}", f"=SUM({letter}{first}:{letter}{last})", bold=True,
              fill=TOTAL_FILLS[group] if group else None)

    # Thông tin lần chạy
    info = total + 2
    finished = run.get("finished_at", "")
    for offset, (label, value) in enumerate((
        ("Dự án", PROJECT_NAME),
        ("Thời điểm chạy", _format_moment(finished)),
        ("Trình duyệt", f"{browser}{' (headless)' if run.get('headless') else ''}"),
        ("Frontend", run.get("frontend_url", "")),
        ("Công cụ", "Selenium 4 + pytest (tools/selenium-tests/)"),
    )):
        _cell(sheet, f"B{info + offset}", label, bold=True, border=False, align=LEFT)
        _cell(sheet, f"C{info + offset}", value, border=False, align=LEFT)
    sheet.freeze_panes = "A6"


def _format_moment(value: str) -> str:
    """'2026-12-19T22:53:35+07:00' -> '2026-12-19 22:53:35 (UTC+07:00)'."""
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return value
    zone = moment.strftime(" (UTC%z)") if moment.tzinfo else ""
    zone = zone[:-3] + ":" + zone[-3:] if zone else ""
    return f"{moment:%Y-%m-%d %H:%M:%S}{zone}"


# ─── Ghép lại ───────────────────────────────────────────────────────────────
def report_path(output: Path, run: dict) -> Path:
    """Nếu ``output`` là thư mục, đặt tên file theo thời điểm chạy test."""
    if output.suffix.lower() == ".xlsx":
        return output
    try:
        moment = datetime.fromisoformat(run["finished_at"])
    except (KeyError, ValueError):
        moment = datetime.now().astimezone()
    return output / f"TestReport_{moment:%Y-%m-%d_%H-%M-%S}.xlsx"


def build_report(results_file: Path, output: Path = config.REPORTS_DIR) -> Path:
    run = json.loads(results_file.read_text(encoding="utf-8")) if results_file.exists() else {"results": []}
    results = {item["tc_id"]: item for item in run.get("results", [])}
    browser = BROWSER_LABEL.get(run.get("browser", ""), run.get("browser") or "Browser")

    by_screen: dict[str, list[TestCase]] = {screen.code: [] for screen in SCREENS}
    for case in CASES:
        by_screen[screen_of(case).code].append(case)
    screens = [screen for screen in SCREENS if by_screen[screen.code]]

    workbook = Workbook()
    _write_summary_sheet(workbook.active, screens, browser, run)
    for screen in screens:
        _write_screen_sheet(workbook, screen, by_screen[screen.code], results, browser)

    path = report_path(output, run)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)
    return path


if __name__ == "__main__":
    results_arg = Path(sys.argv[1]) if len(sys.argv) > 1 else config.RESULTS_FILE
    output_arg = Path(sys.argv[2]) if len(sys.argv) > 2 else config.REPORTS_DIR
    print(f"Đã ghi {build_report(results_arg, output_arg)}")
