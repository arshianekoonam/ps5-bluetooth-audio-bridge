@echo off
title PS5 Bluetooth Audio Bridge (WASAPI)
color 0b
echo ========================================================================
echo    PS5 Bluetooth Audio Bridge - Windows WASAPI Low-Latency Launcher
echo ========================================================================

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in PATH.
    echo Please install Python 3.10+ from https://www.python.org/
    pause
    exit /b 1
)

python -c "import sounddevice" 2>nul
if %errorlevel% neq 0 (
    echo [!] Installing required package: sounddevice ...
    python -m pip install -r "%~dp0requirements.txt"
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install dependencies.
        pause
        exit /b 1
    )
)

python "%~dp0ps5_audio_bridge.py" %*
pause
