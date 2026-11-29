/*
 * The portable build's plugin interface: a native library named by
 * CIV2_PLUGIN, loaded by the host (src/host/port_plugin.c) before the game
 * starts, as a DLL loaded by the original's executable.
 *
 * - Hooks: the game's calls to the functions of CIV2_PLUGIN_HOOKS reach the
 *   platform layer through its import table (src/platform/imports.c), which
 *   asks the plugin before and after each call.  The platform's own calls
 *   are not seen, as user32's own are not in the original.
 * - Memory: the game's, at its 32-bit addresses (the original's data model);
 *   globals found by name in the module's link map (civ2.map beside the
 *   program, or CIV2_PLUGIN_MAP).
 * - Calls: the functions of CIV2_PLUGIN_EXPORTS, as the plugin would call
 *   user32 in the original; only from a hook.  Among them the system's input
 *   (input_key, input_char, input_mouse_move, input_mouse_button: SendInput
 *   in the original; ensure_focus: the focus a window manager gives), the
 *   game's clock (GetTickCount, virtual when headless) and a screenshot of
 *   the desktop (screenshot: a BMP at a module path).
 *
 * Arguments and results are the module's 32-bit values: pointers and handles
 * are module addresses.  Plain C, no game or platform headers.
 */
#ifndef CIV2_PLUGIN_H
#define CIV2_PLUGIN_H

#include <stdint.h>

#define CIV2_PLUGIN_VERSION 1
#define CIV2_PLUGIN_INIT "civ2_plugin_init"

/* X(name, argument count) */
#define CIV2_PLUGIN_HOOKS(X) \
    X(PeekMessageA, 5) X(DispatchMessageA, 1) X(GetKeyState, 1) X(GetAsyncKeyState, 1) X(GetOpenFileNameA, 1) \
    X(GetSaveFileNameA, 1)

#define CIV2_PLUGIN_EXPORTS(X) \
    X(PeekMessageA, 5) X(FindWindowA, 2) X(GetWindow, 2) X(IsWindowVisible, 1) X(IsWindowEnabled, 1) \
    X(GetWindowTextA, 3) X(GetClassNameA, 3) X(GetWindowRect, 2) X(GetClientRect, 2) X(ClientToScreen, 2) X(GetTickCount, 0) \
    X(malloc, 1) X(ensure_focus, 0) X(input_key, 2) X(input_char, 1) X(input_mouse_move, 2) \
    X(input_mouse_button, 2) X(screenshot, 1)

#define CIV2_PLUGIN_ENUM_(name, n) CIV2_HOOK_##name,
enum { CIV2_PLUGIN_HOOKS(CIV2_PLUGIN_ENUM_) CIV2_HOOK_COUNT };
#undef CIV2_PLUGIN_ENUM_

enum { CIV2_BEFORE, CIV2_AFTER };

/* What the host gives the plugin. */
typedef struct Civ2Host {
    int version;
    /* The game's memory: its start, its size in *size.  It may move when the game allocates. */
    uint8_t *(*memory)(uint32_t *size);
    /* A global's address and size, from the link map; 0 if unknown. */
    int (*symbol)(const char *name, uint32_t *address, uint32_t *size);
    /* An exported function's id; -1 if none. */
    int (*function)(const char *name);
    /* Exported function id called with its arguments; its result. */
    uint32_t (*call)(int id, const uint32_t *args);
} Civ2Host;

/* What the plugin gives the host. */
typedef struct Civ2Plugin {
    uint32_t hooks;         /* 1 << CIV2_HOOK_name for each function hooked */
    /* CIV2_BEFORE: nonzero skips the call, *result being its value.
       CIV2_AFTER: *result is the call's value; the plugin may change it. */
    int (*hook)(int id, int phase, const uint32_t *args, uint32_t *result);
} Civ2Plugin;

/* The plugin's entry, exported as CIV2_PLUGIN_INIT: nonzero if it runs. */
typedef int (*Civ2PluginInit)(const Civ2Host *host, Civ2Plugin *plugin);

#endif
