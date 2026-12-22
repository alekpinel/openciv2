/* CIV2_FAST without a window (docs/BOTS.md): nothing drawn where it would
 * only be shown (gdi.c), the game's part included (src/auto/graphics_surface.cpp,
 * src/game/draw_off.cpp). */
#ifndef DRAW_OFF_H
#define DRAW_OFF_H
#include "win32_api.h"
#ifdef __cplusplus
extern "C" {
#endif
extern int plat_draw_off;       /* nothing drawn where it would only be shown, but for a bot's screenshot */
/* A game's window's own bitmap: SURFACE, a SurfaceWindow, its pixels at
   *BITS, shown by window HWND (wnd_install_paint_proc) */
void plat_surface_window(void *surface, const unsigned int *bits, HWND hwnd);
int plat_bits_off(const void *bits);    /* plat_draw_off and BITS those of a game's window's bitmap */
int plat_surface_known(void *surface);
void plat_draw_all(void);       /* every window drawn anew (a bot's screenshot while plat_draw_off) */
void game_surface_repaint(void *surface);  /* (src/game/draw_off.cpp) the SurfaceWindow drawn anew */
#ifdef __cplusplus
}
#endif
#endif
