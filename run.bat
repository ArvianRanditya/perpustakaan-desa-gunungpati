@echo off
REM Script Peluncur Aplikasi Perpustakaan Gunungpati (Windows)
title Sistem Perpustakaan Kelurahan Gunungpati
echo ==========================================================
echo    Sistem Perpustakaan Kelurahan Gunungpati (KKN)
echo    Membuka aplikasi di browser...
echo ==========================================================

cd /d "%~dp0"

IF EXIST venv\Scripts\python.exe (
    venv\Scripts\python.exe app.py
) ELSE (
    python app.py
)

pause
