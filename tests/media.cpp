// SPDX-License-Identifier: GPL-3.0-only
#include "shared.hpp"
#include "patch.hpp"

namespace {
using namespace test;
using namespace ayaori::devices;

void banks(const Module& m,const fs::path& presets,const fs::path& root) {
    MediaStore store(root);
    const auto file=presets/"Crosswind.kinu";
    const auto temporary=root/"local.kinu";
    fs::copy_file(file,temporary);
    const auto bank=store.import_file(temporary).get();
    REQUIRE(bank->bytes().size()>AY_MAX_STATE);
    const auto key=bank->key();
    REQUIRE(fs::remove(temporary));
    auto other=store.import_file(presets/"Paper-bells.kinu").get();
    auto junk=store.import_file(writeFile(root/"junk.kinu","{\"kinu\":1}")).get();
    Instance s(m,48000);
    const auto init=s.save();
    REQUIRE(s.bind(bank) && s.get(127)==57 && s.get(105)==15);
    REQUIRE(s.set(103,21.5f) && s.set(114,11) && s.set(126,-43));
    auto state=s.save();
    REQUIRE(state.size()==292 && !s.bind(junk) && state==s.save());
    REQUIRE(!s.load(init) && s.save()==state);
    const Events notes{on(0,1,69,.9f),glide(2300,1,76,1211),off(12000,1)};
    auto wav=render(s,notes,48000,0);
    std::cout<<"stereo RMS "<<rms(wav,0,12000)<<" and tail "<<rms(wav,38000,46000)<<'\n';
    REQUIRE(rms(wav,0,12000)>.02 && rms(wav,38000,46000)>.0001);
    Instance next(m,48000);
    REQUIRE(!next.load(state) && next.bind(other) && !next.load(state));
    REQUIRE(next.bind(store.open(key).get()) && next.load(state));
    REQUIRE(state==next.save() && render(next,notes,48000)==wav);
    REQUIRE(next.bind({}) && next.save()==init);
    auto& api=m.api();
    auto raw=std::unique_ptr<void,decltype(api.destroy)>(api.create(48000),api.destroy);
    REQUIRE(raw && api.bind(raw.get(),&bank->view())==AY_OK);
    auto v=bank->view(); v.sha256[0]^=1;
    REQUIRE(api.bind(raw.get(),&v)==AY_INVALID);
    v=bank->view(); v.bytes=MaxPatchBytes+1;
    REQUIRE(api.bind(raw.get(),&v)==AY_INVALID);
    v=bank->view(); v.reserved=1;
    REQUIRE(api.bind(raw.get(),&v)==AY_INVALID);
    REQUIRE(api.load(raw.get(),state.data(),uint32_t(state.size()))==AY_OK);
    std::cout<<bank->bytes().size()<<" bytes of portable media; "<<state.size()<<" bytes of state; source removed, exact recall passed\n";
}

void matrix(const Module& m,const fs::path& presets,const fs::path& root) {
    MediaStore store(root);
    auto bank=store.import_file(presets/"Crosswind.kinu").get();
    Instance s(m,48000);
    REQUIRE(s.bind(bank));
    const auto state=s.save();
    const Events score{on(0,1,60),off(9000,1),on(12000,2,64),off(20000,2)};
    const auto baseline=render(s,score,48000);
    for (uint32_t macro=105;macro<=108;macro++) {
        REQUIRE(s.load(state));
        auto phrase=score;
        phrase.push_back(automate(3111,macro,93.f));
        const auto moved=render(s,phrase,48000,0);
        const auto until=macro==107?12000u:3111u; // sample start is latched at note-on
        REQUIRE(std::equal(moved.begin(),moved.begin()+2*until,baseline.begin()));
        REQUIRE(peakDelta(moved,baseline)>.001);
        REQUIRE(s.load(state) && moved==render(s,phrase,48000,1));
    }
    const auto bytes=bank->bytes();
    auto patch=decodePatch({reinterpret_cast<const char*>(bytes.data()),bytes.size()});
    const auto& chain=patch.kinu->fx;
    REQUIRE(chain.count==6);
    for (int i=0;i<chain.count;i++) {
        auto copy=patch;
        copy.kinu->fx.slotsByOrder[i].enabled=false;
        auto path=writeFile(root/("without-"+std::to_string(i)+".kinu"),encodePatch(copy));
        REQUIRE(s.bind(store.import_file(path).get()));
        const auto diff=peakDelta(render(s,score,48000),baseline);
        std::cout<<chain.slotsByOrder[i].spec().name<<" bypass delta "<<diff<<'\n';
        REQUIRE(diff>.0001);
    }
    REQUIRE(s.bind(bank));
    auto killed=score; killed.push_back(panic(21000));
    auto silent=render(s,killed,48000);
    REQUIRE(rms(silent,21000,48000)==0);
    REQUIRE(render(s,score,48000,53)==baseline);
}

void patches(const Module& m,const fs::path& presets,const fs::path& root) {
    MediaStore store(root);
    Instance s(m,44100);
    std::vector<Audio> sounds;
    for (const auto& entry:fs::directory_iterator(presets)) {
        if (entry.path().extension()!=".kinu") continue;
        auto bank=store.import_file(fs::canonical(entry.path())).get();
        REQUIRE(s.bind(bank));
        auto take=render(s,{on(0,1,64),off(22050,1)},26000);
        REQUIRE(rms(take,0,22050)>.001);
        for (const auto& previous:sounds) REQUIRE(peakDelta(previous,take)>.01);
        sounds.push_back(std::move(take));
    }
    REQUIRE(sounds.size()==8);
    std::cout<<"Seven Studio voices and a hybrid sample patch are independently playable\n";
}
} // namespace

int main(int argc,char** argv) try {
    REQUIRE(argc==5);
    const auto m=module(argv[1]);
    const std::string mode=argv[2];
    const auto presets=fs::canonical(argv[3]);
    const auto root=makeFolder(fs::path(argv[4])/mode);
    if (mode=="banks") banks(m,presets,root);
    else if (mode=="matrix") matrix(m,presets,root);
    else if (mode=="presets") patches(m,presets,root);
    else return 2;
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
