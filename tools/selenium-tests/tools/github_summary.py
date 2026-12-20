"""In báo cáo tổng quan của lần chạy vào GitHub Actions Job Summary (trang tóm tắt của workflow run).

Đọc ``reports/results.json`` và danh mục test case, rồi ghi một bản tóm tắt markdown ngắn gọn:
- kết quả chung (Passed/Failed/Blocked/Not run), trình duyệt, địa chỉ, thời gian;
- bảng theo màn hình (SR_001…SR_005);
- danh sách test lỗi hoặc bị bỏ qua kèm lý do.
Báo cáo chi tiết (Excel, report.html, ảnh chụp lỗi) vẫn nằm trong artifact của run.

Trên GitHub Actions, script ghi vào file ``$GITHUB_STEP_SUMMARY``; chạy ở máy thì in ra màn hình:
    python tools/github_summary.py [results.json]
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
from support.test_catalog import BY_ID, CASES, SCREENS, screen_of
from tools.build_test_case_report import (
    BROWSER_LABEL,
    STATUSES,
    _format_moment,
    _status,
)

ICONS = {"Passed": "✅", "Failed": "❌", "Blocked": "⚠️", "Not run": "⏭️"}


def _cell(text: str) -> str:
    """Giá trị an toàn trong ô bảng markdown (một dòng, không có ký tự |)."""
    return " ".join(str(text).split()).replace("|", "\\|")


def _duration(seconds: float) -> str:
    minutes, seconds = divmod(round(seconds), 60)
    return f"{minutes} phút {seconds} giây" if minutes else f"{seconds} giây"


def _artifact_link() -> str:
    server, repo, run_id = (os.getenv(name) for name in ("GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_RUN_ID"))
    if server and repo and run_id:
        return f"[Artifacts của run này]({server}/{repo}/actions/runs/{run_id}#artifacts)"
    return "artifact của run"


def build_summary(results_file: Path) -> str:
    if not results_file.exists():
        return (
            "## 🧪 Kết quả Selenium\n\n"
            "❌ **Không có kết quả**: pytest dừng trước khi chạy được test nào "
            "(vd không truy cập được hệ thống, sai tài khoản admin). Xem log của bước chạy test.\n"
        )

    run = json.loads(results_file.read_text(encoding="utf-8"))
    results = {item["tc_id"]: item for item in run.get("results", [])}
    status_of = {case.id: _status(results.get(case.id)) for case in CASES}
    executed = [case for case in CASES if status_of[case.id] != "Not run"]
    totals = {status: sum(1 for value in status_of.values() if value == status) for status in STATUSES}
    failed = totals["Failed"]

    browser = BROWSER_LABEL.get(run.get("browser", ""), run.get("browser") or "?")
    mode = "headless" if run.get("headless") else "có giao diện"
    duration = sum(item.get("duration", 0.0) for item in results.values())
    verdict = (
        f"❌ **{failed}/{len(executed)} test lỗi**" if failed
        else f"✅ **Đạt {totals['Passed']}/{len(executed)} test**"
    )

    lines = [
        f"## 🧪 Kết quả Selenium – {browser}",
        "",
        verdict,
        "",
        f"- Hệ thống: {run.get('frontend_url', config.FRONTEND_URL)}",
        f"- Trình duyệt: {browser} ({mode})",
        f"- Kết thúc: {_format_moment(run.get('finished_at', ''))} · tổng thời gian chạy test: {_duration(duration)}",
        "",
        "| " + " | ".join(f"{ICONS[status]} {status}" for status in STATUSES) + " | Tổng |",
        "|" + "---:|" * (len(STATUSES) + 1),
        "| " + " | ".join(str(totals[status]) for status in STATUSES) + f" | {len(CASES)} |",
        "",
        "### Theo màn hình",
        "",
        "| Màn hình | Nội dung | Passed | Failed | Blocked | Not run | Kết quả |",
        "|---|---|---:|---:|---:|---:|:---:|",
    ]
    for screen in SCREENS:
        statuses = [status_of[case.id] for case in CASES if screen_of(case) is screen]
        if not statuses:
            continue
        counts = {status: statuses.count(status) for status in STATUSES}
        if counts["Failed"]:
            icon = ICONS["Failed"]
        elif counts["Blocked"]:
            icon = ICONS["Blocked"]
        elif counts["Passed"]:
            icon = ICONS["Passed"]
        else:
            icon = ICONS["Not run"]
        lines.append(
            f"| {screen.code} | {_cell(screen.name)} | "
            + " | ".join(str(counts[status]) for status in STATUSES)
            + f" | {icon} |"
        )

    problems = [case_id for case_id, status in status_of.items() if status in ("Failed", "Blocked")]
    if problems:
        lines += [
            "",
            "### Test lỗi / bị bỏ qua",
            "",
            "| ID | Kịch bản | Kết quả | Lý do |",
            "|---|---|:---:|---|",
        ]
        for case_id in problems:
            message = results[case_id].get("message") or ""
            lines.append(
                f"| {case_id} | {_cell(BY_ID[case_id].title)} | {ICONS[status_of[case_id]]} {status_of[case_id]} "
                f"| {_cell(message[:300])} |"
            )

    lines += [
        "",
        f"Báo cáo chi tiết (file Excel `TestReport_*.xlsx`, `report.html`, ảnh chụp lỗi) trong {_artifact_link()}.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    results_file = Path(sys.argv[1]) if len(sys.argv) > 1 else config.RESULTS_FILE
    summary = build_summary(results_file)
    target = os.getenv("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as file:
            file.write(summary)
    else:
        sys.stdout.write(summary)


if __name__ == "__main__":
    main()
