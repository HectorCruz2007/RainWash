# Programa un respaldo diario de la base de datos (RF-11.7) con el Programador de
# tareas de Windows. Córrelo una vez desde la carpeta del proyecto:
#
#   powershell -ExecutionPolicy Bypass -File scripts\programar_respaldo.ps1
#
# Opcional: -Hora "02:00" para cambiar la hora. Para quitarlo:
#   Unregister-ScheduledTask -TaskName "RainWash - respaldo diario"

param([string]$Hora = "02:00")

$proyecto = Split-Path -Parent $PSScriptRoot
$python = Join-Path $proyecto ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "No encuentro $python. Crea el entorno virtual primero (ver README)."
    exit 1
}

$accion = New-ScheduledTaskAction -Execute $python -Argument "manage.py respaldar" `
    -WorkingDirectory $proyecto
$disparador = New-ScheduledTaskTrigger -Daily -At $Hora
$opciones = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName "RainWash - respaldo diario" -Action $accion `
    -Trigger $disparador -Settings $opciones -Force | Out-Null
Write-Output "Listo: respaldo diario a las $Hora en $(Join-Path $proyecto 'respaldos')."
