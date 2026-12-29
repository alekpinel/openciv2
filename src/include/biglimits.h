/*
 * The city and unit limits (docs/EXTRAS.md, CitiesLimit= and UnitsLimit=).
 *
 * A normal game keeps the original's tables (255 cities and 2048 units:
 * city_table, power_graph_history_block.units) and its records to the byte.
 * With a higher limit `cities` and `units` point at larger tables of the same
 * records (src/game/biglimits.cpp), chosen when a game begins or is loaded.
 * units[unit_limit] is the scratch unit (unit_make_dummy).
 */
#ifndef BIGLIMITS_H
#define BIGLIMITS_H

#define CITIES_MAX 2000
#define UNITS_MAX 16000

extern City *cities;
extern int city_limit;      /* the most cities: the original's 255 */
extern int unit_limit;      /* the most units: the original's 2048 */

/* A game of so many cities and units begins or is about to be read. */
void limits_for_game(int num_cities, int num_units);
/* The units are read: a home city's high byte is only a larger game's. */
void limits_units_read(void);
/* Tests (harness/extras/x-r54-limits.txt). */
void limits_fill_probe(int num_cities, int num_units);
void limits_probe(int);

/*
 * A unit's home city, -1 none.  The record has one byte for it (0xff none);
 * past 255 cities the unused byte after it is the high one: 0..254 as they
 * are, 0x00ff none, a city from 255 on its number + 1.
 */
static inline int unit_home(const Unit &u)
{
    int h;
    if (city_limit <= 255)
        return u.home_city == -1 ? -1 : (int)(u8)u.home_city;
    h = (int)(u8)u.home_city | (int)u.pad_11 << 8;
    return h == 0xff ? -1 : h > 0xff ? h - 1 : h;
}

static inline void unit_set_home(Unit &u, int city)
{
    if (city_limit > 255) {
        if (city >= 0xff)
            city++;
        else if (city < 0)
            city = 0xff;
        u.pad_11 = (u8)(city >> 8);
    }
    u.home_city = (i8)city;
}

/* Where the original reads the byte as signed: cities 128-254 are negative
   there (the same in a game of the original's limits). */
static inline int unit_home_signed(const Unit &u)
{
    return city_limit > 255 ? unit_home(u) : (int)u.home_city;
}

#endif
