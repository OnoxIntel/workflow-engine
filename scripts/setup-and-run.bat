@echo off
REM Check Docker, install if missing (Windows), then start the system.
REM For installation, run as Administrator.

cd /d "%~dp0.."

where docker >nul 2>nul
if not %errorlevel%==0 (
  echo Docker not found. Trying to install Docker Desktop...
  call scripts\install-docker.bat
  if errorlevel 1 exit /b 1
  echo.
  echo After Docker Desktop finishes installing, open it and wait for "Engine running".
  echo Then run this script again: scripts\setup-and-run.bat
  exit /b 0
)

docker info >nul 2>nul
if errorlevel 1 (
  echo Docker is installed but the engine is not running.
  echo Open Docker Desktop and wait until it shows "Engine running".
  echo Then run this script again.
  exit /b 1
)

echo Docker is ready. Starting the system...
docker compose up --build -d --scale worker=3
if errorlevel 1 exit /b 1

echo.
echo System started.
echo UI:  http://localhost:3000
echo API: http://localhost:8000/health
echo.
echo To view logs: docker compose logs -f
echo To stop:      scripts\stop.bat
