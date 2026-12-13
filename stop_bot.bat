@echo off
chcp 65001 >nul
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -like '*bot_server*' } | ForEach-Object { Write-Output ('已停止 ' + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force }"
echo.
echo 按任意键关闭。
pause >nul
