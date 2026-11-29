/*
 * The plugin of the portable build (plugin.h): loaded from CIV2_PLUGIN once
 * the module is instantiated, before the game starts.  The module's import
 * table (src/platform/imports.c) asks it through host_plugin_hook.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <dlfcn.h>
#endif
#include "port.h"
#include "host.h"
#include "plugin.h"
#include "port_plugin.h"

#define HOST(name) w2c_host_host_##name
#define MAX_ARGS 8

typedef struct w2c_host Host;

typedef struct PortPlugin {
    w2c_civ2 *module;
    Civ2Host host;
    Civ2Plugin plugin;
} PortPlugin;

/* (the host's callbacks to the plugin take no context) */
static PortPlugin port_plugin;

static uint8_t *plugin_memory(uint32_t *size)
{
    *size = (uint32_t)port_memory->size;
    return port_memory->data;
}

/* A global in wasm-ld's link map (CIV2_PLUGIN_MAP, or civ2.map beside the program):
   lines "address offset size name"; functions have no address. */
static int plugin_symbol(const char *name, uint32_t *address, uint32_t *size)
{
    const char *env = getenv("CIV2_PLUGIN_MAP");
    char path[4200], line[1024], found[1024];
    unsigned a, offset, n;
    int ok = 0;
    FILE *f;
    if (env && *env)
        snprintf(path, sizeof path, "%s", env);
    else {
        host_base_path(path, 4096);
        strcat(path, "civ2.map");
    }
    if (!(f = fopen(path, "r")))
        return 0;
    while (!ok && fgets(line, sizeof line, f))
        if (sscanf(line, " %x %x %x %1023[^\r\n]", &a, &offset, &n, found) == 4 && !strcmp(found, name)) {
            *address = a;
            *size = n;
            ok = 1;
        }
    fclose(f);
    return ok;
}

/* ---- the module's exported functions (CIV2_PLUGIN_EXPORTS: plugin_NAME) ---- */

#define ARGS_0
#define ARGS_1 , a[0]
#define ARGS_2 , a[0], a[1]
#define ARGS_3 , a[0], a[1], a[2]
#define ARGS_4 , a[0], a[1], a[2], a[3]
#define ARGS_5 , a[0], a[1], a[2], a[3], a[4]
#define THUNK(name, n) \
    static uint32_t call_##name(const uint32_t *a) \
    { (void)a; return w2c_civ2_plugin_##name(port_plugin.module ARGS_##n); }
CIV2_PLUGIN_EXPORTS(THUNK)

#define ENTRY(name, n) {#name, call_##name},
static const struct {
    const char *name;
    uint32_t (*call)(const uint32_t *args);
} exports[] = {CIV2_PLUGIN_EXPORTS(ENTRY)};

#define EXPORT_COUNT ((int)(sizeof exports / sizeof exports[0]))

static int plugin_function(const char *name)
{
    int i;
    for (i = 0; i < EXPORT_COUNT; i++)
        if (!strcmp(exports[i].name, name))
            return i;
    return -1;
}

static uint32_t plugin_call(int id, const uint32_t *args)
{
    return id >= 0 && id < EXPORT_COUNT ? exports[id].call(args) : 0;
}

void port_plugin_load(w2c_civ2 *module)
{
    const char *path = getenv("CIV2_PLUGIN");
    Civ2PluginInit init;
    if (!path || !*path)
        return;
    port_plugin.module = module;
    port_plugin.host = (Civ2Host){CIV2_PLUGIN_VERSION, plugin_memory, plugin_symbol, plugin_function, plugin_call};
#ifdef _WIN32
    HMODULE lib = LoadLibraryA(path);
    init = lib ? (Civ2PluginInit)(void (*)(void))GetProcAddress(lib, CIV2_PLUGIN_INIT) : NULL;
#else
    void *lib = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    init = lib ? (Civ2PluginInit)dlsym(lib, CIV2_PLUGIN_INIT) : NULL;
#endif
    if (!init || !init(&port_plugin.host, &port_plugin.plugin) || !port_plugin.plugin.hook) {
        fprintf(stderr, "civ2: plugin %s not loaded\n", path);
        memset(&port_plugin.plugin, 0, sizeof port_plugin.plugin);
    }
}

/* ---- the module's imports ---- */

u32 HOST(plugin_hooks)(Host *h)
{
    (void)h;
    return port_plugin.plugin.hooks;
}

u32 HOST(plugin_hook)(Host *h, u32 id, u32 phase, u32 args, u32 nargs, u32 result)
{
    uint32_t a[MAX_ARGS] = {0}, r = GET32(result);
    u32 i;
    int handled;
    (void)h;
    for (i = 0; i < nargs && i < MAX_ARGS; i++)
        a[i] = GET32(args + 4 * i);
    handled = port_plugin.plugin.hook((int)id, (int)phase, a, &r);
    PUT32(result, r);
    return (u32)(handled != 0);
}
