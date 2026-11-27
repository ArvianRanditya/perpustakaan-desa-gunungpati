@echo off
REM Script Membungkus Aplikasi Jadi .EXE dengan PyInstaller (Windows)
title Build EXE Perpustakaan Gunungpati
cd /d "%~dp0"

echo Menginstall PyInstaller...
IF EXIST venv\Scripts\pip.exe (
    venv\Scripts\pip.exe install pyinstaller
    venv\Scripts\pyinstaller.exe --onefile --noconsole --name "Perpustakaan-Gunungpati" --add-data "templates;templates" --add-data "static;static" app.py
) ELSE (
    pip install pyinstaller
    pyinstaller --onefile --noconsole --name "Perpustakaan-Gunungpati" --add-data "templates;templates" --add-data "static;static" app.py
)

echo.
echo ======================================================================
echo Build selesai! File EXE tersimpan di folder 'dist\Perpustakaan-Gunungpati.exe'
echo Salin file tersebut ke folder kerja bersama folder 'data\' dan 'backup\'.
echo ======================================================================
pause
