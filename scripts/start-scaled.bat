@echo off
REM Start the stack with 3 workers
cd /d "%~dp0.."
docker compose up --build --scale worker=3

