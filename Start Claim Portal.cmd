@echo off
setlocal
cd /d "%~dp0"
set "PATH=%~dp0ocr;%PATH%"
set "TESSDATA_PREFIX=%~dp0tessdata"
set "BANK_OCR_TESSDATA_DIR="
set "STREAMLIT_BROWSER_GATHER_USAGE_STATS=false"
"%~dp0ocr\tesseract.exe" --list-langs >nul
if errorlevel 1 goto failed
"%~dp0python\python.exe" -c "import streamlit, pypdfium2; from PIL import Image"
if errorlevel 1 goto failed
echo Open http://127.0.0.1:8501 in your browser.
"%~dp0python\python.exe" -m streamlit run "%~dp0streamlit_ui\app.py" --server.address=127.0.0.1 --server.headless=true --browser.gatherUsageStats=false
if errorlevel 1 goto failed
exit /b 0
:failed
echo Could not start the offline app. Keep the full extracted folder together and share the error above with IT.
pause
exit /b 1
