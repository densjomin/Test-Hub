@echo off
chcp 65001 >nul
setlocal
set "HERE=%~dp0"
if not exist "%HERE%out" mkdir "%HERE%out"
echo === BUILD: project code (RUN_BUILD) ===
call "%HERE%_find_python.bat"
if not defined PY (
  echo FAILED: Python not found. Unreal Engine 5 must be installed.
  pause
  exit /b 1
)
"%PY%" "%HERE%tools_07_build.py"
call "%HERE%_finish.bat" "%HERE%out\build_report.txt"
pause
