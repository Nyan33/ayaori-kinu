// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "parameters.hpp"
#include "kinu_fx_dsp.hpp"
#include <limits>

namespace kinu {
class Render {
public:
    Render(int rate,const Instrument&,const Values&);
    void reset() noexcept;
    void process(const AyBlockV2&) noexcept;
    Values values;
private:
    // The Studio envelope adds its release time to the gate. Reserve enough
    // headroom even for 4000 ms at 192 kHz and an indefinitely held MIDI key.
    static constexpr int held=std::numeric_limits<int>::max()-4*192000;
    struct Voice {
        uint32_t id{},lane{};
        int age{},gate{held};
        double key{},velocity{},baseHz{};
        std::array<double,4> onset{};
        // A pitch segment stores the integral of a semitone-linear slide.
        // Echoing Studio's calculation keeps sample playback phase continuous.
        int first{};
        uint32_t length{};
        double phase{},ratio{1.},slope{},targetRatio{1.};
        double phaseAt(int at) const noexcept;
        double ratioAt(int at) const noexcept;
        void glide(double target,uint32_t duration) noexcept;
        void release() noexcept;
    };
    void event(const AyEvent&) noexcept;
    void span(float* output,int frames) noexcept;
    std::array<Voice,24> voices{};
    ayaori::ClockMap clock;
    ayaori::devices::KinuSignal signal;
    ayaori::devices::KinuChain chain;
    KinuPatch patch;
    double level{};
};
} // namespace kinu
