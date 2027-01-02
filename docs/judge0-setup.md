# Hướng dẫn dựng và chia sẻ Judge0

Mục tiêu: dựng Judge0 self-host, gửi code thử và nhận đúng 5 loại kết quả
(Accepted, Wrong Answer, Time Limit Exceeded, Compile Error, Runtime Error).
Xem bối cảnh trong [roadmap.md](roadmap.md).

## Cách chạy nhanh với docker-compose (khuyến nghị cho local)

Stack local đã **gộp sẵn Judge0 vào `docker-compose.yml` ở thư mục gốc**, không cần
làm các bước 1–7 bên dưới (bước đó dành cho khi cần dựng Judge0 trên VM riêng
để chia sẻ cho cả nhóm).

### Bước 1: tạo file `judge0.conf` ở thư mục gốc

`docker-compose.yml` đọc cấu hình Judge0 bằng `env_file: ./judge0.conf`, giống
các nhánh khác của nhóm. File này **không commit lên git** (đã có trong
`.gitignore`), nên mỗi người tự tạo một bản.

Copy nội dung mẫu dưới đây thành `judge0.conf`, rồi điền 3 giá trị
`<...>`:

```bash
# judge0.conf (thư mục gốc)
REDIS_HOST=judge0-redis
REDIS_PORT=6379
REDIS_PASSWORD=<mật khẩu Redis>
POSTGRES_HOST=judge0-db
POSTGRES_PORT=5432
POSTGRES_DB=judge0
POSTGRES_USER=judge0
POSTGRES_PASSWORD=<mật khẩu Postgres của Judge0>

# Xác thực: backend gửi header X-Auth-Token
AUTHN_HEADER=X-Auth-Token
AUTHN_TOKEN=<token giống JUDGE0_AUTH_TOKEN trong .env>

# Hành vi API
ENABLE_WAIT_RESULT=false
MAX_QUEUE_SIZE=200
# Số worker chạy song song, nên bằng số vCPU của máy Judge0. Để trống thì Judge0 1.13.1 dùng 2*nproc.
# Tối thiểu 2: backend có hai hàng đợi (bài trên lớp, bài luyện tập), mỗi hàng đợi cần ít nhất 1.
# GRADING_WORKERS + PRACTICE_GRADING_WORKERS trong .env không nên vượt số này.
COUNT=4
ENABLE_PER_PROCESS_AND_THREAD_TIME_LIMIT=true
ENABLE_PER_PROCESS_AND_THREAD_MEMORY_LIMIT=true

# Giới hạn thời gian (giây) — hai trần MAX phải >=
# JUDGE0_MAX_CPU_TIME_SECONDS / JUDGE0_MAX_WALL_TIME_SECONDS trong
# backend/app/core/config.py
CPU_TIME_LIMIT=15
MAX_CPU_TIME_LIMIT=15
WALL_TIME_LIMIT=20
MAX_WALL_TIME_LIMIT=20

# Giới hạn bộ nhớ (KB) — trần bộ nhớ phải >= memory_limit_kb của ngôn ngữ
# nặng nhất trong backend/app/core/config.py (Java: 6_144_000 KB)
MEMORY_LIMIT=128000
MAX_MEMORY_LIMIT=6144000
```

Sinh 2 mật khẩu ngẫu nhiên:

```bash
openssl rand -hex 16   # dùng cho REDIS_PASSWORD và POSTGRES_PASSWORD
openssl rand -hex 24   # dùng cho AUTHN_TOKEN
```

### Năng lực chấm: số worker và chấm theo lô

Kết quả review production `1.0.0-rc.1` (19/11/2026): Judge0 chạy testcase **gần như tuần tự**. Một bài lặp vô hạn trên đề 50 test chiếm máy chấm khoảng 237 s, nên bài của sinh viên khác phải xếp hàng (và "Kiểm tra đáp án" với `RUN_TIMEOUT_SECONDS=10` bị quá giờ).

- **Tăng số worker:** đặt `COUNT=<số worker>` trong `judge0.conf` (biến của Judge0 cho số tiến trình worker chạy song song), rồi chạy `docker compose restart workers` trên máy Judge0 riêng, hoặc `docker compose up -d judge0-workers` với compose của repo này (máy dùng file ghi đè cgroup v2 thì giữ đủ các cờ `-f` như lúc dựng, xem mục "Về cgroup v2"). Chọn bằng số vCPU của máy Judge0; mẫu đặt 4. Để trống thì Judge0 1.13.1 dùng `2*nproc`. EC2 1–2 vCPU chỉ đủ cho nhóm nhỏ, nên nâng lên loại 4 vCPU trước buổi thi hoặc demo. Ở backend, đặt `GRADING_WORKERS + PRACTICE_GRADING_WORKERS` (bài trên lớp và bài luyện tập) không vượt số này; `COUNT=4` thì đặt 3 và 1. `COUNT` tối thiểu là 2 vì mỗi hàng đợi cần ít nhất 1 worker. Máy đang chạy không tự nhận giá trị mới từ file mẫu, phải tự sửa `.env` và `judge0.conf`.
- **Kiểm tra:** gửi 2 bài lặp vô hạn cùng lúc (Admin, `POST /problems/{id}/run-preview` ở 2 tab). Nếu tổng thời gian vẫn gấp đôi một bài, các worker chưa chạy song song.
- **Backend chấm theo lô** `GRADING_CHUNK_SIZE` (mặc định 10 test). Lô có test quá thời gian thì không gửi các lô sau (test còn lại có trạng thái `skipped`), và lô lỗi biên dịch cũng dừng. Xem docs/api-design-submission.md, mục "Chấm theo lô và dừng sớm".
- **Không chấm trùng:** mỗi bài chỉ một worker giữ quyền chấm (lease `GRADING_LEASE_SECONDS`, mặc định 120 s, gia hạn trong lúc chờ Judge0). Backend restart giữa chừng thì sau tối đa một lease bài được chấm lại. Xem docs/api-design-submission.md, mục "Nhận bài chấm và chống chấm trùng".

### Phiên bản ngôn ngữ (image `cham-code/judge0:1.13.1-langs2026`)

Judge0 CE 1.13.1 là bản phát hành cuối và chỉ có Python 3.8, Node 12, GCC 9.2, OpenJDK 13. Thư mục `judge0-image/` build image riêng từ `judge0/judge0:1.13.1`, cài thêm các phiên bản mới và đăng ký thành ngôn ngữ id 200-204. Các id cũ vẫn còn trong image. Backend mặc định dùng id mới (`_DEFAULT_LANGUAGES` trong `backend/app/core/config.py`).

| Ngôn ngữ | `judge0_id` | Phiên bản | Cờ biên dịch mặc định | Id cũ (image gốc) |
|---|---|---|---|---|
| Python | 200 | 3.14.10 | — | 71 (3.8.1) |
| JavaScript | 201 | Node.js 24.23.0 LTS | — | 63 (Node 12.14.0) |
| C | 202 | GCC 14.4.0 | `-O2` (lệnh biên dịch có sẵn `-lm`) | 50 (GCC 9.2.0) |
| C++ | 203 | GCC 14.4.0 | `-std=c++17 -O2` (muốn C++20: `{"cpp":{"compiler_options":"-std=c++20 -O2"}}`) | 54 (GCC 9.2.0) |
| Java | 204 | Eclipse Temurin JDK 21.0.13.1 LTS | như cũ (`-J-Xmx256m`...) | 62 (OpenJDK 13) |

**Build image** (lần đầu khoảng 1 giờ, GCC và Python build từ mã nguồn; image khoảng 15.8 GB, base đã 14.2 GB):

```bash
docker compose build judge0-server      # hoặc: docker build -t cham-code/judge0:1.13.1-langs2026 judge0-image
docker compose up -d judge0-server judge0-workers
curl -H "X-Auth-Token: <AUTHN_TOKEN>" http://localhost:2358/languages   # phải có id 200-204
```

- Mọi gói tải qua HTTPS từ nguồn chính thức (python.org, nodejs.org, ftp.gnu.org, Adoptium) và được kiểm tra sha256 ghi trong `Dockerfile`. Đổi phiên bản thì sửa `ARG` tương ứng, `judge0-image/languages.rb` và đường dẫn trong `config.py`/Dockerfile.
- Docker Desktop mặc định 8 GB RAM: build GCC với nhiều luồng làm BuildKit hết bộ nhớ (`rpc error ... EOF`). Dockerfile dùng `BUILD_JOBS=4`, có thể tăng bằng `--build-arg BUILD_JOBS=6` khi chỉ còn GCC cần build.
- Image có **precompiled header** cho `<bits/stdc++.h>` với các cờ `-std=c++20`/`-std=c++17`, có hoặc không `-O2`. Driver C++ include header này ở dòng đầu, nên biên dịch source driver C++ còn khoảng 2,3 giây với `-std=c++17 -O2` và 4-5 giây với `-std=c++20 -O2` (GCC 9 cũ không có PCH: khoảng 6,9 giây). Đổi cờ C++ sang tổ hợp khác thì vẫn chấm đúng nhưng mỗi lần biên dịch chậm hơn vài giây. Khi nhiều bài biên dịch cùng lúc, biên dịch chậm có thể vượt giới hạn wall 20 s của Judge0 và bị chấm `compile_error`.
- Stack thử nghiệm song song (cổng 2359, DB/Redis riêng) để kiểm tra image mới mà không đụng stack chính: `docker compose -p cham-code-judge0-next -f judge0-image/docker-compose.test.yml up -d`, chạy `tools.live_judge_check` với `JUDGE0_URL=http://localhost:2359`, xong thì `down -v`.

**Quay về image gốc** (hoặc backend nối tới Judge0 chưa nâng cấp, vd instance production cũ): đổi `image` trong `docker-compose.yml` về `judge0/judge0:1.13.1` và đặt trong `.env`:

```env
JUDGE_LANGUAGES={"python":{"judge0_id":71},"javascript":{"judge0_id":63},"c":{"judge0_id":50,"compiler_options":null},"cpp":{"judge0_id":54,"compiler_options":"-std=c++17"},"java":{"judge0_id":62,"memory_limit_kb":6144000}}
```

Driver của cả 5 ngôn ngữ chỉ dùng cú pháp có từ các phiên bản cũ, nên chấm được trên cả hai image. Chỉ các ngôn ngữ python, javascript, c, cpp, java được hỗ trợ; khoá khác (vd `go`) trong `JUDGE_LANGUAGES` bị bỏ qua.

### Bước 2: khai báo token trong `.env`

Backend đọc `JUDGE0_AUTH_TOKEN` (header `X-Auth-Token` gửi kèm mỗi request)
từ `backend/.env`. Giá trị này **phải khớp** với `AUTHN_TOKEN` trong
`judge0.conf`, nếu không Judge0 sẽ trả 401.

Mật khẩu Postgres/Redis của Judge0 chỉ nằm trong `judge0.conf` — backend không
dùng tới, nên không cần khai báo ở `.env`.

```bash
cp .env.example .env      # điền JUDGE0_AUTH_TOKEN
```

### Bước 3: chạy

```bash
docker compose up -d
```

| Service | Cổng | Vai trò |
|---|---|---|
| `judge0-server` | 2358 | API chấm code (chỉ mở cho localhost) |
| `judge0-workers` | — | Worker chạy code trong sandbox `isolate` |
| `judge0-db` / `judge0-redis` | — | Lưu trữ nội bộ của Judge0 |
| `postgres` / `migrate` | 5432 | DB chính của ứng dụng + chạy migration |
| `pgadmin` | 5050 | Giao diện quản trị DB |


### Chuyển giữa Judge0 local và Judge0 trên AWS/VPS

Backend đọc **hai nhóm tên biến**, nhóm chuẩn được ưu tiên:

| Nhóm | URL | Token | Dùng cho |
|---|---|---|---|
| Chuẩn | `JUDGE0_URL` | `JUDGE0_AUTH_TOKEN` | Judge0 local (docker compose) |
| Alias | `JUDGE0_API_URL` | `JUDGE0_API_TOKEN` | Instance dựng trên AWS/VPS |

Nhờ vậy chuyển sang instance từ xa chỉ cần sửa `backend/.env`:

```env
# Judge0 local (docker compose)
JUDGE0_URL=http://localhost:2358
JUDGE0_AUTH_TOKEN=local-dev-token-abc123

# hoặc Judge0 trên AWS/VPS
JUDGE0_API_URL=https://utc2-judge0.duckdns.org
JUDGE0_API_TOKEN=<token>
```

Không cần sửa code, và không nên commit URL/token thật lên git.

### Về cgroup v2

Bản Judge0 chính thức (`judge0/judge0:1.13.1`) dùng sandbox `isolate` chỉ chạy
được trên **cgroup v1**. Docker Desktop / WSL2 / Ubuntu ≥ 22.04 đều dùng
**cgroup v2** → mọi bài nộp sẽ trả `Internal Error (13)`.

Mặc định compose dùng image chính thức `judge0/judge0:1.13.1` (giống các nhánh
khác của nhóm). Nếu máy bạn chạy cgroup v2 thì dùng thêm file override
`docker-compose.cgroupv2.yml` (file này **không commit**, tự tạo theo mẫu bên
dưới):

```yaml
# docker-compose.cgroupv2.yml
services:
  judge0-server:
    image: mrkushalsm/judge0:cgv2
  judge0-workers:
    image: mrkushalsm/judge0:cgv2
    volumes:
      - /sys/fs/cgroup:/sys/fs/cgroup:rw   # isolate cần quyền ghi vào cgroup
```

```bash
docker compose -f docker-compose.yml -f docker-compose.cgroupv2.yml up -d
```

Kiểm tra máy đang dùng loại nào:

```bash
docker run --rm --entrypoint sh mrkushalsm/judge0:cgv2 -c "stat -fc %T /sys/fs/cgroup/"
# cgroup2fs = cgroup v2 (dùng image cgv2) | tmpfs = cgroup v1 (image chính thức cũng được)
```

### Kiểm tra nhanh sau khi dựng

```bash
# Judge0 còn sống?
curl -s -H "X-Auth-Token: <JUDGE0_AUTH_TOKEN>" http://localhost:2358/about

# Chấm thử đủ 5 ngôn ngữ + các trạng thái kết quả (cần backend chạy)
cd backend && python -m tools.live_judge_check
```

### Chấm lời giải tham khảo của lộ trình

> Bài tập, lời giải mẫu và testcase ẩn **không nằm trong repo này** vì repo công khai. Chép thư mục nội dung vào `content/roadmap/` (đã có trong `.gitignore`), hoặc thêm `--content-dir <đường dẫn>` vào các lệnh bên dưới.

`tools.roadmap_judge_check` chấm lời giải trong `content/roadmap/` trên Judge0 thật, bằng đúng hàm chấm bài nộp của backend. Chạy trước khi nạp bài mới vào hệ thống. Python lấy từ `solutions.json`, JavaScript/C/C++/Java từ `reference/NN.{js,c,cpp,java}` (NN là thứ tự trong `problems.json`).

Công cụ không đọc `.env` và không dùng DB, nên phải đặt hai biến môi trường trong terminal:

```powershell
cd backend
$env:JUDGE0_URL = "http://localhost:2358"; $env:JUDGE0_AUTH_TOKEN = "<AUTHN_TOKEN trong judge0.conf>"
python -m tools.roadmap_judge_check                                  # mọi chặng đã có bài, cả 5 ngôn ngữ
python -m tools.roadmap_judge_check --stage 2 --stage 3 --language c --language java --json ket-qua.json
# Đo một lời giải chậm: đạt khi nó bị quá thời gian
python -m tools.roadmap_judge_check --stage 2 --problem 4 --source cham.cpp --expect time_limit_exceeded
```

- Mỗi dòng gồm kết quả, số test đạt, thời gian CPU lớn nhất của một testcase trên giới hạn, và bộ nhớ lớn nhất của một lượt chạy. Dùng quá 50% giới hạn thời gian thì có cảnh báo, nhưng vẫn tính là đạt.
- Mã thoát: 0 khi mọi ca như mong đợi, 1 khi có ca khác mong đợi (kể cả thiếu file lời giải) hoặc có lời giải thừa không ứng với bài nào, 2 khi sai tham số hoặc cấu hình. Chặng chưa có `problems.json` bị bỏ qua và được liệt kê ở đầu kết quả.
- Giới hạn lấy từ giá trị mặc định trong `backend/app/core/config.py`. Biến môi trường đang có trong terminal vẫn ghi đè được, vd `JUDGE_LANGUAGES`, `JUDGE0_MAX_CPU_TIME_SECONDS`, `JUDGE0_MAX_WALL_TIME_SECONDS`, `JUDGE_CASES_PER_RUN`, `JUDGE_RUN_MAX_BYTES`. Công cụ không biết cấu hình riêng của máy chủ đang chạy backend: máy chủ đặt khác thì phải đặt cùng giá trị trong terminal trước khi đo.
- Địa chỉ khác `localhost`/`127.0.0.1` bị từ chối, trừ khi thêm `--allow-remote`. `--jobs` (mặc định 2) không nên vượt số worker Judge0, nếu không số đo thời gian bị nhiễu.

### Kiểm tra luồng sinh viên và AI review (E2E Playwright)

Cần backend, frontend và Judge0 đang chạy, cùng một tài khoản admin. Kịch bản tự tạo giảng
viên, sinh viên, lớp và bài, không cần dữ liệu seed.

```powershell
cd frontend
$env:E2E_ADMIN_EMAIL = "<email admin>"; $env:E2E_ADMIN_PASSWORD = "<mật khẩu admin>"
npm run test:e2e:student   # luồng sinh viên + chấm đủ ngôn ngữ trên Judge0 thật
npm run test:e2e:ai        # AI review, cần thêm Ollama (không có thì tự bỏ qua)
```

Luồng AI review cần Ollama ở `OLLAMA_BASE_URL` có sẵn model `OLLAMA_MODEL`
(mặc định `qwen2.5-coder:7b`, xem `.env` ở gốc repo).

---

## Dựng Judge0 trên VM riêng (khi cần chia sẻ cho cả nhóm)

Các bước 1–7 dưới đây dành cho trường hợp dựng Judge0 trên một VM riêng
(Multipass/VPS) để **chia sẻ cho cả nhóm** qua Tailscale — xem
[Chia sẻ Judge0 cho cả nhóm](#chia-sẻ-judge0-cho-cả-nhóm-tailscale).

## Bước 0: Kiểm tra máy mình thuộc trường hợp nào

Judge0 (bản 1.13.x) dùng sandbox `isolate`. Với `judge0.conf` theo `judge0.conf.example`
(`ENABLE_PER_PROCESS_AND_THREAD_TIME_LIMIT=true`, `ENABLE_PER_PROCESS_AND_THREAD_MEMORY_LIMIT=true`), isolate
giới hạn bằng rlimit, **không dùng cgroup**, nên chạy được cả trên cgroup v2 (Docker Desktop, Ubuntu 24.04):
đã kiểm chứng image `1.13.1-langs2026` trên cgroup v2 với `live_judge_check` (103/103) và `bench_grading`
(accepted, wrong answer, runtime error, time limit đều đúng). Production (EC2 Ubuntu 24.04) dùng cách này,
không sửa GRUB. Các bước cgroup v1 bên dưới chỉ cần khi đặt hai cờ trên về `false`, vì khi đó isolate
**bắt buộc chạy trên cgroup v1**.

```bash
stat -fc %T /sys/fs/cgroup/   # cgroup2fs = đang dùng v2 | tmpfs = đang dùng v1
systemctl --version | head -1 # xem phiên bản systemd
```

| Kết quả | Cách làm |
|---|---|
| `tmpfs` (đã là v1) | Cài thẳng trên máy, bỏ qua bước 1 và 2, làm từ **bước 3** |
| `cgroup2fs` và systemd **≤ 255** (vd Ubuntu 22.04/24.04) | Có thể chuyển máy sang v1 bằng GRUB (xem [Phụ lục](#phụ-lục-chuyển-máy-thật-sang-cgroup-v1)) hoặc dùng VM như bên dưới |
| `cgroup2fs` và systemd **≥ 258** (vd Ubuntu 26.04) | **Bắt buộc dùng VM**, vì systemd ≥ 258 đã bỏ hẳn cgroup v1. Đừng sửa GRUB trên máy thật |
| Windows / macOS | Dùng VM (Multipass có bản cho cả 2 hệ điều hành) hoặc dùng Judge0 chung của nhóm |

> **Gợi ý cho nhóm:** chỉ cần **1 máy** (hoặc 1 VPS) chạy Judge0 cho cả nhóm dùng
> chung. Các bạn khác **không cần làm Bước 1–7**, chỉ cần làm theo
> [Chia sẻ Judge0 cho cả nhóm](#chia-sẻ-judge0-cho-cả-nhóm-tailscale), Phần B.

---

## Bước 1: Tạo VM Ubuntu 22.04 bằng Multipass

```bash
sudo snap install multipass
multipass launch 22.04 --name judge0 --cpus 4 --memory 4G --disk 20G
multipass shell judge0          # vào shell của VM
```

Các lệnh từ đây tới hết bước 4 đều chạy **bên trong VM**.

## Bước 2: Chuyển VM sang cgroup v1 và cài Docker

> Chạy **từng lệnh một**, lệnh trước xong mới dán lệnh sau. Dán nhiều dòng cùng lúc
> dễ bị dính dòng (vd thành `update-grubcurl: command not found`).

```bash
# 1. Thêm tham số kernel. Tạo file riêng để không bị file cấu hình của cloud image ghi đè.
#    Giữ nguyên $GRUB_CMDLINE_LINUX trong nháy đơn, GRUB sẽ tự xử lý biến này.
echo 'GRUB_CMDLINE_LINUX="$GRUB_CMDLINE_LINUX systemd.unified_cgroup_hierarchy=0"' | sudo tee /etc/default/grub.d/99-cgroup-v1.cfg

# 2. Cập nhật GRUB và kiểm tra, lệnh grep phải ra số > 0
sudo update-grub
grep -c 'unified_cgroup_hierarchy=0' /boot/grub/grub.cfg

# 3. Cài Docker
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu

# 4. Khởi động lại VM
sudo reboot
```

Đợi khoảng 20 giây rồi `multipass shell judge0` lại, sau đó kiểm tra:

```bash
stat -fc %T /sys/fs/cgroup/   # phải ra: tmpfs
docker ps                     # chạy được mà không cần sudo
```

## Bước 3: Tải và cấu hình Judge0

> Vào https://github.com/judge0/judge0/releases xem bản mới nhất. **Dùng bản ≥ 1.13.1**
> vì các bản cũ hơn có lỗ hổng thoát sandbox (CVE-2024-28185, CVE-2024-28189, CVE-2024-29021).
> Nếu bản mới đã hỗ trợ cgroup v2 thì có thể bỏ qua bước 1–2.

> Dùng **Judge0 CE** (`judge0-v1.13.1.zip`), **không dùng bản Extra CE** (`-extra`).
> Bản Extra có bộ ngôn ngữ và `language_id` khác, không cần cho môn học.

```bash
sudo apt install -y unzip     # cloud image Ubuntu 22.04 thường chưa có unzip
wget https://github.com/judge0/judge0/releases/download/v1.13.1/judge0-v1.13.1.zip
unzip judge0-v1.13.1.zip
cd judge0-v1.13.1
```

Đặt mật khẩu trong `judge0.conf` (**bắt buộc**, để trống thì Judge0 không chạy):

```bash
# Sinh 2 mật khẩu ngẫu nhiên và ghi thẳng vào file
sed -i "s/^REDIS_PASSWORD=.*/REDIS_PASSWORD=$(openssl rand -hex 16)/; s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 16)/" judge0.conf

# Kiểm tra: 2 dòng, mỗi dòng có một chuỗi hex phía sau dấu =
grep -E '^(REDIS|POSTGRES)_PASSWORD' judge0.conf
```

## Bước 4: Khởi động

```bash
docker compose up -d db redis
sleep 10                      # đợi DB và Redis sẵn sàng
docker compose up -d
sleep 5
docker compose ps             # server và workers phải ở trạng thái "running"

curl -s http://localhost:2358/about
```

## Bước 5: Gọi Judge0 từ máy thật

Thoát VM (`exit`) rồi lấy IP của VM:

```bash
multipass info judge0 | grep IPv4     # vd 10.92.x.x
export J0=http://<IP_VM>:2358

curl -s $J0/languages | jq '.[] | select(.name | test("Python|C\\+\\+|Java|^C "))'
```

Ghi lại `language_id` của các ngôn ngữ sẽ hỗ trợ. Với bản 1.13.1 thường là:
Python 3 = `71`, C++ = `54`, Java = `62`, C = `50`. **Hãy kiểm tra lại bằng lệnh trên**,
đừng hard-code theo tài liệu này.

---

## Bước 6: Thử đủ 5 loại kết quả

Dùng `wait=true` để nhận kết quả ngay (chỉ dùng khi thử; khi làm thật thì bỏ `wait` và poll bằng token).

```bash
submit() {  # $1 = JSON body
  curl -s -X POST "$J0/submissions?base64_encoded=false&wait=true" \
    -H 'Content-Type: application/json' -d "$1" \
    | jq '{status: .status.description, stdout, stderr, compile_output, time, memory}'
}
```

**1. Accepted (Python):**
```bash
submit '{"language_id":71,"source_code":"print(int(input())*2)","stdin":"21","expected_output":"42"}'
```

**2. Wrong Answer:**
```bash
submit '{"language_id":71,"source_code":"print(int(input())+1)","stdin":"21","expected_output":"42"}'
```

**3. Time Limit Exceeded (C++):**
```bash
submit '{"language_id":54,"source_code":"int main(){while(true){}}","cpu_time_limit":1}'
```

**4. Compile Error (C++):** bài này **phải gọi với `base64_encoded=true`**. Thông báo lỗi của GCC có
dấu nháy ‘ ’, nên nếu gọi với `base64_encoded=false` thì Judge0 không trả kết quả mà chỉ trả về
`{"error":"some attributes for this submission cannot be converted to UTF-8, use base64_encoded=true ..."}`.

```bash
SRC=$(printf 'int main(){ return 0 }' | base64 -w0)
R=$(curl -s -X POST "$J0/submissions?base64_encoded=true&wait=true" \
  -H 'Content-Type: application/json' -d "{\"language_id\":54,\"source_code\":\"$SRC\"}")
echo "$R" | jq '.status'                          # {"id":6,"description":"Compilation Error"}
echo "$R" | jq -r '.compile_output' | base64 -d   # nội dung lỗi biên dịch
```

> ⚠️ **Quy ước cho backend (`judge_client`)**: **luôn gửi và nhận bằng `base64_encoded=true`**.
> Code, stdin và output của sinh viên có thể chứa ký tự bất kỳ. Lưu ý: base64 Judge0 trả về
> có ký tự xuống dòng giữa chuỗi, nên khi giải mã phải bỏ `\n` trước, hoặc dùng
> `base64.b64decode` của Python (hàm này tự bỏ qua ký tự xuống dòng).

**5. Runtime Error (Python):**
```bash
submit '{"language_id":71,"source_code":"print(1/0)"}'
```

Bảng status id cần nhớ khi code phần `judge_client`:

| id | Ý nghĩa |
|---|---|
| 1, 2 | In Queue, Processing (chưa có kết quả, cần poll tiếp) |
| 3 | Accepted |
| 4 | Wrong Answer |
| 5 | Time Limit Exceeded |
| 6 | Compilation Error |
| 7–12 | Runtime Error (SIGSEGV, SIGXFSZ, SIGFPE, SIGABRT, NZEC, Other) |
| 13 | Internal Error (lỗi của Judge0, không phải lỗi của sinh viên) |
| 14 | Exec Format Error |

Kết quả đo thử trên VM (4 CPU, 4GB, Judge0 CE 1.13.1, ngày 29/09/2026):

| Bài | Kết quả | time | memory |
|---|---|---|---|
| Python AC | Accepted | 0.008s | ~4 MB |
| C++ AC (đọc stdin) | Accepted | 0.001s | ~6.7 MB |
| Java AC | Accepted | 0.027s | ~50 MB |
| C++ vòng lặp vô hạn, `cpu_time_limit=1` | Time Limit Exceeded | 1.096s | ~28 MB |

Java tốn RAM hơn hẳn (JVM), nên đặt `memory_limit` cho Java cao hơn các ngôn ngữ khác.

## Bước 7: Thử batch (giống cách backend sẽ chấm nhiều testcase)

```bash
curl -s -X POST "$J0/submissions/batch?base64_encoded=false" \
  -H 'Content-Type: application/json' -d '{"submissions":[
    {"language_id":71,"source_code":"print(int(input())*2)","stdin":"1","expected_output":"2"},
    {"language_id":71,"source_code":"print(int(input())*2)","stdin":"5","expected_output":"10"},
    {"language_id":71,"source_code":"print(int(input())*2)","stdin":"7","expected_output":"15"}
  ]}' | tee /tmp/batch.json

TOKENS=$(jq -r 'map(.token) | join(",")' /tmp/batch.json)
curl -s "$J0/submissions/batch?tokens=$TOKENS&base64_encoded=false&fields=token,status" | jq
```

Kết quả mong đợi: 2 testcase đầu ra `Accepted`, testcase thứ 3 ra `Wrong Answer`.
Backend sẽ tổng hợp như sau: `passed_count = 2`, và `status` của Submission lấy theo testcase đầu tiên bị fail.

---

## Xong spike khi

- [ ] Bước 6 ra đúng cả 5 loại kết quả
- [ ] Bước 7 batch chạy được và poll ra kết quả bằng token
- [ ] Đã ghi `language_id` thật và `JUDGE0_URL` để báo cho nhóm
- [ ] Đã đo thử: một bài Python đơn giản chạy mất bao lâu (`time`), bao nhiêu RAM (`memory`)

## Xử lý sự cố

| Triệu chứng | Nguyên nhân / cách xử lý |
|---|---|
| Mọi bài đều ra `Internal Error` (status 13), log có `No such file or directory @ rb_sysopen - /box/...` | Máy vẫn đang ở cgroup v2. Chạy lại `stat -fc %T /sys/fs/cgroup/` và làm lại bước 2 |
| `workers` cứ restart liên tục | Xem `docker compose logs workers`. Thường do thiếu `REDIS_PASSWORD`/`POSTGRES_PASSWORD` hoặc DB chưa sẵn sàng. Chạy `docker compose restart` |
| Java luôn báo lỗi bộ nhớ hoặc Runtime Error | JVM cần nhiều RAM. Tăng `memory_limit` (đơn vị KB, vd `256000`) |
| Máy thật không `curl` được tới VM | Kiểm tra IP bằng `multipass info judge0`, firewall (`ufw`) trong VM |

## Lưu ý bảo mật

- Container của Judge0 chạy ở chế độ `privileged`. **Không bao giờ public trực tiếp cổng 2358 ra internet.**
  Muốn backend đã deploy gọi tới thì chỉ mở qua Tailscale Funnel (HTTPS, cổng 443) và bắt buộc có `AUTHN_TOKEN`,
  xem [Mở Judge0 cho backend đã deploy](#mở-judge0-cho-backend-đã-deploy-tailscale-funnel).
- Khi chia sẻ cho nhóm hoặc lên server thật, **bắt buộc bật `AUTHN_TOKEN`** trong `judge0.conf` (xem bước A2). Backend gửi token này qua header `X-Auth-Token`.
- CI trên GitHub không chạy được Judge0 (không có cgroup v1), nên test backend phải **mock** `judge_client`.

## Chia sẻ Judge0 cho cả nhóm (Tailscale)

Cả nhóm dùng chung **1 Judge0** do một người host (gọi là **người host**). Các thành viên khác
**không cài Judge0**, chỉ cần cài Tailscale để kết nối tới máy của người host.

```
Máy thành viên ──(Tailscale, mã hoá)──▶ VM judge0 (100.x.y.z:2358) trên máy người host
```

**Vì sao dùng Tailscale:**
- Dùng được dù mọi người ở khác mạng (nhà, trường, 4G). Không cần mở cổng router.
- Judge0 **không bị lộ ra internet**, chỉ người được chia sẻ mới kết nối được.
- VM của Multipass chỉ gọi được từ chính máy người host, nên cài Tailscale **thẳng trong VM** để VM có IP riêng mà thành viên gọi tới được.

**Ai cần kết nối và khi nào:** FE gần như không cần, vì FE gọi backend chứ không gọi Judge0.
BE chỉ cần kết nối khi làm phần chấm bài (`judge_client`, Phase 3), vì unit test đã mock Judge0.

### Phần A: Người host (làm 1 lần)

Điều kiện: đã làm xong Bước 1–7 ở trên, Judge0 chạy ổn trong VM.

**A1. Cài Tailscale trong VM** (chạy trong `multipass shell judge0`, từng lệnh một):

```bash
curl -fsSL https://tailscale.com/install.sh | sh
```

```bash
sudo tailscale up --hostname judge0
```

Lệnh thứ hai in ra một link đăng nhập. Mở link trên trình duyệt, đăng nhập bằng tài khoản
Tailscale của người host (tạo mới bằng Google/GitHub/Microsoft đều được). Sau đó lấy IP của VM:

```bash
tailscale ip -4        # vd 100.101.102.103, đây là IP gửi cho nhóm
```

Tailscale tự khởi động cùng VM, nên sau khi VM khởi động lại không phải chạy `tailscale up` nữa.

**A2. Bật xác thực bằng token cho Judge0** (trong thư mục `judge0-v1.13.1`):

```bash
sed -i "s/^AUTHN_TOKEN=.*/AUTHN_TOKEN=$(openssl rand -hex 24)/" judge0.conf
grep -E '^AUTHN_(HEADER|TOKEN)=' judge0.conf     # AUTHN_HEADER để trống = dùng mặc định X-Auth-Token
```

```bash
docker compose restart server workers
```

Kiểm tra: gọi **không có token** thì phải bị từ chối (mã 401), gọi **có token** thì được chấm (mã 201):

> Dán **từng khối một**. Dán nhiều dòng cùng lúc dễ bị dính dòng, vd `TOKEN=...` dính với
> `BODY=...` làm token bị sai, và mọi lệnh đều ra 401.

```bash
TOKEN=$(grep '^AUTHN_TOKEN=' judge0.conf | cut -d= -f2)
```

```bash
BODY='{"language_id":71,"source_code":"print(1)"}'
```

```bash
# Không có token: phải ra 401
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://localhost:2358/submissions -H 'Content-Type: application/json' -d "$BODY"
```

```bash
# Token sai: phải ra 401
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://localhost:2358/submissions -H 'Content-Type: application/json' -H 'X-Auth-Token: sai-token' -d "$BODY"
```

```bash
# Có token: phải ra 201
curl -s -o /dev/null -w '%{http_code}\n' -X POST http://localhost:2358/submissions -H 'Content-Type: application/json' -H "X-Auth-Token: $TOKEN" -d "$BODY"
```

**A3. Chia sẻ máy `judge0` cho từng thành viên:**

1. Vào https://login.tailscale.com/admin/machines
2. Ở dòng máy `judge0`, bấm **`...`** → **Share...**
3. Nhập email của thành viên (hoặc tạo link mời) rồi gửi đi

Chia sẻ theo cách này thì thành viên **chỉ thấy đúng máy `judge0`**, không thấy các thiết bị khác
của người host. Họ dùng tailnet (mạng Tailscale riêng) của chính họ, nên không phải vào chung
tailnet của người host. Giới hạn của gói miễn phí có thể thay đổi, xem trang giá của Tailscale.

**A4. Gửi cho thành viên** qua tin nhắn riêng, **không commit lên git**:
- IP Tailscale của VM (`100.x.y.z`)
- `AUTHN_TOKEN`

**Vận hành hằng ngày:**
- Thành viên chỉ gọi được Judge0 khi **máy người host đang bật và VM đang chạy**. Sau khi khởi
  động lại máy, chạy `multipass start judge0`. Các container Judge0 và Tailscale sẽ tự chạy lại.
- Nếu đã bật [Funnel](#mở-judge0-cho-backend-đã-deploy-tailscale-funnel) thì **backend đã deploy
  cũng phụ thuộc vào máy người host**: máy tắt, ngủ (sleep/suspend) hoặc mất mạng thì chức năng
  chấm bài trên bản deploy ngừng hoạt động. Hôm demo phải tắt chế độ ngủ của máy người host.
- Muốn **thu hồi quyền** của một người: vào trang Machines → `judge0` → Share → gỡ người đó.
- Muốn **đổi token** (vd khi token bị lộ): làm lại bước A2 rồi gửi token mới cho nhóm.

### Phần B: Thành viên (mỗi người làm 1 lần)

**B1. Cài Tailscale** và đăng nhập bằng tài khoản của mình:
- Windows / macOS: tải app tại https://tailscale.com/download, đăng nhập.
- Linux: `curl -fsSL https://tailscale.com/install.sh | sh` rồi `sudo tailscale up`.

**B2. Nhận chia sẻ:** mở email hoặc link mời từ người host, bấm **Accept**. Máy `judge0` sẽ xuất hiện
trong danh sách máy của mình trên Tailscale.

**B3. Kiểm tra kết nối** (thay IP và token bằng thông tin người host gửi):

```bash
# Linux / macOS / Git Bash
curl -s -H "X-Auth-Token: <TOKEN>" http://100.x.y.z:2358/about
```

```powershell
# Windows PowerShell: phải gõ curl.exe, vì curl trong PowerShell là lệnh khác
curl.exe -s -H "X-Auth-Token: <TOKEN>" http://100.x.y.z:2358/about
```

Kết quả đúng là một đoạn JSON có `"version":"1.13.1"`.

**B4. Dùng trong backend (từ Phase 3):** khai báo trong file `.env` ở máy mình (không commit):

```env
JUDGE0_URL=http://100.x.y.z:2358
JUDGE0_AUTH_TOKEN=<TOKEN>
```

Tên biến sẽ được chốt khi viết `judge_client`, lúc đó cập nhật cả `.env.example`.

### Xử lý sự cố khi kết nối

| Triệu chứng | Cách xử lý |
|---|---|
| `curl` bị treo rồi timeout | Máy người host đang tắt hoặc VM chưa chạy (`multipass start judge0`). Kiểm tra Tailscale đã bật ở cả 2 phía: `tailscale status` phải thấy máy `judge0` |
| Không thấy máy `judge0` trong Tailscale | Chưa bấm Accept lời mời chia sẻ, hoặc đang đăng nhập Tailscale bằng tài khoản khác với email được mời |
| Trả về 401 | Sai hoặc thiếu header `X-Auth-Token`, hoặc người host vừa đổi token |
| `tailscale ping judge0` được nhưng `curl` không được | Container Judge0 chưa chạy. Người host chạy `docker compose ps` trong VM để kiểm tra |

## Mở Judge0 cho backend đã deploy (Tailscale Funnel)

Backend deploy trên Render **không vào được mạng Tailscale**, nên không gọi được địa chỉ
`100.x.y.z` ở trên. Cần một URL HTTPS công khai trỏ về Judge0 trong VM của người host.
Dùng **Tailscale Funnel** vì:

- Tailscale đã cài sẵn trong VM (bước A1), không phải cài thêm gì.
- Có URL HTTPS **cố định, miễn phí, không cần domain**: `https://judge0.<tên-tailnet>.ts.net`.
- Không cần mở cổng router. Chứng chỉ HTTPS do Tailscale tự cấp.
- Chỉ public cổng 443. Cổng 2358 vẫn không bị lộ trực tiếp ra internet.

> Không dùng Cloudflare quick tunnel (`*.trycloudflare.com`): URL đổi sau mỗi lần khởi động lại
> và không cam kết uptime. Cloudflare named tunnel thì bắt buộc phải có domain riêng.

```
Backend (Render) ──HTTPS + X-Auth-Token──▶ https://judge0.<tên-tailnet>.ts.net
                                               │ Tailscale Funnel (cổng 443)
                                               ▼
                                 VM judge0 ──▶ localhost:2358 (Judge0)
```

### Bật Funnel (người host, làm 1 lần)

Điều kiện: đã làm xong Phần A, **đặc biệt là A2 (bật `AUTHN_TOKEN`)**. Mở ra internet mà
không có token thì ai cũng gửi code lên chạy được.

Chạy trong `multipass shell judge0`, **từng lệnh một**:

```bash
# Trong thư mục judge0-v1.13.1: token phải có giá trị, không được để trống
grep -E '^AUTHN_TOKEN=' judge0.conf
```

```bash
tailscale version          # cần >= 1.38.3
```

```bash
sudo tailscale funnel --bg 2358
```

Lần đầu chạy, lệnh sẽ in ra link để bật HTTPS và Funnel cho tailnet. Mở link, đăng nhập đúng
tài khoản Tailscale đang quản lý VM, bấm bật, rồi chạy lại lệnh trên. Có `--bg` thì Funnel
chạy nền và **tự bật lại sau khi VM khởi động lại**.

```bash
tailscale funnel status    # in ra URL dạng https://judge0.<tên-tailnet>.ts.net
```

### Kiểm tra từ bên ngoài

Phải test từ một máy **không đăng nhập Tailscale** (vd laptop dùng 4G từ điện thoại, hoặc tắt
Tailscale trên máy đó), thì mới chắc request đi qua internet thật. Lần gọi đầu có thể chậm vài
giây vì Tailscale đang cấp chứng chỉ.

```bash
URL=https://judge0.<tên-tailnet>.ts.net
```

```bash
# Không có token: phải ra 401
curl -s -o /dev/null -w '%{http_code}\n' $URL/about
```

```bash
# Có token: JSON có "version":"1.13.1"
curl -s -H "X-Auth-Token: <TOKEN>" $URL/about
```

```bash
# Chấm thử: status phải là Accepted
curl -s -X POST "$URL/submissions?base64_encoded=false&wait=true" \
  -H 'Content-Type: application/json' -H "X-Auth-Token: <TOKEN>" \
  -d '{"language_id":71,"source_code":"print(int(input())*2)","stdin":"21","expected_output":"42"}'
```

### Khai báo trên Render

Vào service backend → **Environment**, thêm 2 biến (**không commit URL và token vào git**):

```env
JUDGE0_URL=https://judge0.<tên-tailnet>.ts.net
JUDGE0_AUTH_TOKEN=<TOKEN>
```

Thành viên trong nhóm cũng có thể dùng URL này trong `.env` ở máy mình thay cho
`http://100.x.y.z:2358`, khi đó không cần cài Tailscale (Phần B).

> Khi viết `judge_client`: dùng batch + poll bằng token như bước 7, **không dùng `wait=true`**,
> để request không bị treo lâu qua đường hầm.

### Tắt Funnel

```bash
sudo tailscale funnel --bg off     # tắt Funnel, Judge0 vẫn dùng được qua Tailscale như cũ
```

Đổi token (vd khi token bị lộ): làm lại bước A2, rồi cập nhật `JUDGE0_AUTH_TOKEN` trên Render
và gửi token mới cho nhóm.

### Xử lý sự cố Funnel

| Triệu chứng | Cách xử lý |
|---|---|
| `tailscale funnel` báo chưa được phép dùng Funnel | Chưa bấm bật trong link mà lệnh in ra, hoặc policy của tailnet thiếu node attribute `funnel`. Vào trang admin của Tailscale để bật |
| `funnel status` báo `Funnel on` nhưng sau hơn 10 phút URL vẫn không phân giải được (`dig +short @1.1.1.1 judge0.<tên-tailnet>.ts.net` không ra IP) | Bản ghi DNS công khai chưa được tạo, hay gặp khi bật Funnel lần đầu. Tắt rồi bật lại: `sudo tailscale funnel --https=443 off` rồi `sudo tailscale funnel --bg 2358`, đợi vài phút |
| Gọi URL bị timeout | Máy người host đang tắt hoặc ngủ, hoặc VM chưa chạy (`multipass start judge0`). Chạy `tailscale funnel status` trong VM để xem Funnel còn bật không |
| Trả về 401 | Sai hoặc thiếu header `X-Auth-Token`, hoặc biến `JUDGE0_AUTH_TOKEN` trên Render chưa khớp token mới |
| Trả về 502 | Funnel vẫn chạy nhưng Judge0 chưa lên. Chạy `docker compose ps` trong VM để kiểm tra |

---

## Phụ lục: chuyển máy thật sang cgroup v1

**Chỉ áp dụng khi systemd ≤ 255.** Nếu systemd 256–257 thì phải thêm cả
`SYSTEMD_CGROUP_ENABLE_LEGACY_FORCE=1`. Nếu systemd ≥ 258 thì **không làm được**, phải dùng VM.

```bash
sudo sed -i 's/^GRUB_CMDLINE_LINUX="\(.*\)"/GRUB_CMDLINE_LINUX="\1 systemd.unified_cgroup_hierarchy=0"/' /etc/default/grub
sudo update-grub && sudo reboot
```

Muốn hoàn tác thì xoá tham số vừa thêm trong `/etc/default/grub`, rồi chạy lại `update-grub` và reboot.
