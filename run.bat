@echo off
setlocal

cd /d "%~dp0"

if not exist "input" mkdir "input"
if not exist "output" mkdir "output"

set "PY_CMD=python"
where py >nul 2>nul
if %ERRORLEVEL%==0 (
    py -3 --version >nul 2>nul
    if %ERRORLEVEL%==0 set "PY_CMD=py -3"
)

%PY_CMD% "%~dp0uniquize.py" %*
set "EXIT_CODE=%ERRORLEVEL%"

echo.
if not "%EXIT_CODE%"=="0" echo Script finished with exit code %EXIT_CODE%.
pause
exit /b %EXIT_CODE%
