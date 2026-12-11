@echo off
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
cd /d "%~dp0"
echo ================================================
echo  Full experiment reproduction
echo  data - tests - experiments - charts
echo  It may take a few minutes. Keep this window open.
echo ================================================
call scripts\_find_python.bat
if errorlevel 1 (
    pause
    exit /b 1
)
echo Interpreter: %PY_EXE%
%PY_EXE% scripts\run_all_experiments.py %*
set "RESULT=%ERRORLEVEL%"
echo.
if not "%RESULT%"=="0" (
    echo Reproduction did not finish successfully. See results\runs for the log.
) else (
    echo Done. CSV, charts and run logs are in the results folder.
)
pause
exit /b %RESULT%
