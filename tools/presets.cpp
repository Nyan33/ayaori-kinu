// SPDX-License-Identifier: GPL-3.0-only
// Write portable .kinu presets, independently of any audio device or UI.
#include "patch.hpp"
#include <array>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <numbers>

namespace {
namespace fs=std::filesystem;
using namespace ayaori::devices;

KinuPatch crosswind() {
    // An original struck partial with a short, bright transient. The softer
    // body loops; the release and the reflections belong to the patch.
    auto sample=std::make_shared<ayaori::Sample>();
    sample->rate=48000;
    sample->channels=2;
    for (int i=0;i<38400;i++) {
        const double t=double(i)/sample->rate;
        const double phase=2*std::numbers::pi*220*t;
        for (double side:{-1.,1.}) {
            const double a=.45*std::sin(phase)+.17*std::sin(phase*2+side*.22);
            const double b=.19*std::sin(phase*3.012)+.11*std::sin(phase*5.98+side*.17);
            const double y=a*(.72+.28*std::exp(-t*9))+b*std::exp(-t*20);
            sample->pcm.push_back(int16_t(std::lround(32760*y)));
        }
    }
    KinuPatch p;
    auto& a=p.osc[0];
    a.load(sample,57); a.loop=true;
    a.loopIn=14400; a.loopOut=33600; a.fadeMs=50;
    p.osc[1].gain=63;
    p.morphB=23; p.fineB=4; p.blend=24; p.spread=24;
    p.attack=3; p.decay=655; p.sustain=43; p.release=515;
    p.depth=9; p.edge=7; p.cutoff=2500; p.sweep=9;
    using R=KinuRoute;
    p.routes[0]={R::Macro1,R::Cutoff,66};
    p.routes[1]={R::Macro2,R::Blend,55};
    p.routes[2]={R::Macro3,R::StartA,65};
    p.routes[3]={R::Macro4,R::PanB,75};
    p.routes[4]={R::Velocity,R::GainB,22};
    p.routes[5]={R::Lfo,R::MorphB,12};
    p.macro={15,9,0,9};
    for (int type:{KinuInsert::Drive,KinuInsert::Chorus,KinuInsert::Eq,
                   KinuInsert::Delay,KinuInsert::Room,KinuInsert::Comp}) p.fx.append(type);
    auto& fx=p.fx.slotsByOrder;
    fx[0].mix=16; fx[1].mix=20; fx[3].mix=12; fx[3].params[0]=375;
    fx[4].mix=14; fx[5].mix=52;
    return p;
}

void store(const fs::path& path,const KinuPatch& p,int level=-60) {
    Instrument instrument;
    instrument.enabled=true;
    instrument.kinu=p;
    instrument.levelDb10=level;
    const auto encoded=encodePatch(instrument);
    if (encodePatch(decodePatch(encoded))!=encoded) throw std::runtime_error("preset round-trip failed");
    if (fs::is_symlink(path)) throw std::runtime_error("refuse linked output");
    std::ofstream out(path,std::ios::binary);
    out.write(encoded.data(),std::streamsize(encoded.size()));
    out.close();
    if (!out) throw std::runtime_error("could not write preset");
}
} // namespace

int main(int argc,char** argv) try {
    if (argc!=2) throw std::invalid_argument("pass the build's Presets directory");
    const fs::path dest=argv[1];
    if (fs::is_symlink(dest)) throw std::runtime_error("refuse linked directory");
    fs::create_directories(dest);
    constexpr std::array names{"Shuttle","Copper-bass","Paper-bells","Night-ferry",
                               "Folded-lead","Reed-pulse","Init-sine"};
    static_assert(names.size()==std::tuple_size_v<decltype(KinuPresets)>);
    for (size_t i=0;i<names.size();i++) store(dest/(std::string(names[i])+".kinu"),KinuPresets[i].patch);
    store(dest/"Crosswind.kinu",crosswind(),-30);
    return 0;
} catch(const std::exception& e){ std::cerr<<e.what()<<'\n'; return 1; }
