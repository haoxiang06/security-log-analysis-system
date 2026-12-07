@echo off
rem Pick a Python interpreter that has tkinter, matplotlib, python-docx and pytest.
rem Result is exported to the caller as PY_EXE.
setlocal
set "PY_EXE="

if defined PYTHON call :try "%PYTHON%"
if not defined PY_EXE if defined CONDA_PREFIX call :try "%CONDA_PREFIX%\python.exe"
if not defined PY_EXE call :try "python"
if not defined PY_EXE call :try "py -3"
if not defined PY_EXE call :try "D:\anaconda\python.exe"
if not defined PY_EXE if exist "%USERPROFILE%\anaconda3\python.exe" call :try "%USERPROFILE%\anaconda3\python.exe"

if not defined PY_EXE goto notfound

endlocal & set "PY_EXE=%PY_EXE%"
exit /b 0

:try
%~1 -c "import tkinter, matplotlib, docx, pytest" >nul 2>&1
if not errorlevel 1 set "PY_EXE=%1"
exit /b 0

:notfound
echo [ERROR] No Python found with tkinter, matplotlib, python-docx and pytest.
echo.
echo Fix options:
echo   1) python -m pip install -r requirements.txt
echo   2) set PYTHON=C:\path\to\python.exe   then run this script again
exit /b 1
