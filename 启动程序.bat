@echo off
setlocal
cd /d "%~dp0"
echo ================================================
echo  Security Log Analyzer - starting GUI
echo ================================================
call scripts\_find_python.bat
if errorlevel 1 (
    pause
    exit /b 1
)
echo Interpreter: %PY_EXE%
%PY_EXE% app.py
if errorlevel 1 (
    echo.
    echo The program exited with an error. Please keep the message above.
    pause
    exit /b 1
)
endlocal
