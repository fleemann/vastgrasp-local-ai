# Builds the native device window (VastGrasp.exe) with the C# compiler that is part of Windows.
# Usage: powershell -ExecutionPolicy Bypass -File packaging\windows\window.ps1 C:\out\VastGrasp.exe
param([Parameter(Mandatory)][string]$Output)
$ErrorActionPreference = 'Stop'
$framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$csc = Join-Path $framework 'csc.exe'
if (!(Test-Path $csc)) { throw '.NET Framework 4 compiler not found.' }
$source = Join-Path $PSScriptRoot 'window.cs'
$png = [IO.File]::ReadAllBytes((Join-Path $PSScriptRoot '..\linux\com.vastgrasp.LocalAI.png'))
$work = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid()))
try {
    # An icon file may carry one PNG as it is: 6 bytes of header, 16 bytes of directory, then the image.
    $icon = Join-Path $work.FullName 'window.ico'
    $stream = [IO.File]::Create($icon)
    $writer = New-Object IO.BinaryWriter $stream
    $writer.Write([uint16]0); $writer.Write([uint16]1); $writer.Write([uint16]1)
    $writer.Write([byte]0); $writer.Write([byte]0); $writer.Write([byte]0); $writer.Write([byte]0)
    $writer.Write([uint16]1); $writer.Write([uint16]32); $writer.Write([uint32]$png.Length); $writer.Write([uint32]22)
    $writer.Write($png); $writer.Close()
    $refs = 'WPF\PresentationFramework.dll', 'WPF\PresentationCore.dll', 'WPF\WindowsBase.dll', 'System.Xaml.dll',
            'System.Web.Extensions.dll' | ForEach-Object { '/r:' + (Join-Path $framework $_) }
    $target = Join-Path $work.FullName 'VastGrasp.exe'
    & $csc /nologo /target:winexe /platform:anycpu /optimize+ /warnaserror+ "/out:$target" "/win32icon:$icon" $refs $source
    if ($LASTEXITCODE -ne 0) { throw 'Compilation failed.' }
    $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Output)
    Copy-Item -LiteralPath $target -Destination $Output -Force
    (Get-FileHash -Algorithm SHA256 -LiteralPath $Output).Hash.ToLower() + '  ' + $Output
} finally { Remove-Item -LiteralPath $work.FullName -Recurse -Force }
