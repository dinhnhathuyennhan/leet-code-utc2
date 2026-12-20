"""Sổ ghi dữ liệu do bộ test tạo ra, để dọn dẹp chính xác (``support/cleanup.py``).

Dữ liệu test trông như dữ liệu thật nên không nhận ra được qua tên. Vì vậy MỖI thứ test sắp tạo
(tài khoản, lớp học phần, đề nguồn, lớp hành chính) được ghi vào sổ TRƯỚC khi gọi API/giao diện
tạo nó; bước dọn dẹp chỉ đụng tới thứ có trong sổ. Ghi trước nên kể cả khi test dừng giữa chừng
(lỗi, Ctrl+C) thì lần dọn sau vẫn biết phải dọn gì.

Các giá trị ghi vào sổ đều đã được kiểm tra là CHƯA có trong hệ thống (``data.TAKEN``), nên sổ
không bao giờ chứa dữ liệu thật có sẵn.

Sổ là file ``tools/selenium-tests/.test-data/ledger.jsonl`` (không commit), mỗi dòng một mục, có ghi
môi trường (``E2E_API_URL``) để sổ dùng chung được cho local và production.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import config

LEDGER_FILE: Path = config.ROOT / ".test-data" / "ledger.jsonl"

KINDS = ("course", "bank_problem", "class", "user")  # thứ tự dọn: lớp HP trước, tài khoản sau cùng


def record(kind: str, key: str | int, label: str = "") -> None:
    """Ghi một mục: ``kind`` trong KINDS; ``key`` là mã lớp HP, id đề nguồn, mã lớp hành chính hoặc email."""
    if kind not in KINDS:
        raise ValueError(f"kind phải là một trong {KINDS}")
    LEDGER_FILE.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "env": config.API_URL,
        "kind": kind,
        "key": str(key),
        "label": label,
        "at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    with LEDGER_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _read_all() -> list[dict]:
    if not LEDGER_FILE.exists():
        return []
    return [json.loads(line) for line in LEDGER_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]


def pending() -> list[dict]:
    """Các mục chưa dọn của môi trường hiện tại (bỏ trùng, giữ mục ghi sớm nhất)."""
    seen, result = set(), []
    for entry in _read_all():
        identity = (entry["kind"], entry["key"].lower())
        if entry["env"] == config.API_URL and identity not in seen:
            seen.add(identity)
            result.append(entry)
    return result


def forget(kind: str, key: str | int) -> None:
    """Gạch một mục vừa ghi (vd tạo bị từ chối 409 vì email đã thuộc về người khác) để không dọn nhầm."""
    identity = (kind, str(key).lower())
    keep = [entry for entry in _read_all()
            if not (entry["env"] == config.API_URL and (entry["kind"], entry["key"].lower()) == identity)]
    LEDGER_FILE.write_text("".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in keep), encoding="utf-8")


def keep_only(remaining: list[dict]) -> None:
    """Ghi lại sổ: giữ mục của môi trường khác và ``remaining`` (mục chưa dọn được) của môi trường này."""
    others = [entry for entry in _read_all() if entry["env"] != config.API_URL]
    lines = [json.dumps(entry, ensure_ascii=False) for entry in [*others, *remaining]]
    LEDGER_FILE.parent.mkdir(parents=True, exist_ok=True)
    LEDGER_FILE.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
