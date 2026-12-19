@echo off
rem Arranca la pagina de audiolibros. Deja esta ventana abierta mientras la uses; al cerrarla se detiene.
start "" /min powershell -NoProfile -Command "for($i=0;$i -lt 90;$i++){try{Invoke-WebRequest http://localhost:8610/healthz -UseBasicParsing -TimeoutSec 2 | Out-Null; Start-Process http://localhost:8610; break}catch{Start-Sleep 2}}"
wsl -d Ubuntu-24.04 -- bash -lc "$HOME/audiolibros/iniciar.sh"
pause
