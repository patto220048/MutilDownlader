@echo off
rem Chạy từ mã nguồn (không cần build). Bản exe nằm ở dist\MutilDownlader\MutilDownlader.exe
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
start "" pythonw main.py
