# Origin and compatibility

**License: GPL-3.0-only.** See [LICENSE](LICENSE). The shared sources retain
their original SPDX notices. No part of this extraction changes the license of
Ayaori or its SDK.

## What came from where

- [Ayaori Studio 40bc489](https://github.com/Nyan33/ayaori/tree/40bc4898080b603d0215b8ec3ef57ff35f54f9c2)
  is the reference revision. Kinu was introduced in
  [aff310c](https://github.com/Nyan33/ayaori/commit/aff310c5e8b078c08a7f21811077f1f469d2bb0d)
  and gained sampled oscillators and its instrument effects in
  [a7df698](https://github.com/Nyan33/ayaori/commit/a7df698a8ac9ddbf8c9c40afbcef7e3b0d65be90).
- `core/src/devices/kinu.cpp`, `kinu.hpp`, `kinu_fx.hpp` and `kinu_fx_dsp.*`
  are unchanged. Studio's sample and automation types, PCM codec, digest,
  filter, room, dynamics and delay implementations are included under `core/`.
  Only the required clock math, processing block size and portable-patch
  traversal were extracted from the larger session sources. `patch.hpp`
  contains the narrow instrument record needed here.
- The [editor screenshot](https://github.com/Nyan33/ayaori/blob/40bc4898080b603d0215b8ec3ef57ff35f54f9c2/docs/screenshots/kinu.png)
  is a real Qt offscreen capture of Studio on Linux. It shows the built-in
  editor, not an additional graphical runtime for this package.
- [Ayaori Native SDK 2.2.0](https://github.com/Nyan33/ayaori-plugin-sdk/tree/12a94ca7a45fdad83fcd5638ef783a53709d3899)
  supplies the C ABI, manifest writer, loader and reference host. The glibc
  counter in `tests/realtime.cpp` is adapted from its allocation test.
- `src/` supplies Kinu’s ABI 2 adapter and live MIDI voice scheduler.
  `tools/presets.cpp` exports Studio’s seven factory sounds and synthesizes
  Crosswind’s stereo source from first principles. No external recordings,
  sample library or vendor software are distributed.

- The 100 new factory banks in `presets/` use original synthesis recipes
  in `tools/design/`. No commercial presets, samples, recorded performers
  or vendor binaries were used. The Classic folder wraps the original
  eight banks without rewriting them. All are distributed under this
  repository’s GPL-3.0-only terms.

## Guarding existing songs

Studio’s built-in ID remains `kinu`. The native package is separately
identified as `org.ayaori.kinu`; it does not shadow a project instrument.
Older built-in projects keep their own instrument identity. Keep changes to
the shared DSP in sync: edit the common implementation once, update both
trees from it, advance the reviewed reference pin and run the checks below.
Do not maintain a second imitation of the oscillator or patch reader.

Put a Studio checkout at the pinned revision in `../ayaori`. Starting
at the Kinu root, add `-DKINU_STUDIO=<absolute-path-to-ayaori>` to the
SDK-source build from [README](README.md). Python 3.10+ and the reference
engine are used only for the additional comparison tests. No Qt is needed.

~~~sh
python3 -B tools/compare_studio.py ../ayaori
cmake -S . -B build-check -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DKINU_SDK="$PWD/../ayaori-plugin-sdk" -DKINU_STUDIO="$PWD/../ayaori"
cmake --build build-check --parallel 3
ctest --test-dir build-check --output-on-failure --no-tests=error
~~~

The first check compares 22 shared sources or exact excerpts, including the
portable patch layout. The interchange test links Studio’s own player and
loads the separate module through the SDK. It reopens a v7 fixture, verifies
v7/v8 round trips and compares notes, glide, cutoff automation, release and
instrument FX for every factory patch at 44.1 and 48 kHz. A small floating-point
tolerance accommodates platform math libraries. This does not test a different
host’s audio device.

To include the original Windows examples, pass the extracted `Examples`
folder as a final argument. On Linux with Ninja:

~~~sh
./build-check/kinu_interchange "$PWD/build-check/Kinu.ayplug" "$PWD/build-check/Presets" \
  "$PWD/build-check/scratch" "$PWD/../ayaori/src/devices/tests/kinu-v7.ayaori" \
  "/absolute/path/to/Examples"
~~~

The extra pass expects `Kinu-Studio.ayaori` (v7), `Kinu-Hybrid.ayaori` (v8)
and `Nacre.kinu`. It compares all stereo frames after reopening the two
projects and plays the portable patch through both implementations.
