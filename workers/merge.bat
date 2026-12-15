@echo off
REM Switch code page to UTF-8 to ensure file output is correctly encoded.
chcp 65001 >nul

setlocal enabledelayedexpansion

REM Set the output filename
set OUTPUT_FILE=001.py

REM Delete the output file if it already exists
if exist "%OUTPUT_FILE%" del "%OUTPUT_FILE%"

REM Merge all .py files in the current directory
for %%f in (*.py) do (
    if not "%%f"=="%OUTPUT_FILE%" (
        echo # === File Start: %%f ===>>"%OUTPUT_FILE%"
        type "%%f">>"%OUTPUT_FILE%"
        echo.>>"%OUTPUT_FILE%"
        echo # === File End: %%f ===>>"%OUTPUT_FILE%"
        echo.>>"%OUTPUT_FILE%"
    )
)

echo All Python source files have been merged into %OUTPUT_FILE%
pause