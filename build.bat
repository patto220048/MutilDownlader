@echo off
rem Build dist\MutilDownlader\MutilDownlader.exe  (needs: pip install pyinstaller)
cd /d "%~dp0"
python -m pip install -q -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build build_tools\MutilDownlader.spec
if exist ffmpeg.exe copy /y ffmpeg.exe dist\MutilDownlader\ >nul
echo.
echo Xong: dist\MutilDownlader\MutilDownlader.exe
