@echo off
rem Kiem tra bao cao TVGS - Cai dat. Nguoi xay dung: Hoang Duc Vu
setlocal
title Kiem tra bao cao TVGS - Cai dat
cd /d "%~dp0"
call "cong_cu\tim_python.bat"
if defined PY goto co_python

echo May chua co Python. Dang cai Python 3.13 dung chung cho may...
winget install --id Python.Python.3.13 -e --source winget --scope user --accept-package-agreements --accept-source-agreements
call "cong_cu\tim_python.bat"
if defined PY goto co_python
echo.
echo Khong tu cai duoc Python. Tai tai https://www.python.org/downloads/
echo Khi cai nho tich "Add python.exe to PATH", sau do chay lai tep nay.
goto het

:co_python
%PY% -X utf8 "cong_cu\cai_dat.py"
if errorlevel 1 goto loi
echo.
echo XONG. Mo cong cu bang tep 2_MO_CONG_CU.bat
goto het

:loi
echo.
echo CHUA XONG. Chup man hinh nay gui nguoi phu trach.

:het
echo.
pause
exit /b
