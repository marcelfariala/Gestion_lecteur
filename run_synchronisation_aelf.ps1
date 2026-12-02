$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$OutputEncoding = [System.Text.UTF8Encoding]::new()
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()

$projetAelf = $PSScriptRoot
$pythonAelf = Join-Path $projetAelf ".venv\Scripts\python.exe"
$manageAelf = Join-Path $projetAelf "manage.py"
$dossierJournauxAelf = Join-Path $projetAelf "logs"
$journalAelf = Join-Path $dossierJournauxAelf "synchronisation-aelf.log"

if (-not (Test-Path -LiteralPath $dossierJournauxAelf)) {
    New-Item -ItemType Directory -Path $dossierJournauxAelf | Out-Null
}

$horodatageAelf = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

try {
    Push-Location -LiteralPath $projetAelf
    $resultatAelf = & $pythonAelf $manageAelf synchroniser_lectures_aelf --jours 90 2>&1
    $codeAelf = $LASTEXITCODE
    Add-Content -LiteralPath $journalAelf -Encoding utf8 -Value (
        "[$horodatageAelf] $($resultatAelf -join ' ')"
    )
    exit $codeAelf
}
catch {
    Add-Content -LiteralPath $journalAelf -Encoding utf8 -Value (
        "[$horodatageAelf] ERREUR: $($_.Exception.Message)"
    )
    exit 1
}
finally {
    Pop-Location
}
