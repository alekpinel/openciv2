/* More than eight civilizations: src/include/bigcivs.h. */
#include "game.h"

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
    if (big)
        civ_looks_load();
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

/* Until there are colours of their own: the first seven again. */
void civ_looks_load(void)
{
    for (int civ = CIV_BASE; civ < CIV_MAX; civ++) {
        int like = (civ - 1) % 7 + 1;
        civ_primary_colors_block.civ_colors.high[civ - CIV_BASE] = civ_primary_colors_block.civ_colors[like];
        for (int k = 0; k < 2; k++)
            memcpy(&editor_tile_backdrop_sprite_block.civ_flag_sprites.high[civ - CIV_BASE][k], &editor_tile_backdrop_sprite_block.civ_flag_sprites[like][k], sizeof(Sprite));
        memcpy(&road_sprites_block.civ_portrait_sprites.high[civ - CIV_BASE], &road_sprites_block.civ_portrait_sprites[like], sizeof(Sprite));
    }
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
    civs_for_game(num_enemies > 6 ? CIV_MAX : CIV_BASE);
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
