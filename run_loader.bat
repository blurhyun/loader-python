@echo off
rem Loader: login ແລ້ວເປີດເກມພ້ອມ Wallhack / Aimbot ຈຳລອງ
chcp 65001 >nul
cd /d "%~dp0"

set "PY=python"
where py >nul 2>nul && set "PY=py"

if not exist database.json (
    %PY% admin.py || goto error
)
%PY% loader.py || goto error
exit /b 0

:error
echo.
echo Something went wrong. Please read the message above.
pause
exit /b 1
