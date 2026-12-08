@echo off
REM Demo: register a workflow, start a run, and poll status.
REM Prereq: stack running (scripts\start.bat or scripts\start-scaled.bat)
cd /d "%~dp0.."
powershell -ExecutionPolicy Bypass -File "%~dp0..\examples\demo.ps1"

