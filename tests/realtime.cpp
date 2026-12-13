// SPDX-License-Identifier: GPL-3.0-only
// glibc allocation counter adapted from the Ayaori SDK 2 realtime test.
#include "shared.hpp"
#include <cstdlib>

#if defined(__GLIBC__) && defined(__linux__) && !defined(KINU_NO_INTERPOSE) && !defined(__SANITIZE_ADDRESS__)
#define KINU_COUNT_ALLOC 1
static thread_local bool counting;
static thread_local unsigned changes;
extern "C" {
void* __libc_malloc(size_t);
void* __libc_calloc(size_t,size_t);
void* __libc_realloc(void*,size_t);
void __libc_free(void*);
void* malloc(size_t n) noexcept {if(counting) ++changes;return __libc_malloc(n);}
void* calloc(size_t n,size_t size) noexcept {if(counting) ++changes;return __libc_calloc(n,size);}
void* realloc(void* p,size_t n) noexcept {if(counting) ++changes;return __libc_realloc(p,n);}
void free(void* p) noexcept {if(counting && p) ++changes;__libc_free(p);}
}
#endif

int main(int argc,char** argv) try {
    using namespace test;
    REQUIRE(argc==4);
    const auto m=module(argv[1]);
    Instance s(m,48000);
    MediaStore store(makeFolder(fs::path(argv[3])/"realtime"));
    const auto bank=store.import_file(fs::canonical(argv[2])).get();
    REQUIRE(s.bind(bank));
    std::array<AyEvent,AY_MAX_EVENTS> motion{},strike{};
    for (uint32_t i=0;i<motion.size();i++) {
        motion[i]=automate(i,105+i%4,float(i%101));
        if (i<24) strike[i]=on(i,1+i,40.f+i,.25f);
        else if (i<48) strike[i]=glide(i,1+i%24,52.f+i%24,700);
        else strike[i]=motion[i];
    }
    std::array<float,AY_MAX_BLOCK*2> audio{};
    AyBlockV2 b{sizeof(b),AY_MAX_BLOCK,0,nullptr,audio.data(),nullptr,AY_MAX_EVENTS,0};
    int status=0;
    float energy=0;
#ifdef KINU_COUNT_ALLOC
    const auto& api=m.api();
    counting=true;
    auto* testObject=api.create(48000);
    api.destroy(testObject);
    counting=false;
    REQUIRE(testObject && changes>=2);
    changes=0;
    counting=true;
#endif
    for (int take=0;take<10;take++) {
        s.reset();
        for (int i=0;i<32;i++) {
            b.position=uint64_t(i)*AY_MAX_BLOCK;
            b.events=i==0 ? strike.data() : motion.data();
            status|=s.process(b);
            energy+=std::abs(audio[400]);
        }
    }
#ifdef KINU_COUNT_ALLOC
    counting=false;
    std::cout<<"Heap counter inside .ayplug: "<<changes<<" malloc/calloc/realloc/free calls\n";
    REQUIRE(changes==0);
#else
    std::cout<<"No glibc heap interposition on this build\n";
#endif
    REQUIRE(!status && energy>0 && std::isfinite(energy));
    std::cout<<"24 voices, 6 inserts, 81920 timed events, 10 resets\n";
    return 0;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
