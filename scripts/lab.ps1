param(
    [ValidateSet('start','stop','logs','health','monitor','status','unit','integration','restart','diagnostics','check','export','measure')]
    [string]$Action='health',
    [ValidateSet('http','ssh','ftp','tcp','udp')]
    [string]$Node='http'
)
$ErrorActionPreference='Stop'
$previousPath=$env:Path
$previousLive=$env:SPECTRE_LIVE
Push-Location "$PSScriptRoot/.."
try {
    if (Test-Path D:\Docker\resources\bin\docker.exe) {
        $env:Path="D:\Docker\resources\bin;$env:Path"
    }
    $compose=@('compose','-p','spectre','-f','infrastructure/docker-compose.yml')
    function Invoke-LabCompose {
        docker @compose @args
        if ($LASTEXITCODE) { throw "Compose failed ($LASTEXITCODE)" }
    }
    switch ($Action) {
        start {
            Invoke-LabCompose config -q
            Invoke-LabCompose build central
            Invoke-LabCompose up -d --wait --wait-timeout 90
        }
        stop { Invoke-LabCompose stop }
        logs { Invoke-LabCompose logs --tail 80 -f }
        health { Invoke-LabCompose ps -a }
        monitor { Invoke-LabCompose exec central python -m telemetry monitor }
        status { Invoke-LabCompose exec -T central python -m telemetry status }
        measure { py -3.11 scripts/measure.py }
        check { Invoke-LabCompose exec -T traffic python check.py }
        export { Invoke-LabCompose exec -T central cat /tmp/events.jsonl }
        restart { Invoke-LabCompose restart $Node }
        diagnostics {
            Invoke-LabCompose ps -a
            Invoke-LabCompose logs --tail 30
            docker network inspect spectre-network
            $ids=Invoke-LabCompose ps -q
            if ($ids) { docker stats --no-stream $ids }
        }
        unit { py -3.11 -m pytest tests/unit -q }
        integration {
            $env:SPECTRE_LIVE='1'
            py -3.11 -m pytest tests/integration -q
        }
    }
    if ($LASTEXITCODE) { throw "$Action failed ($LASTEXITCODE)" }
} finally {
    Pop-Location
    $env:Path=$previousPath
    $env:SPECTRE_LIVE=$previousLive
}
