@echo off
cd /d "%~dp0"
title BioMap Streamlit Server

echo.
echo ==========================================
echo  BioMap - Streamlit Server
echo ==========================================
echo.

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Creating virtual environment...
  python -m venv .venv
  if errorlevel 1 (
    echo.
    echo Failed to create .venv. Please install Python 3.9 or later.
    pause
    exit /b 1
  )
) else (
  echo [1/3] Virtual environment found.
)

echo [2/3] Installing/checking dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Dependency installation failed. Please check your network connection.
  pause
  exit /b 1
)

echo [3/3] Starting BioMap...
echo.
echo Browser URL:
echo http://localhost:8501
echo.
echo Keep this window open while using BioMap.
echo Press Ctrl+C in this window to stop the server.
echo.

start "" powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Sleep -Seconds 6; Start-Process 'http://localhost:8501'"
".venv\Scripts\python.exe" -m streamlit run --server.port 8501 --server.headless true --server.showEmailPrompt false --browser.gatherUsageStats false app.py

echo.
echo BioMap server stopped.
pause
