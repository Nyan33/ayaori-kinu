# Kinu

Kinu is a 24-voice instrument for [Ayaori’s native plug-in format](https://github.com/Nyan33/ayaori-plugin-sdk).
Blend two wavetables, substitute your own recordings, or keep one of each.
The [factory library](docs/factory.md) includes **100 new sounds plus
eight classics**. Try Maple Grand, Tine and Timber, a picked electric bass,
the 808s or a slow pad. Each new sound has four performance
macros for brightness, balance, texture and spread.

## Install the external instrument

1. Download the Windows or Linux x64 ZIP from [Releases](https://github.com/Nyan33/ayaori-kinu/releases)
   when available. Pre-release builds are under
   [Windows x64 → Artifacts](https://github.com/Nyan33/ayaori-kinu/actions/workflows/build.yml).
   An Actions download wraps the platform ZIP and its checksum.
2. Extract the platform ZIP. Keep `Kinu.ayplug/` intact, including
   `manifest.json`, the module, `Presets/` and `media/`. Keep its neighboring
   `Kinu.ayplug.sha256`. Windows needs the
   [Microsoft C++ x64 runtime](https://aka.ms/vs/17/release/vc_redist.x64.exe).
3. Add the parent folder to a compatible [Ayaori Studio](https://github.com/Nyan33/ayaori)
   build. Add the external Kinu instrument, open its parameter window,
   choose **Factory**, then select a `.aypreset`. A host with AYP3 factory
   support is required. If the **Factory** button is absent, update the host;
   dragging a descriptor into an older built-in editor is not equivalent.

Kinu is an **AyPlug ABI 2** module, not a VST or standalone application.
The v1.0.0 Windows ZIP contains matching Kinu and SDK sources. New slim ZIPs
include exact source links and licensing inside `Kinu.ayplug`. This instrument
does not overwrite old project settings or install anything in Studio.

![Classic Kinu editor in the original Studio build](docs/studio-editor.png)

*Historical Studio editor, not a custom editor shipped by the external module.*
Existing songs with built-in Kinu use a different instrument ID. The old
`.kinu` format stores the two sources, loop points, modulation matrix and
FX. The new `.aypreset` references the matching bank by digest.

Load native code only from a build you trust. A checksum distributed next to
a file can detect changes but does not authenticate its publisher.

## Build and hear it

Use a 64-bit C11/C++20 toolchain and CMake 3.25+. No Qt, audio device, Studio
checkout or proprietary plug-in is needed. From the root of this repository,
place the unpacked SDK sources in `../ayaori-plugin-sdk`, or fetch this pin:

~~~sh
git clone https://github.com/Nyan33/ayaori-plugin-sdk.git ../ayaori-plugin-sdk
git -C ../ayaori-plugin-sdk checkout --detach 12a94ca7a45fdad83fcd5638ef783a53709d3899
~~~

**Windows**, PowerShell with Visual Studio 2022 and the x64 C++ tools:

~~~powershell
cmake -S . -B build -A x64 "-DKINU_SDK=$PWD/../ayaori-plugin-sdk"
cmake --build build --config Release --parallel 3
ctest --test-dir build -C Release --output-on-failure --no-tests=error
ctest --test-dir build -C Release -R kinu_host_render -V
~~~

**Linux**, with Ninja:

~~~sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DKINU_SDK="$PWD/../ayaori-plugin-sdk"
cmake --build build --parallel 3
ctest --test-dir build --output-on-failure --no-tests=error
ctest --test-dir build -R kinu_host_render -V
~~~

Open the **Listen** path printed by the last command. The SDK host plays two
bars through Kinu → Trim, saves the pair, starts a new process and compares
the two WAVs byte for byte. `macro.wav` moves two controls during the phrase.
The package itself is `build/Release/Kinu.ayplug` on Visual Studio or
`build/Kinu.ayplug` on Ninja. The eight legacy test banks go in `build/Presets`.
Use the [packaging step](docs/factory.md#releasing) for the full library.

If you already installed the SDK, use `-DCMAKE_PREFIX_PATH=<install-prefix>`
instead of `-DKINU_SDK=...`. This builds the module and presets without the
reference host or the source-based integration tests.

### Play your own sound in the SDK host

Save a portable patch in Studio and substitute its absolute path for
`Crosswind.kinu` below. Use a fresh project directory on each run.
This Linux example uses a local build and its own module pins.

~~~sh
H="$PWD/build/sdk/ayplug"
S="$PWD/build/Kinu.ayplug"
F="$PWD/build/sdk/examples/Trim.ayplug"
A="$(cat "$S.sha256")"
B="$(cat "$F.sha256")"
D="$(mktemp -d)"
K="$("$H" import "$D" "$PWD/build/Presets/Crosswind.kinu")"
"$H" probe "$S" "$A"
"$H" render "$S" "$A" "$F" "$B" "$D/take.wav" --project "$D" --bank source "$K" --save "$D/take.aypair"
"$H" render "$S" "$A" "$F" "$B" "$D/move.wav" --project "$D" --load "$D/take.aypair" --at 48001 source 105 85
printf '%s\n' "$D"
~~~

The host stores the complete `.kinu` as a content-addressed media bank.
Keep the project’s `media/` next to the `.aypair`. The 292-byte module state
contains a bank digest and 30 typed control values, not the recordings.
A missing or mismatched bank is rejected before the active sound is replaced.

## Controls and limits

| Parameter IDs | Function |
| --- | --- |
| 101–104 | Morph A/B, Blend and Cutoff (Hz) |
| 105–108 | Matrix macros 1–4, 0–100 |
| 109–113 | Level, Tune A, Fine A, Tune B, Fine B |
| 114–122 | ADSR, filter edge and sweep, LFO rate and depth, stereo spread |
| 123–130 | Level, pan, root key and tracking for the two sources |

Only **101–108** accept timed events. The other controls prepare a new signal
off the audio thread and restart voices. Choose source mode, trim, loop,
crossfade, routing, FX order and FX settings in Studio before saving the
portable patch. Up to eight serial slots can contain saturator, chorus, EQ,
delay, reverb or compressor. This does not alter a track’s mixer inserts.

MIDI notes and semitone-linear pitch glides use a channel and a placement ID.
The module supports 24 voices, preferring to steal a release tail before a
held key. This module does not implement per-note pan or volume glide, or
the optional SDK editor extension. Use Studio’s parameter window for Factory.
A `.ayaori` song is **not** a `.kinu` bank.

## Android ARM64, local cross-build only

With NDK r28c on Linux, set `ANDROID_NDK_HOME` to the NDK root:

~~~sh
cmake -S . -B build-android -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
  -DKINU_SDK="$PWD/../ayaori-plugin-sdk" \
  -DCMAKE_TOOLCHAIN_FILE="$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26 -DANDROID_STL=c++_static
cmake --build build-android --target Kinu_bundle --parallel 3
~~~

This produces `build-android/Kinu.ayplug/Kinu.so` and its manifest, not an
APK. A native ARM64 host is required. Cross-compilation does not verify
phone playback or latency. Only Windows x64 runs in this repository’s Actions.

[Source history and compatibility tests](ORIGIN.md) · [GPL-3.0-only](LICENSE)
