@echo off
REM Install "Add to Calibre" context menu for supported ebook formats.
REM Run as Administrator.

set PYTHON_PATH=python
set SCRIPT_PATH=%~dp0

REM Supported extensions
for %%e in (.epub .pdf .mobi .azw .azw3 .djvu .rtf .lit .pdb .prc .cbr .cbz .chm .doc .docx .txt .fb2) do (
    echo Registering %%e ...
    reg add "HKCR\SystemFileAssociations\%%e\shell\AddToCalibre" /ve /d "Add to Calibre" /f >nul
    reg add "HKCR\SystemFileAssociations\%%e\shell\AddToCalibre" /v "Icon" /d "%SCRIPT_PATH%calibre_adder\icon.ico" /f >nul 2>nul
    reg add "HKCR\SystemFileAssociations\%%e\shell\AddToCalibre\command" /ve /d "\"%PYTHON_PATH%\" -m calibre_adder \"%%1\"" /f >nul
)

REM Also add for directories (batch mode)
reg add "HKCR\Directory\shell\AddToCalibre" /ve /d "Add all books to Calibre" /f >nul
reg add "HKCR\Directory\shell\AddToCalibre\command" /ve /d "\"%PYTHON_PATH%\" -m calibre_adder \"%%1\"" /f >nul

echo.
echo Context menu installed. You may need to restart Explorer.
echo.
echo NOTE: Edit this script to set PYTHON_PATH if python is not on your PATH.
pause
