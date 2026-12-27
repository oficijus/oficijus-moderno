@echo off
chcp 65001 >nul
title OFICIJUS Moderno (Local)
cd /d "%~dp0"
echo =========================================
echo   OFICIJUS Moderno - 100%% Local / SQLite
echo =========================================
echo Iniciando servidor em http://127.0.0.1:8765 ...
echo Mantenha esta janela aberta enquanto usa o sistema.
echo.
where py >nul 2>nul
if %errorlevel%==0 (
  py server.py
) else (
  python server.py
)
pause
