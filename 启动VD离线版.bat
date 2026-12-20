@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if %errorlevel%==0 (
    python "%~dp0launch_vd_offline.py" %*
) else (
    py -3 "%~dp0launch_vd_offline.py" %*
)
if errorlevel 1 pause
