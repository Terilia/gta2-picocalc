@echo off
setlocal
cd /d "%~dp0"

if "%~1"=="" (
    echo GTA 2 PicoCalc Builder and Asset Converter
    echo ------------------------------------------
    set /p GTA_SRC="Enter path to your PC GTA 2 folder (e.g. C:\GTA2): "
    set /p GTA_DST="Enter SD card drive or output folder (e.g. E:\): "
) else (
    set "GTA_SRC=%~1"
    set "GTA_DST=%~2"
    if "%~2"=="" set "GTA_DST=%~dp0output_sd"
)

set "GTA_SRC=%GTA_SRC:"=%"
set "GTA_DST=%GTA_DST:"=%"

where python >nul 2>nul
if %errorlevel%==0 (
    python convert.py "%GTA_SRC%" "%GTA_DST%" %3 %4 %5 %6 %7
) else (
    py -3 convert.py "%GTA_SRC%" "%GTA_DST%" %3 %4 %5 %6 %7
)

if errorlevel 1 (
    echo.
    echo Conversion failed. Make sure Git, Python 3.10+, and dependencies are installed:
    echo   pip install -r requirements.txt
    pause
    exit /b 1
)
echo.
pause
