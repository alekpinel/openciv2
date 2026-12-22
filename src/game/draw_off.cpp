/*
 * (port) CIV2_FAST without a window (docs/BOTS.md, src/platform/draw_off.h):
 * nothing is drawn where it would only be shown, so a bot's screenshot has
 * each of the game's windows draw itself anew first, as when it is resized
 * (SurfaceWindow::repaint: its redraw callback, then its bitmap to the
 * window).  The window that was active stays so.
 */
#include "auto_common.h"
#include "../platform/draw_off.h"

extern "C" void game_surface_repaint(void *surface)
{
    u8 *active = *(u8 **)&modal_wnd.active_child;
    ((SurfaceWindow *)surface)->repaint();
    *(u8 **)&modal_wnd.active_child = active;
}
