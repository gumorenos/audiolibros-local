# Prepara Windows (WSL2 + driver NVIDIA) y lanza el instalador dentro de Ubuntu. Se puede repetir sin problema.
$ErrorActionPreference = 'Stop'
$distro = 'Ubuntu-24.04'
function Fallo($m) { Write-Host "`nERROR: $m" -ForegroundColor Red; exit 1 }
function Titulo($m) { Write-Host "`n== $m" -ForegroundColor Cyan }

Titulo 'Comprobando Windows y la tarjeta NVIDIA'
$os = Get-CimInstance Win32_OperatingSystem
if ([int]$os.BuildNumber -lt 19044) { Fallo 'Hace falta Windows 10 21H2 o Windows 11. Actualiza Windows.' }
$ramGb = [math]::Round($os.TotalVisibleMemorySize / 1MB)
if ($ramGb -lt 16) { Write-Host "AVISO: tienes $ramGb GB de RAM; se recomiendan 16 GB o mas." -ForegroundColor Yellow }
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if (-not $smi) { Fallo 'No encuentro el driver NVIDIA. Instalalo desde https://www.nvidia.com/drivers (RTX 4070, Windows) y reinicia.' }
$linea = (& nvidia-smi --query-gpu=name,driver_version --format=csv,noheader)
Write-Host "Tarjeta: $linea"
$ver = [version](($linea -split ',')[1].Trim())
if ($ver.Major -lt 580) { Fallo "Tu driver NVIDIA ($ver) es viejo: hace falta la version 580 o superior. Actualizalo en https://www.nvidia.com/drivers y reinicia." }
$libre = [math]::Round((Get-PSDrive C).Free / 1GB)
Write-Host "Espacio libre en C: $libre GB (se necesitan unos 100 GB mientras se instala; quedan ocupados unos 75 GB)"
if ($libre -lt 100) { Fallo 'No hay espacio suficiente en C:. Libera disco y repite.' }

Titulo 'WSL2 y Ubuntu 24.04'
$esAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$distros = ((& wsl.exe -l -q 2>$null) -join '') -replace "`0", ''
if ($distros -notmatch [regex]::Escape($distro)) {
    if (-not $esAdmin) { Fallo 'Falta instalar WSL. Cierra esto, haz clic derecho en INSTALAR.bat > "Ejecutar como administrador", y repite.' }
    Write-Host 'Instalando WSL2 y Ubuntu 24.04. Si pide reiniciar, reinicia y vuelve a abrir INSTALAR.bat.'
    Write-Host 'Cuando Ubuntu pida un usuario y una contrasena, inventa unos y APUNTALOS (la contrasena se usa durante la instalacion).'
    & wsl.exe --install -d $distro
    Write-Host "`nCuando Ubuntu termine de configurarse, cierra su ventana y vuelve a abrir INSTALAR.bat." -ForegroundColor Yellow
    exit 0
}
& wsl.exe --update | Out-Null
& wsl.exe --set-default-version 2 | Out-Null
& wsl.exe -d $distro -- true
if ($LASTEXITCODE -ne 0) { Fallo "No se pudo abrir $distro. Reinicia el PC y repite." }

Titulo 'Instalando dentro de Ubuntu (tarda: descarga unos 60 GB; se puede cortar y repetir)'
# por si el zip pasó por algo que cambió los saltos de línea: los scripts de Linux necesitan LF
Get-ChildItem $PSScriptRoot -Recurse -Include *.sh,*.py,*.txt,*.diff,*.in,*.yaml,*.html | ForEach-Object {
    $t = [IO.File]::ReadAllText($_.FullName); if ($t.Contains("`r`n")) { [IO.File]::WriteAllText($_.FullName, $t.Replace("`r`n", "`n")) } }
$aqui = (& wsl.exe -d $distro -- wslpath -a "$PSScriptRoot").Trim()
& wsl.exe -d $distro -- bash "$aqui/instalar-wsl.sh"
if ($LASTEXITCODE -ne 0) { Fallo 'La instalacion no termino. Vuelve a abrir INSTALAR.bat: sigue donde se quedo.' }
Write-Host "`nLISTO. Usa INICIAR.bat para abrir la pagina de audiolibros." -ForegroundColor Green
