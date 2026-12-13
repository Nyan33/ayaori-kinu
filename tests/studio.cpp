// SPDX-License-Identifier: GPL-3.0-only
// This executable links Studio's own engine, NOT the extracted Kinu core.
// The separately compiled module is loaded only through the SDK's host.
#include "shared.hpp"
#include "project.hpp"
#include "src/devices/codec.hpp"
#include "src/devices/player.hpp"
#include <iterator>

namespace {
using namespace test;
using namespace ayaori;
using namespace ayaori::devices;

std::string read(const fs::path& path) {
    std::ifstream in(path,std::ios::binary);
    REQUIRE(in);
    return {std::istreambuf_iterator<char>(in),{}};
}

void project(const fs::path& file,int expected) {
    int version=0;
    auto song=readSong(file,&version);
    REQUIRE(song.valid() && version==expected);
    auto again=decode(encode(song),&version);
    REQUIRE(again==song && version==expected);
    auto a=std::make_unique<Stream>(song);
    auto b=std::make_unique<Stream>(again);
    REQUIRE(a->plan.frames==b->plan.frames);
    const auto frames=a->plan.frames;
    Audio first(2*frames),second(2*frames);
    for (int i=0;i<frames;i+=197) a->render(i,std::min(frames-i,197),first.data()+2*i);
    for (int i=0;i<frames;i+=256) b->render(i,std::min(frames-i,256),second.data()+2*i);
    REQUIRE(rms(first,0,frames)>.0001 && first==second);
    std::cout<<file.filename().string()<<" v"<<version<<": "<<frames<<" stereo frames preserved after reopen\n";
}

void compare(const Module& m,MediaStore& store,const fs::path& path,int rate) {
    const auto file=read(path);
    auto instrument=decodePatch(file);
    REQUIRE(encodePatch(instrument)==file);
    auto bank=store.import_file(fs::canonical(path)).get();
    Instance module(m,rate);
    REQUIRE(module.bind(bank));

    // A held voice glides against a fixed harmony. The destination cutoff
    // is stepped in the middle of the slide; the sample bank stays attached.
    Song s;
    s.rack.instruments[0]=instrument;
    s.tracks[0].gain=100;
    auto& notes=s.tracks[0].clips[0].notes;
    notes.push_back({s.nextId++,0,2*PPQ,69,105});
    notes.back().slides.push_back({Step,2*Step,76,25,{},{}});
    notes.push_back({s.nextId++,Step,3*Step,57,79});
    const Target cutoff{Param::Cutoff,1};
    REQUIRE(s.create(cutoff));
    const auto start=instrument.kinu->cutoff;
    s.automation.back().keys={{0,start,true},{2*Step,832,true},{SongTicks,832,true}};
    REQUIRE(s.valid());
    int version=0;
    auto restored=decode(encode(s),&version);
    REQUIRE(restored==s && version==(instrument.kinu->expanded()?8:7));
    const auto plan=compile(restored,rate);
    KinuPlayer native;
    native.prepare(plan,0);
    KinuChain chain;
    chain.prepare(instrument.kinu->fx,rate);
    const int frames=rate*3/2;
    Audio expected(2*frames);
    for (int first=0;first<frames;first+=211) {
        auto n=std::min(frames-first,211);
        auto* out=expected.data()+2*first;
        native.render(plan.gains[0],plan.controls[0],first,n,out);
        chain.process(plan.clock,first,n,out);
    }
    const auto at=[&](int tick){return uint32_t(plan.clock.frame(tick));};
    const Events score{on(0,1,69,105.f/127),on(at(Step),2,57,79.f/127),
        glide(at(Step),1,76.25f,at(3*Step)-at(Step)),automate(at(2*Step),104,832),
        off(at(4*Step),2),off(at(2*PPQ),1)};
    auto actual=test::render(module,score,frames,0);
    const auto delta=peakDelta(expected,actual);
    std::cout<<path.filename().string()<<" at "<<rate<<" Hz; peak deviation "<<delta<<'\n';
    REQUIRE(rms(actual,0,frames)>.0001 && delta<2.e-6);
}
} // namespace

int main(int argc,char** argv) try {
    REQUIRE(argc==5 || argc==6);
    auto m=test::module(argv[1]);
    auto root=makeFolder(fs::path(argv[3])/"compat");
    MediaStore store(root);
    project(argv[4],7);
    for (const auto& entry:fs::directory_iterator(argv[2])) {
        if (entry.path().extension()!=".kinu") continue;
        for (int rate:{44100,48000}) compare(m,store,entry.path(),rate);
    }
    if (argc==6) {
        const auto examples=fs::canonical(argv[5]);
        project(examples/"Kinu-Studio.ayaori",7);
        project(examples/"Kinu-Hybrid.ayaori",8);
        for (int rate:{44100,48000}) compare(m,store,examples/"Nacre.kinu",rate);
    }
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
