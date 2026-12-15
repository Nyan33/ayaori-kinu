#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Validate the checked-in AYP3 factory before copying it into a clean module.

Studio's Factory picker is confined to one directory. Keep source categories
in Git, present them as prefixes at runtime, keep all legacy filenames stable.
No preset (and certainly no binary) is generated from download URLs in CI.
"""
import hashlib
import re
import stat
import struct
from pathlib import Path

CLASSIC = {"Shuttle", "Copper-bass", "Paper-bells", "Night-ferry", "Folded-lead",
           "Reed-pulse", "Init-sine", "Crosswind"}
MINIMUM = {"Piano": 8, "Keys": 8, "Electric Bass": 8, "Synth Bass": 10,
           "Hard Bass": 10, "Sub Bass": 8, "Lead": 10, "Pad": 8, "Pluck": 8,
           "Bell & Mallet": 6, "Strings & Brass": 6, "Motion": 5, "FX & Percussion": 5}
MAX_BANK = 16 * 1024 * 1024
ID = b"org.ayaori.kinu"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def regular(path: Path, limit: int):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= limit, f"Bad factory file: {path}")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    require(len(raw) == info.st_size, f"Factory file changed: {path}")
    return raw


def folder(path):
    require(stat.S_ISDIR(path.lstat().st_mode) and not getattr(path, "is_junction", lambda: False)(),
            f"Expected a local directory: {path}")


def bank_key(raw):
    # AYP3 v1 / state schema 1 / Kinu bank. Verify the outer digest and the
    # actual plug-in's inner media reference, not just the file extension.
    head = b"AYP3\x01\x01\0\0" + bytes([len(ID), 3, 0, 0]) + struct.pack("<I", 292) + ID
    require(len(raw) == len(head) + 64 + 292 + 64 and raw.startswith(head)
            and sha(raw[:-64]).encode() == raw[-64:], "Invalid AYP3 ID, state length or checksum")
    key = raw[len(head):len(head)+64]
    require(re.fullmatch(b"[0-9a-f]{64}", key), "Bad Kinu media digest")
    state = raw[len(head)+64:-64]
    prefix = struct.pack("<II", 1, 1) + bytes.fromhex(key.decode()) + b"KINU" + struct.pack("<II", 1, 30)
    require(state.startswith(prefix), "Kinu state references a different bank")
    return key.decode()


def pretty(text):
    require(re.fullmatch(r"[A-Za-z0-9]+(?:[ &-]+[A-Za-z0-9]+)*", text)
            and len(text) <= 68, f"Non-portable preset component: {text}")
    return text


def collect(root: Path):
    """Return exact relative package paths mapped to their reviewed input files."""
    folder(root)
    folder(root/"media")
    files, seen, counts, keys = {}, set(), {}, set()
    for category in sorted(root.iterdir()):
        if category.name == "media":
            continue
        folder(category)
        label = pretty(category.name)
        sources = list(sorted(category.iterdir()))
        require(sources, f"Empty category: {label}")
        counts[label] = len(sources)
        if label == "Classic":
            require({f.stem for f in sources} == CLASSIC, "Changed Classic inventory")
        for f in sources:
            require(f.suffix == ".aypreset", f"Unexpected factory input: {f}")
            leaf = pretty(f.stem) + f.suffix
            if label != "Classic":
                leaf = label + " - " + leaf
            require(leaf.casefold() not in seen, f"Ambiguous preset: {leaf}")
            seen.add(leaf.casefold())
            digest = bank_key(regular(f, 451))
            # Each supplied factory voice is a complete, distinct bank; do not
            # silently turn another sound's descriptor into a new factory slot.
            require(digest not in keys, f"Duplicate voice: {leaf}")
            keys.add(digest)
            files["Presets/" + leaf] = f
            bank = root/"media"/(digest + ".bin")
            raw = regular(bank, MAX_BANK)
            require(sha(raw) == digest and raw.startswith(b'{"kinu":1,"level":'),
                    f"Corrupt bank for {leaf}")
            files["media/" + bank.name] = bank
    require("Classic" in counts and all(counts.get(c, 0) >= n for c, n in MINIMUM.items()),
            "Incomplete factory categories")
    require({p.name for p in (root/"media").iterdir()} == {d + ".bin" for d in keys},
            "Unexpected or unreferenced media")
    return files


def install(root: Path, package: Path):
    files = collect(root)
    folder(package)
    require(not any((package/d).exists() for d in ("Presets", "media")), "Not a fresh module")
    for d in ("Presets", "media"):
        (package/d).mkdir()
    for target, original in files.items():
        raw = regular(original, MAX_BANK)
        if target.startswith("media/"):
            require(target == "media/" + sha(raw) + ".bin", "Bank changed while staging")
        else:
            require("media/" + bank_key(raw) + ".bin" in files, "Preset changed while staging")
        (package/target).write_bytes(raw)
    return files
