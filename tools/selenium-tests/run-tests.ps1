# Chay bo kiem thu Selenium va sinh bao cao (Windows PowerShell).
#   .\run-tests.ps1                      chay tat ca, Chrome co giao dien
#   .\run-tests.ps1 --headless           chay an trinh duyet (nhanh hon)
#   .\run-tests.ps1 -m smoke --headless  moi tham so deu duoc chuyen nguyen cho pytest
# Neu PowerShell chan chay script: powershell -ExecutionPolicy Bypass -File .\run-tests.ps1 --headless
# Ket qua: reports\report.html va reports\TestReport_<ngay>_<gio>.xlsx
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = "1"

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Da tao file .env tu .env.example."
    Write-Host "Mo tools\selenium-tests\.env, dien E2E_ADMIN_EMAIL va E2E_ADMIN_PASSWORD roi chay lai."
    exit 1
}

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host "[1/3] Tao moi truong Python .venv ..."
    if (Get-Command py -ErrorAction SilentlyContinue) { & py -3.11 -m venv .venv }
    if (-not (Test-Path $python)) { & python -m venv .venv }
    if (-not (Test-Path $python)) {
        Write-Host "Khong tao duoc .venv. Hay cai Python 3.11 (https://www.python.org/downloads/) roi chay lai."
        exit 1
    }
}

Write-Host "[2/3] Cai/cap nhat thu vien ..."
& $python -m pip install -q --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { exit 1 }

$started = Get-Date
Write-Host "[3/3] Chay test: pytest $args"
& $python -m pytest @args
$result = $LASTEXITCODE

$latest = Get-ChildItem "reports\TestReport_*.xlsx" -ErrorAction SilentlyContinue |
    Where-Object { $_.LastWriteTime -ge $started } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Write-Host ""
Write-Host "================= KET QUA ================="
Write-Host "  Bao cao HTML : $(Join-Path $PSScriptRoot 'reports\report.html')"
if ($latest) { Write-Host "  Bao cao Excel: $($latest.FullName)" }
else { Write-Host "  Khong co bao cao Excel moi (lan chay dung truoc khi co ket qua)." }
if ($result -eq 0) { Write-Host "  Tat ca test deu dat." }
else { Write-Host "  Co test loi hoac bi bo qua: xem bao cao. Ma thoat pytest = $result" }
Write-Host "==========================================="
exit $result
