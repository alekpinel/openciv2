/*
 * (port) The bot bridge's state (src/platform/bridge.c): the game's
 * globals as one JSON object, from the player's civilization's side.
 */
#include <stdarg.h>
#include "auto_common.h"

namespace {

/* A growing JSON text. */
struct Json {
    char *buf;
    int len, cap;
};

void put(Json *j, const char *s, int n)
{
    if (j->len + n + 1 > j->cap) {
        j->cap = (j->len + n + 1) * 2;
        j->buf = (char *)realloc(j->buf, (size_t)j->cap);
    }
    memcpy(j->buf + j->len, s, (size_t)n);
    j->len += n;
    j->buf[j->len] = 0;
}

void putf(Json *j, const char *fmt, ...)
{
    char tmp[512];
    va_list ap;
    int n;
    va_start(ap, fmt);
    n = vsnprintf(tmp, sizeof tmp, fmt, ap);
    va_end(ap);
    put(j, tmp, n < (int)sizeof tmp ? n : (int)sizeof tmp - 1);
}

/* A game text (Windows-1252, read as Latin-1) as a JSON string. */
void put_string(Json *j, const char *s)
{
    put(j, "\"", 1);
    for (; s && *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') {
            char e[2] = {'\\', (char)c};
            put(j, e, 2);
        } else if (c < 0x20 || c >= 0x80)
            putf(j, "\\u%04x", c);
        else
            put(j, (const char *)&c, 1);
    }
    put(j, "\"", 1);
}

void put_civ(Json *j, int c)
{
    const Civ *civ = &civs[c];
    putf(j, "{\"id\":%d,\"name\":", c);
    put_string(j, civ_name_plural(c));
    putf(j, ",\"gold\":%d,\"government\":%d,\"tax_rate\":%d,\"science_rate\":%d,"
            "\"researching\":%d,\"research_progress\":%d,\"num_advances\":%d,\"num_cities\":%d}",
         (int)civ->gold, civ->government, civ->tax_rate * 10, civ->science_rate * 10,
         civ->researching, civ->research_progress, civ->num_advances, civ->num_cities);
}

void put_units(Json *j, int c)
{
    int i, first = 1;
    put(j, "[", 1);
    for (i = 0; i < game.num_units; i++) {
        const Unit *u = &units[i];
        if (u->id == 0 || u->owner != c)
            continue;
        putf(j, "%s{\"index\":%d,\"id\":%d,\"type\":%d,\"type_name\":", first ? "" : ",", i, (int)u->id, u->type);
        put_string(j, label_string(unit_types[u->type].name));
        putf(j, ",\"x\":%d,\"y\":%d,\"moves_used\":%d,\"damage\":%d,\"orders\":%d,\"home_city\":%d,"
                "\"goto_x\":%d,\"goto_y\":%d,\"flags\":%u}",
             u->x, u->y, u->moves_used, u->damage, u->orders, u->home_city, u->goto_x, u->goto_y,
             (unsigned)u->flags);
        first = 0;
    }
    put(j, "]", 1);
}

void put_cities(Json *j, int c)
{
    int i, first = 1;
    put(j, "[", 1);
    for (i = 0; i < game.num_cities; i++) {
        const City *city = &cities[i];
        if (city->id == 0 || city->owner != c)
            continue;
        putf(j, "%s{\"index\":%d,\"id\":%d,\"name\":", first ? "" : ",", i, (int)city->id);
        put_string(j, city->name);
        putf(j, ",\"x\":%d,\"y\":%d,\"size\":%d,\"building\":%d,\"food_box\":%d,\"shield_box\":%d,"
                "\"total_food\":%d,\"total_shields\":%d,\"trade\":%d,\"science\":%d,\"tax\":%d,"
                "\"happy\":%d,\"unhappy\":%d,\"flags\":%u}",
             city->x, city->y, city->size, city->building, city->food_box, city->shield_box,
             city->total_food, city->total_shields, city->trade, city->science, city->tax,
             city->happy, city->unhappy, (unsigned)city->flags);
        first = 0;
    }
    put(j, "]", 1);
}

}  // namespace

/* The state as JSON (malloc'd; the caller frees it). */
EXTERN_C char *bridge_state_json(void)
{
    Json j = {NULL, 0, 0};
    int c = game.player_civ;
    putf(&j, "{\"ok\":true,\"turn\":%d,\"year\":%d,\"player_civ\":%d,\"turn_civ\":%d,"
             "\"player_turn_active\":%s,\"active_unit\":%d,\"civs_alive\":%u,"
             "\"map\":{\"width\":%d,\"height\":%d,\"flat\":%s},\"civ\":",
         game.turn, game.year, c, game.turn_civ, player_turn_active ? "true" : "false", game.active_unit,
         (unsigned)game.civs_alive, map.width, map.height, map.flat ? "true" : "false");
    if (c >= 0 && c < 8) {
        put_civ(&j, c);
        put(&j, ",\"units\":", 9);
        put_units(&j, c);
        put(&j, ",\"cities\":", 10);
        put_cities(&j, c);
    } else
        put(&j, "null,\"units\":[],\"cities\":[]", 27);
    put(&j, "}", 1);
    return j.buf;
}
