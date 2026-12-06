# Windows x64 device MSI

Build on the Windows runner with Python 3.11+ and WiX 3 (candle.exe and light.exe in the same bin directory). Linux development builds use wixl. The builder reads both dependencies locally, verifies their hashes before extraction and installs the encoder under Program Files beside the embedded CPython runtime. The Start menu opens the common browser dashboard through pythonw.

```powershell
$work = Join-Path $env:RUNNER_TEMP 'vg-windows'
New-Item -ItemType Directory -Force $work | Out-Null
$zip = Join-Path $work 'python-3.14.10-embed-amd64.zip'
$encoder = Join-Path $work 'ffmpeg-9.1-essentials_build.zip'
$msi = Join-Path $work 'VastGrasp-x64-test.msi'
Invoke-WebRequest 'https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip' -OutFile $zip
Invoke-WebRequest 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip' -OutFile $encoder
$window = Join-Path $work 'VastGrasp.exe'
powershell -ExecutionPolicy Bypass -File packaging/windows/window.ps1 $window
if ($LASTEXITCODE) { exit $LASTEXITCODE }
python packaging/windows/build.py $zip $msi --ffmpeg-zip $encoder --window $window
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$result = Start-Process msiexec.exe -ArgumentList "/i `"$msi`" /qn /norestart" -Wait -PassThru
if ($result.ExitCode) { exit $result.ExitCode }
$app = Join-Path $env:ProgramFiles 'VastGrasp Lokale KI'
$python = Join-Path $app 'runtime/python.exe'
& $python -I tests/test_windows_cpu.py -v
if ($LASTEXITCODE) { exit $LASTEXITCODE }
python tests/native_acceptance.py --python $python --entry (Join-Path $app device.py)
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $python -I tests/native_pairing.py $app
exit $LASTEXITCODE
```

The acceptance harness uses an independent ffprobe on PATH and disposable local credentials. The native kernel tests check Job Object membership, memory and CPU limits, the 60% hard cap under one-bit process affinity, parent death, the wall clock watchdog and writes across the 16 MiB boundary. Wine can run the encoder and transport. Its Job Object and byte-range lock implementations differ from Windows.

## Inputs and distribution

| Input | SHA-256 |
|---|---|
| CPython 3.14.10 Windows x64 embeddable ZIP | `90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159` |
| Gyan FFmpeg 9.1 x64 essentials ZIP | `b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd` |
| Extracted FFmpeg executable | `ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07` |

The installed licenses directory includes the vendor GPLv3 text and exact FFmpeg source revision. The archive digest was cross-checked against Gyan's checksum and the GitHub release asset digest. The vendor build also links third-party libraries. Arrange availability of corresponding source, patches and build scripts before public redistribution. [Publisher checksum](https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip.sha256) · [Vendor release](https://github.com/GyanD/codexffmpeg/releases/tag/9.1) · [FFmpeg sources](https://github.com/FFmpeg/FFmpeg/tree/74e4393595cf2b5857f0da925c4e0dd74ea306e5)

The CI MSI stays on the runner. The public Windows release uses `release.ps1` on the publisher's signing host with the intended Authenticode certificate and trusted timestamp.
