@echo off
setlocal
if not exist "%~dp0HALO.html" (
  echo HALO.html is missing. Extract the whole ZIP first.
  pause
  exit /b 1
)
if /i "%~1"=="--check" (
  echo HALO Portable is available.
  exit /b 0
)
start "" "%~dp0HALO.html"
