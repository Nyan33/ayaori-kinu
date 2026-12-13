// SPDX-License-Identifier: GPL-3.0-only
#include "render.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace kinu {
Render::Render(int rate,const Instrument& file,const Values& settings):
    values(settings), patch(edit(file,settings)) {
    clock.rate=rate;
    signal.prepare(patch,rate);
    chain.prepare(patch.fx,rate);
    level=.50*std::pow(10.,values[index(109)]/200.);
}

void Render::reset() noexcept {
    voices.fill(Voice{});
    chain.reset();
}

double Render::Voice::phaseAt(int at) const noexcept {
    const auto ageInSegment=uint32_t(at-first);
    const auto span=std::min(ageInSegment,length);
    const double area=slope ? std::expm1(slope*span)/slope : span;
    return phase + ratio*area + (ageInSegment-span)*targetRatio;
}
double Render::Voice::ratioAt(int at) const noexcept {
    const auto elapsed=uint32_t(at-first);
    return elapsed>=length ? targetRatio : ratio*std::exp(slope*elapsed);
}
void Render::Voice::glide(double target,uint32_t duration) noexcept {
    const double nextPhase=phaseAt(age);
    const double prior=ratioAt(age);
    first=age; length=duration; phase=nextPhase; ratio=prior;
    targetRatio=std::exp2((target-key)/12.);
    slope=std::log(targetRatio/ratio)/duration;
}
void Render::Voice::release() noexcept {
    if (uint32_t(age-first)>=length) { gate=age; return; }
    const auto endPhase=phaseAt(age);
    const auto endRatio=ratioAt(age);
    first=gate=age; length=0; phase=endPhase;
    ratio=targetRatio=endRatio; slope=0.;
}

void Render::event(const AyEvent& e) noexcept {
    if (e.kind==AY_PARAMETER) { values[index(e.id)]=e.value; return; }
    if (e.kind==AY_PANIC) { reset(); return; }
    auto voice=std::find_if(voices.begin(),voices.end(),[&](const Voice& v){
        return e.id==v.id && e.lane==v.lane;
    });
    if (e.kind==AY_ON) {
        if (voice==voices.end())
            voice=std::find_if(voices.begin(),voices.end(),[](const Voice& v){ return !v.id; });
        if (voice==voices.end()) {
            // Prefer a release tail; if all keys are held, retire the oldest.
            // A late note-off matches an ID, never a reused voice index.
            voice=std::max_element(voices.begin(),voices.end(),[](const Voice& a,const Voice& b){
                if ((a.gate==held)!=(b.gate==held)) return a.gate==held;
                return a.gate==held ? a.age<b.age : a.age-a.gate<b.age-b.gate;
            });
        }
        *voice=Voice{};
        voice->id=e.id; voice->lane=e.lane; voice->key=e.value;
        const double midiVelocity=std::round(e.velocity*127.)/127.;
        voice->velocity=float(midiVelocity)==e.velocity ? midiVelocity : e.velocity;
        // Use the same radians-to-Hz arithmetic as Studio's scheduled player.
        constexpr double tau=2*std::numbers::pi;
        voice->baseHz=(tau*440.*std::exp2((voice->key-69.)/12.))/tau;
        for (size_t i=0;i<4;i++) voice->onset[i]=values[4+i];
    } else if (voice!=voices.end() && voice->gate==held) {
        if (e.kind==AY_OFF) voice->release();
        else if (e.kind==AY_GLIDE) voice->glide(e.value,e.duration);
    }
}

void Render::span(float* output,int frames) noexcept {
    std::fill_n(output,2*frames,0.f);
    ayaori::devices::KinuFrame controls(patch);
    controls.morphA=values[0]; controls.morphB=values[1];
    controls.blend=values[2]; controls.cutoff=values[3];
    for (size_t i=0;i<4;i++) controls.macro[i]=values[4+i];
    for (auto& voice: voices) {
        if (!voice.id) continue;
        controls.velocity=voice.velocity;
        controls.key=voice.key/127.;
        controls.onset=voice.onset;
        const auto gain=voice.velocity*level;
        const auto end=voice.gate+signal.releaseFrames();
        const int count=std::min(frames,end-voice.age);
        auto phase=voice.phaseAt(voice.age);
        for (int i=0;i<count;++i,++voice.age) {
            const double after=voice.phaseAt(voice.age+1);
            const auto v=signal.at(phase*voice.baseHz/clock.rate,voice.baseHz*(after-phase),
                                   voice.age,voice.gate,controls);
            output[2*i]+=float(v.left*gain);
            output[2*i+1]+=float(v.right*gain);
            phase=after;
        }
        if (voice.age==end) voice.id=0;
    }
    // Kinu's own delay uses milliseconds, not a DAW tempo map.
    chain.process(clock,0,frames,output);
}

void Render::process(const AyBlockV2& b) noexcept {
    uint32_t begin=0;
    for (uint32_t i=0;i<b.count;i++) {
        const auto& e=b.events[i];
        if (e.frame>begin) span(b.output+2*begin,int(e.frame-begin));
        event(e);
        begin=e.frame;
    }
    span(b.output+2*begin,int(b.frames-begin));
}
} // namespace kinu
