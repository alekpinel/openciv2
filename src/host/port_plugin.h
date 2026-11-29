/*
 * The plugin of the portable build (port_plugin.c, plugin.h).
 */
#ifndef CIV2_PORT_PLUGIN_H
#define CIV2_PORT_PLUGIN_H

#include "port.h"

/* Loads the plugin CIV2_PLUGIN names, if any: after the module is instantiated, before it starts. */
void port_plugin_load(w2c_civ2 *module);

#endif
