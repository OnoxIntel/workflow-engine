@echo off
REM Install Docker Desktop on Windows using winget.
REM Run this script as Administrator.

cd /d "%~dp0.."

where docker >nul 2>nul
if %errorlevel%==0 (
  echo Docker is already installed:
  docker --version
  docker compose version
  exit /b 0
)

where winget >nul 2>nul
if not %errorlevel%==0 (
  echo winget not found. Install Docker Desktop manually:
  echo https://www.docker.com/products/docker-desktop/
  exit /b 1
)

echo Installing Docker Desktop...
winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
if errorlevel 1 (
  echo.
  echo Installation failed or requires manual steps.
  echo Install manually from: https://www.docker.com/products/docker-desktop/
  exit /b 1
)

echo.
echo Docker Desktop installed.
echo Next steps:
echo 1. Open Docker Desktop and wait until it shows "Engine running".
echo 2. Open a new terminal and run: scripts\start-scaled.bat
