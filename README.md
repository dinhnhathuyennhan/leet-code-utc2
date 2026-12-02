# ChamCode: nền tảng chấm bài lập trình (UTC2)

ChamCode dùng cho các học phần lập trình:

- Giảng viên tạo khoá học, buổi học và bài tập.
- Sinh viên nộp code và được chấm tự động bằng [Judge0](https://judge0.com). Hỗ trợ Python, JavaScript, C, C++ và Java.
- Sinh viên nhận nhận xét code bằng AI (Ollama). Mỗi sinh viên được dùng 3 lần cho mỗi bài.
- Admin quản lý tài khoản, lớp hành chính và ngân hàng đề.

| Thành phần | Công nghệ | Thư mục |
|---|---|---|
| Backend | FastAPI, SQLModel, Alembic, PostgreSQL 17 | [backend/](backend/) |
| Frontend | Next.js 16, React 19, TanStack Query, Tailwind 4 | [frontend/](frontend/) |
| Chấm bài | Judge0 CE 1.13 (tự host) | [docs/judge0-setup.md](docs/judge0-setup.md) |
| AI review | Ollama, model `qwen2.5-coder:7b` | [docs/ui-design-ai-review.md](docs/ui-design-ai-review.md) |

```
Trình duyệt ──► frontend :3000 ──► backend :8000 ──► PostgreSQL
                                        ├──► Judge0 (chấm bài, hàng đợi nền)
                                        └──► Ollama (AI review, tuỳ chọn)
```

## Chạy toàn hệ thống bằng Docker

Cần Docker Desktop, hoặc Docker Engine với Compose v2.

```bash
cp .env.example .env                 # điền POSTGRES_PASSWORD, JWT_SECRET_KEY, JUDGE0_AUTH_TOKEN
cp judge0.conf.example judge0.conf   # đổi 3 giá trị change-me; AUTHN_TOKEN = JUDGE0_AUTH_TOKEN
docker compose up -d --build
```

Lệnh `docker compose up` dựng các dịch vụ theo thứ tự sau:

1. PostgreSQL.
2. `migrate`, chạy `alembic upgrade head`.
3. Judge0.
4. Backend.
5. Frontend.

Sau khi chạy xong:

| Dịch vụ | Địa chỉ |
|---|---|
| Giao diện | http://localhost:3000 |
| API và Swagger | http://localhost:8000/docs |
| pgAdmin | http://localhost:5050 |
| Judge0 | http://localhost:2358 |

Mọi cổng chỉ mở trên `127.0.0.1`.

**Máy dùng cgroup v2** (Docker Desktop trên Windows/macOS, WSL2, Ubuntu ≥ 22.04): image Judge0 chính thức trả `Internal Error (13)` cho mọi bài nộp. Tạo file `docker-compose.cgroupv2.yml` theo [docs/judge0-setup.md](docs/judge0-setup.md#về-cgroup-v2), rồi chạy:

```bash
docker compose -f docker-compose.yml -f docker-compose.cgroupv2.yml up -d --build
```

**AI review** cần Ollama chạy trên máy host (`ollama pull qwen2.5-coder:7b`). Backend gọi Ollama qua `host.docker.internal:11434`. Không có Ollama thì các chức năng khác vẫn chạy bình thường.

### Dữ liệu demo

DB mới không có tài khoản nào. Lệnh sau tạo 1 admin, 1 giảng viên, 3 sinh viên, 2 khoá học, bài tập và bài nộp mẫu:

```bash
docker compose exec backend python -m tools.seed_demo_data
```

Mọi tài khoản demo có mật khẩu `SEED_DEFAULT_PASSWORD`, mặc định là `Password@123`:

| Vai trò | Email |
|---|---|
| Admin | `admin@st.utc2.edu.vn` |
| Giảng viên | `1111111117@st.utc2.edu.vn` |
| Sinh viên | `6751071001@st.utc2.edu.vn` |

## Chạy từng phần để phát triển

Chạy hạ tầng bằng Docker, còn backend và frontend chạy trực tiếp trên máy:

```bash
docker compose up -d postgres migrate judge0-server judge0-workers

# Backend (Python 3.11). Trong .env đặt DB_SERVER=localhost
cd backend
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload

# Frontend (Node 20)
cd frontend
npm install --legacy-peer-deps
npm run dev
```

Kiểm tra code giống như CI:

```bash
cd backend  && ruff check . && pytest
cd frontend && npm run lint && npx tsc --noEmit && npm test && npm run build
```

## Triển khai production

Xem [docs/deploy-ec2-cd.md](docs/deploy-ec2-cd.md).

- Production dùng [deploy/docker-compose.prod.yml](deploy/docker-compose.prod.yml), gồm PostgreSQL, backend, frontend và Caddy (tự cấp HTTPS).
- Image được build và đẩy lên Docker Hub qua GitHub Actions (`cd.yaml`).
- Judge0 và Ollama chạy ở máy riêng. Backend trỏ tới Judge0 bằng `JUDGE0_URL`, và tới Ollama qua Tailscale (`TS_AUTHKEY`).

## Tài khoản và bảo mật

- Tài khoản do admin tạo hoặc import từ file Excel "Danh sách lớp học phần".
- Mật khẩu tạm của sinh viên là MSSV. Của giảng viên và admin là email.
- Lần đăng nhập đầu, người dùng **bắt buộc đổi mật khẩu**. Backend chặn mọi API (trừ đổi mật khẩu, xem hồ sơ và đăng xuất) cho tới khi đổi xong.

  Mật khẩu tạm đoán được là hạn chế đã biết. Nhóm chấp nhận hạn chế này để việc phát tài khoản cho cả lớp được đơn giản.
- Đăng nhập sai 5 lần trong 15 phút thì email bị khoá tạm 15 phút.
- Đổi mật khẩu, reset mật khẩu, khoá tài khoản hoặc đăng xuất đều thu hồi mọi phiên của tài khoản đó.

## Tài liệu

- Đặc tả API: [docs/api-design-*.md](docs/).
- Use case: [docs/use-cases-*.md](docs/).
- Sơ đồ PlantUML: [docs/diagrams/](docs/diagrams/).
- Hướng dẫn nâng cấp DB local: [docs/db-schema-upgrade-local-guide.md](docs/db-schema-upgrade-local-guide.md).
