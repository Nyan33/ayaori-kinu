// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "patch.hpp"
#include "automation.hpp"
#include "aycheck_v2.h"
#include <array>
#include <cmath>

namespace kinu {
using ayaori::devices::Instrument;
using ayaori::devices::KinuPatch;

// The first eight wire IDs and units are identical to Studio's lanes. Others
// need a fresh signal on the control thread, not an update inside process().
inline constexpr auto parameters = std::to_array<AyParam>({
    {101,0,AY_AUTOMATE,0,100,49,"Morph A (%)","Oscillator A",nullptr},
    {102,0,AY_AUTOMATE,0,100,83,"Morph B (%)","Oscillator B",nullptr},
    {103,0,AY_AUTOMATE,0,100,29,"Blend (%)","Mix",nullptr},
    {104,0,AY_AUTOMATE,40,18000,3900,"Cutoff (Hz)","Filter",nullptr},
    {105,0,AY_AUTOMATE,0,100,0,"Macro 1","Matrix",nullptr},
    {106,0,AY_AUTOMATE,0,100,0,"Macro 2","Matrix",nullptr},
    {107,0,AY_AUTOMATE,0,100,0,"Macro 3","Matrix",nullptr},
    {108,0,AY_AUTOMATE,0,100,0,"Macro 4","Matrix",nullptr},
    {109,0,AY_DISCRETE,-600,60,-60,"Level (0.1 dB)","Mix",nullptr},
    {110,0,AY_DISCRETE,-24,24,0,"Tune A (st)","Oscillator A",nullptr},
    {111,0,AY_DISCRETE,-100,100,0,"Fine A (ct)","Oscillator A",nullptr},
    {112,0,AY_DISCRETE,-24,24,12,"Tune B (st)","Oscillator B",nullptr},
    {113,0,AY_DISCRETE,-100,100,9,"Fine B (ct)","Oscillator B",nullptr},
    {114,0,AY_DISCRETE,1,3000,8,"Attack (ms)","Envelope",nullptr},
    {115,0,AY_DISCRETE,5,3000,365,"Decay (ms)","Envelope",nullptr},
    {116,0,AY_DISCRETE,0,100,54,"Sustain (%)","Envelope",nullptr},
    {117,0,AY_DISCRETE,5,4000,440,"Release (ms)","Envelope",nullptr},
    {118,0,AY_DISCRETE,0,100,32,"Edge (%)","Filter",nullptr},
    {119,0,AY_DISCRETE,-36,36,17,"Sweep (st)","Filter",nullptr},
    {120,0,AY_DISCRETE,5,2000,63,"LFO (0.01 Hz)","Motion",nullptr},
    {121,0,AY_DISCRETE,0,100,16,"Depth (%)","Motion",nullptr},
    {122,0,AY_DISCRETE,0,100,40,"Spread (%)","Mix",nullptr},
    {123,0,AY_DISCRETE,0,100,100,"Gain A (%)","Oscillator A",nullptr},
    {124,0,AY_DISCRETE,-100,100,0,"Pan A (%)","Oscillator A",nullptr},
    {125,0,AY_DISCRETE,0,100,100,"Gain B (%)","Oscillator B",nullptr},
    {126,0,AY_DISCRETE,-100,100,0,"Pan B (%)","Oscillator B",nullptr},
    {127,0,AY_DISCRETE,0,127,60,"Root A (MIDI)","Sample A",nullptr},
    {128,0,AY_DISCRETE,0,1,1,"Tracking A","Sample A","Fixed|Tracked"},
    {129,0,AY_DISCRETE,0,127,60,"Root B (MIDI)","Sample B",nullptr},
    {130,0,AY_DISCRETE,0,1,1,"Tracking B","Sample B","Fixed|Tracked"}
});
static_assert([] {
    for (size_t i=0; i<parameters.size(); ++i) {
        if (parameters[i].id!=101+i) return false;
        if (i<ayaori::KinuParams.size() && parameters[i].id!=uint32_t(ayaori::KinuParams[i])) return false;
    }
    return parameters.size()<=AY_MAX_PARAMS;
}());

using Values=std::array<float,parameters.size()>;
inline constexpr size_t index(uint32_t id) noexcept {
    return id >= 101 && id < 101+parameters.size() ? id-101 : parameters.size();
}
inline Instrument factory() {
    Instrument result;
    result.enabled=true;
    result.kinu.emplace();
    return result;
}

inline Values controls(const Instrument& file) noexcept {
    const auto& p=*file.kinu;
    const auto& a=p.osc[0]; const auto& b=p.osc[1];
    const int fields[]{p.morphA,p.morphB,p.blend,p.cutoff,p.macro[0],p.macro[1],p.macro[2],
        p.macro[3],file.levelDb10,p.tuneA,p.fineA,p.tuneB,p.fineB,p.attack,p.decay,p.sustain,
        p.release,p.edge,p.sweep,p.rate100,p.depth,p.spread,a.gain,a.pan,b.gain,b.pan,
        a.root,a.tracking,b.root,b.tracking};
    static_assert(std::size(fields)==parameters.size());
    Values result{};
    for (size_t i=0; i<result.size(); ++i) result[i]=float(fields[i]);
    return result;
}

// Timed values (101..108) remain floating point in KinuFrame. The integer
// patch carries the other controls, which are always set off the audio thread.
inline KinuPatch edit(const Instrument& file,const Values& values) {
    auto p=*file.kinu;
    auto read=[&](uint32_t id){return int(values[index(id)]);};
    p.tuneA=read(110); p.fineA=read(111); p.tuneB=read(112); p.fineB=read(113);
    p.attack=read(114); p.decay=read(115); p.sustain=read(116); p.release=read(117);
    p.edge=read(118); p.sweep=read(119); p.rate100=read(120);
    p.depth=read(121); p.spread=read(122);
    auto& a=p.osc[0]; auto& b=p.osc[1];
    a.gain=read(123); a.pan=read(124); b.gain=read(125); b.pan=read(126);
    a.root=read(127); a.tracking=read(128)!=0;
    b.root=read(129); b.tracking=read(130)!=0;
    return p;
}
} // namespace kinu
