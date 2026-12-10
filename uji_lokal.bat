@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Uji Lokal - Dashboard Kontrak Biomassa (versi online)

rem Uji tampilan baru memakai file Excel di komputer, sebelum dipasang di GitHub.
rem Data hanya diproses di komputer ini. Tidak ada yang diunggah.

set "PY_CMD="
where py >nul 2>nul && set "PY_CMD=py -3"
if "%PY_CMD%"=="" ( where python >nul 2>nul && set "PY_CMD=python" )
if "%PY_CMD%"=="" ( echo [ERROR] Python tidak ditemukan. & pause & exit /b 1 )

echo Menyiapkan dependency...
%PY_CMD% -m pip install -q -r requirements.txt || ( echo [ERROR] Gagal install dependency. & pause & exit /b 1 )

set "XLSX="
for /f "delims=" %%F in ('dir /b /o-d "..\*.xlsx" 2^>nul') do if not defined XLSX set "XLSX=..\%%F"
if not defined XLSX ( echo [ERROR] Tidak ada file .xlsx di folder induk. & pause & exit /b 1 )
echo File Excel : %XLSX%

set /p DASHBOARD_CODE=Kode uji (minimal 10 karakter, bebas):
%PY_CMD% scripts\sync.py --excel "%XLSX%" --out web\data --status status\last_sync_lokal.json
if errorlevel 1 ( pause & exit /b 1 )

echo.
echo Membuka http://127.0.0.1:8765  (tutup jendela ini untuk berhenti)
start "" "http://127.0.0.1:8765/index.html"
cd web
%PY_CMD% -m http.server 8765 --bind 127.0.0.1
