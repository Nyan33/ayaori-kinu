#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the shared engine and patch format with a Studio checkout, read-only."""
from pathlib import Path
import argparse
import difflib
import sys

ROOT = Path(__file__).resolve().parents[1]
STUDIO = "40bc4898080b603d0215b8ec3ef57ff35f54f9c2"
DEVICES = "src/devices/"
DSP = ("kinu.hpp", "kinu.cpp", "kinu_fx.hpp", "kinu_fx_dsp.hpp", "kinu_fx_dsp.cpp")
COMMON = ("delay", "digest", "dynamics", "equalizer", "room")


def between(text, start, stop):
    i = text.index(start)
    return text[i:text.index(stop, i)]


def sources(studio):
    def read(rel):
        return (studio / rel).read_text(encoding="utf-8")

    for path in ["samples.hpp", "automation.hpp", "sample_codec.hpp"]:
        yield path, read(path)
    for name in (*DSP, *(base + suffix for base in COMMON for suffix in (".hpp", ".cpp"))):
        path = DEVICES + name
        yield path, read(path)

    # Don't bring the mixer, sequencer, SoundFont reader or filesystem helpers
    # into the module. Include only shared constants, clock math and the exact
    # .kinu reader/writer used by Studio. No regex rewriting of field order.
    header = "// SPDX-License-Identifier: GPL-3.0-only\n// Shared excerpts from Ayaori Studio; see ORIGIN.md.\n"
    yield "engine.hpp", header + """#pragma once
#include "automation.hpp"
#include <cstdint>

namespace ayaori {
""" + between(read("engine.hpp"), "constexpr int PPQ", "constexpr int Rate") + "}\n"

    yield "clock.cpp", header + """#include "engine.hpp"
#include <algorithm>

namespace ayaori {
""" + between(read("engine.cpp"), "int frameAt(", "static constexpr double Tau") + between(
        read("automation.cpp"), "int ClockMap::frame(", "ClockMap timeline(") + "}\n"

    yield DEVICES+"fx_dsp.hpp", header + """#pragma once
#include "delay.hpp"
#include "dynamics.hpp"
#include "equalizer.hpp"
#include "room.hpp"
#include <variant>
#include <stdexcept>
#include <algorithm>

namespace ayaori::devices {
""" + between(read(DEVICES+"fx_dsp.hpp"), "constexpr int Block", "struct SlotMeter") + "}\n"

    codec = read(DEVICES+"codec.cpp")
    writer = between(codec, "struct Writer {", "    void field(const SoundFont")
    writer = writer.replace("    void field(Filter type) { field(int(type)); }\n", "")
    reader = between(codec, "struct Reader {", "    void field(SoundFont")
    reader = reader.replace("    const fs::path* project;\n", "").replace(
        "    std::map<std::string,SoundFont::Ptr> cache;\n", "").replace(
        "    void field(Filter& type) { int n; field(n); type = Filter(n); }\n", "")
    body = between(codec, "std::string encodePatch(", "std::string encodeRack(").replace(
        "Reader reader{in,nullptr,{}}", "Reader reader{in}")
    yield DEVICES+"patch.cpp", header + """#include "patch.hpp"
#include "../../sample_codec.hpp"
#include <charconv>
#include <sstream>
#include <stdexcept>

namespace ayaori::devices {
namespace {
""" + between(codec, "void require(bool ok)", "const SoundFont::Ptr& factory()") + writer + "};\n" + reader + "};\n\n" + between(
        codec, "template<class IO, class T, class... Fields>", "template<class IO, class Config>") + between(
        codec, "template<class IO,class P>\nvoid synthKnobs", "template<class IO, class Config>\nvoid orderedRack") + "} // namespace\n\n" + body + "}\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path, help="Checkout of Nyan33/ayaori at " + STUDIO)
    args = parser.parse_args()
    errors, count = 0, 0
    for name, expected in sources(args.studio):
        actual = (ROOT / "core" / name).read_text(encoding="utf-8")
        count += 1
        if actual != expected:
            errors += 1
            sys.stderr.writelines(difflib.unified_diff(
                expected.splitlines(keepends=True), actual.splitlines(keepends=True),
                "Studio/" + name, "Kinu/" + name, n=1))
    print(f"{count-errors}/{count} shared files match Studio, including the .kinu field order.")
    return int(errors != 0)


if __name__ == "__main__":
    sys.exit(main())
