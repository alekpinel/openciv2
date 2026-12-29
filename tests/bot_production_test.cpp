// SOURCE src/auto/city.cpp city_production_category
// SOURCE src/auto/city.cpp city_save_build_state
// SOURCE src/auto/city.cpp city_shields_after_change
// SOURCE src/game/bot.cpp set_production
// A bot's build action (docs/BOTS.md): the shields after the change are worked
// out from the city's own, not from those city_save_build_state kept last (the
// city window's or the last city bought in).
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "native.h"
#ifndef _MSC_VER
#undef __cdecl
#define __cdecl
#endif
typedef int8_t i8;
typedef uint8_t u8;
typedef int16_t i16;
typedef uint16_t u16;
typedef int32_t i32;
typedef uint32_t u32;
typedef unsigned int uint;
#include "enums.h"

static struct { int difficulty; } game;
static struct { unsigned char change_penalty; } cosmic;
static struct { int saved_build_category, saved_shield_box; } city_calc;
static struct { int owner, flags; i8 building; i16 shield_box; } cities[2];
static struct { int units_in_production[UNIT_TYPE_COUNT]; } civs[2];
static int fail(const char *) { return 0; }
static int civ_can_build_unit(int, int, int) { return 1; }
static int city_can_build_improvement(int, int, int) { return 1; }
static int civ_can_build_wonder(int, int) { return 1; }

#include "production.inc"

enum { WARRIORS = 2, PHALANX = 3, TEMPLE = 4 };

static void add(int c, int building, int shields) {
    cities[c].flags = CITYF_AUTOBUILD;
    cities[c].owner = 1;
    cities[c].building = (i8)building;
    cities[c].shield_box = (i16)shields;
}

int main() {
    game.difficulty = DIFF_EMPEROR;
    cosmic.change_penalty = 50;

    // no shields: none after the change, whatever another city had
    add(0, -TEMPLE, 40);
    add(1, WARRIORS, 0);
    civs[1].units_in_production[WARRIORS] = 1;
    city_save_build_state(0);
    assert(set_production(1, -TEMPLE));
    assert(cities[1].shield_box == 0 && cities[1].building == -TEMPLE);
    assert(civs[1].units_in_production[WARRIORS] == 0);
    assert(!(cities[1].flags & CITYF_AUTOBUILD));

    // 116 shields, a unit for a unit: all kept
    add(0, -TEMPLE, 50);
    add(1, WARRIORS, 116);
    city_save_build_state(0);
    assert(set_production(1, PHALANX));
    assert(cities[1].shield_box == 116 && cities[1].building == PHALANX);

    // a unit for an improvement: half of its own lost, the other city's untouched
    add(1, WARRIORS, 116);
    city_save_build_state(0);
    assert(set_production(1, -TEMPLE));
    assert(cities[1].shield_box == 58);
    assert(cities[0].shield_box == 50 && cities[0].building == -TEMPLE);

    // Chieftain: nothing lost
    game.difficulty = DIFF_CHIEFTAIN;
    add(1, WARRIORS, 116);
    city_save_build_state(0);
    assert(set_production(1, -TEMPLE));
    assert(cities[1].shield_box == 116);
    puts("bot production: passed");
}
