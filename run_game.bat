@echo off
rem ເກມ DOM ປົກກະຕິ (ບໍ່ມີ cheat)
chcp 65001 >nul
cd /d "%~dp0"

set "PY=python"
where py >nul 2>nul && set "PY=py"

%PY% dom.py || (
    echo.
    echo Something went wrong. Please read the message above.
    pause
    exit /b 1
)
exit /b 0
