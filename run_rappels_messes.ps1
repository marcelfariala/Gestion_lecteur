$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"
$OutputEncoding = [System.Text.UTF8Encoding]::new()
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()

$projetRappels = $PSScriptRoot
$pythonRappels = Join-Path $projetRappels ".venv\Scripts\python.exe"
$manageRappels = Join-Path $projetRappels "manage.py"
$dossierJournauxRappels = Join-Path $projetRappels "logs"
$journalRappels = Join-Path $dossierJournauxRappels "rappels-messes.log"

if (-not (Test-Path -LiteralPath $dossierJournauxRappels)) {
    New-Item -ItemType Directory -Path $dossierJournauxRappels | Out-Null
}

$horodatageRappels = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

try {
    Push-Location -LiteralPath $projetRappels
    $resultatRappels = & $pythonRappels $manageRappels envoyer_rappels_messes 2>&1
    $codeRappels = $LASTEXITCODE
    Add-Content -LiteralPath $journalRappels -Encoding utf8 -Value (
        "[$horodatageRappels] $($resultatRappels -join ' ')"
    )
    exit $codeRappels
}
catch {
    Add-Content -LiteralPath $journalRappels -Encoding utf8 -Value (
        "[$horodatageRappels] ERREUR: $($_.Exception.Message)"
    )
    exit 1
}
finally {
    Pop-Location
}
