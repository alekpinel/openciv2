// SOURCE src/platform/resources.c FindResourceA
// SOURCE src/platform/resources.c FreeLibrary
// FindResourceA gives a resource the same handle each time it is found, as
// Windows does, kept until its module is freed.  One made each time used up
// the handles in a long game (the game finds its dialogs' and pictures'
// resources again and again), until the "out of handles" error.  The fix is
// ported from ymzuowei's fork (CIV2-B022, commit 76d304f9).
#include <cassert>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>

// resources.c is C: its allocations convert as C's do.
struct AnyPtr {
    void *p;
    template <class T> operator T *() const { return (T *)p; }
};
#define malloc(size) (AnyPtr{std::malloc(size)})

#define WINAPI
#define API_TRACE()
typedef int WINBOOL;
#define TRUE 1
#define FALSE 0
typedef const char *LPCSTR;
typedef uint32_t Handle;
typedef Handle HRSRC, HMODULE;
enum ObjType { OBJ_MODULE = 13, OBJ_RSRC = 14 };

struct Res {
    const unsigned char *p;
    unsigned size;
    HRSRC handle;
    Res *next;
};
struct Module {
    Res *resources;
    char name[260];
    unsigned char *image;
};

static Module *the_module;
static const HMODULE exe_module = 1, dll = 2;
static Module *module_of(HMODULE) { return the_module; }

// Two resources: "A" and "B" (the same bytes twice, as a module may have).
static const unsigned char bytes_a[8] = {1}, bytes_b[8] = {2};
static const unsigned char *find_res(Module *, const char *name, const char *, unsigned *size)
{
    *size = 8;
    return !strcmp(name, "A") ? bytes_a : !strcmp(name, "B") ? bytes_b : nullptr;
}
char plat_res_module[32];

static std::set<Handle> live;
static Handle next_handle = 100;
static int made;
static Handle obj_new(ObjType, void *) { made++; live.insert(next_handle); return next_handle++; }
static void obj_free(Handle h) { live.erase(h); }
static AnyPtr obj_get(Handle h, ObjType t) { return AnyPtr{h == dll && t == OBJ_MODULE ? the_module : nullptr}; }

#include "production.inc"

int main()
{
    Module *m = (Module *)std::calloc(1, sizeof *m);           // (FreeLibrary frees it)
    std::strcpy(m->name, "C:\\CIV2\\TAKECIV.DLL");
    m->image = (unsigned char *)std::calloc(1, 1);
    the_module = m;
    HRSRC a = FindResourceA(dll, "A", "GIFS");
    for (int i = 0; i < 10000; i++)
        assert(FindResourceA(dll, "A", "GIFS") == a);          // (the same handle each time)
    HRSRC b = FindResourceA(dll, "B", "GIFS");
    std::printf("A found 10001 times: handle %u; B: %u; handles made %d; module %s\n", a, b, made, plat_res_module);
    assert(a && b && a != b);
    assert(made == 2);
    assert(!FindResourceA(dll, "C", "GIFS"));
    assert(!std::strcmp(plat_res_module, "takeciv.dll"));
    assert(FreeLibrary(dll) == TRUE);                           // (the module freed: its handles too)
    assert(live.empty());
    std::printf("module freed: live handles %zu\n", live.size());
    return 0;
}
