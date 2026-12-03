"""Build an MSI with the official embeddable CPython. Run release.ps1 before publishing."""
from pathlib import Path
import argparse
import hashlib
import shutil
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile

VERSION = "1.0.0"
RUNTIME_SHA256 = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"
ROOT = Path(__file__).resolve().parents[2]
UPGRADE = uuid.UUID("42ca1156-4ce5-4c0b-a61e-88b3b243b1f1")


def guid(name):
    return str(uuid.uuid5(UPGRADE, name)).upper()


def build(runtime, output):
    if hashlib.sha256(runtime.read_bytes()).hexdigest() != RUNTIME_SHA256:
        raise ValueError("Unexpected SHA-256 for the Python 3.14.10 x64 embeddable runtime")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        with zipfile.ZipFile(runtime) as archive:
            for name in archive.namelist():
                if Path(name).name != name or ":" in name or "\\" in name:
                    raise ValueError("Unexpected Python runtime layout")
            archive.extractall(work / "runtime")
        for name in ["setup.py", "draft_device.py", "packaging/device.py"]:
            shutil.copyfile(ROOT / name, work / Path(name).name)
        tag = ET.SubElement
        wix = ET.Element("Wix", xmlns="http://schemas.microsoft.com/wix/2006/wi")
        product = tag(wix, "Product", Id=guid("Product/"+VERSION), UpgradeCode=str(UPGRADE),
                      Name="VastGrasp Lokale KI", Manufacturer="VastGrasp", Language="1031", Version=VERSION)
        tag(product, "Package", InstallerVersion="500", Compressed="yes", InstallScope="perMachine")
        tag(product, "MajorUpgrade", DowngradeErrorMessage="Eine neuere Version ist installiert.")
        tag(product, "Media", Id="1", Cabinet="client.cab", EmbedCab="yes")
        base = tag(product, "Directory", Id="TARGETDIR", Name="SourceDir")
        pf = tag(base, "Directory", Id="ProgramFiles64Folder")
        app = tag(pf, "Directory", Id="AppDirectory", Name="VastGrasp Lokale KI")
        libs = tag(app, "Directory", Id="Runtime", Name="runtime")
        tag(base, "Directory", Id="ProgramMenuFolder")
        feature = tag(product, "Feature", Id="Client", Title="VastGrasp Lokale KI", Level="1")
        for path in [*sorted((work/"runtime").iterdir()), *(work/n for n in ("draft_device.py","setup.py","device.py"))]:
            relative = path.relative_to(work).as_posix()
            fid = "F"+hashlib.sha256(relative.encode()).hexdigest()[:23]
            component = tag(libs if path.parent.name=="runtime" else app,"Component",Id="C"+fid,Guid=guid(relative),Win64="yes")
            file = tag(component,"File",Id=fid,Source=relative,KeyPath="yes")
            if path.name=="python.exe":
                tag(file,"Shortcut",Id="StartVastGrasp",Directory="ProgramMenuFolder",Name="VastGrasp Lokale KI",
                    Advertise="yes",Arguments='-I "[AppDirectory]device.py"',WorkingDirectory="AppDirectory")
            tag(feature,"ComponentRef",Id="C"+fid)
        ET.ElementTree(wix).write(work/"build.wxs",encoding="utf-8",xml_declaration=True)
        subprocess.run(["wixl","-a","x64","-o",str(work/"test.msi"),"build.wxs"],cwd=work,check=True)
        output.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(work/"test.msi",output)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("python_zip",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    build(args.python_zip,args.output)
