@echo off
REM Start the stack with 3 workers
docker compose up --build --scale worker=3
