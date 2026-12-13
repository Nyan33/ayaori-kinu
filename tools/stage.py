#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Prepare a fresh artifact directory from a clean Git build. No publishing."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SDK = "de7101030157652eaa97f754b31d0857cce4505e"
BANKS = ("Shuttle", "Copper-bass", "Paper-bells", "Night-ferry", "Folded-lead",
         "Reed-pulse", "Init-sine", "Crosswind")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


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


def validate(package, target):
    suffix = "dll" if target == "windows-x86_64" else "so"
    leaf = "Kinu." + suffix
    require(package.name == "Kinu.ayplug" and not package.is_symlink(), "Invalid package path")
    require({p.name for p in package.iterdir()} == {leaf, "manifest.json"}, "Unexpected package layout")
    module = package / leaf
    meta = json.loads((package / "manifest.json").read_text(encoding="utf-8"))
    require(meta["id"] == "org.ayaori.kinu" and meta["abi"] == 2 and meta["target"] == target
            and meta["module"] == leaf and meta["role"] == "instrument", "Unexpected manifest")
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("presets", type=Path)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--target", choices=("windows-x86_64", "linux-x86_64"), required=True)
    args = parser.parse_args()
    output = args.output.absolute()
    pin = validate(args.package, args.target)
    output.mkdir()
    folder = output / "Kinu.ayplug"
    shutil.copytree(args.package, folder)
    shutil.copyfile(pin, output / pin.name)
    validate(folder, args.target)
    (output / "Presets").mkdir()
    for name in BANKS:
        path = args.presets / (name + ".kinu")
        require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 16*1024*1024,
                "Invalid preset: " + name)
        require(json.loads(path.read_bytes())["kinu"] == 1, "Invalid preset version")
        shutil.copyfile(path, output / "Presets" / path.name)
    for name in ("README.md", "LICENSE", "ORIGIN.md"):
        shutil.copyfile(ROOT / name, output / name)
    (output / "docs").mkdir()
    shutil.copyfile(ROOT / "docs/studio-editor.png", output / "docs/studio-editor.png")
    head = archive(ROOT, output / "Kinu-source.zip")
    archive(args.sdk, output / "AyaoriSDK-source.zip", SDK)
    files = sorted(path for path in output.rglob("*") if path.is_file())
    sums = "".join(f"{digest(path)}  {path.relative_to(output).as_posix()}\n" for path in files)
    (output / "SHA256SUMS").write_bytes(sums.encode("ascii"))
    print(f"Kinu {head} / SDK {SDK}: {len(files)} verified files")
    print("Module SHA-256:", pin.read_text(encoding="ascii").strip())


if __name__ == "__main__":
    main()
