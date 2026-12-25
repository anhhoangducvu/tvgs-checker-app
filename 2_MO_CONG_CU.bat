@echo off
rem Kiem tra bao cao TVGS - Mo nhanh. Nguoi xay dung: Hoang Duc Vu
cd /d "%~dp0"
call "cong_cu\tim_python.bat"
if not defined PY goto chua_cai
%PY% -c "import sys, importlib.util as u; sys.exit(any(u.find_spec(m) is None for m in ('streamlit', 'docx', 'pypdf', 'PIL', 'requests')))" >nul 2>&1
if errorlevel 1 goto chua_cai
start "Kiem tra bao cao TVGS" /min %PY% -X utf8 "cong_cu\mo_cong_cu.py"
exit /b

:chua_cai
echo May nay chua cai dat, chuyen sang buoc cai dat.
call "%~dp01_CAI_DAT.bat"
exit /b
