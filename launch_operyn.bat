@echo off
setlocal
cd /d "%~dp0"

if not exist "src\operyn\desktop\shell.py" (
    echo [ERROR] Could not find src\operyn\desktop\shell.py
    echo Make sure launch_operyn.bat stays in the Operyn repository root.
    pause
    exit /b 1
)

where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "src\operyn\desktop\shell.py"
    exit /b 0
)

where python >nul 2>nul
if %errorlevel%==0 (
    start "" python "src\operyn\desktop\shell.py"
    exit /b 0
)

echo [ERROR] Python 3.10+ was not found on PATH.
echo Install Python from https://www.python.org/downloads/ and try again.
pause
exit /b 1
