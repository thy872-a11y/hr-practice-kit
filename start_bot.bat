@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 HR 实操助手（本机离线版）...
echo 关闭这个窗口就等于让机器人下线。
echo.
set "PY=%~dp0..\douyin_kb\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" scripts\bot_server.py
echo.
echo 服务已停止。按任意键关闭。
pause >nul
