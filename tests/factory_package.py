#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the release gate on a disposable snapshot, never the tracked library."""
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tools"))
from factory import bank_key, collect, install


class FactoryTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.presets = self.root / "presets"
        shutil.copytree(ROOT/"presets", self.presets)
        self.grand = self.presets/"Piano"/"Maple Grand.aypreset"
        self.bank = self.presets/"media"/(bank_key(self.grand.read_bytes()) + ".bin")

    def rejected(self):
        with self.assertRaises((ValueError, FileNotFoundError)):
            collect(self.presets)

    def test_inventory(self):
        dest = self.root/"Kinu.ayplug"
        dest.mkdir()
        files = install(self.presets, dest)
        self.assertIn("Presets/Crosswind.aypreset", files)
        self.assertIn("Presets/Piano - Maple Grand.aypreset", files)
        self.assertGreaterEqual(len(list((dest/"Presets").glob("*.aypreset"))), 108)
        self.assertEqual(len(files), 2*len(list((dest/"media").glob("*.bin"))))
        with self.assertRaises(ValueError):
            install(self.presets, dest)

    def test_missing_and_corrupt_bank(self):
        self.bank.write_bytes(b'{"kinu":1,"level":0}')
        self.rejected()
        self.bank.unlink()
        self.rejected()

    def test_unreferenced_media(self):
        (self.presets/"media"/("a"*64+".bin")).write_bytes(b"extra")
        self.rejected()

    def test_duplicate_sound(self):
        shutil.copyfile(self.grand, self.grand.with_name("Not a new voice.aypreset"))
        self.rejected()

    def test_missing_category(self):
        shutil.rmtree(self.presets/"Hard Bass")
        self.rejected()

    def test_no_linked_input(self):
        other = self.root/"other"
        self.bank.rename(other)
        try:
            self.bank.symlink_to(other)
        except OSError:
            self.skipTest("links not enabled for this account")
        self.rejected()

    def test_identity_schema_and_internal_binding(self):
        actual = self.grand.read_bytes()
        for offset in (0, 5, 6, 9, 12, 16, 95, 103, 135):
            with self.subTest(offset=offset):
                bad = bytearray(actual)
                bad[offset] ^= 1
                bad[-64:] = hashlib.sha256(bad[:-64]).hexdigest().encode()
                with self.assertRaises(ValueError):
                    bank_key(bad)
        for bad in (actual[:-1], actual+b'x', actual[:-1]+b'!'):
            with self.assertRaises(ValueError):
                bank_key(bad)

    def test_flattening_collision(self):
        # Two *different* sounds whose names only collide when flattened on a
        # case-insensitive system. Copying one sound would trip dedupe first.
        p = self.presets/"Piano - Love"
        p.mkdir()
        (self.grand.parent/"Open Lid.aypreset").rename(p/"song.aypreset")
        self.grand.rename(self.grand.parent/"Love - Song.aypreset")
        with self.assertRaisesRegex(ValueError, "Ambiguous preset"):
            collect(self.presets)


if __name__ == "__main__":
    unittest.main()
