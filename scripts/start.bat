@echo off
REM Start the full stack (API, worker, PostgreSQL, Redis, frontend)
cd /d "%~dp0.."
docker compose up --build

