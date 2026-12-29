/* More than eight civilizations: src/include/bigcivs.h. */
#include "game.h"
#include "../platform/hd.h"

int big_game;
int civ_count = CIV_BASE;

/* The larger tables of a big game (civs[CIV_MAX]: scratch). */
static Civ big_civs[CIV_MAX + 1];
static CivNames big_names[CIV_MAX];
Civ *civs = civ_table;
CivNames *civ_names = civ_names_table;

static unsigned unit_high[UNITS_MAX + 2], city_high[CITIES_MAX + 1], tile_high[32768], known_by_high[100], list_high[28];
static const void *list_masks;
static unsigned alive_high, human_high, start_high, scratch;

/* Which record of the table (count of size bytes at base) holds p: -1 none. */
static int record_of(const void *p, const void *base, unsigned size, unsigned count)
{
    uptr at = (uptr)p - (uptr)base;
    return base && at < (uptr)size * count ? (int)(at / size) : -1;
}

unsigned &civ_mask_high(const void *mask)
{
    int i;
    if ((i = record_of(mask, map_data.tiles, sizeof(Tile), 32768)) >= 0 && i < map.area)
        return tile_high[i];
    if ((i = record_of(mask, units, sizeof(Unit), unit_limit + 2)) >= 0)
        return unit_high[i];
    if ((i = record_of(mask, cities, sizeof(City), city_limit + 1)) >= 0)
        return city_high[i];
    if (mask == &game.civs_alive)
        return alive_high;
    if (mask == &game.human_players)
        return human_high;
    if (mask == &game.civs_at_start)
        return start_high;
    if ((i = record_of(mask, game.advance_known_by, 1, 100)) >= 0)
        return known_by_high[i];
    if ((i = record_of(mask, list_masks, 1, 28)) >= 0)
        return list_high[i];
    return scratch = 0;
}

void civ_mask_list(const void *masks)
{
    list_masks = masks;
}

int graph_row_of(const void *row)
{
    int i = record_of(row, power_graph_history_block.power_graph_history, sizeof(GraphRow), 151);
    return i < 0 ? 150 : i;
}

/* (tile_civ: 0 nobody, 1 civilization 0 ...) */
static unsigned char tile_civ[32768], tile_rad[32768];

int civ_row_owner(const void *row)
{
    int i = record_of(row, civs, sizeof(Civ), CIV_MAX);
    return i < 0 ? CIV_MAX : i;
}

int city_row_owner(const void *row)
{
    int i = record_of(row, cities, sizeof(City), city_limit + 1);
    return i < 0 ? CITIES_MAX + 1 : i;
}

/* The map as civilization civ (8-21) knows it, there or not. */
static void known_map(int civ, int wanted)
{
    if (wanted && !map_data.known.high[civ - CIV_BASE]) {
        map_data.known_handles.high[civ - CIV_BASE] = (void *)mem_handle_alloc_tracked(((uint)map.area + 3) & ~3u);
        map_data.known.high[civ - CIV_BASE] = (u8 *)mem_lock_handle((iptr)map_data.known_handles.high[civ - CIV_BASE]);
        memset(map_data.known.high[civ - CIV_BASE], 0, map.area);
    } else if (!wanted && map_data.known.high[civ - CIV_BASE]) {
        mem_unlock_handle((iptr)map_data.known_handles.high[civ - CIV_BASE]);
        mem_free_handle((iptr)map_data.known_handles.high[civ - CIV_BASE]);
        map_data.known_handles.high[civ - CIV_BASE] = nullptr;
        map_data.known.high[civ - CIV_BASE] = nullptr;
    }
}

static short rules_color[21];

void leader_color_read(int leader)
{
    rules_color[leader] = leaders[leader].color;
    if (big_game)
        leaders[leader].color = (i16)(leader + 1);
}

void civs_for_game(int count)
{
    if (count < CIV_BASE)
        count = CIV_BASE;
    if (count > CIV_MAX)
        count = CIV_MAX;
    int big = count > CIV_BASE;
    if (count == civ_count && big == big_game)
        return;
    if (map_data.allocated)
        for (int civ = CIV_BASE; civ < CIV_MAX; civ++)
            known_map(civ, big && civ < count);
    if (big != big_game) {
        /* the names the setup has filled in come along; the rest starts empty */
        CivNames *names = big ? big_names : civ_names_table;
        memcpy(names, civ_names, sizeof(CivNames) * CIV_BASE);
        civ_names = names;
        Civ *table = big ? big_civs : civ_table;
        memset(table, 0, sizeof(Civ) * (big ? CIV_MAX + 1 : CIV_BASE));
        civs = table;
    }
    big_game = big;
    civ_count = count;
    memset(unit_high, 0, sizeof unit_high);
    memset(city_high, 0, sizeof city_high);
    memset(tile_high, 0, sizeof tile_high);
    memset(known_by_high, 0, sizeof known_by_high);
    alive_high = human_high = start_high = 0;
    for (int i = 0; i < CIV_MORE; i++)
        setup_chosen_leaders.high[i] = -1;
    memset(tile_rad, 0, sizeof tile_rad);
    memset(tile_civ, 0, sizeof tile_civ);
    for (int i = 0; i < 21; i++)
        if (rules_color[i])
            leaders[i].color = big ? (i16)(i + 1) : rules_color[i];
}

static int tile_index(const Tile *tile)
{
    int i = record_of(tile, map_data.tiles, sizeof(Tile), 32768);
    return i < map.area ? i : -1;
}

int tile_owner_of(const Tile *tile)
{
    int i = big_game ? tile_index(tile) : -1, civ = tile->owner >> 4;
    return i >= 0 ? tile_civ[i] - 1 : civ == 0xf ? -1 : civ;
}

void tile_owner_put(Tile *tile, int civ)
{
    int i = big_game ? tile_index(tile) : -1;
    if (i >= 0)
        tile_civ[i] = civ < 0 || civ >= CIV_SLOTS ? 0 : civ + 1;
    if (big_game && civ >= CIV_BASE)
        civ = 0xf;
    tile->owner = (tile->owner & 0xf) | (byte)(civ << 4);
}

int tile_radius_of(const Tile *tile)
{
    int i = big_game ? tile_index(tile) : -1;
    return i >= 0 ? tile_rad[i] : tile->radius >> 5;
}

void tile_radius_put(Tile *tile, int civ)
{
    int i = big_game ? tile_index(tile) : -1;
    if (i >= 0)
        tile_rad[i] = civ;
    if (big_game && civ >= CIV_BASE)
        civ = 0;
    tile->radius = (tile->radius & 0x1f) | (byte)((civ & 7) << 5);
}

void tiles_unowned(void)
{
    if (big_game) {
        memset(tile_civ, 0, sizeof tile_civ);
        memset(tile_rad, 0, sizeof tile_rad);
    }
}

/* The tribes' colours in a big game, each its own: the flag's and the
   shield's, a darker and a brighter one (the bars, the names).  Colours of
   the original's palette, the nearest of the running game's taken; other:
   for a palette with nothing near (the original's: no mint, hot pink or
   bright violet). */
static const struct {
    unsigned main, dark, bright;
    unsigned other[3];
} tribe_colors[21] = {
    {0xefefef, 0xafafaf, 0xffffff},     /* Romans: white */
    {0x8b8f3f, 0x636b37, 0xbbbb43},     /* Babylonians: olive */
    {0x1b1b1b, 0x000000, 0x535353},     /* Germans: black */
    {0xdfcfab, 0xb39f83, 0xfff3cf},     /* Egyptians: sand */
    {0x37afbf, 0x1f7b93, 0x3fbbc7},     /* Americans: cyan */
    {0x7fa3f7, 0x5367bf, 0xb7dff7},     /* Greeks: light blue */
    {0xeb830b, 0xe3530f, 0xf3b707},     /* Indians: orange */
    {0x878787, 0x4b4b4b, 0xb7b7b7},     /* Russians: grey */
    {0x57ab27, 0x17530b, 0x57ab27},     /* Zulus: green */
    {0x4b5fb7, 0x2b338f, 0x4b5fb7},     /* French: blue */
    {0x0f5b7b, 0x004367, 0x2f9baf},     /* Aztecs: dark teal */
    {0x7fe8b0, 0x3f9f77, 0x7fe8b0},     /* Chinese: mint (not a red: the barbarians') */
    {0xff288c, 0x9f175f, 0xff288c, {0xcb67ab, 0x6f3f87, 0xcb67ab}},     /* English: hot pink */
    {0xb43cff, 0x6f1fa7, 0xb43cff, {0x8367b3, 0x6f3f87, 0xcfcfef}},     /* Mongols: bright violet */
    {0x1f5b0f, 0x073b00, 0x4b9b23},     /* Celts: dark green */
    {0xffafaf, 0xc37b77, 0xdfc7d7},     /* Japanese: pink */
    {0x0f136f, 0x00005f, 0x2b338f},     /* Vikings: navy */
    {0xffff00, 0xf3b707, 0xffff00},     /* Spanish: yellow */
    {0xc47854, 0x8b4f37, 0xc47854},     /* Persians: copper */
    {0x6f3f87, 0x4b2b5b, 0x774f9f},     /* Carthaginians: purple */
    {0x774717, 0x4b2b0b, 0xd37b2f},     /* Sioux: brown */
};

/* The palette's entry nearest to rgb; to otherwise (0: none), if it has none near. */
static int palette_nearest(unsigned rgb, unsigned otherwise)
{
    const u8 *entry = (const u8 *)&game_palette_block.game_palette + 4;
    int best = 0, least = 1 << 30;
    for (int i = 0; i < 192; i++) {
        if (i >= 165 && i <= 167)
            continue;           /* (these three differ from picture to picture) */
        int r = entry[i * 4] - (int)(rgb >> 16 & 255), g = entry[i * 4 + 1] - (int)(rgb >> 8 & 255),
            b = entry[i * 4 + 2] - (int)(rgb & 255), d = r * r + g * g + b * b;
        if (d < least)
            least = d, best = i;
    }
    if (least > 4000 && otherwise)
        return palette_nearest(otherwise, 0);
    return best;
}

/* The end of gfx_load_city_sprites, the CITIES sheet still there: in a big
   game every tribe's flags from the blue ones. */
void civ_looks_load(void)
{
    static int made;
    if (!big_game)
        return;
    if (!made++)
        for (int i = 0; i < CIV_MORE; i++) {
            sprite_init(&road_sprites_block.civ_portrait_sprites.high[i]);
            for (int k = 0; k < 2; k++)
                sprite_init(&editor_tile_backdrop_sprite_block.civ_flag_sprites.high[i][k]);
        }
    CivColors blue = civ_primary_colors_block.civ_colors[3];
    for (int civ = 1; civ < CIV_MAX; civ++) {
        CivColors *c = &civ_primary_colors_block.civ_colors[civ];
        unsigned rgb = tribe_colors[civ - 1].main;
        const unsigned *other = tribe_colors[civ - 1].other;
        c->primary = palette_nearest(rgb, other[0]);
        c->mid = palette_nearest(tribe_colors[civ - 1].dark, other[1]);
        c->secondary = palette_nearest(tribe_colors[civ - 1].bright, other[2]);
        for (int k = 0; k < 2; k++) {
            Sprite *flag = &editor_tile_backdrop_sprite_block.civ_flag_sprites[civ][k];
            char key[64], white[64], cloth[64];
            int y = k ? 0x1c0 : 0x1a9;
            flag->free();
            sprite_grab_from_sheet(flag, 46, y, 0xe, 0x16);
            flag->replace_color(blue.primary, c->primary);
            flag->replace_color(blue.mid, c->mid);
            snprintf(white, sizeof white, "crop/file/cities/16,%d,14,22", y);
            snprintf(cloth, sizeof cloth, "crop/file/cities/46,%d,14,22", y);
            snprintf(key, sizeof key, "civ/%d/flag%d", civ, k);
            hd_tinted_picture(key, white, cloth, rgb);
            if (hd_art)
                hd_sprite_bind(flag, flag->data_handle, key, 0);
        }
        static const char *const tinted[] = {"crop/file/cities/338,423,64,48", "faction/flag"};
        for (const char *t : tinted) {
            char key[80], white[80], cloth[80];
            snprintf(key, sizeof key, "tint/%s/%d", t, 1000 + civ);
            snprintf(white, sizeof white, "tint/%s/211", t);
            snprintf(cloth, sizeof cloth, "tint/%s/217", t);
            hd_tinted_picture(key, white, cloth, rgb);
        }
    }
}

/* The edge of a civilization's name and line in the power graph: light
   where its colour is too dark for the picture behind. */
int civ_edge_color(int civ, int usual)
{
    unsigned rgb = big_game && civ > 0 ? tribe_colors[civ - 1].main : 0xffffff;
    return (rgb >> 16) * 3 + (rgb >> 8 & 255) * 6 + (rgb & 255) < 800 ? 22 : usual;
}

struct CasualtyEntry &casualty_at(int civ, int i)
{
    static CasualtyEntry high[CIV_MORE][300];
    return civ < CIV_BASE || !big_game ? net.casualty_log[civ * 300 + i] : high[civ - CIV_BASE][i];
}

int big_game_offered(void)
{
    return plat_extras && game.multiplayer == 0 && (!plat_replay || getenv("CIV2_TEST_BIG"));
}

/* CIV2_CIVS=N: a new game with so many civilizations whatever the dialog says. */
int big_game_asked(void)
{
    static const char *const v = getenv("CIV2_CIVS");
    int n = v ? atoi(v) : 0;
    return n > 7 && n < CIV_MAX ? n : 0;
}

int setup_big_choice(int choice)
{
    if (big_game_asked())
        return big_game_asked() - 1;
    return choice >= 100 ? choice - 100 : 0;
}

void setup_big_game(int num_enemies)
{
    int was = big_game;
    civs_for_game(num_enemies > 6 ? CIV_MAX : CIV_BASE);
    if (was != big_game) {      /* (loading a game does this by itself: rules_load) */
        gfx_load_city_sprites();
        gfx_load_icon_sprites();
    }
    if (big_game)
        game.num_enemies = (u8)num_enemies;
}

/* One table to or from the file. */
static int table(FILE *file, void *p, int size, int write)
{
    return size == 0 || (write ? fwrite(p, size, 1, file) : fread(p, size, 1, file)) == 1;
}
#define TABLE(x) table(file, &(x), sizeof(x), write)

int bigcivs_file(FILE *file, int part, int write)
{
    if (part == 1) {
        char mark[4] = {'B', 'I', 'G', '1'};
        int count = civ_count;
        return TABLE(mark) && !memcmp(mark, "BIG1", 4) && TABLE(count) && count == civ_count &&
               TABLE(alive_high) && TABLE(human_high) && TABLE(start_high) && TABLE(known_by_high) &&
               TABLE(game.power_rank.high) && TABLE(game.civ_by_rank.high) &&
               TABLE(civs[0].treaties.high) && TABLE(civs[0].attitude.high) && TABLE(civs[0].last_contact_turn.high) &&
               TABLE(civs[0].reputation_credit.high) && TABLE(civs[0].aggression_counter.high) &&
               TABLE(power_graph_history_block.power_graph_history[0].high);
    }
    return table(file, unit_high, game.num_units * 4, write) && table(file, city_high, game.num_cities * 4, write) &&
           table(file, cities[0].revealed_size.high, game.num_cities * CIV_MORE, write) &&
           table(file, tile_high, map.area * 4, write) && table(file, tile_civ, map.area, write) &&
           table(file, tile_rad, map.area, write);
}

/* Tests (harness/hd/hd-bigcivs.txt): the player has met everyone and sees
   the world, each civilization has a unit beside the player's; and what the
   side tables hold, a sum, in hook.log. */
void big_probe(int)
{
    unsigned sum = 2166136261u;
    auto add = [&](unsigned v) { sum = (sum ^ v) * 16777619u; };
    for (int a = 0; a < CIV_SLOTS; a++) {
        add(game.power_rank[a]);
        for (int b = 0; b < CIV_SLOTS; b++)
            add(civs[a].treaties[b]), add(civs[a].attitude[b]), add(civs[a].last_contact_turn[b]);
    }
    for (int i = 0; i < map.area; i++)
        add(map_data.tiles[i].visible), add(tile_owner_of(map_data.tiles + i)), add(tile_radius_of(map_data.tiles + i));
    for (int i = 0; i < game.num_units; i++)
        add(units[i].visibility), add(units[i].owner);
    for (int i = 0; i < game.num_cities; i++)
        add(cities[i].known_to), add(cities[i].owner);
    for (int i = 0; i < 100; i++)
        add(game.advance_known_by[i]);
    plat_log("big probe: %d civilizations, alive %x, %d cities, %d units, sum %08x\n", CIV_SLOTS,
             (unsigned)game.civs_alive, (int)game.num_cities, (int)game.num_units, sum);
}

void big_meet_probe(int)
{
    int me = (int)human_civ[0], i, n = 0;
    int u = unit_find_nearest(map.width / 2, map.height / 2, me, -1), x = units[u].x, y = units[u].y;
    game.reveal_map = 1;
    for (int a = 1; a < CIV_SLOTS; a++)     /* (nor declares war) */
        for (i = 1; i < CIV_SLOTS; i++)
            civs[a].treaties[i] |= TREATY_CONTACT | TREATY_PEACE;
    human_civ[0] = 0;      /* (nobody comes to talk) */
    unsigned players = game.human_players;
    game.human_players = 0;
    for (i = 1; i < CIV_SLOTS; i++)
        if (i != me) {
            civs[me].treaties[i] |= TREATY_CONTACT | (i % 3 == 0 ? TREATY_PEACE : i % 5 == 0 ? TREATY_WAR : 0);
            civs[i].treaties[me] |= TREATY_CONTACT | (i % 3 == 0 ? TREATY_PEACE : i % 5 == 0 ? TREATY_WAR : 0);
        }
    for (i = 0; i < 80 && n < 21; i++) {
        int tx = map_wrap_x(x - 8 + i % 9 * 2 + (i / 9 & 1)), ty = y - 5 + i / 9;
        if (!map_in_bounds(tx, ty) || tile_is_ocean(tx, ty) || tile_first_unit(tx, ty) >= 0)
            continue;
        n++;
        if (n != me && n % 2)
            unit_create(2, n, tx, ty);
        else if (n != me)
            city_create(tx, ty, n);
    }
    game.human_players = players;
    human_civ[0] = me;
    mapview_center_if_moved(x, y);
    map_redraw_all_views(me, 1);
    big_probe(0);
}
