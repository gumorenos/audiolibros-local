@echo off
rem Doble clic. Puede pedir permiso de administrador y reiniciar el PC; si pasa, vuelve a abrir este archivo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1"
pause
