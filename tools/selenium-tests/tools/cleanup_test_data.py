"""Dọn dữ liệu test còn sót (vd lần chạy bị ngắt giữa chừng, hoặc chạy với ``SELENIUM_CLEANUP=0``).

Bước dọn tự động sau mỗi lần pytest và tool này dùng chung một sổ: ``.test-data/ledger.jsonl``.
Mọi thứ bộ test tạo ra (tài khoản, lớp học phần, đề nguồn, lớp hành chính) được ghi sổ trước
khi tạo, nên chỉ thứ có trong sổ mới bị dọn; dữ liệu thật không bao giờ bị đụng tới.

    python tools/cleanup_test_data.py          # xem trước, không thay đổi gì
    python tools/cleanup_test_data.py --yes    # xoá/khoá thật

Môi trường lấy theo cấu hình như khi chạy pytest (``.env``, hoặc ``SELENIUM_ENV=local``).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
from support import api_client, cleanup, ledger

ACTIONS = {"course": "xoá lớp học phần", "bank_problem": "xoá đề nguồn", "class": "xoá lớp hành chính",
           "user": "khoá tài khoản"}


def main() -> None:
    apply = "--yes" in sys.argv[1:]
    print(f"Môi trường: {config.API_URL}")
    entries = ledger.pending()
    if not entries:
        print("Sổ dữ liệu test trống: không có gì cần dọn.")
        return

    if not apply:
        for entry in sorted(entries, key=lambda item: ledger.KINDS.index(item["kind"])):
            label = f" ({entry['label']})" if entry.get("label") else ""
            print(f"  {ACTIONS[entry['kind']]}: {entry['key']}{label}")
        print(f"{len(entries)} mục. Chưa thay đổi gì. Chạy lại với --yes để thực hiện.")
        return

    if not config.ADMIN_EMAIL or not config.ADMIN_PASSWORD:
        raise SystemExit("Thiếu E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD")
    report = cleanup.cleanup(api_client.admin_client())
    print(f"Đã {report.summary()}")


if __name__ == "__main__":
    main()
