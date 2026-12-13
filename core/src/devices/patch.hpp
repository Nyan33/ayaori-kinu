// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "kinu.hpp"
#include <optional>
#include <string>

namespace ayaori::devices {
// Only the portion of a Studio instrument that a .kinu file can contain.
// No rack, application preferences or file references cross this boundary.
struct Instrument {
    bool enabled{};
    int levelDb10 = -60;
    std::optional<KinuPatch> kinu;
    bool valid() const noexcept {
        return enabled && levelDb10 >= -600 && levelDb10 <= 60 && kinu && kinu->valid();
    }
};
inline constexpr std::size_t MaxPatchBytes=16*1024*1024;
std::string encodePatch(const Instrument&);
Instrument decodePatch(std::string_view);
}
