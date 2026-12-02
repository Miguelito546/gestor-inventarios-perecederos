@echo off
rem Copia todos los datos de la base actual a la base de [base_nueva] (por ejemplo, de Aiven a TiDB).
rem Los pasos estan en LEEME.txt, seccion "Mudar la base a TiDB".
cd /d "%~dp0"
if exist GestorInventarios.exe (
  start "" GestorInventarios.exe --mudar-base
) else (
  python -m app.mudanza
  pause
)
