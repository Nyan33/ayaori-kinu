// SPDX-License-Identifier: GPL-3.0-only
#include "shared.hpp"

namespace {
using namespace test;

void contract(const Module& m) {
    Instance s(m,48000);
    const auto& api=m.api();
    REQUIRE(std::string(api.id)=="org.ayaori.kinu" && api.role==AY_INSTRUMENT_V2);
    REQUIRE(api.flags==(AY_MIDI_V2|AY_GLIDE_V2|AY_MEDIA_V2));
    REQUIRE(api.parameter_count==30);
    REQUIRE(!api.create(7999) && !api.create(192001));
    const auto init=s.save();
    REQUIRE(init.size()==292);
    for (unsigned i=0;i<api.parameter_count;i++) {
        const auto& d=api.parameters[i];
        REQUIRE(s.get(d.id)==d.initial);
        REQUIRE(!s.set(d.id,d.minimum-1) && !s.set(d.id,d.maximum+1));
        REQUIRE(!s.set(d.id,NAN) && !s.set(d.id,INFINITY));
        REQUIRE(s.set(d.id,d.minimum) && s.get(d.id)==d.minimum);
        REQUIRE(s.set(d.id,d.maximum) && s.get(d.id)==d.maximum);
        REQUIRE(s.set(d.id,d.initial));
    }
    REQUIRE(s.save()==init);
    REQUIRE(!s.set(0,0) && !s.set(110,1.5f));
    REQUIRE(s.set(101,12.25f) && s.set(130,0));
    const auto saved=s.save();
    REQUIRE(s.load(init) && s.get(101)==49 && s.get(130)==1);
    REQUIRE(s.load(saved) && s.get(101)==12.25f && s.get(130)==0);
    for (unsigned i: {0u,4u,8u,40u,44u,48u,52u}) {
        auto wrong=saved; wrong[i]^=0x40;
        REQUIRE(!s.load(wrong) && s.save()==saved);
    }
    auto shortState=saved;
    shortState.pop_back();
    REQUIRE(!s.load(shortState) && s.save()==saved);
    std::cout<<"30 control ranges, initial values, discrete steps and transactional state passed\n";
}

void reject(const Module& m) {
    const auto& api=m.api();
    auto raw=std::unique_ptr<void,decltype(api.destroy)>(api.create(48000),api.destroy);
    REQUIRE(raw);
    float audio[512]{};
    AyEvent batch[]{automate(1,101,77),automate(2,104,3000)};
    AyBlockV2 block{sizeof(block),256,0,nullptr,audio,batch,2,0};
    auto invalid=[&]{
        std::fill_n(audio,512,1.f);
        REQUIRE(api.process(raw.get(),&block)==AY_INVALID);
        float value=0;
        REQUIRE(api.get(raw.get(),101,&value)==AY_OK && value==49);
        REQUIRE(std::all_of(audio,audio+512,[](float x){return x==0;}));
    };
    batch[1].frame=0; invalid();
    batch[1].frame=256; invalid();
    batch[1]=automate(30,109,0); invalid();
    batch[1]=automate(33,104,NAN); invalid();
    batch[1]=on(63,1,69,0); invalid();
    batch[1]=glide(99,1,84,0); invalid();
    batch[1]=on(99,7,69,1,16); invalid();
    batch[1]=on(99,7,69); block.position=UINT64_MAX; invalid();
    block.position=0; block.count=257; invalid();
    block.count=2; block.events=nullptr; invalid();
    block.events=batch; block.reserved=1; invalid();
    block.reserved=0;
    REQUIRE(api.process(raw.get(),&block)==AY_OK);
    REQUIRE(api.save(raw.get(),nullptr,1)==0);
    uint8_t bytes[64]{};
    REQUIRE(api.save(raw.get(),bytes,sizeof(bytes))==0);
    REQUIRE(api.get(raw.get(),104,nullptr)==AY_INVALID);
    std::cout<<"Malformed event batches neither mutate the voice nor leak prior audio\n";
}

void voices(const Module& m) {
    for (auto rate:{8000u,44100u,48000u,96000u,192000u}) {
        Instance s(m,rate);
        for (auto id:{101u,102u,103u,118u,119u,121u,122u}) REQUIRE(s.set(id,0));
        REQUIRE(s.set(104,18000) && s.set(116,100) && s.set(117,23));
        const auto lane=Events{on(17,1,69),glide(rate/4,1,81,rate/8),off(3*rate/4,1)};
        const auto solo=render(s,lane,rate);
        REQUIRE(solo==render(s,lane,rate,0));
        REQUIRE(rms(solo,0,17)==0 && rms(solo,rate/2,rate*3/4)>.03);
        REQUIRE(rms(solo,rate*4/5,rate)==0);
        auto pitch=[&](uint32_t start) {
            int crossings=0;
            for (auto i=start;i<start+rate/8;i++)
                if (solo[2*i]<0 && solo[2*i+2]>=0) crossings++;
            return crossings*8;
        };
        REQUIRE(std::abs(pitch(rate/12)-440)<=8 && std::abs(pitch(rate/2)-880)<=8);
        const Events neighbor{on(0,1,60,.75f,1),off(rate-1,1,1)};
        auto both=lane;
        both.insert(both.end(),neighbor.begin(),neighbor.end());
        auto other=render(s,neighbor,rate,79);
        auto mixed=render(s,both,rate,127);
        for (size_t i=0;i<mixed.size();i++) REQUIRE(std::abs(mixed[i]-other[i]-solo[i])<1e-6);
        std::cout<<rate<<" Hz: isolated A4 to A5 glide and adjacent note passed\n";
    }
    Instance s(m,48000);
    Events stress;
    for (uint32_t id=1;id<=25;id++) stress.push_back(on(id,id,32.f+id,.5f));
    for (uint32_t id=2;id<=24;id++) stress.push_back(off(100,id));
    auto stolen=render(s,stress,4096);
    stress.push_back(off(200,1));
    REQUIRE(render(s,stress,4096,1)==stolen);
    stress.push_back(panic(1025));
    const auto stopped=render(s,stress,2048);
    REQUIRE(rms(stopped,700,1025)>.001 && rms(stopped,1025,2048)==0);
}

void timed(const Module& m) {
    Instance s(m,48000);
    const auto saved=s.save();
    auto base=render(s,{on(0,1,65)},5000);
    Events events{on(0,1,65),automate(1025,104,41.5f),automate(1025,103,72.5f),
                  glide(1143,1,84.5f,UINT32_MAX),glide(1357,1,42.25f,351),off(1401,1)};
    auto moved=render(s,events,5000,47);
    REQUIRE(s.get(104)==41.5f && s.get(103)==72.5f);
    REQUIRE(std::equal(base.begin(),base.begin()+2050,moved.begin()));
    REQUIRE(peakDelta(base,moved)>.01);
    REQUIRE(s.load(saved) && render(s,events,5000,1)==moved);
    REQUIRE(s.load(saved) && render(s,events,5000,0)==moved);
    std::cout<<"Offset 1025 edits, interrupted long slide and release are block-size independent\n";
}
} // namespace

int main(int argc,char** argv) try {
    REQUIRE(argc==3);
    const auto m=module(argv[1]);
    const std::string mode=argv[2];
    if (mode=="contract") contract(m);
    else if (mode=="reject") reject(m);
    else if (mode=="voices") voices(m);
    else if (mode=="timed") timed(m);
    else return 2;
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
