@echo off
setlocal

set "ROOT=%~dp0"
set "PYTHON_EXE=%ROOT%.venv\Scripts\python.exe"

if not exist "%PYTHON_EXE%" (
  echo Missing virtual environment: %PYTHON_EXE%
  exit /b 1
)

for /f "delims=" %%F in ('where /r "%LOCALAPPDATA%\Microsoft\WinGet\Packages" ffmpeg.exe 2^>nul') do (
  set "PATH=%%~dpF;%PATH%"
  goto :ffmpeg_ready
)

:ffmpeg_ready
"%PYTHON_EXE%" -m pytest %*
exit /b %ERRORLEVEL%
