# Run on Windows with the publisher certificate in CurrentUser\My and its hardware-backed signing provider.
param(
    [Parameter(Mandatory)][string]$InputMsi,
    [Parameter(Mandatory)][ValidatePattern('^[0-9A-Fa-f]{40}$')][string]$Thumbprint,
    [Parameter(Mandatory)][string]$OutputDirectory
)
$ErrorActionPreference = 'Stop'
$signTool = (Get-Command signtool.exe -CommandType Application).Source
$cert = Get-Item "Cert:\CurrentUser\My\$Thumbprint"
if (!$cert.HasPrivateKey -or $cert.NotAfter -le [datetime]::Now) { throw 'Signing identity unavailable or expired.' }
$temp = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid()))
try {
    $msi = Join-Path $temp.FullName 'VastGrasp-x64.msi'
    Copy-Item -LiteralPath $InputMsi -Destination $msi
    & $signTool sign /sha1 $Thumbprint /fd SHA256 /tr https://timestamp.digicert.com /td SHA256 $msi
    if ($LASTEXITCODE -ne 0) { throw 'Signing failed.' }
    & $signTool verify /pa /all /tw $msi
    if ($LASTEXITCODE -ne 0) { throw 'Publisher or timestamp verification failed.' }
    $signature = Get-AuthenticodeSignature -LiteralPath $msi
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Thumbprint -ne $Thumbprint -or !$signature.TimeStamperCertificate) {
        throw 'The expected trusted publisher and timestamp are required.'
    }
    $null = New-Item -ItemType Directory -Force -Path $OutputDirectory
    Copy-Item -LiteralPath $msi -Destination (Join-Path $OutputDirectory 'VastGrasp-x64.msi')
} finally { Remove-Item -LiteralPath $temp.FullName -Recurse -Force }
