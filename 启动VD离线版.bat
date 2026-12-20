@echo off
chcp 65001 >nul
cd /d "F:\Codex\VD-Offline"
"C:\Users\admin\AppData\Local\Programs\Python\Python314\python.exe" "F:\Codex\VD-Offline\launch_vd_offline.py" %*
if errorlevel 1 pause
