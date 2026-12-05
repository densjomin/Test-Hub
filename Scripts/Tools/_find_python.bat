@echo off
rem Finds Python of Unreal Engine 5 (or any Python) and puts it into PY.
set "PY="
for /d %%D in ("C:\Program Files\Epic Games\UE_5*") do if exist "%%~D\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" set "PY=%%~D\Engine\Binaries\ThirdParty\Python3\Win64\python.exe"
if not defined PY for /d %%D in ("D:\Epic Games\UE_5*" "E:\Epic Games\UE_5*" "L:\Epic Games\UE_5*") do if exist "%%~D\Engine\Binaries\ThirdParty\Python3\Win64\python.exe" set "PY=%%~D\Engine\Binaries\ThirdParty\Python3\Win64\python.exe"
if not defined PY for %%P in (python.exe py.exe) do if not defined PY if not "%%~$PATH:P"=="" set "PY=%%~$PATH:P"
