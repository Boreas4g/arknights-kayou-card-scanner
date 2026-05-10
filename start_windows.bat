@echo off
setlocal
cd /d "%~dp0"

set "PYTHON="
set "INSTALL_TRIED="

:find_python
where py >nul 2>nul
if not errorlevel 1 (
  py -3.9 --version >nul 2>nul
  if not errorlevel 1 set "PYTHON=py -3.9"
)

if "%PYTHON%"=="" (
  where python >nul 2>nul
  if not errorlevel 1 (
    python --version >nul 2>nul
    if not errorlevel 1 set "PYTHON=python"
  )
)

if "%PYTHON%"=="" (
  if "%INSTALL_TRIED%"=="1" (
    echo Python was installed, but this window cannot find it yet.
    echo Please close this window and run start_windows.bat again.
    pause
    exit /b 1
  )
  echo Python was not found. Installing Python 3.9 with winget...
  where winget >nul 2>nul
  if errorlevel 1 (
    echo winget was not found on this computer.
    echo Please install "App Installer" from Microsoft Store, then run this file again.
    pause
    exit /b 1
  )
  winget install --id Python.Python.3.9 --source winget --accept-package-agreements --accept-source-agreements
  if errorlevel 1 (
    echo Python installation failed.
    pause
    exit /b 1
  )
  set "INSTALL_TRIED=1"
  set "PATH=%LocalAppData%\Programs\Python\Python39;%LocalAppData%\Programs\Python\Python39\Scripts;%PATH%"
  set "PYTHON="
  goto find_python
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PYTHON% -m venv .venv
  if errorlevel 1 (
    echo Failed to create virtual environment.
    pause
    exit /b 1
  )
)

call ".venv\Scripts\activate.bat"

echo Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo Failed to install dependencies.
  pause
  exit /b 1
)

echo.
echo Project is starting...
echo Open http://127.0.0.1:5000 in your browser.
echo.
python app.py

pause
