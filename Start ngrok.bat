@echo off
title ngrok - Shohayok (keep this window open)
rem Change the address below if your ngrok domain is different.
set NGROK_DOMAIN=arrive-algebra-coastline.ngrok-free.dev
set PORT=8090
taskkill /f /im ngrok.exe >nul 2>&1
timeout /t 2 /nobreak >nul
ngrok http --url %NGROK_DOMAIN% %PORT%
pause
