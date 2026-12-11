@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
echo ================================================
echo  Build the Word report from real CSV and screenshots
echo ================================================
call scripts\_find_python.bat
if errorlevel 1 (
    pause
    exit /b 1
)
echo Interpreter: %PY_EXE%
%PY_EXE% scripts\build_report.py
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" (
    echo Failed. Check that docs\templates\the template exists.
) else (
    echo Report generated in the docs folder.
)
pause
exit /b %RESULT%
