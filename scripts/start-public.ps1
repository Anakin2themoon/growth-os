[CmdletBinding()]
param(
    [Parameter(Mandatory)][uri]$Origin,
    [Parameter(Mandatory)][string]$Release,
    [Parameter(Mandatory)][string]$Database,
    [ValidateRange(1,65535)][int]$Port = 3082,
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
$releasePath = (Resolve-Path -LiteralPath $Release).Path
$databasePath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Database)
if ($Python -ne 'python') {
    $Python = (Resolve-Path -LiteralPath $Python).Path
}
$null = New-Item -Path (Split-Path -Parent $databasePath) -ItemType Directory -Force
$savedOrigin = $env:GROWTH_PUBLIC_ORIGIN
$env:GROWTH_PUBLIC_ORIGIN = $Origin.OriginalString
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    & $Python -m growth.public --port $Port --release $releasePath --db $databasePath
    if ($LASTEXITCODE -ne 0) { throw "Public portal exited with code $LASTEXITCODE." }
} finally {
    Pop-Location
    $env:GROWTH_PUBLIC_ORIGIN = $savedOrigin
}
