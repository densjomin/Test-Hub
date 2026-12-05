@echo off
chcp 65001 >nul
setlocal
set "HERE=%~dp0"
if not exist "%HERE%out" mkdir "%HERE%out"
echo === POMOSHNIK: popup check ===
> "%HERE%out\popup_check.txt" echo POPUP CHECK
>> "%HERE%out\popup_check.txt" echo If you see this, the popup button works.
>> "%HERE%out\popup_check.txt" echo.
>> "%HERE%out\popup_check.txt" echo POPUP_OK
>> "%HERE%out\popup_check.txt" echo FINISHED
call "%HERE%..\Tools\_finish.bat" "%HERE%out\popup_check.txt"
