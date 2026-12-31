@echo off
setlocal DisableDelayedExpansion
set "launcherDir=%~dp0app\candidate"
if not exist "%launcherDir%\VD.Launcher.exe" (
    echo [VD-Offline] Launcher not found: "%launcherDir%\VD.Launcher.exe"
    pause
    exit /b 1
)
start "" /D "%launcherDir%" "%launcherDir%\VD.Launcher.exe" %*
if errorlevel 1 (
    echo [VD-Offline] Could not start VD.Launcher.exe
    pause
    exit /b 1
)
exit /b 0
