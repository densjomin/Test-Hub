@echo off
rem End of any script: report (+ Unreal log tail if FAILED) -> clipboard -> Notepad.
rem Usage: call "<project>\Scripts\Tools\_finish.bat" "<report.txt>" ["<log.txt>"]
if not defined PY call "%~dp0_find_python.bat"
"%PY%" "%~dp0tools_02_finish.py" %1 %2
