// SPDX-License-Identifier: GPL-3.0-only
#include "render.hpp"
#include "digest.hpp"
#include "aystate_v2.h"
#include <algorithm>
#include <array>
#include <cstring>
#include <memory>
#include <span>

namespace kinu {
namespace {
using Digest=std::array<uint8_t,32>;
constexpr uint32_t Tag=0x554e494b; // KINU
constexpr uint32_t StateHeader=40; // version, bank flag, SHA-256
constexpr uint32_t StateBytes=StateHeader+12+8*uint32_t(parameters.size());
static_assert(StateBytes<=AY_MAX_STATE);

struct Instance {
    explicit Instance(int hz):rate(hz) {}
    int rate;
    Instrument original=factory();
    Digest hash{};
    bool hasBank=false;
    std::unique_ptr<Render> engine=std::make_unique<Render>(rate,original,controls(original));
};

void* create(uint32_t rate) noexcept {
    if (rate<8000 || rate>192000) return nullptr;
    try { return new Instance(int(rate)); }
    catch (...) { return nullptr; }
}
void destroy(void* raw) noexcept { delete static_cast<Instance*>(raw); }
void reset(void* raw) noexcept {
    if (raw) static_cast<Instance*>(raw)->engine->reset();
}
int32_t process(void* raw,const AyBlockV2* block) noexcept {
    if (!raw || !ay_validate_block_v2(ayaori_plugin_v2(AY_ABI_V2),block))
        return ay_silence_v2(block,AY_INVALID);
    static_cast<Instance*>(raw)->engine->process(*block);
    return AY_OK;
}
int32_t get(const void* raw,uint32_t id,float* out) noexcept {
    const auto slot=index(id);
    if (!raw || !out || slot>=parameters.size()) return AY_INVALID;
    *out=static_cast<const Instance*>(raw)->engine->values[slot];
    return AY_OK;
}
int32_t set(void* raw,uint32_t id,float value) noexcept {
    const auto slot=index(id);
    if (!raw || slot>=parameters.size() || !ay_value_v2(&parameters[slot],value)) return AY_INVALID;
    auto& inst=*static_cast<Instance*>(raw);
    auto& values=inst.engine->values;
    if (values[slot]==value) return AY_OK;
    if (parameters[slot].flags&AY_AUTOMATE) { values[slot]=value; return AY_OK; }
    try {
        auto updated=values;
        updated[slot]=value;
        inst.engine=std::make_unique<Render>(inst.rate,inst.original,updated);
        return AY_OK;
    } catch (...) { return AY_INVALID; }
}

uint32_t save(const void* raw,uint8_t* out,uint32_t cap) noexcept {
    if (!raw) return 0;
    if (!out) return cap==0 ? StateBytes : 0;
    if (cap<StateBytes) return 0;
    const auto& inst=*static_cast<const Instance*>(raw);
    ay_put32_v2(out,1);
    ay_put32_v2(out+4,inst.hasBank ? 1u : 0u);
    std::copy(inst.hash.begin(),inst.hash.end(),out+8);
    const auto n=ay_save_params_v2(Tag,parameters.data(),uint32_t(parameters.size()),
                                  inst.engine->values.data(),out+StateHeader,cap-StateHeader);
    return n==StateBytes-StateHeader ? StateBytes : 0;
}
int32_t load(void* raw,const uint8_t* in,uint32_t bytes) noexcept {
    if (!raw || !in || bytes!=StateBytes || ay_get32_v2(in)!=1) return AY_INVALID;
    auto& inst=*static_cast<Instance*>(raw);
    if (ay_get32_v2(in+4)!=uint32_t(inst.hasBank) ||
        !std::equal(inst.hash.begin(),inst.hash.end(),in+8)) return AY_INVALID;
    Values settings{};
    if (ay_load_params_v2(Tag,parameters.data(),uint32_t(parameters.size()),settings.data(),
                           in+StateHeader,bytes-StateHeader)!=AY_OK) return AY_INVALID;
    try {
        inst.engine=std::make_unique<Render>(inst.rate,inst.original,settings);
        return AY_OK;
    } catch (...) { return AY_INVALID; }
}

int32_t bind(void* raw,const AyMediaV2* bank) noexcept {
    if (!raw) return AY_INVALID;
    auto& inst=*static_cast<Instance*>(raw);
    try {
        Instrument next=factory();
        Digest hash{};
        if (bank) {
            if (bank->size!=sizeof(*bank) || bank->reserved || !bank->data ||
                !bank->bytes || bank->bytes>ayaori::devices::MaxPatchBytes) return AY_INVALID;
            const size_t count=size_t(bank->bytes);
            const auto actual=ayaori::devices::sha256(std::span<const uint8_t>(bank->data,count));
            constexpr std::string_view hex="0123456789abcdef";
            for (size_t i=0;i<hash.size();i++) {
                const auto n=bank->sha256[i];
                if (hex[n>>4]!=actual[i*2] || hex[n&15]!=actual[i*2+1]) return AY_INVALID;
                hash[i]=n;
            }
            next=ayaori::devices::decodePatch(
                std::string_view(reinterpret_cast<const char*>(bank->data),count));
        }
        // Decode and prepare the entire candidate before touching the live
        // controls. No data from a transient AyMediaV2 pointer is retained.
        auto prepared=std::make_unique<Render>(inst.rate,next,controls(next));
        static_assert(std::is_nothrow_move_assignable_v<Instrument>);
        inst.original=std::move(next);
        inst.hash=hash;
        inst.hasBank=bank!=nullptr;
        inst.engine=std::move(prepared);
        return AY_OK;
    } catch (...) { return AY_INVALID; }
}
const AyPluginV2 descriptor{
    AY_ABI_V2,sizeof(AyPluginV2),AY_INSTRUMENT_V2,AY_MIDI_V2|AY_GLIDE_V2|AY_MEDIA_V2,
    0,2,uint32_t(parameters.size()),0,"org.ayaori.kinu","Kinu","Ayaori",KINU_VERSION,
    parameters.data(),create,destroy,reset,process,get,set,save,load,bind
};
} // namespace
} // namespace kinu

extern "C" AY_V2_EXPORT const AyPluginV2* ayaori_plugin_v2(uint32_t abi) {
    return abi==AY_ABI_V2 ? &kinu::descriptor : nullptr;
}
