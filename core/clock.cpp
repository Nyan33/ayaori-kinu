// SPDX-License-Identifier: GPL-3.0-only
// Shared excerpts from Ayaori Studio; see ORIGIN.md.
#include "engine.hpp"
#include <algorithm>

namespace ayaori {
int frameAt(int tick, int bpm, int rate) {
    return int((int64_t(tick) * rate * 60 + bpm * PPQ / 2) / (bpm * PPQ));
}
int ClockMap::frame(int tick) const noexcept {
    tick=std::clamp(tick,0,SongTicks);
    return boundaries.empty()?frameAt(tick,bpm,rate):boundaries[tick];
}
int ClockMap::tick(int pos) const noexcept {
    pos=std::max(pos,0);
    if (!boundaries.empty())
        return int(std::upper_bound(boundaries.begin(),boundaries.end(),pos)-boundaries.begin())-1;
    int t=int(std::min<int64_t>(SongTicks,int64_t(pos)*bpm*PPQ/(60*rate)));
    return t<SongTicks && frame(t+1)<=pos ? t+1 : t;
}
}
