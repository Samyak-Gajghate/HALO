@echo off
setlocal
where wsl.exe >nul 2>&1
if errorlevel 1 (
  echo HALO requires WSL 2 with Ubuntu. See CROSS-PLATFORM.md.
  exit /b 1
)
if not defined HALO_WSL_DISTRO set "HALO_WSL_DISTRO=Ubuntu-24.04"
set "mode="
if "%~1"=="" goto launch
if /i "%~1"=="--setup" set "mode=--setup"
if /i "%~1"=="--check" set "mode=--check"
if not defined mode (
  echo Usage: run-windows.cmd [--setup^|--check]
  exit /b 2
)
:launch
wsl.exe -d "%HALO_WSL_DISTRO%" --cd "%~dp0." --exec /bin/sh ./run-ubuntu %mode%
set "status=%errorlevel%"
if not "%status%"=="0" echo HALO failed. Check wsl.exe -l -v and CROSS-PLATFORM.md.
exit /b %status%
