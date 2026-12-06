$ErrorActionPreference = 'Stop'
if (Test-Path (Join-Path $env:ProgramFiles 'VastGrasp Lokale KI')) { throw 'Use a fresh Windows test machine.' }
$work = Join-Path ([IO.Path]::GetTempPath()) ('vastgrasp-' + [Guid]::NewGuid())
New-Item -ItemType Directory $work | Out-Null
$zip = Join-Path $work 'python.zip'
Invoke-WebRequest 'https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip' -OutFile $zip
$encoder = Join-Path $work 'ffmpeg-9.1-essentials_build.zip'
Invoke-WebRequest 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip' -OutFile $encoder
if (-not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
  choco install ffmpeg -y --no-progress
  if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
$msi = Join-Path $work 'VastGrasp-x64.msi'
$window = Join-Path $work 'VastGrasp.exe'
powershell -ExecutionPolicy Bypass -File packaging/windows/window.ps1 $window
if ($LASTEXITCODE) { exit $LASTEXITCODE }
python packaging/windows/build.py $zip $msi --ffmpeg-zip $encoder --window $window
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$install = Start-Process msiexec -Wait -PassThru -ArgumentList "/i `"$msi`" /qn /norestart"
if ($install.ExitCode -notin 0,3010) { throw "MSI installation failed: $($install.ExitCode)" }
try {
  $client = Join-Path $env:ProgramFiles 'VastGrasp Lokale KI'
  $python = Join-Path $client 'runtime/python.exe'
  python tests/native_acceptance.py --python $python --entry (Join-Path $client 'device.py')
  if ($LASTEXITCODE) { exit $LASTEXITCODE }
  & $python -I tests/native_pairing.py $client
  if ($LASTEXITCODE) { exit $LASTEXITCODE }
  & $python -I tests/native_history.py (Join-Path $client device.py)
  if ($LASTEXITCODE) { exit $LASTEXITCODE }
  & $python -I tests/test_windows_cpu.py -v
  if ($LASTEXITCODE) { exit $LASTEXITCODE }
} finally {
  $remove = Start-Process msiexec -Wait -PassThru -ArgumentList "/x `"$msi`" /qn /norestart"
  if ($remove.ExitCode -notin 0,3010) { throw "MSI removal failed: $($remove.ExitCode)" }
}
