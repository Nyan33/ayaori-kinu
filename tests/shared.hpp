// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "host.hpp"
#include "media.hpp"
#include "sequence.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

namespace test {
namespace fs=std::filesystem;
using namespace ayaori::sdk;
#define REQUIRE(c) do { if (!(c)) throw std::runtime_error(std::string(__FILE__)+":"+std::to_string(__LINE__)+" " #c); } while(false)

inline Module module(const fs::path& package) {
    // Only the new package just built by the current project.
    auto pin=package;
    pin+=".sha256";
    std::string hex;
    REQUIRE(std::ifstream(pin)>>hex);
    return Module({fs::canonical(package),hex});
}

inline fs::path makeFolder(const fs::path& parent) {
    auto root=parent/("test-"+std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    REQUIRE(fs::create_directories(root));
    return fs::canonical(root);
}

inline fs::path writeFile(const fs::path& path,const std::string& data) {
    REQUIRE(!fs::exists(path));
    std::ofstream out(path,std::ios::binary);
    out.write(data.data(),std::streamsize(data.size()));
    out.close();
    REQUIRE(out);
    return path;
}

inline AyEvent on(uint32_t frame,uint32_t id,float note,float velocity=1.f,uint32_t lane=0) {
    return {frame,AY_ON,lane,id,0,note,velocity,0};
}
inline AyEvent off(uint32_t frame,uint32_t id,uint32_t lane=0) {
    return {frame,AY_OFF,lane,id,0,0,0,0};
}
inline AyEvent glide(uint32_t frame,uint32_t id,float note,uint32_t duration,uint32_t lane=0) {
    return {frame,AY_GLIDE,lane,id,duration,note,0,0};
}

using Audio=std::vector<float>;
inline Audio render(Instance& source,Events events,uint32_t frames,uint32_t block=256) {
    source.reset();
    std::stable_sort(events.begin(),events.end(),[](auto& a,auto& b){return a.frame<b.frame;});
    REQUIRE(block<=AY_MAX_BLOCK);
    Audio audio(2*frames,std::numeric_limits<float>::quiet_NaN());
    size_t cursor=0;
    for (uint32_t pos=0;pos<frames;) {
        const auto count=std::min(block ? block : (pos*31u+13u)%256u+1u,frames-pos);
        std::array<AyEvent,AY_MAX_EVENTS> batch;
        uint32_t n=0;
        while (cursor<events.size() && events[cursor].frame<pos+count) {
            REQUIRE(n<batch.size());
            batch[n]=events[cursor++];
            batch[n++].frame-=pos;
        }
        AyBlockV2 b{sizeof(b),count,pos,nullptr,audio.data()+2*pos,batch.data(),n,0};
        REQUIRE(source.process(b)==AY_OK);
        pos+=count;
    }
    REQUIRE(cursor==events.size());
    REQUIRE(std::all_of(audio.begin(),audio.end(),[](float x){return std::isfinite(x);}));
    return audio;
}

inline double rms(const Audio& data,size_t begin,size_t end) {
    REQUIRE(begin<end && end*2<=data.size());
    double sum=0;
    for (size_t i=begin*2;i<end*2;i++) sum+=double(data[i])*data[i];
    return std::sqrt(sum/(2*(end-begin)));
}
inline double peakDelta(const Audio& a,const Audio& b) {
    REQUIRE(a.size()==b.size());
    double peak=0;
    for (size_t i=0;i<a.size();i++) peak=std::max(peak,std::abs(double(a[i])-b[i]));
    return peak;
}
} // namespace test
