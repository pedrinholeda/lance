@echo off
rem Abre o lance: painel no navegador e o supervisor rodando. Feche esta janela para parar.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ambiente nao instalado. Veja "Instalacao" no README.md.
  pause
  exit /b 1
)
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" lance.py iniciar %*
if errorlevel 1 pause
