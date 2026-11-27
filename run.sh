#!/usr/bin/env bash
# Script Peluncur Aplikasi Perpustakaan Gunungpati (Mac / Linux)

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" >/dev/null 2>&1 && pwd )"
cd "$DIR"

if [ -d "venv" ]; then
    PYTHON="./venv/bin/python"
else
    PYTHON="python3"
fi

echo "=========================================================="
echo "   Sistem Perpustakaan Kelurahan Gunungpati (KKN)"
echo "   Membuka aplikasi di browser..."
echo "=========================================================="

$PYTHON app.py
