@echo off
rem One click for live Applink: starts the Shohayok server (callbacks + automations, no window needed)
rem and the ngrok tunnel. Keep both black windows open. The PC must stay on and online.
cd /d "%~dp0"
set NGROK_DOMAIN=arrive-algebra-coastline.ngrok-free.dev
set PORT=8090
where py >nul 2>nul && (set PY=py) || (set PY=python)
start "Shohayok server (keep open)" cmd /k %PY% run_server.py --port %PORT%
timeout /t 3 /nobreak >nul
taskkill /f /im ngrok.exe >nul 2>&1
timeout /t 2 /nobreak >nul
start "ngrok - Shohayok (keep open)" cmd /k ngrok http --url %NGROK_DOMAIN% %PORT%
echo.
echo Started. Test: https://%NGROK_DOMAIN%/sms/receive
echo You can close THIS window. Keep the two other windows open.
pause
