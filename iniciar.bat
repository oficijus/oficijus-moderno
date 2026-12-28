@echo off
chcp 65001 >nul
title OFICIJUS Moderno (Local)
cd /d "%~dp0"
echo =========================================
echo   OFICIJUS Moderno - 100%% Local / SQLite
echo =========================================
echo.

set "PYCMD="
where py >nul 2>nul && set "PYCMD=py"
if not defined PYCMD (
  where python >nul 2>nul && set "PYCMD=python"
)

if not defined PYCMD (
  echo [!] Python nao encontrado neste computador.
  echo.
  echo Instale gratuitamente em: https://www.python.org/downloads/
  echo IMPORTANTE: na instalacao, marque a opcao "Add python.exe to PATH".
  echo Depois, de um duplo clique em iniciar.bat novamente.
  echo.
  pause
  exit /b 1
)

if not exist "data\oficijus.db" (
  echo [1/2] Primeiro uso detectado! Criando banco de dados local limpo...
  %PYCMD% init_db.py
  if errorlevel 1 (
    echo.
    echo [!] Nao foi possivel inicializar o banco de dados.
    pause
    exit /b 1
  )
  echo.
)

echo Iniciando servidor em http://127.0.0.1:8765 ...
echo Mantenha esta janela aberta enquanto usa o sistema.
echo.
%PYCMD% server.py
pause
