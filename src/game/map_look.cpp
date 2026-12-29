/*
 * (port) Two additions to the map with HD graphics (docs/EXTRAS.md;
 * src/include/extras.h: X_CITY_BANNERS, X_DIM_UNSEEN), after OpenCiv1's map:
 * a city's name and size on a banner in its owner's two colours, and the
 * land out of sight darker.  Both only show: nothing here changes what the
 * game computes, what a player is told or rand().
 */
#include "game.h"
#include "../platform/hd.h"

int map_banners_on(void)
{
    return hd_art && extra_ui(X_CITY_BANNERS);
}

/* ---- the banners ---- */

static int brightness(void *bits, int index)
{
    unsigned c = hd_bits_colour(bits, index);
    return (int)(((c >> 16) & 255) * 299 + ((c >> 8) & 255) * 587 + (c & 255) * 114) / 1000;
}

enum { BLACK = 10, WHITE = 41 };

/* The city's banner, its middle at x, its top at y (MapView::draw_city_names,
   whose font is chosen).  The size's box has room for two digits always: a
   part of the map drawn again must find the rest of the banner in place. */
void map_draw_city_banner(MapView *view, int city, int x, int y)
{
    char size[12];
    RECT r;
    GameFont *font = (GameFont *)&view->tile_font;
    void *bits = (void *)view->bits;
    const City *c = &cities[city];
    int own = c->owner == *(i8 *)&human_civ || game.reveal_map != 0 ||
              ((game.game_flags & GAME_SCENARIO) != 0 && (scenario.flags[0] & 8) != 0);
    int light = civ_color_secondary(c->owner), dark = civ_color_mid(c->owner);
    int pad = view->zoom_scale(4) < 2 ? 2 : view->zoom_scale(4);
    int h = font->font_cached_height() + 2, nw = font->text_width(c->name) + 2 * pad;
    int sw = font->text_width("88") + 2 * pad, w = sw + nw + 1, left = x - w / 2, n;
    snprintf(size, sizeof size, "%d", own ? c->size : (int)(i8)c->revealed_size[*(i8 *)&human_civ]);
    n = font->text_width(size);
    SetRect(&r, left - 1, y - 1, left + w + 1, y + h + 1);
    gfx_fill_rect(view, &r, BLACK);
    SetRect(&r, left, y, left + sw, y + h);
    gfx_fill_rect(view, &r, dark);
    SetRect(&r, left + sw + 1, y, left + w, y + h);
    gfx_fill_rect(view, &r, light);
    text_set_colors(brightness(bits, dark) > 140 ? BLACK : WHITE, 0xffffffff, 0xffffffff, 0xffffffff);
    text_draw_shadowed(view, size, left + (sw - n) / 2, y + 1);
    text_set_colors(brightness(bits, light) > 110 ? BLACK : WHITE, 0xffffffff, 0xffffffff, 0xffffffff);
    text_draw_shadowed(view, c->name, left + sw + 1 + pad, y + 1);
}

/* ---- the land out of sight ----

   In sight, for the player at the map: what their units see now, by the
   game's own rule (unit_reveal_surroundings: the squares around, two away
   for a unit that sees two, over its own element or from the air), and the
   squares of their cities' radius. */

#define TILES 32768
static u8 in_sight[TILES], sight_new[TILES];
static int sight_civ = -1, sight_area, redrawing;
static unsigned sight_key;
static struct { i16 x, y; } changed[TILES];
static int nchanged;

static int dimming(void)
{
    return hd_art && extra_ui(X_DIM_UNSEEN) && game.reveal_map == 0 && *(i8 *)&human_civ > 0 && map.area > 0 &&
           map.area <= TILES;
}

static int tile_number(int x, int y) { return y * (map.width >> 1) + (x >> 1); }

static void see(int x, int y, int squares, int domain)
{
    int i;
    for (i = 0; i < squares; i++) {
        int tx = map_wrap_x(dir_dy_table_block.city_tile_dx_table[i] + x);
        int ty = dir_dy_table_block.city_tile_dy_table[i] + y;
        if (!map_in_bounds(tx, ty))
            continue;
        if (i >= 8 && i != 20 && domain >= 0 && domain != 1 && (tile_is_ocean(tx, ty) != 0) != (domain == 2))
            continue;
        sight_new[tile_number(tx, ty)] = 1;
    }
}

/* What the player sees now, worked out again if their units or cities are
   not as they were; the squares that changed are noted.  A unit on its way
   from one square to the next has no place on the map (unit_stack_unlink):
   until it arrives they see what they saw, or the land around it would go
   dark and light again at each step. */
static void sight_update(void)
{
    int i, civ = *(i8 *)&human_civ;
    unsigned key = 2166136261u;
    if (civ == sight_civ && map.area == sight_area)
        for (i = 0; i < game.num_units; i++)
            if (units[i].id != 0 && units[i].owner == civ && units[i].x < 0)
                return;
    for (i = 0; i < game.num_units; i++)
        if (units[i].id != 0 && units[i].owner == civ && units[i].x >= 0)
            key = (key ^ (unsigned)(units[i].x | units[i].y << 10 | units[i].type << 20)) * 16777619u;
    for (i = 0; i < game.num_cities; i++)
        if (cities[i].id != 0 && cities[i].owner == civ)
            key = (key ^ (unsigned)(cities[i].x | cities[i].y << 10 | 1u << 31)) * 16777619u;
    if (key == sight_key && civ == sight_civ && map.area == sight_area)
        return;
    memset(sight_new, 0, map.area);
    for (i = 0; i < game.num_units; i++)
        if (units[i].id != 0 && units[i].owner == civ && units[i].x >= 0) {
            const UnitType *t = &unit_types[units[i].type];
            if (t->flags & UTYPE_SEE_TWO_SPACES)
                see(units[i].x, units[i].y, 25, t->domain);
            else {
                see(units[i].x, units[i].y, 8, -1);
                if (map_in_bounds(units[i].x, units[i].y))
                    sight_new[tile_number(units[i].x, units[i].y)] = 1;
            }
        }
    for (i = 0; i < game.num_cities; i++)
        if (cities[i].id != 0 && cities[i].owner == civ)
            see(cities[i].x, cities[i].y, 21, -1);
    if (civ == sight_civ && map.area == sight_area)
        for (i = 0; i < map.area && nchanged < TILES; i++)
            if (sight_new[i] != in_sight[i]) {
                int y = i / (map.width >> 1);
                changed[nchanged].x = (i16)(i % (map.width >> 1) * 2 + (y & 1));
                changed[nchanged++].y = (i16)y;
            }
    memcpy(in_sight, sight_new, map.area);
    sight_key = key;
    sight_civ = civ;
    sight_area = map.area;
}

/* A part of the map is about to be drawn. */
void map_sight_begin(void)
{
    if (dimming())
        sight_update();
}

/* It is drawn: the squares elsewhere that came into sight or went out of it. */
void map_sight_end(void)
{
    int i;
    if (redrawing || !nchanged)
        return;
    redrawing = 1;
    for (i = 0; i < nchanged; i++)
        map_redraw_tile_all_views(changed[i].x, changed[i].y);
    nchanged = 0;
    redrawing = 0;
}

/* The square's terrain is drawn (at sx, sy), not yet what stands on it. */
void map_sight_tile(MapView *view, int x, int y, int sx, int sy)
{
    if (dimming() && sight_area == map.area && !in_sight[tile_number(x, y)])
        hd_map_dim((void *)view->bits, sx, sy, view->tile_width, view->tile_height, (const int *)&view->clip_left, 62);
}

/* A test's (harness/hd/hd-banners.txt): the squares in sight before, while
   and after the player's first unit is off the map, as in a move. */
void sight_probe(int)
{
    int n[3], unit = -1;
    for (int i = 0; i < game.num_units && unit < 0; i++)
        if (units[i].id != 0 && units[i].owner == *(i8 *)&human_civ && units[i].x >= 0)
            unit = i;
    if (unit < 0 || !dimming())
        return;
    int x = units[unit].x, y = units[unit].y;
    for (int k = 0; k < 3; k++) {
        if (k == 1)
            units[unit].x = (i16)-200;
        if (k == 2)
            units[unit].x = (i16)x;
        map_redraw_tile_all_views(x, y);
        n[k] = 0;
        for (int i = 0; i < map.area; i++)
            n[k] += in_sight[i];
    }
    plat_log("sight probe: %d squares, %d in a move, %d after\n", n[0], n[1], n[2]);
}
