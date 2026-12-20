#!/usr/bin/env bash
# Chạy bộ kiểm thử Selenium và sinh báo cáo (Linux, macOS, Git Bash trên Windows).
#   ./run-tests.sh                      chạy tất cả, Chrome có giao diện
#   ./run-tests.sh --headless           chạy ẩn trình duyệt (nhanh hơn)
#   ./run-tests.sh -m smoke --headless  mọi tham số đều được chuyển nguyên cho pytest
# Kết quả: reports/report.html và reports/TestReport_<ngày>_<giờ>.xlsx
set -u
cd "$(dirname "$0")"
export PYTHONUTF8=1

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Đã tạo file .env từ .env.example."
  echo "Mở tools/selenium-tests/.env, điền E2E_ADMIN_EMAIL và E2E_ADMIN_PASSWORD rồi chạy lại."
  exit 1
fi

if [ -x .venv/Scripts/python.exe ]; then PY=.venv/Scripts/python.exe; else PY=.venv/bin/python; fi
if [ ! -x "$PY" ]; then
  echo "[1/3] Tạo môi trường Python .venv ..."
  for candidate in python3.11 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then "$candidate" -m venv .venv && break; fi
  done
  if [ -x .venv/Scripts/python.exe ]; then PY=.venv/Scripts/python.exe; else PY=.venv/bin/python; fi
  if [ ! -x "$PY" ]; then
    echo "Không tạo được .venv. Hãy cài Python 3.11 rồi chạy lại."
    exit 1
  fi
fi

echo "[2/3] Cài/cập nhật thư viện ..."
"$PY" -m pip install -q --disable-pip-version-check -r requirements.txt || exit 1

before=$(ls -t reports/TestReport_*.xlsx 2>/dev/null | head -n 1)
echo "[3/3] Chạy test: pytest $*"
"$PY" -m pytest "$@"
result=$?

latest=$(ls -t reports/TestReport_*.xlsx 2>/dev/null | head -n 1)
echo
echo "================= KẾT QUẢ ================="
echo "  Báo cáo HTML : $(pwd)/reports/report.html"
if [ -n "$latest" ] && [ "$latest" != "$before" ]; then
  echo "  Báo cáo Excel: $(pwd)/$latest"
else
  echo "  Không có báo cáo Excel mới (lần chạy dừng trước khi có kết quả)."
fi
if [ "$result" -eq 0 ]; then echo "  Tất cả test đều đạt."; else echo "  Có test lỗi hoặc bị bỏ qua: xem báo cáo. Mã thoát pytest = $result"; fi
echo "==========================================="
exit "$result"
