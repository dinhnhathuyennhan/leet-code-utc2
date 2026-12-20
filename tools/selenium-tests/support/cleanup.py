"""Dọn dữ liệu do bộ test tạo ra, theo sổ ``support/ledger.py`` (dùng được cho cả production).

Chỉ đụng tới thứ có trong sổ của môi trường hiện tại:
- lớp học phần: XOÁ (``DELETE /courses/{id}?force=true``), kéo theo buổi học, bài tập, testcase,
  ghi danh và bài nộp của lớp;
- đề nguồn trong ngân hàng đề: XOÁ (``DELETE /problems/{id}``);
- lớp hành chính: XOÁ (``DELETE /classes/{id}``), chỉ lớp test tự tạo, không bao giờ là lớp
  ``data.CLASS_ID`` dùng chung;
- tài khoản: KHOÁ (``POST /users/{id}/lock``). Backend không có API xoá tài khoản, nên tài khoản
  test vẫn còn trong danh sách ở trạng thái khoá. Không bao giờ khoá tài khoản admin.

Mục dọn xong (hoặc không còn tồn tại) được gạch khỏi sổ; mục lỗi giữ lại cho lần dọn sau.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from support import data, ledger
from support.api_client import ApiClient

ROLE_ADMIN = 1


@dataclass
class CleanupReport:
    deleted: list[str] = field(default_factory=list)
    locked: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def summary(self) -> str:
        text = f"xoá {len(self.deleted)} mục (lớp học phần/đề/lớp hành chính), khoá {len(self.locked)} tài khoản"
        if self.errors:
            text += f", {len(self.errors)} lỗi (giữ lại trong sổ):\n  " + "\n  ".join(self.errors)
        return text


def all_users(admin: ApiClient) -> list[dict]:
    users, page = [], 1
    while True:
        body = admin.expect("GET", "/users", params={"page": page, "page_size": 100})
        users.extend(body["items"])
        if page * 100 >= body["total"]:
            return users
        page += 1


DELETE_PATHS = {
    "course": ("/courses/{key}", {"force": "true"}),
    "bank_problem": ("/problems/{key}", None),
    "class": ("/classes/{key}", None),
}


def cleanup(admin: ApiClient) -> CleanupReport:
    report = CleanupReport()
    entries = sorted(ledger.pending(), key=lambda entry: ledger.KINDS.index(entry["kind"]))
    remaining: list[dict] = []
    users_by_email = None

    for entry in entries:
        kind, key = entry["kind"], entry["key"]
        label = f"{kind} {key}" + (f" ({entry['label']})" if entry.get("label") else "")

        if kind in DELETE_PATHS:
            if kind == "class" and key == data.CLASS_ID:
                continue  # lớp hành chính dùng chung, còn chứa sinh viên
            path, params = DELETE_PATHS[kind]
            status, body = admin.call("DELETE", path.format(key=key), params=params)
            if status in (200, 204):
                report.deleted.append(label)
            elif status != 404:  # 404: chưa từng được tạo hoặc đã xoá
                report.errors.append(f"xoá {label} -> {status}: {body}")
                remaining.append(entry)
            continue

        # kind == "user": tra theo email
        if users_by_email is None:
            users_by_email = {user["email"].lower(): user for user in all_users(admin)}
        user = users_by_email.get(key.lower())
        if user is None or not user["is_active"]:
            continue  # chưa từng được tạo, hoặc đã khoá (vd kịch bản khoá tài khoản)
        if user["role_id"] == ROLE_ADMIN:
            report.errors.append(f"bỏ qua {label}: là tài khoản admin")
            continue
        status, body = admin.call("POST", f"/users/{user['user_id']}/lock")
        if status == 200:
            report.locked.append(label)
        else:
            report.errors.append(f"khoá {label} -> {status}: {body}")
            remaining.append(entry)

    ledger.keep_only(remaining)
    return report
