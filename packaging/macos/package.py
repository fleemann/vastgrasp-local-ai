"""Build the native, relocatable application and component PKG on its target Mac."""
import argparse
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile

from assets import prepare

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APP = "VastGrasp.app"
MACH64 = b"\xcf\xfa\xed\xfe"


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def tool_output(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.STDOUT)


def identities():
    team = os.environ["TEAM_ID"]
    app = os.environ["APPLICATION_IDENTITY"]
    pkg = os.environ["INSTALLER_IDENTITY"]
    profile = os.environ["NOTARY_PROFILE"]
    if (not re.fullmatch("[A-Z0-9]{10}", team) or not profile
            or any(not value.startswith("Developer ID " + role + ": ") or not value.endswith(f" ({team})")
                   for value, role in ((app, "Application"), (pkg, "Installer")))):
        raise ValueError("Expected matching Developer ID Application and Installer identities and notary profile")
    return team, app, pkg, profile


def native_files(bundle, arch):
    binaries = []
    for file in sorted(bundle.rglob("*")):
        if file.is_symlink() or not file.is_file():
            continue
        with file.open("rb") as src:
            magic = src.read(4)
            if magic != MACH64:
                if magic in {bytes.fromhex(x) for x in ("feedface", "cefaedfe", "feedfacf", "cafebabe", "cafebabf")}:
                    raise ValueError(f"Expected a thin, native 64-bit binary: {file.name}")
                continue
        if tool_output("/usr/bin/lipo", "-archs", file).strip() != arch:
            raise ValueError(f"Unexpected architecture: {file.name}")
        for dep in tool_output("/usr/bin/otool", "-L", file).splitlines()[1:]:
            library = dep.strip().split(" (compatibility version")[0]
            if not library.startswith(("/System/Library/", "/usr/lib/", "@loader_path/", "@rpath/", "@executable_path/")):
                raise ValueError(f"Non-relocatable dependency in {file.name}: {library}")
        binaries.append(file)
    return binaries


def build(output, *, production):
    arch = platform.machine()
    if sys.platform != "darwin" or arch not in ("arm64", "x86_64"):
        raise RuntimeError("Build on a native arm64 or Intel Mac")
    translated = subprocess.run(["/usr/sbin/sysctl", "-in", "sysctl.proc_translated"], capture_output=True)
    if translated.stdout.strip() == b"1" or tool_output("/usr/bin/uname", "-m").strip() != arch:
        raise RuntimeError("Use a native build process")
    signing = identities() if production else None
    version = os.environ.get("VASTGRASP_VERSION", "1.11.0")
    if not re.fullmatch(r"[0-9]+(\.[0-9]+){2}", version):
        raise ValueError("Expected a three-part package version")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        payload = work / "payload"
        app = payload / APP
        contents = app / "Contents"
        resources = contents / "Resources"
        client = resources / "Client"
        macos = contents / "MacOS"
        client.mkdir(parents=True)
        macos.mkdir()
        prepare(arch, Path(os.environ.get("VASTGRASP_MAC_CACHE", work / "cache")), resources)
        run(sys.executable, ROOT / "packaging/payload.py", client)
        bin_dir = client / "bin"
        bin_dir.mkdir(exist_ok=True)
        build_env = dict(os.environ, MACOSX_DEPLOYMENT_TARGET="12.0", CC="/usr/bin/clang")
        run("/bin/sh", resources / "CodecSources/codecs.sh", bin_dir, env=build_env)
        for src, dest in (("encoder.c", bin_dir / "macos-encoder"), ("launcher.c", macos / "VastGrasp")):
            run("/usr/bin/clang", "-std=c11", "-D_DARWIN_C_SOURCE", "-O2", "-Wall", "-Wextra", "-Werror",
                "-arch", arch, HERE / src, "-o", dest, env=build_env)
        identifier = "com.vastgrasp.localai" if production else "com.vastgrasp.localai.qa"
        info = dict(CFBundleIdentifier=identifier + ".device", CFBundleName="VastGrasp", CFBundleExecutable="VastGrasp",
                    CFBundlePackageType="APPL", CFBundleVersion=version, CFBundleShortVersionString=version,
                    LSMinimumSystemVersion="12.0", LSUIElement=True, NSHighResolutionCapable=True)
        (contents / "Info.plist").write_bytes(plistlib.dumps(info))
        command = payload / "VastGrasp Lokale KI.command"
        shutil.copyfile(HERE / "VastGrasp.command", command)
        command.chmod(0o755)
        binaries = native_files(app, arch)
        for required in (bin_dir / "ffmpeg", bin_dir / "macos-encoder", macos / "VastGrasp",
                         (resources / "python/bin/python3").resolve()):
            if required not in binaries:
                raise ValueError(f"Missing native executable: {required}")
        sign = ["/usr/bin/codesign", "--force", "--sign", signing[1] if signing else "-"]
        sign += ["--options", "runtime", "--timestamp"] if signing else ["--timestamp=none"]
        for binary in binaries:
            if binary.parent != macos:  # The main executable is signed with its enclosing app.
                run(*sign, binary)
        run(*sign, app)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
        if signing and "TeamIdentifier=" + signing[0] not in tool_output("/usr/bin/codesign", "-dv", "--verbose=4", app):
            raise RuntimeError("Unexpected application signing team")
        # Verify the actual signed runtime, libraries, input/output pipes, encode and process cleanup.
        run(resources / "python/bin/python3", "-I", "-B", ROOT / "tests/test_macos_cpu.py", "--installed", client,
            env=dict(os.environ, SSL_CERT_FILE=str(resources / "cacert.pem")))
        run(macos / "VastGrasp", "--help")
        components = work / "components.plist"
        run("/usr/bin/pkgbuild", "--analyze", "--root", payload, components)
        bundles = plistlib.loads(components.read_bytes())
        for bundle in bundles:
            bundle["BundleIsRelocatable"] = False
        components.write_bytes(plistlib.dumps(bundles))
        pkg = work / "VastGrasp.pkg"
        install_at = "/Applications/VastGrasp" if production else "/Applications/VastGrasp QA"
        run("/usr/bin/pkgbuild", "--root", payload, "--component-plist", components, "--install-location", install_at,
            "--ownership", "recommended", "--identifier", identifier, "--version", version,
            *(["--sign", signing[2], "--timestamp"] if signing else []), pkg)
        if signing:
            if "1. " + signing[2] not in tool_output("/usr/sbin/pkgutil", "--check-signature", pkg):
                raise RuntimeError("Unexpected package signer")
            result = tool_output("/usr/bin/xcrun", "notarytool", "submit", pkg, "--keychain-profile", signing[3],
                                 "--wait", "--output-format", "json")
            if json.loads(result)["status"] != "Accepted":
                raise RuntimeError("Package notarization was not accepted")
            run("/usr/bin/xcrun", "stapler", "staple", pkg)
            run("/usr/bin/xcrun", "stapler", "validate", pkg)
            run("/usr/sbin/spctl", "--assess", "--type", "install", "--verbose=2", pkg)
        output.mkdir(parents=True, exist_ok=True)
        name = "VastGrasp.pkg" if production else f"VastGrasp-QA-{arch}.pkg"
        shutil.copyfile(pkg, output / name)
        print(output / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("qa", "release"))
    parser.add_argument("output", type=Path)
    opts = parser.parse_args()
    build(opts.output.resolve(), production=opts.mode == "release")
