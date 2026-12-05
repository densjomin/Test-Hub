@echo off
chcp 65001 >nul
setlocal
set "HERE=%~dp0"
set "REPORT=sorter_stop_report.txt"
if not exist "%HERE%out" mkdir "%HERE%out"
echo === SORTER: stop and remove from autostart ===
set "PY="
for /d %%D in ("C:\Program Files\Epic Games\UE_5*") do if exist "%%~D\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" set "PY=%%~D\Engine\Binaries\ThirdParty\Python3\Win64\python.exe"
if not defined PY for /d %%D in ("D:\Epic Games\UE_5*" "E:\Epic Games\UE_5*" "L:\Epic Games\UE_5*") do if exist "%%~D\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" set "PY=%%~D\Engine\Binaries\ThirdParty\Python3\Win64\python.exe"
if not defined PY for %%P in (python.exe py.exe) do if not defined PY if not "%%~$PATH:P"=="" set "PY=%%~$PATH:P"
if not defined PY (
  echo FAILED: Python not found. Unreal Engine 5 must be installed.
  echo FAILED: Python not found. Unreal Engine 5 must be installed.> "%HERE%out\%REPORT%"
  start "" notepad "%HERE%out\%REPORT%"
  pause
  exit /b 1
)
"%PY%" "%HERE%sorter_01_main.py" remove
start "" notepad "%HERE%out\%REPORT%"
pause
