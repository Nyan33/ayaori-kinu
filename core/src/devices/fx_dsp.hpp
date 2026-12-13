// SPDX-License-Identifier: GPL-3.0-only
// Shared excerpts from Ayaori Studio; see ORIGIN.md.
#pragma once
#include "delay.hpp"
#include "dynamics.hpp"
#include "equalizer.hpp"
#include "room.hpp"
#include <variant>
#include <stdexcept>
#include <algorithm>

namespace ayaori::devices {
constexpr int Block = 256;
}
