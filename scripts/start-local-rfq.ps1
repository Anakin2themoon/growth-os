[CmdletBinding()]
param(
    [string]$GoogleClientJson,
    [switch]$CopyInboxPassword,
    [string]$Python
)

$ErrorActionPreference = 'Stop'
if (-not $IsWindows -and $PSVersionTable.PSEdition -ne 'Desktop') {
    throw 'This launcher stores the operator password using Windows user encryption.'
}

$repo = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $repo '.runtime'
$null = New-Item -ItemType Directory -Path $runtime -Force
$passwordFile = Join-Path $runtime 'local-rfq-operator.xml'
if (-not (Test-Path -LiteralPath $passwordFile -PathType Leaf)) {
    $bytes = New-Object byte[] 24
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
    } finally {
        $rng.Dispose()
    }
    $initial = ConvertTo-SecureString ([Convert]::ToBase64String($bytes)) -AsPlainText -Force
    $initial | Export-Clixml -LiteralPath $passwordFile
}
$secure = Import-Clixml -LiteralPath $passwordFile
$password = [Net.NetworkCredential]::new('', $secure).Password
if ($CopyInboxPassword) {
    Set-Clipboard -Value $password
    Write-Host 'Operator password copied to the clipboard.'
    return
}

if (-not $Python) {
    $workspacePython = Join-Path (Split-Path -Parent $repo) '.local/py39/Scripts/python.exe'
    $Python = if (Test-Path -LiteralPath $workspacePython -PathType Leaf) { $workspacePython } else { 'python' }
}

$release = Join-Path (Split-Path -Parent $repo) 'china_agri_growth/release.json'
$database = Join-Path $runtime 'local-google-inbox.sqlite3'
$launchArgs = @('-m', 'growth.public', '--port', '3080', '--staff-port', '3081',
                '--release', $release, '--db', $database)
if ($GoogleClientJson) {
    $client = (Resolve-Path -LiteralPath $GoogleClientJson).Path
    $launchArgs += @('--local-google','--google-client-json',$client)
} else {
    $launchArgs += '--review'
}

$previous = $env:GROWTH_STAFF_PASSWORD
$env:GROWTH_STAFF_PASSWORD = $password
Push-Location $repo
try {
    & $Python @launchArgs
    if ($LASTEXITCODE -ne 0) { throw "Local inquiry service exited with code $LASTEXITCODE." }
} finally {
    Pop-Location
    $env:GROWTH_STAFF_PASSWORD = $previous
}
