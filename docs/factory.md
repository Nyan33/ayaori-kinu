# Kinu · factory library

**100 original voices in 13 families, plus the eight Classic sounds.** AYP3
presets are for the external `org.ayaori.kinu` module, not the old built-in
editor’s patch dialog. Keep the whole `Kinu.ayplug` directory together. In
a compatible Studio build add Kinu as an instrument, open its parameters,
choose **Factory**, then pick a sound. No external sample pack is needed.

## Listening map

| Family | New | Start here |
| --- | ---: | --- |
| Piano | 8 | Maple Grand for chords; Muted Felt at low velocity; House Octaves for stabs |
| Keys | 8 | Electric piano, tine, reed, FM, drawbar organs and clav |
| Electric Bass | 8 | Fingerboard, Chrome Pick, Thumb Slap, mutes and fretless colors |
| Synth Bass | 10 | Acid, Reese, Retro Analog, Synth, Modulated and Misc |
| Hard Bass | 10 | Donk, hardstyle, distorted, modulated, neuro, fuzz and stab |
| Sub Bass | 8 | Five 808s with different pitch falls and tails, plus three subs |
| Lead | 10 | Violet Ribbon, Floodlit, Tin Whistle and Pocket Console |
| Pad | 8 | Slow Aurora and Amber Steam: hold a chord for several seconds |
| Pluck | 8 | Nylon Canopy, Koto Thread, Harp Steps and short synth plucks |
| Bell & Mallet | 6 | Marimba, vibraphone, music box, steel pan, bells and chimes |
| Strings & Brass | 6 | Three string and three brass colors, from pizzicato to swells |
| Motion | 5 | Play a long note. These are free-running modulations, not a synced arpeggiator. |
| FX & Percussion | 5 | Two sweeps, snare, hat and clap |
| Classic | — | Seven Studio originals and Crosswind, with their original filenames |

Try MIDI 33–50 for bass, 48–76 for chords and 60–84 for leads. These
are guidelines, not key switches. A finger sound and a slap sound are
separate patches; no performance detector changes articulation for you.
The acoustic colors are synthesized interpretations, not recordings or
multi-sampled pianos. Sample layers change speed with pitch. All new voices
respond to velocity; some blend separately excited soft and hard layers.

The four macros share a layout across the new sounds:

1. **Brightness** opens the filter.
2. **Balance** moves the blend toward the opposite layer.
3. **Texture** changes a wavetable shape or reduces the first sample layer.
4. **Spread** moves the two sources apart. Return it to zero for a centered bass.

## Files and validation

- Git: `presets/<family>/<name>.aypreset` plus `presets/media/<sha256>.bin`.
- ZIP: `Kinu.ayplug/Presets/<family> - <name>.aypreset` and
  `Kinu.ayplug/media/<sha256>.bin`. The current picker accepts only direct
  children of `Presets`. Classic names are unchanged. The packaged folder
  is read-only content; it is not the user's saved-preset directory.
- Every descriptor binds one complete Kinu bank. The bank includes its
  original PCM when relevant. Renaming a bank, repacking it as text, moving
  the descriptor alone or copying the DLL alone breaks recall.
- To add a factory sound, supply the matching fresh-bank AYP3 descriptor
  and digest-named media, commit both, then run `python -B tests/factory_package.py`.
  Filenames must be distinct on case-insensitive systems. Actions discovers
  the new files, rejects missing, duplicate, orphaned or modified media and
  compares the factory state with the built instrument's own serialization.
  Stock downloads do not need NumPy, Python or an authoring utility.

## Re-authoring these sounds

Only for maintainers: use an SDK 2.2 source build with `aypreset.hpp` for
the authoring tool. The distribution build uses the checked-in bytes,
not a floating-point regeneration step. No third-party sample input is used.

~~~sh
# From the repository root, after a native Ninja build with the SDK.
python3 -B tools/design/author.py build/kinu_factory_host build/Kinu.ayplug build/Presets /tmp/kinu-audition
# The last path must not already exist. NumPy 2.3.5 was used for this set.
~~~

The recipes in `tools/design/` compute partial envelopes, coupled-string
inharmonicity and beating, filtered excitation, FM, formant sweeps and
808 pitch drops. `levels.json` stores the calibrated output trims in tenths
of a decibel. The SDK host binds each bank to Kinu and writes an AYP3
descriptor from the actual processor's `save()`. Sample rounding can vary
between math libraries; recheck every changed digest and hear the result
before accepting a regenerated bank. Runtime assets are the committed ones.

## Releasing

The workflow creates a Windows ZIP on ordinary pushes and pull requests.
Both `.github/workflows/build.yml` and `tools/stage.py` pin the same
published SDK 2.2 revision. Its own AYP3 reader validates every factory
sound on the Windows runner. Wait until the SDK release and a compatible
host are public. Run **Publish Kinu Windows v1.0.0** from `main`, provide
the full commit SHA and the successful corresponding push build run ID,
and check the explicit publication switch. No ordinary push publishes
a release. Windows Actions builds the ZIP; the manual release verifies the
ZIP and matching source, uploads both ZIP and checksum to a draft, downloads
both again to check their bytes, and then publishes. Existing published
assets are never replaced.

To run the same packaging and recall checks locally from a clean Git clone
using the pinned SDK (example for Linux, not a Windows qualification):

~~~sh
python3 -B tools/stage.py build/Kinu.ayplug ../ayaori-plugin-sdk out --target linux-x86_64 --dist dist --extracted unpacked
build/kinu_factory_host proof "$PWD/unpacked/Kinu.ayplug"
~~~

The three output directories must be new. The ZIP has a stable member order,
permissions and timestamps. Repacking identical inputs gives identical bytes;
this does not claim that different compilers produce identical binaries.
