@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PYCMD="
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
if %errorlevel%==0 set "PYCMD=python"

if not defined PYCMD (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul
    if %errorlevel%==0 set "PYCMD=py -3"
)

if not defined PYCMD (
    echo [错误] 未检测到可用的 Python 3.11+！
    echo 请先前往 https://www.python.org/downloads/ 下载安装 Python 3.11 或更高版本，
    echo 安装时务必勾选 "Add Python to PATH"（不要用微软商店空壳 python.exe）。
    echo.
    pause
    exit /b 1
)

%PYCMD% "%~dp0launch_vd_offline.py" %*
if errorlevel 1 (
    echo.
    echo [提示] 启动失败，请把上面的错误信息截图或发 saves\live-play\launcher.log 给群主。
    pause
)
