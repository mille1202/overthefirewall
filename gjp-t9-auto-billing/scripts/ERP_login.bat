@echo off
chcp 65001 >nul
rem 一键启动+登录 ERP。放在 scripts 目录下，双击即可。
rem 前提：先把 assets\login.example.json 复制为仓库根目录的 login.json 并填好密码。
set SCRIPT_DIR=%~dp0
set PY=D:\python\python.exe
if not exist "%PY%" set PY=python

echo Starting Grasp ERP...
start "" "D:\GraspServer\GMCloud\GraspCloudERP.exe"
echo Waiting for login window and logging in...
"%PY%" "%SCRIPT_DIR%login_only.py"
echo.
echo Done. ERP should be logged in. You can close this window.
timeout /t 5 >nul
