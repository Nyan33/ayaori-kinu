#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Prepare a fresh artifact directory from a clean Git build. No publishing."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import shutil
import struct
import subprocess
import zipfile

from factory import install, require

ROOT = Path(__file__).resolve().parents[1]
SDK = "12a94ca7a45fdad83fcd5638ef783a53709d3899"
VERSION = "1.0.0"


def source_version(root=ROOT):
    matches = re.findall(r"(?m)^project\(Kinu VERSION ([0-9]+\.[0-9]+\.[0-9]+) LANGUAGES", (root/"CMakeLists.txt").read_text())
    require(len(matches) == 1, "Kinu needs one CMake release version")
    return matches[0]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def archive(repo, dest, revision=None):
    head = git(repo, "rev-parse", "HEAD")
    require(not revision or head == revision, "Unexpected SDK revision")
    require(not git(repo, "status", "--porcelain", "--untracked-files=no"), "Tracked changes found")
    git(repo, "archive", "--format=zip", "--output=" + str(dest), "HEAD")
    with zipfile.ZipFile(dest) as z:
        require(z.comment.decode().strip() == head and not z.testzip(), "Invalid source ZIP")
    return head


def validate(package, target, *, version=VERSION):
    suffix = "dll" if target == "windows-x86_64" else "so"
    leaf = "Kinu." + suffix
    require(package.name == "Kinu.ayplug" and not package.is_symlink(), "Invalid package path")
    require({p.name for p in package.iterdir()} == {leaf, "manifest.json"}, "Unexpected package layout")
    module = package / leaf
    meta = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    require(meta["id"] == "org.ayaori.kinu" and meta["abi"] == 2 and meta["target"] == target
            and meta["module"] == leaf and meta["role"] == "instrument"
            and meta["version"] == version, "Unexpected manifest")
    pin = Path(str(package) + ".sha256")
    require(pin.read_text(encoding="ascii").strip() == digest(module) == meta["sha256"], "Module digest mismatch")
    raw = module.read_bytes()
    if suffix == "dll":
        pos = struct.unpack_from("<I", raw, 60)[0]
        require(raw[:2] == b"MZ" and raw[pos:pos+6] == b"PE\0\0\x64\x86", "Not x86-64 PE")
    else:
        require(raw[:5] == b"\x7fELF\x02" and raw[18:20] == b"\x3e\x00", "Not x86-64 ELF")
    for path in (module, package / "manifest.json", pin):
        require(path.is_file() and not path.is_symlink(), "Linked or missing package member")
    return pin


def release(output, dist, target, extracted, *, version=VERSION):
    """Archive in byte-stable order, verify, then extract for native smoke tests."""
    dist.mkdir()
    platform = "Windows-x64" if target == "windows-x86_64" else "Linux-x64"
    dest = dist / f"Kinu-{version}-{platform}.zip"
    files = sorted(f.relative_to(output).as_posix() for f in output.rglob("*") if f.is_file())
    with zipfile.ZipFile(dest, "x") as archive_file:
        for name in files:
            meta = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            meta.create_system = 3
            meta.external_attr = 0o100644 << 16
            method = zipfile.ZIP_STORED if name.endswith(".zip") else zipfile.ZIP_DEFLATED
            archive_file.writestr(meta, (output/name).read_bytes(), compress_type=method)
    with zipfile.ZipFile(dest) as z:
        require(z.namelist() == files and not z.testzip(), "Broken release ZIP")
        extracted.mkdir()
        z.extractall(extracted)
    require(sorted(f.relative_to(extracted).as_posix() for f in extracted.rglob("*") if f.is_file()) == files,
            "ZIP layout mismatch")
    for name in files:
        require(digest(extracted/name) == digest(output/name), f"ZIP mismatch for {name}")
    checksum = f"{digest(dest)}  {dest.name}\n"
    dest.with_suffix(".zip.sha256").write_bytes(checksum.encode("ascii"))
    print(checksum.strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--target", choices=("windows-x86_64", "linux-x86_64"), required=True)
    parser.add_argument("--dist", type=Path, required=True)
    parser.add_argument("--extracted", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.absolute()
    version = source_version()
    pin = validate(args.package, args.target, version=version)
    output.mkdir()
    folder = output / "Kinu.ayplug"
    shutil.copytree(args.package, folder)
    shutil.copyfile(pin, output / pin.name)
    validate(folder, args.target, version=version)
    installed = install(ROOT / "presets", folder)
    for name in ("README.md", "LICENSE", "ORIGIN.md"):
        shutil.copyfile(ROOT / name, output / name)
    (output / "docs").mkdir()
    for name in ("studio-editor.png", "factory.md"):
        shutil.copyfile(ROOT / "docs" / name, output / "docs" / name)
    head = archive(ROOT, output / "Kinu-source.zip")
    # Don't accidentally ship local/untracked media or a source snapshot that
    # cannot recreate the release bank. Compare both descriptors and PCM.
    with zipfile.ZipFile(output / "Kinu-source.zip") as source:
        for member, origin in installed.items():
            name = origin.relative_to(ROOT).as_posix()
            require(source.read(name) == (folder/member).read_bytes(), f"Not from this checkout: {name}")
    archive(args.sdk, output / "AyaoriSDK-source.zip", SDK)
    files = sorted(path for path in output.rglob("*") if path.is_file())
    sums = "".join(f"{digest(path)}  {path.relative_to(output).as_posix()}\n" for path in files)
    (output / "SHA256SUMS").write_bytes(sums.encode("ascii"))
    print(f"Kinu {head} / SDK {SDK}: {len(installed)//2} sounds; {len(files)} verified files")
    print("Module SHA-256:", pin.read_text(encoding="ascii").strip())
    release(output, args.dist, args.target, args.extracted, version=version)


if __name__ == "__main__":
    main()
