@echo off
:: 1. Force Windows to work in the exact folder this .bat file is in
cd /d "%~dp0"

:: 2. Kill ghost servers
taskkill /F /IM python.exe >nul 2>&1

:: 3. Open the browser
start http://127.0.0.1:5000

:: 4. Run the app using the Windows Python Launcher
py app.py

:: 5. Pause so we can read any errors!
pause