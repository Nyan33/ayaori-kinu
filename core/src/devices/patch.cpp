// SPDX-License-Identifier: GPL-3.0-only
// Shared excerpts from Ayaori Studio; see ORIGIN.md.
#include "patch.hpp"
#include "../../sample_codec.hpp"
#include <charconv>
#include <sstream>
#include <stdexcept>

namespace ayaori::devices {
namespace {
void require(bool ok) {
    if (!ok) throw std::runtime_error("Invalid device settings");
}

struct Writer {
    std::string out;
    void token(std::string_view text) { out += text; }
    void field(int n) { out += std::to_string(n); }
    void field(const SamplePtr& audio) {
        if(!audio){token("null");return;}
        token("[");field(audio->rate);token(",");field(audio->channels);token(",\"");
        std::ostringstream bytes;bytes.exceptions(std::ios::badbit|std::ios::failbit);
        ayaori::codec::writePcm(bytes,*audio);token(bytes.view());token("\"]");
    }
};
struct Reader {
    std::string_view& in;
    void space() { in.remove_prefix(std::min(in.size(),in.find_first_not_of(" \n\t\r"))); }
    void token(std::string_view text) {
        space(); require(in.starts_with(text)); in.remove_prefix(text.size());
    }
    void field(int& n) {
        space();
        require(!in.empty());
        auto [p, ec] = std::from_chars(in.data(),in.data()+in.size(),n);
        require(ec == std::errc{} && (in.front() != '0' || p == in.data()+1) && !in.starts_with("-0"));
        in.remove_prefix(p-in.data());
    }
    void field(bool& b) {
        int n; field(n); require(n == 0 || n == 1); b = n != 0;
    }
    void field(SamplePtr& audio) {
        space();
        if(in.starts_with("null")){token("null");audio.reset();return;}
        int sampleRate,channels;
        token("[");field(sampleRate);token(",");field(channels);token(",\"");
        const auto n=in.find('"');require(n!=in.npos);
        audio=ayaori::codec::readPcm(sampleRate,channels,in.substr(0,n));
        in.remove_prefix(n);token("\"]");
    }
};

template<class IO, class T, class... Fields>
void row(IO& io, T& head, Fields&... fields) {
    io.token("["); io.field(head);
    ((io.token(","), io.field(fields)), ...);
    io.token("]");
}

template<class IO,class P>
void synthKnobs(IO& io,P& p){
    row(io,p.morphA,p.tuneA,p.morphB,p.tuneB,p.fineB,p.blend,p.attack,p.decay,
        p.sustain,p.release,p.cutoff,p.edge,p.sweep,p.rate100,p.depth,p.spread);
}
template<class IO,class P>
void layers(IO& io,P& p){
    io.token("[");io.field(p.fineA);
    for(auto& src:p.osc){
        io.token(",");
        row(io,src.sample,src.tracking,src.loop,src.gain,src.pan,src.root,src.first,
            src.last,src.loopIn,src.loopOut,src.fadeMs,src.audio);
    }
    io.token(",[");
    for(int i=0;i<KinuMacros;++i){if(i)io.token(",");io.field(p.macro[i]);}
    io.token("]");
    for(auto& r:p.routes){io.token(",");row(io,r.from,r.to,r.amount,r.enabled);}
    auto& fx=p.fx;
    io.token(",[");io.field(fx.next);io.token(",");io.field(fx.count);
    require(fx.count>=0&&fx.count<=KinuFx::capacity);
    for(int i=0;i<fx.count;++i){
        auto& slot=fx.slotsByOrder[i];auto& u=slot.params;
        io.token(",");row(io,slot.id,slot.type,slot.mix,slot.enabled,u[0],u[1],u[2],u[3]);
    }
    io.token("]");require(fx.valid());
    io.token("]");
}
template<class IO,class I>
void onePatch(IO& io,I& instrument){
    io.token("{\"kinu\":1,\"level\":");io.field(instrument.levelDb10);
    io.token(",\"knobs\":");synthKnobs(io,*instrument.kinu);
    io.token(",\"layers\":");layers(io,*instrument.kinu);io.token("}");
}

} // namespace

std::string encodePatch(const Instrument& instrument){
    require(instrument.valid()&&instrument.kinu);
    Writer writer;
    onePatch(writer,instrument);
    require(writer.out.size()<=MaxPatchBytes);
    return std::move(writer.out);
}
Instrument decodePatch(std::string_view in){
    require(in.size()<=MaxPatchBytes);
    Reader reader{in};
    Instrument result;result.enabled=true;result.kinu.emplace();
    onePatch(reader,result);reader.space();
    require(in.empty()&&result.valid());return result;
}
}
