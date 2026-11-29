/*
 * The import table (portable build): the game's entry points into the
 * functions a plugin may hook (src/host/plugin.h).  Each asks the plugin
 * before and after the platform's own (plat_*, plat.h); the platform's calls
 * go to those directly.  Also the functions the module exports to the
 * plugin, as user32 is to a DLL in the original.
 */
#include "plat.h"
#include "../host/host.h"
#include "../host/plugin.h"

#ifdef __wasm__

#undef PeekMessageA
#undef DispatchMessageA
#undef GetKeyState
#undef GetAsyncKeyState
#undef GetOpenFileNameA
#undef GetSaveFileNameA

#define U(p) ((uint32_t)(uintptr_t)(p))
#define P(v) ((void *)(uintptr_t)(v))

/* call's result, unless the plugin answers before it; the plugin sees the result after it. */
static uint32_t hooked(int id, uint32_t *args, int n, uint32_t (*call)(uint32_t *args))
{
    static int asked;
    static uint32_t mask;
    uint32_t r = 0;
    if (!asked) {
        asked = 1;
        mask = host_plugin_hooks();
    }
    if (!(mask & (1u << id)))
        return call(args);
    if (host_plugin_hook(id, CIV2_BEFORE, args, n, &r))
        return r;
    r = call(args);
    host_plugin_hook(id, CIV2_AFTER, args, n, &r);
    return r;
}

static uint32_t peek(uint32_t *a) { return (uint32_t)plat_PeekMessageA(P(a[0]), a[1], a[2], a[3], a[4]); }
static uint32_t dispatch(uint32_t *a) { return (uint32_t)plat_DispatchMessageA(P(a[0])); }
static uint32_t key(uint32_t *a) { return (uint16_t)plat_GetKeyState((int)a[0]); }
static uint32_t async_key(uint32_t *a) { return (uint16_t)plat_GetAsyncKeyState((int)a[0]); }
static uint32_t open_file(uint32_t *a) { return (uint32_t)plat_GetOpenFileNameA(P(a[0])); }
static uint32_t save_file(uint32_t *a) { return (uint32_t)plat_GetSaveFileNameA(P(a[0])); }

WINBOOL WINAPI PeekMessageA(LPMSG msg, HWND h, UINT lo, UINT hi, UINT remove)
{
    uint32_t a[] = {U(msg), h, lo, hi, remove};
    return (WINBOOL)hooked(CIV2_HOOK_PeekMessageA, a, 5, peek);
}

LRESULT WINAPI DispatchMessageA(const MSG *m)
{
    uint32_t a[] = {U(m)};
    return (LRESULT)(int32_t)hooked(CIV2_HOOK_DispatchMessageA, a, 1, dispatch);
}

SHORT WINAPI GetKeyState(int vk)
{
    uint32_t a[] = {(uint32_t)vk};
    return (SHORT)hooked(CIV2_HOOK_GetKeyState, a, 1, key);
}

SHORT WINAPI GetAsyncKeyState(int vk)
{
    uint32_t a[] = {(uint32_t)vk};
    return (SHORT)hooked(CIV2_HOOK_GetAsyncKeyState, a, 1, async_key);
}

WINBOOL WINAPI GetOpenFileNameA(LPOPENFILENAMEA ofn)
{
    uint32_t a[] = {U(ofn)};
    return (WINBOOL)hooked(CIV2_HOOK_GetOpenFileNameA, a, 1, open_file);
}

WINBOOL WINAPI GetSaveFileNameA(LPOPENFILENAMEA ofn)
{
    uint32_t a[] = {U(ofn)};
    return (WINBOOL)hooked(CIV2_HOOK_GetSaveFileNameA, a, 1, save_file);
}

/* ---- exported to the plugin (CIV2_PLUGIN_EXPORTS): plugin_NAME ---- */

#define EXPORT(name) __attribute__((export_name("plugin_" #name))) uint32_t plugin_##name

EXPORT(PeekMessageA)(uint32_t msg, uint32_t h, uint32_t lo, uint32_t hi, uint32_t remove)
{
    return (uint32_t)plat_PeekMessageA(P(msg), h, lo, hi, remove);
}
EXPORT(FindWindowA)(uint32_t cls, uint32_t title) { return FindWindowA(P(cls), P(title)); }
EXPORT(GetWindow)(uint32_t h, uint32_t cmd) { return GetWindow(h, cmd); }
EXPORT(IsWindowVisible)(uint32_t h) { return (uint32_t)IsWindowVisible(h); }
EXPORT(IsWindowEnabled)(uint32_t h) { return (uint32_t)IsWindowEnabled(h); }
EXPORT(GetWindowTextA)(uint32_t h, uint32_t buf, uint32_t n) { return (uint32_t)GetWindowTextA(h, P(buf), (int)n); }
EXPORT(GetClassNameA)(uint32_t h, uint32_t buf, uint32_t n) { return (uint32_t)GetClassNameA(h, P(buf), (int)n); }
EXPORT(GetWindowRect)(uint32_t h, uint32_t rect) { return (uint32_t)GetWindowRect(h, P(rect)); }
EXPORT(GetClientRect)(uint32_t h, uint32_t rect) { return (uint32_t)GetClientRect(h, P(rect)); }
EXPORT(ClientToScreen)(uint32_t h, uint32_t pt) { return (uint32_t)ClientToScreen(h, P(pt)); }
EXPORT(GetTickCount)(void) { return GetTickCount(); }
EXPORT(malloc)(uint32_t n) { return U(malloc(n)); }
EXPORT(ensure_focus)(void) { plat_ensure_focus(); return 0; }
EXPORT(input_key)(uint32_t vk, uint32_t down) { input_key((int)vk, (int)down); return 0; }
EXPORT(input_char)(uint32_t code) { input_char(code); return 0; }
EXPORT(input_mouse_move)(uint32_t x, uint32_t y) { input_mouse_move((int)x, (int)y); return 0; }
EXPORT(input_mouse_button)(uint32_t button, uint32_t down) { input_mouse_button((int)button, (int)down); return 0; }
EXPORT(screenshot)(uint32_t path) { plat_screenshot(P(path)); return 0; }

#endif
