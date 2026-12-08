@echo off
REM Run lint, type checks, and tests
cd /d "%~dp0.."

ruff check engine
if errorlevel 1 exit /b 1

mypy --config-file engine/mypy.ini --explicit-package-bases engine/app engine/handlers
if errorlevel 1 exit /b 1

python -m pytest -q engine/tests
if errorlevel 1 exit /b 1

