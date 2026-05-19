@echo off
setlocal

set "ROOT=%~dp0"
set "PYTHON_EXE=%ROOT%.venv\Scripts\python.exe"
set "HF_HUB_DISABLE_SYMLINKS_WARNING=1"

if not exist "%PYTHON_EXE%" (
  echo Missing virtual environment: %PYTHON_EXE%
  echo Run: C:\Users\MN\AppData\Local\Programs\Python\Python312\python.exe -m venv .venv
  exit /b 1
)

for /f "delims=" %%F in ('where /r "%LOCALAPPDATA%\Microsoft\WinGet\Packages" ffmpeg.exe 2^>nul') do (
  set "PATH=%%~dpF;%PATH%"
  goto :ffmpeg_ready
)

:ffmpeg_ready
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo Missing ffmpeg.exe. Install FFmpeg or restart the shell after winget install.
  exit /b 1
)
where ffprobe >nul 2>nul
if errorlevel 1 (
  echo Missing ffprobe.exe. Install FFmpeg or restart the shell after winget install.
  exit /b 1
)
"%PYTHON_EXE%" -m app.cli %*
exit /b %ERRORLEVEL%
