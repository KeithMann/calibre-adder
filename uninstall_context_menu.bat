@echo off
REM Remove "Add to Calibre" context menu entries.
REM Run as Administrator.

for %%e in (.epub .pdf .mobi .azw .azw3 .djvu .rtf .lit .pdb .prc .cbr .cbz .chm .doc .docx .txt .fb2) do (
    echo Removing %%e ...
    reg delete "HKCR\SystemFileAssociations\%%e\shell\AddToCalibre" /f >nul 2>nul
)

reg delete "HKCR\Directory\shell\AddToCalibre" /f >nul 2>nul

echo.
echo Context menu removed.
pause
