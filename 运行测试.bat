@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
echo ================================================
echo  Run the independent test suite (pytest)
echo ================================================
call scripts\_find_python.bat
if errorlevel 1 (
    pause
    exit /b 1
)
echo Interpreter: %PY_EXE%
%PY_EXE% -m pytest tests -v
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" (
    echo Some tests failed. Please read the output above.
) else (
    echo All tests passed.
)
pause
exit /b %RESULT%
