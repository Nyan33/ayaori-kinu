#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline authoring only: use a local SDK 2.2 source build and a new directory."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from bass import bass
from keys import keys
from melodic import melodic
from signature import signature
from voices import Library


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host', type=Path, help='local kinu_factory_host')
    parser.add_argument('package', type=Path, help='local Kinu.ayplug with its sibling pin')
    parser.add_argument('classic', type=Path, help='build/Presets containing eight .kinu patches')
    parser.add_argument('output', type=Path, help='new, empty destination; must not exist')
    args = parser.parse_args()
    levels = json.loads(Path(__file__).with_name('levels.json').read_text())
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / 'banks'
        lib = Library(source, levels)
        for group in (signature, keys, bass, melodic):
            group(lib)
        if set(lib.names) != set(levels):
            raise ValueError('Missing or stale voice trims')
        shutil.copytree(args.classic, source/'Classic')
        subprocess.run([args.host.resolve(strict=True), 'author', args.package.resolve(strict=True),
                        source, args.output], check=True)
    print(f'{len(lib.names)} voices plus Classic')


if __name__ == '__main__':
    main()
