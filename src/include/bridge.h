/*
 * (port) The bot bridge (src/platform/bridge.c, src/game/bridge_game.cpp):
 * the game's waits for input, marked where it pumps messages for them.  The
 * game is ready for input when it is at the innermost wait, not inside a
 * window procedure run from it.
 */
#ifndef CIV2_BRIDGE_H
#define CIV2_BRIDGE_H

#include "native.h"

/* MAP: orders on the map; MODAL: a dialog or another modal window; CITY:
   the city window opened by the game (a new city, the turn's reports). */
enum { BRIDGE_WAIT_NONE, BRIDGE_WAIT_MAP, BRIDGE_WAIT_MODAL, BRIDGE_WAIT_CITY };

EXTERN_C void bridge_wait_enter(int kind);
EXTERN_C void bridge_wait_leave(void);
/* The innermost wait's kind if the game is at it, else BRIDGE_WAIT_NONE. */
EXTERN_C int bridge_wait_kind(void);

#endif
