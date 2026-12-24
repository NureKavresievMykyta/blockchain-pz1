@echo off
cd /d "%~dp0"
set "exe=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if exist "%exe%" (
 "%exe%" %*
) else (
 py %*
)
