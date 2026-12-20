@echo off
rem Chay bo kiem thu Selenium va sinh bao cao (Windows, cmd hoac nhap dup).
rem   run-tests.bat                      chay tat ca, Chrome co giao dien
rem   run-tests.bat --headless           chay an trinh duyet (nhanh hon)
rem   run-tests.bat -m smoke --headless  moi tham so deu duoc chuyen nguyen cho pytest
rem Ket qua: reports\report.html va reports\TestReport_<ngay>_<gio>.xlsx
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo Da tao file .env tu .env.example.
  echo Mo tools\selenium-tests\.env, dien E2E_ADMIN_EMAIL va E2E_ADMIN_PASSWORD roi chay lai.
  goto :fail
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Tao moi truong Python .venv ...
  py -3.11 -m venv .venv 2>nul || python -m venv .venv
  if not exist ".venv\Scripts\python.exe" (
    echo Khong tao duoc .venv. Hay cai Python 3.11 ^(https://www.python.org/downloads/^) roi chay lai.
    goto :fail
  )
)

echo [2/3] Cai/cap nhat thu vien ...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :fail

set BEFORE=
for /f "delims=" %%F in ('dir /b /o-d "reports\TestReport_*.xlsx" 2^>nul') do if not defined BEFORE set "BEFORE=%%F"
echo [3/3] Chay test: pytest %*
".venv\Scripts\python.exe" -m pytest %*
set RESULT=%ERRORLEVEL%

set LATEST=
for /f "delims=" %%F in ('dir /b /o-d "reports\TestReport_*.xlsx" 2^>nul') do if not defined LATEST set "LATEST=%%F"
echo.
echo ================= KET QUA =================
echo   Bao cao HTML : %CD%\reports\report.html
if defined LATEST if /i not "%LATEST%"=="%BEFORE%" echo   Bao cao Excel: %CD%\reports\%LATEST%
if /i "%LATEST%"=="%BEFORE%" echo   Khong co bao cao Excel moi ^(lan chay dung truoc khi co ket qua^).
if "%RESULT%"=="0" (echo   Tat ca test deu dat.) else (echo   Co test loi hoac bi bo qua: xem bao cao. Ma thoat pytest = %RESULT%)
echo ===========================================
if /i "%~1"=="" pause
exit /b %RESULT%

:fail
if /i "%~1"=="" pause
exit /b 1
