/* The city and unit limits: src/include/biglimits.h. */
#include "game.h"


/* The larger tables, with their scratch entries (a city's: cities[255] in
   the original's; the units' scratch unit and the one after it). */
static City big_cities[CITIES_MAX + 1];
static Unit big_units[UNITS_MAX + 2];

City *cities = city_table;
Unit *units = power_graph_history_block.units;
int city_limit = 255, unit_limit = 2048;

void limits_for_game(int num_cities, int num_units)
{
    int c = extras_cities_limit(), u = extras_units_limit();
    if (big_game) {     /* (three times the civilizations: three times the room at least) */
        c = c < 1000 ? 1000 : c;
        u = u < 8000 ? 8000 : u;
    }
    if (c < num_cities)
        c = num_cities;
    if (u < num_units)
        u = num_units;
    city_limit = c > CITIES_MAX ? CITIES_MAX : c;
    unit_limit = u > UNITS_MAX ? UNITS_MAX : u;
    City *table = city_limit > 255 ? big_cities : city_table;
    Unit *list = unit_limit > 2048 ? big_units : power_graph_history_block.units;
    if (table != cities) {
        cities = table;
        memset(cities, 0, sizeof(City) * (city_limit > 255 ? CITIES_MAX + 1 : 256));
    }
    if (list != units) {
        int i, n = unit_limit > 2048 ? UNITS_MAX : 2048;
        units = list;
        for (i = 0; i < n; i++) {
            memset(units + i, 0, sizeof(Unit));
            units[i].prev_in_stack = units[i].next_in_stack = -1;
        }
    }
}

void limits_units_read(void)
{
    int i;
    if (city_limit > 255 && game.num_cities <= 255)
        for (i = 0; i < game.num_units; i++)
            units[i].pad_11 = 0;
}

/* Tests (harness/extras/x-r54-limits.txt): cities founded on the land for
   the player (away from the others: no meetings) until there are so many,
   then units in them, their homes the cities in turn; and what the game has then, with a sum of the
   units' homes, in hook.log. */
void limits_fill_probe(int num_cities, int num_units)
{
    int i, k, x, y, civ = *(i8 *)&human_civ, first = game.num_cities;
    for (k = 1; k < CIV_SLOTS; k++)      /* (they have met: no emissary waits for an answer) */
        if (k != civ) {
            civs[civ].treaties[k] |= TREATY_CONTACT;
            civs[k].treaties[civ] |= TREATY_CONTACT;
        }
    for (y = 1; y < map.height - 1; y++)
        for (x = y & 1; x < map.width; x += 2)
            if (game.num_cities < num_cities && !tile_is_ocean(x, y) && city_at(x, y) < 0 && tile_first_unit(x, y) < 0) {
                for (k = 0; k < game.num_units; k++)
                    if (units[k].id != 0 && units[k].owner != civ && map_distance(x, y, units[k].x, units[k].y) < 4)
                        break;
                for (i = 0; i < game.num_cities; i++)
                    if (cities[i].id != 0 && cities[i].owner != civ && map_distance(x, y, cities[i].x, cities[i].y) < 5)
                        break;
                if (k == game.num_units && i == game.num_cities)
                    city_create(x, y, civ);
            }
    for (i = 0; i < 2 * num_units && game.num_units < num_units; i++) {
        int city = first + i % (game.num_cities - first);
        int u = unit_create(2, civ, cities[city].x, cities[city].y);
        if (u >= 0)
            unit_set_home(units[u], city);
    }
    limits_probe(0);
}

void limits_probe(int)
{
    int i, homes = 0, wrong = 0;
    unsigned sum = 0;
    for (i = 0; i < game.num_units; i++)
        if (units[i].id != 0) {
            int h = unit_home(units[i]);
            sum = sum * 31 + (unsigned)h;
            homes += h > 255;
            wrong += h < -1 || h >= game.num_cities;
        }
    plat_log("limits probe: %d of %d cities, %d of %d units, %d with a home past the 256th, %d wrong, sum %08x\n",
             (int)game.num_cities, city_limit, (int)game.num_units, unit_limit, homes, wrong, sum);
}
