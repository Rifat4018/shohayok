@echo off
rem Creates desktop shortcuts for Shohayok (operator and customer).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $w=New-Object -ComObject WScript.Shell; foreach($n in @('Shohayok','Shohayok Operator','Shohayok Customer')){ $s=$w.CreateShortcut((Join-Path $d ($n+'.lnk'))); $s.TargetPath=(Join-Path (Get-Location) ($n+'.pyw')); $s.WorkingDirectory=(Get-Location).Path; $s.Save() }"
echo Shortcuts created on your Desktop.
pause
