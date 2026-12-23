# Báo cáo test case API

`Testcase API.xlsx` được sinh từ collection Postman và log chạy thật, theo mẫu của giảng viên
(sheet `Report bug` + mỗi API một sheet). Thư mục `postman/` không đưa lên Git.

## Quyết định thiết kế

- Chỉ gồm test case đã có trong Postman. Request `00 Setup`, `(chuẩn bị)`, `(dọn dẹp)` vẫn chạy nhưng không tính là test case.
- Result lấy từ log chạy thật: mọi assertion đạt là `Passed`, có assertion hỏng là `Failed` kèm lý do ở Note, không có trong log là `Not run`.
- Cách khác đã cân nhắc: nhập tay vào Excel. Không chọn vì hơn 400 dòng, dễ sai và nhanh lỗi thời.

## Tạo lại báo cáo

**Lưu ý:** tạo lại sẽ ghi đè file Excel, kể cả phần sửa tay. Điền sẵn `OWNER` ở đầu `generate_report.py` nếu muốn giữ.

1. Bật container `cham-code-db`, chạy backend ở cổng 8000 với DB đã migrate.
2. Chạy collection, ghi log vào `data/run-console.txt` (UTF-8) và giờ bắt đầu vào `data/run-started-at.txt`:
   `postman collection run "postman/collections/LeetCode UTC2 API" -e postman/environments/Local.environment.yaml --env-var "seed_password=..." --no-report-events -x`
3. Nếu backend có route mới: lưu `http://localhost:8000/openapi.json` vào `data/openapi.json`.
4. `uv run --with pyyaml --with openpyxl python postman/report/generate_report.py`
5. `powershell -ExecutionPolicy Bypass -File postman/report/recalc.ps1` (Excel tính sẵn giá trị công thức)

Case validate mới có thể cần thêm một dòng vào `FIELD_RULES`; script sẽ dừng và báo tên case.
