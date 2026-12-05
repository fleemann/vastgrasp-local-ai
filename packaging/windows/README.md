# Windows x64 device MSI

Build on the Windows runner with Python 3.11+ and WiX 3 (candle.exe and light.exe in the same bin directory). Linux development builds use wixl. The builder reads both dependencies locally, verifies their hashes before extraction and installs the encoder under Program Files beside the embedded CPython runtime. The Start menu opens the common browser dashboard through pythonw.

```powershell
$work = Join-Path $env:RUNNER_TEMP 'vg-windows'
New-Item -ItemType Directory -Force $work | Out-Null
$zip = Join-Path $work 'python-3.14.10-embed-amd64.zip'
$wheel = Join-Path $work 'imageio_ffmpeg-0.6.0-py3-none-win_amd64.whl'
$msi = Join-Path $work 'VastGrasp-x64-test.msi'
Invoke-WebRequest 'https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip' -OutFile $zip
python -m pip download --no-deps --only-binary=:all: --platform win_amd64 --dest $work imageio-ffmpeg==0.6.0
if ($LASTEXITCODE) { exit $LASTEXITCODE }
python packaging/windows/build.py $zip $msi --ffmpeg-wheel $wheel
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
| imageio-ffmpeg 0.6.0 Windows x64 wheel | `02fa47c83703c37df6bfe4896aab339013f62bf02c5ebf2dce6da56af04ffc0a` |
| Extracted FFmpeg executable | `2ce797a0f88d7f067180338fb227f7b1928ea727bd9a4d7a1d022f7c52af71a3` |

The wheel contains the same executable as the upstream Gyan 7.1 essentials ZIP. The installed licenses directory includes the vendor GPLv3 text, imageio's license and the FFmpeg source revision. The wheel pin reproduces the executable bytes. The vendor build also links third-party libraries. Arrange availability of corresponding source, patches and build scripts for the distributed binary before public redistribution. [PyPI wheel](https://pypi.org/project/imageio-ffmpeg/0.6.0/#files) · [Vendor archive and source revision](https://github.com/GyanD/codexffmpeg/releases/tag/7.1) · [FFmpeg sources](https://github.com/FFmpeg/FFmpeg/tree/b08d7969c550a804a59511c7b83f2dd8cc0499b8)

The CI MSI stays on the runner. The public Windows release uses `release.ps1` on the publisher's signing host with the intended Authenticode certificate and trusted timestamp.
