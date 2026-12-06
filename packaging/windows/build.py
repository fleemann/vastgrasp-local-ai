"""Build an MSI with the official embeddable CPython. Run release.ps1 before publishing."""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile

VERSION = "1.13.0"
FFMPEG_ZIP = "ffmpeg-9.1-essentials_build.zip"
FFMPEG_ZIP_SHA256 = "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd"
ENCODER = "ffmpeg-9.1-essentials_build/bin/ffmpeg.exe"
ENCODER_SHA256 = "ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07"
RUNTIME_SHA256 = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "packaging"))
from payload import FILES, stage

UPGRADE = uuid.UUID("42ca1156-4ce5-4c0b-a61e-88b3b243b1f1")


def guid(name):
    return str(uuid.uuid5(UPGRADE, name)).upper()


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def stage_encoder(work, ffmpeg_zip):
    if digest(ffmpeg_zip) != FFMPEG_ZIP_SHA256:
        raise ValueError("Unexpected SHA-256 for the Gyan FFmpeg 9.1 essentials ZIP")
    binary = work / "bin" / "ffmpeg.exe"
    binary.parent.mkdir()
    notices = work / "licenses"
    notices.mkdir()
    with zipfile.ZipFile(ffmpeg_zip) as archive:
        with archive.open(ENCODER) as source, binary.open("wb") as target:
            shutil.copyfileobj(source, target, length=1024**2)
    if digest(binary) != ENCODER_SHA256:
        raise ValueError("Unexpected Windows FFmpeg executable")
    for name in ("FFmpeg-SOURCES.txt", "FFmpeg-GPL-3.txt"):
        shutil.copyfile(Path(__file__).with_name(name), notices / name)


def compile_msi(work):
    wixl = shutil.which("wixl")
    if wixl:
        subprocess.run([wixl, "-a", "x64", "-o", "test.msi", "build.wxs"], cwd=work, check=True)
        return
    if os.name != "nt":
        raise RuntimeError("Install wixl to build the Windows MSI on this host")
    candidates = []
    if os.environ.get("WIX"):
        candidates.append(Path(os.environ["WIX"]) / "bin")
    candle = shutil.which("candle.exe")
    if candle:
        candidates.append(Path(candle).parent)
    for key in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(key):
            candidates.extend(sorted(Path(os.environ[key]).glob("WiX Toolset v3.*/bin"), reverse=True))
    for folder in candidates:
        candle, light = folder / "candle.exe", folder / "light.exe"
        if candle.is_file() and light.is_file():
            subprocess.run([str(candle), "-nologo", "-arch", "x64", "-out", "build.wixobj", "build.wxs"],
                           cwd=work, check=True)
            subprocess.run([str(light), "-nologo", "-out", "test.msi", "build.wixobj"], cwd=work, check=True)
            return
    raise RuntimeError("WiX 3 candle.exe and light.exe must be in the same WiX bin directory")


def build(runtime, output, ffmpeg_zip, window=None):
    if digest(runtime) != RUNTIME_SHA256:
        raise ValueError("Unexpected SHA-256 for the Python 3.14.10 x64 embeddable runtime")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        with zipfile.ZipFile(runtime) as archive:
            for name in archive.namelist():
                if Path(name).name != name or ":" in name or "\\" in name:
                    raise ValueError("Unexpected Python runtime layout")
            archive.extractall(work / "runtime")
        stage(work)
        stage_encoder(work, ffmpeg_zip)
        if window:  # The native device window, built on Windows with window.ps1.
            shutil.copyfile(window, work / "VastGrasp.exe")
        else:
            print("No --window given: this MSI shows the device page in a browser tab.", file=sys.stderr)
        tag = ET.SubElement
        wix = ET.Element("Wix", xmlns="http://schemas.microsoft.com/wix/2006/wi")
        product = tag(wix, "Product", Id=guid("Product/"+VERSION), UpgradeCode=str(UPGRADE),
                      Name="VastGrasp Lokale KI", Manufacturer="VastGrasp", Language="1031", Version=VERSION)
        tag(product, "Package", Id="*", InstallerVersion="500", Compressed="yes", InstallScope="perMachine")
        tag(product, "MajorUpgrade", DowngradeErrorMessage="Eine neuere Version ist installiert.")
        # wixl writes no File.Version, so costing would keep the old versioned runtime files that the
        # upgrade then removes. Reinstalling every file keeps upgrades complete with both MSI compilers.
        tag(product, "Property", Id="REINSTALLMODE", Value="amus")
        tag(product, "Media", Id="1", Cabinet="client.cab", EmbedCab="yes")
        base = tag(product, "Directory", Id="TARGETDIR", Name="SourceDir")
        pf = tag(base, "Directory", Id="ProgramFiles64Folder")
        app = tag(pf, "Directory", Id="AppDirectory", Name="VastGrasp Lokale KI")
        folders = {".": app}
        for name in ("runtime", "bin", "licenses"):
            folders[name] = tag(app, "Directory", Id=name.title(), Name=name)
        tag(base, "Directory", Id="ProgramMenuFolder")
        feature = tag(product, "Feature", Id="Client", Title="VastGrasp Lokale KI", Level="1")
        paths = [work / Path(name).name for name in FILES]
        if window:
            paths.append(work / "VastGrasp.exe")
        for name in ("runtime", "bin", "licenses"):
            paths.extend((work / name).iterdir())
        for path in sorted(paths):
            relative = path.relative_to(work).as_posix()
            fid = "F"+hashlib.sha256(relative.encode()).hexdigest()[:23]
            component = tag(folders[path.parent.relative_to(work).as_posix()],"Component",Id="C"+fid,Guid=guid(relative),Win64="yes")
            file = tag(component,"File",Id=fid,Source=relative,KeyPath="yes")
            if path.name=="pythonw.exe":
                tag(file,"Shortcut",Id="StartVastGrasp",Directory="ProgramMenuFolder",Name="VastGrasp Lokale KI",
                    Advertise="yes",Arguments='-I "[AppDirectory]device.py"',WorkingDirectory="AppDirectory")
                # Open the device dashboard after an interactive install or upgrade. Silent installs stay headless.
                tag(product,"CustomAction",Id="OpenClient",FileKey=fid,ExeCommand='-I "[AppDirectory]device.py"',
                    Return="asyncNoWait",Impersonate="yes")
                # The worker keeps running without its window. Ask it to stop before files are checked for use.
                tag(product,"CustomAction",Id="CloseClient",FileKey=fid,ExeCommand='-I "[AppDirectory]device.py" --quit',
                    Return="ignore",Impersonate="yes")
                # A real uninstall revokes the device and removes this user's autostart, settings and downloads.
                # Upgrades keep them. It also stops the client, so its order relative to CloseClient is free.
                tag(product,"CustomAction",Id="RemoveUserData",FileKey=fid,ExeCommand='-I "[AppDirectory]device.py" --uninstall',
                    Return="ignore",Impersonate="yes")
                sequence = tag(product,"InstallExecuteSequence")
                tag(sequence,"Custom",Action="CloseClient",After="CostFinalize")
                tag(sequence,"Custom",Action="RemoveUserData",After="CostFinalize").text = 'REMOVE="ALL" AND NOT UPGRADINGPRODUCTCODE'
                tag(sequence,"Custom",Action="OpenClient",After="InstallFinalize").text = "NOT Installed AND UILevel > 2"
            tag(feature,"ComponentRef",Id="C"+fid)
        ET.ElementTree(wix).write(work/"build.wxs",encoding="utf-8",xml_declaration=True)
        compile_msi(work)
        output.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(work/"test.msi",output)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("python_zip",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--ffmpeg-zip", type=Path, help="Gyan FFmpeg 9.1 essentials ZIP (default: beside Python ZIP)")
    parser.add_argument("--window", type=Path, help="VastGrasp.exe from packaging/windows/window.ps1")
    args=parser.parse_args()
    build(args.python_zip, args.output, args.ffmpeg_zip or args.python_zip.with_name(FFMPEG_ZIP), args.window)
