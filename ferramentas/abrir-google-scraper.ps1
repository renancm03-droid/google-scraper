# Abre o Google Scraper no navegador.
# Se o Docker Desktop estiver fechado, abre ele, espera o scraper subir e depois abre o link.

$ErrorActionPreference = 'SilentlyContinue'
$Host.UI.RawUI.WindowTitle = 'Google Scraper'
$url     = 'http://localhost:8080'
$kit     = Join-Path (Split-Path $PSScriptRoot -Parent) 'google-maps-scraper-kit'
$desktop = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
$docker  = 'C:\Program Files\Docker\Docker\resources\bin\docker.exe'

function Test-Scraper {
    try { Invoke-WebRequest "$url/api/v1/jobs" -UseBasicParsing -TimeoutSec 3 | Out-Null; $true } catch { $false }
}

function Wait-Until([scriptblock]$cond, [int]$seconds, [string]$msg) {
    Write-Host "  $msg" -NoNewline
    for ($i = 0; $i -lt $seconds; $i += 3) {
        if (& $cond) { Write-Host ' ok' -ForegroundColor Green; return $true }
        Write-Host '.' -NoNewline; Start-Sleep 3
    }
    Write-Host ' tempo esgotado' -ForegroundColor Red; return $false
}

Write-Host ''
Write-Host '  Google Scraper' -ForegroundColor Cyan
Write-Host ''

if (-not (Test-Scraper)) {
    if (-not (Get-Process 'Docker Desktop' -ErrorAction SilentlyContinue)) {
        Write-Host '  Abrindo o Docker Desktop...'
        Start-Process $desktop
    }
    $engine = Wait-Until { & $docker info *> $null; $LASTEXITCODE -eq 0 } 180 'Esperando o Docker iniciar'
    if ($engine) {
        & $docker compose -f (Join-Path $kit 'docker-compose.yml') up -d *> $null
        $ok = Wait-Until { Test-Scraper } 90 'Esperando o scraper responder'
    }
    if (-not ($engine -and $ok)) {
        Write-Host ''
        Write-Host '  Nao consegui iniciar o scraper. Abra o Docker Desktop, espere "Engine running"' -ForegroundColor Yellow
        Write-Host '  e clique no atalho de novo.' -ForegroundColor Yellow
        Read-Host '  Enter para fechar'
        exit 1
    }
}

Write-Host "  Abrindo $url"
Start-Process $url
Start-Sleep 1
