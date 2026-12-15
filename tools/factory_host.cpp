// SPDX-License-Identifier: GPL-3.0-only
// Offline support for sound designers and CI; never shipped as a playback dependency.
#include "../tests/shared.hpp"
#include <aypreset.hpp>

namespace {
using namespace test;

// A .kinu bank is the full instrument, including any PCM. Never derive a
// parameter layout from it here: ask the actual built module for the state.
void author(const Module& m, const fs::path& input, const fs::path& output) {
    REQUIRE(fs::create_directory(output));
    MediaStore store(fs::canonical(output));
    for (auto& dir: fs::directory_iterator(input)) {
        REQUIRE(!dir.is_symlink() && dir.is_directory());
        auto category = output / dir.path().filename();
        REQUIRE(fs::create_directory(category));
        for (auto& file: fs::directory_iterator(dir.path())) {
            REQUIRE(file.is_regular_file() && !file.is_symlink() && file.path().extension()==".kinu");
            auto bank=store.import_file(fs::canonical(file.path())).get();
            Instance synth(m,48000);
            REQUIRE(synth.bind(bank));
            const auto blob=ayaori::preset::encode(m.metadata().id,synth.save(),{"kinu",bank->key()});
            auto path=category / file.path().filename().replace_extension(".aypreset");
            writeFile(path,std::string(blob.begin(),blob.end()));
        }
    }
}

void restore(const fs::path& file, MediaStore& store, Instance& synth) {
    REQUIRE(file.extension()==".aypreset" && !fs::is_symlink(file) && fs::file_size(file)==451);
    std::ifstream in(file,std::ios::binary);
    State wire(451);
    REQUIRE(in.read(reinterpret_cast<char*>(wire.data()),wire.size()));
    constexpr auto id="org.ayaori.kinu";
    auto request=ayaori::preset::required_media(wire,id);
    auto bank=store.open(request.sha256).get();
    auto state=ayaori::preset::decode(wire,id,{"kinu",bank->key()}).state;
    REQUIRE(synth.bind(bank) && state==synth.save());
    REQUIRE(synth.load(state) && state==synth.save());
}

// Non-realtime smoke test of the actual release layout, not a second synth.
void proof(const Module& m, const fs::path& package) {
    MediaStore store(fs::canonical(package));
    size_t tested=0;
    for (auto& f: fs::directory_iterator(package/"Presets")) {
        std::cout << f.path().filename() << std::endl;
        Instance synth(m,48000);
        restore(f.path(),store,synth);
        const auto key=f.path().filename().string().find("Bass")!=std::string::npos ? 40.f : 60.f;
        const Events phrase{on(0,1,key,.8f),off(19200,1)};
        const auto ref=render(synth,phrase,24000);
        REQUIRE(rms(ref,0,19200)>.0001);
        Instance next(m,48000);
        restore(f.path(),store,next);
        REQUIRE(render(next,phrase,24000,137)==ref);
        ++tested;
    }
    REQUIRE(tested>0);
    std::cout<<tested<<" factory patches recalled, rendered and compared."<<std::endl;
}

// One note per line: start, duration, key, velocity, glide target & duration.
// Native stereo float output is for local metering and audition only.
void play(const Module& m, const fs::path& package, const fs::path& name, const fs::path& out) {
    REQUIRE(name==name.filename());
    MediaStore store(fs::canonical(package));
    uint32_t rate,total;
    REQUIRE(std::cin>>rate>>total);
    REQUIRE(total && total<=48000*120 && (rate==48000 || rate==44100));
    Instance synth(m,rate);
    restore(package/"Presets"/name,store,synth);
    int macro,value;
    REQUIRE(std::cin>>macro>>value && macro>=0 && macro<=4);
    if(macro)REQUIRE(synth.set(104+macro,float(value)));
    Events events;
    uint32_t start,duration,glideFrames,id=0;
    float key,velocity,target;
    while(std::cin>>start>>duration>>key>>velocity>>target>>glideFrames) {
        REQUIRE(duration && start<total && duration<=total-start && glideFrames<=duration);
        events.push_back(on(start,++id,key,velocity));
        if(glideFrames)events.push_back(glide(start+duration-glideFrames,id,target,glideFrames));
        events.push_back(off(start+duration,id));
    }
    REQUIRE(std::cin.eof() && id);
    const auto audio=render(synth,events,total);
    writeFile(out,std::string(reinterpret_cast<const char*>(audio.data()),audio.size()*sizeof(float)));
}
}

int main(int argc,char** argv) try {
    REQUIRE(argc>=3);
    const auto m=test::module(argv[2]);
    std::string action(argv[1]);
    if(action=="author" && argc==5){ author(m,argv[3],argv[4]);return 0; }
    if(action=="proof" && argc==3){ proof(m,argv[2]);return 0; }
    if(action=="play" && argc==5){ play(m,argv[2],argv[3],argv[4]);return 0; }
    throw std::invalid_argument("Expected proof, play or author");
} catch(const std::exception& e){ std::cerr<<e.what()<<'\n';return 1; }
