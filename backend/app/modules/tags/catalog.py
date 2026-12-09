"""Danh sách tag v1 (slug, tên tiếng Việt, tên tiếng Anh) theo thứ tự hiển thị.

DB thật được nạp bằng migration ``b5c6d7e8f9a0`` (migration giữ bản sao riêng của danh
sách này, có test kiểm tra hai bản khớp nhau). ``create_all`` (chỉ dùng trong test) tự
nạp danh sách này qua sự kiện ``after_create`` của bảng ``tag``.
"""
from sqlalchemy import event, insert

from app.models.entities import Tag

TAGS_V1: list[tuple[str, str, str]] = [
    ("array", "Mảng", "Array"),
    ("string", "Chuỗi", "String"),
    ("hash-table", "Bảng băm", "Hash Table"),
    ("math", "Toán", "Math"),
    ("sorting", "Sắp xếp", "Sorting"),
    ("two-pointers", "Hai con trỏ", "Two Pointers"),
    ("stack", "Ngăn xếp", "Stack"),
    ("queue", "Hàng đợi", "Queue"),
    ("linked-list", "Danh sách liên kết", "Linked List"),
    ("tree", "Cây", "Tree"),
    ("graph", "Đồ thị", "Graph"),
    ("recursion", "Đệ quy", "Recursion"),
    ("dynamic-programming", "Quy hoạch động", "Dynamic Programming"),
    ("greedy", "Tham lam", "Greedy"),
    ("binary-search", "Tìm kiếm nhị phân", "Binary Search"),
    ("simulation", "Mô phỏng", "Simulation"),
]


@event.listens_for(Tag.__table__, "after_create")
def _seed_tags(target, connection, **_kwargs) -> None:
    connection.execute(insert(target), [
        {"slug": slug, "name_vi": name_vi, "name_en": name_en, "sort_order": order}
        for order, (slug, name_vi, name_en) in enumerate(TAGS_V1, start=1)
    ])
