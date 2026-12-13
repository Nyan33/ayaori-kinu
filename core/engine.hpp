// SPDX-License-Identifier: GPL-3.0-only
// Shared excerpts from Ayaori Studio; see ORIGIN.md.
#pragma once
#include "automation.hpp"
#include <cstdint>

namespace ayaori {
constexpr int PPQ = 960, Step = PPQ / 4, ClipTicks = 16 * PPQ, SongTicks = 2 * ClipTicks;
}
