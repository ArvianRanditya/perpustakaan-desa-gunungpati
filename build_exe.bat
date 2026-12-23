@echo off
REM Script Membungkus Aplikasi Jadi .EXE dengan PyInstaller (Windows)
title Build EXE Perpustakaan Gunungpati
cd /d "%~dp0"

echo Menyiapkan dependensi dan PyInstaller...
IF EXIST venv\Scripts\pip.exe (
    venv\Scripts\pip.exe install -r requirements.txt pyinstaller
    venv\Scripts\pyinstaller.exe --noconfirm --onefile --noconsole --name "Perpustakaan-Gunungpati" --icon "static\img\app-icon.ico" --add-data "templates;templates" --add-data "static;static" --collect-all openpyxl --collect-all webview --collect-all pythonnet --collect-all clr_loader app.py
) ELSE (
    pip install -r requirements.txt pyinstaller
    pyinstaller --noconfirm --onefile --noconsole --name "Perpustakaan-Gunungpati" --icon "static\img\app-icon.ico" --add-data "templates;templates" --add-data "static;static" --collect-all openpyxl --collect-all webview --collect-all pythonnet --collect-all clr_loader app.py
)

IF NOT EXIST dist\data mkdir dist\data
IF NOT EXIST dist\backup mkdir dist\backup

echo.
echo ======================================================================
echo Build selesai! File EXE tersimpan di folder 'dist\Perpustakaan-Gunungpati.exe'
echo Pastikan folder 'data\' dan 'backup\' tetap berada di sebelah file .exe.
echo ======================================================================
pause
