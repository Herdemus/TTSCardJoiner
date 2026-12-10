@echo off
rem Build TTS Card Joiner v1.8.9 into a single exe (PyInstaller)
setlocal
cd /d "%~dp0"
set "APPVER=1.8.9"
set "NAME=TTSCardJoiner_v%APPVER%"

py -3 -m pip install --upgrade pyinstaller pillow tkinterdnd2
if errorlevel 1 goto :fail

py -3 -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "%NAME%" ^
  --icon "TTSCardJoiner_v%APPVER%.ico" ^
  --collect-all tkinterdnd2 ^
  "%NAME%.py"
if errorlevel 1 goto :fail

move /y "dist\%NAME%.exe" "%~dp0" >nul
rmdir /s /q build dist 2>nul
del /q "%NAME%.spec" 2>nul
echo.
echo Done: %~dp0%NAME%.exe
pause
exit /b 0

:fail
echo.
echo Build FAILED.
pause
exit /b 1








