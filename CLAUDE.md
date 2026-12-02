# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Monorepo của nền tảng chấm bài lập trình "ChamCode" (UTC2): `backend/` (FastAPI + SQLModel + PostgreSQL) và `frontend/` (Next.js 16 / React 19). Code chấm bài chạy qua Judge0; AI review code chạy qua Ollama. Comment và thông báo lỗi trong code viết bằng tiếng Việt.

## Commands

Cấu hình qua `.env` ở root (xem `.env.example`). Backend đọc `DB_SERVER/DB_PORT/DB_NAME/DB_USER/DB_PASSWORD`, `JWT_SECRET_KEY`, `JUDGE0_*`, `OLLAMA_*`.

Toàn hệ thống (Postgres `cham-code-db`, pgAdmin, Judge0, backend :8000, frontend :3000): `docker compose up -d --build` (cần `.env` và `judge0.conf` copy từ `*.example`, xem `README.md`). Service `migrate` tự chạy `scripts/init_db.py && alembic upgrade head` trước khi backend lên. Chỉ hạ tầng: `docker compose up -d postgres migrate judge0-server judge0-workers`.

Backend (chạy từ `backend/`, Python 3.11):
```bash
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload
ruff check .                        # lint (CI chạy bước này)
pytest                              # toàn bộ test (dùng SQLite in-memory, không cần DB thật)
pytest tests/unit/modules/users/test_user_service.py::test_name   # một test
alembic upgrade head                # cần DB_* trỏ tới Postgres (DB_SERVER=localhost khi chạy ngoài docker)
alembic revision --autogenerate -m "msg"
```
Chạy script trong `backend/tools/` cần `PYTHONPATH=.` (và `PYTHONUTF8=1` trên Windows), ví dụ `tools/seed_demo_data.py` (seed dữ liệu demo, gồm cả admin `admin@st.utc2.edu.vn`; trong docker: `docker compose exec backend python -m tools.seed_demo_data`).

Frontend (chạy từ `frontend/`, Node 20):
```bash
npm install --legacy-peer-deps
npm run dev
npm run lint                        # eslint --max-warnings=0
npx tsc --noEmit
npm test                            # vitest run (API được mock bằng MSW)
npm test -- path/to/file.test.tsx   # một file (đừng gọi thẳng `npx vitest`: trên Windows với ổ đĩa chữ thường sẽ lỗi "failed to find the runner")
npm run build
```
CI (`.github/workflows/ci.yaml`) chạy: ruff → import `app.main` → pytest cho backend; lint → tsc → vitest → build cho frontend.

## Backend architecture

- `app/main.py`: lifespan chạy `grading_queue.start()` để khôi phục các bài nộp đang chờ chấm; shutdown dừng queue.
- Phân tầng theo module: `app/api/<x>.py` (router FastAPI, gom ở `api/router.py`) → `app/modules/<x>/service.py` + `schemas.py` → `app/models/entities.py` (SQLModel). Lỗi nghiệp vụ là subclass của `AppError` (`core/exceptions.py`, mang `status_code` + `error_code`), được `core/exception_handlers.py` chuyển thành JSON `{error_code, message}`.
- Phân quyền theo `role_id` (`core/dependencies.py::Role`: 1 admin, 2 teacher, 3 student). Nhiều endpoint không dùng `require_role` mà kiểm tra quyền trong service (vd `users.reset_password`).
- Auth: JWT access + refresh (cookie HttpOnly), claim `tv` = `User.token_version`; đổi/reset mật khẩu, khoá tài khoản và đăng xuất tăng `token_version` để thu hồi mọi token. Access token có claim `mcp` (= `must_change_password`) cho frontend; `get_current_user` chặn bằng 403 `PASSWORD_CHANGE_REQUIRED` khi cờ này bật (đọc từ DB), chỉ `get_current_user_allow_password_change` (đổi mật khẩu, `/users/me`) bỏ qua.
- Điểm: `modules/courses/grade_service.py` là nơi duy nhất tính điểm bài/buổi/tổng (`session_totals`, `overall_score` = TB các buổi có bài); bảng điểm frontend và file xlsx chỉ hiển thị lại.
- Chấm bài (`modules/submissions/judge0/`): submit → `grading_queue` (ThreadPoolExecutor, `GRADING_WORKERS`) → `service.grade_submission` → `harness.py` bọc code học viên theo ngôn ngữ/tên hàm → `judge0_client` gọi Judge0 theo batch/poll. `modules/judge0/client.py` là client Judge0 dùng cho chạy thử. Có thể trỏ Judge0 local hoặc AWS qua `JUDGE0_URL`/`JUDGE0_API_URL` (nhóm `JUDGE0_URL` ưu tiên).
- `modules/ai_review/`: gọi Ollama (qua proxy Tailscale `TS_PROXY_URL` khi deploy; `entrypoint.sh` dựng Tailscale rồi `alembic upgrade head` trước khi chạy uvicorn). Review song ngữ, cache theo locale.
- `app/shared/excel.py` + `modules/students/service.py`: import hàng loạt sinh viên từ file "Danh sách lớp học phần" của phòng đào tạo.

### Mô hình user (quan trọng)

`User.user_id` là **UUID** (không phải MSSV). MSSV nằm ở `student_code` (10 chữ số, unique, chỉ sinh viên có). Không có `date_of_birth`. Mật khẩu tạm: sinh viên = `student_code`, giáo viên/admin = email (quy tắc ở `core/security/passwords.py::temporary_password_for`). Email bắt buộc đuôi `@st.utc2.edu.vn`. Khoá ngoại tới user (`course.created_by`, `enrollment.student_id`, `submission.student_id`) đều là UUID. Dữ liệu seed/tool nên tra user theo email, không theo `user_id`.

### Migrations

`backend/alembic/versions/` (ruff bỏ qua thư mục này). Migration `e6f7a8b9c0d1` (đổi `user_id` sang UUID) từ chối chạy nếu còn tài khoản sinh viên không có `student_code` 10 chữ số hợp lệ; nó cũng chạy trong một transaction nên lỗi sẽ rollback toàn bộ lần `upgrade`. Hướng dẫn nâng cấp DB local: `docs/db-schema-upgrade-local-guide.md`.

### Tests

`backend/tests/{unit,integration,e2e,support}`. `conftest.py` tự nạp `.env` root, đặt `JWT_SECRET_KEY` giả nếu thiếu, và dựng DB SQLite in-memory (`StaticPool`) — test không cần Postgres/Judge0. Có builder tạo file Excel danh sách lớp để test import.

## Frontend architecture

Next.js App Router. `src/app/(auth)` và `src/app/(dashboard)/{admin,teacher,student}` tách theo vai trò; `route-guard.tsx` chặn truy cập theo role. Gọi API qua `src/lib/api` (axios client + `endpoints/` + `transformers/` chuyển response backend sang kiểu UI), dữ liệu server dùng TanStack Query, form dùng react-hook-form + zod (`lib/validations`), UI dùng shadcn/base-ui + Tailwind 4, i18n ở `lib/i18n`. `NEXT_PUBLIC_API_URL` trỏ tới backend. Script `npm run test:ui*` / `test:e2e-create` là test Playwright cần backend + frontend đang chạy, không nằm trong CI.

## Docs

`docs/api-design-*.md` (đặc tả API), `docs/use-cases-auth.md`, `docs/diagrams/*.puml` (PlantUML). Khi đổi hành vi auth/tài khoản, cập nhật các tài liệu này cho khớp code.
