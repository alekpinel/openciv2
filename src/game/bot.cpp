/*
 * (port) A program that plays the player's civilization (docs/BOTS.md):
 * CIV2_BOT=command starts it (src/host/host_bot.c) once a game is under
 * way; one JSON message a line each way over its standard input and output.
 *
 * The game sends: "hello" (the rules and the map's size) once; "turn" (what
 * the civilization knows: itself, its units and cities, the squares it has
 * seen, the units and cities of others there) at the start of each of its
 * turns; "result" after each action; "question" when the game asks the
 * player something (the bot answers it, even in the middle of an action);
 * "message" for what the game only tells the player (in an action: in its
 * result instead).  The bot sends actions until "end_turn".
 *
 * The actions are the human player's: the same functions the Orders menu,
 * the map's moves and the city window call, so the rules, the questions and
 * the messages are a human's.  The civilization stays a human player's for
 * the other civilizations and the rules.
 *
 * In a hot-seat game (CIV2_START=hotseat) each player is a person or a
 * program: CIV2_PLAYER1 to CIV2_PLAYER7, by the place in the set-up, "human"
 * or a command, each its own program; CIV2_BOT's one program plays all the
 * others, each in its turn (each message says whose it is, "player").
 */
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <string>
#include "game.h"
#include "utf8.h"
#include "../host/codepages.h"
extern "C" {
#include "../host/host.h"
}

enum { BOT_OFF, BOT_RUNNING, BOT_GONE };

/* The programs: one for each place of CIV2_PLAYER1 ... with a command, and
   CIV2_BOT's. */
enum { SEATS = 7, SHARED = SEATS, PROGRAMS };
static int state[PROGRAMS];             /* (BOT_OFF) */
static int bot_civ = -1;                /* (hot seat: the player whose turn it is, -1 between turns) */
static int hello_sent;                  /* (a bit for each civilization) */
static int setup_seat = -1;             /* the player choosing a tribe in the set-up, from 0; -1 none */
static int seat_of_civ[CIV_MAX];        /* (those of seats_known) */
static unsigned seats_known;            /* (a bit for each civilization) */
static int in_action;                   /* the messages go in the action's result */
static std::string action_messages;     /* (JSON objects, comma separated) */
static const char *name_for_city;       /* found_city's "name": the name dialog answered */
static int choice_for_next = -1;        /* airlift's "city": the choice of cities answered */
/* the command, read as the program starts (not during a turn: the unit
   tests call the game's functions on a stack of their own, getenv's
   crashing there) */
static const char *const bot_command = getenv("CIV2_BOT");
static const char *const hide_bots = getenv("CIV2_HIDE_BOTS");
static const struct Players {
    const char *v[SEATS];
    int count;                          /* (the last one given) */
    Players() : count(0)
    {
        for (int i = 0; i < SEATS; i++) {
            char name[16];
            snprintf(name, sizeof name, "CIV2_PLAYER%d", i + 1);
            v[i] = getenv(name);
            if (v[i] && *v[i])
                count = i + 1;
            else
                v[i] = 0;
        }
    }
} players;

/* ---- writing JSON ---- */

/* The game's text (its code page, characters outside it escaped:
   src/include/utf8.h) as a JSON string. */
static void put_text(std::string &o, const char *s)
{
    const unsigned short *page = codepage_table(plat_text_codepage_name());
    if (!page)
        page = codepage_1252;
    o += '"';
    if (s)
        while (*s) {
            unsigned char b = (unsigned char)*s;
            unsigned c;
            int len;
            if (b == U8_ESC && s[1] && (c = u8_decode(s + 1, -1, &len)) != U8_BAD) {
                o.append(s + 1, (size_t)len);
                s += 1 + len;
                continue;
            }
            s++;
            if (b == '"' || b == '\\') {
                o += '\\';
                o += (char)b;
            } else if (b < 0x20) {
                char e[8];
                snprintf(e, sizeof e, "\\u%04x", b);
                o += e;
            } else if (b < 0x80)
                o += (char)b;
            else {
                c = codepage_to_unicode(page, b);
                if (!c)
                    c = 0xfffd;
                if (c < 0x800) {
                    o += (char)(0xc0 | c >> 6);
                    o += (char)(0x80 | (c & 0x3f));
                } else {
                    o += (char)(0xe0 | c >> 12);
                    o += (char)(0x80 | ((c >> 6) & 0x3f));
                    o += (char)(0x80 | (c & 0x3f));
                }
            }
        }
    o += '"';
}

static void put(std::string &o, const char *fmt, ...)
{
    char b[512];
    va_list a;
    va_start(a, fmt);
    vsnprintf(b, sizeof b, fmt, a);
    va_end(a);
    o += b;
}

/* A string id's text (the rules' names). */
static void put_name(std::string &o, i32 string_id)
{
    char b[260] = "";
    str_append_string_id(b, string_id);
    put_text(o, b);
}

static void send_to(int program, const std::string &o)
{
    std::string line = o + "\n";
    if (bot_civ >= 0)
        line.insert(1, "\"player\":" + std::to_string(bot_civ) + ",");
    if (program >= 0 && state[program] == BOT_RUNNING &&
        host_bot_write(program, line.data(), (int)line.size()) < 0) {
        plat_log("bot %d: its program has gone (writing)\n", program + 1);
        state[program] = BOT_GONE;
    }
}

/* To the program that plays now. */
static int program_now(void);
static void send(const std::string &o)
{
    send_to(program_now(), o);
}

/* ---- reading JSON: an object of numbers, strings, true/false/null and
   arrays of numbers or strings (what the actions need) ---- */

struct Value {
    char key[32];
    int kind;                   /* 'n' number, 's' string, 'a' array, 'b' true/false, 0 null */
    double num;
    std::string str;
    double nums[32];
    std::string strs[24];       /* (the first 24 strings) */
    int count;
};

struct Message {
    Value v[16];
    int n;
    const Value *get(const char *key) const
    {
        for (int i = 0; i < n; i++)
            if (!strcmp(v[i].key, key))
                return &v[i];
        return 0;
    }
    int has(const char *key) const { return get(key) != 0; }
    int num(const char *key, int def) const
    {
        const Value *x = get(key);
        return x && (x->kind == 'n' || x->kind == 'b') ? (int)x->num : def;
    }
    const char *str(const char *key) const
    {
        const Value *x = get(key);
        return x && x->kind == 's' ? x->str.c_str() : 0;
    }
};

static void skip_ws(const char *&p)
{
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')
        p++;
}

static int parse_string(const char *&p, std::string &out)
{
    if (*p != '"')
        return 0;
    p++;
    out.clear();
    while (*p && *p != '"') {
        if (*p == '\\') {
            p++;
            switch (*p) {
            case 'n': out += '\n'; break;
            case 't': out += '\t'; break;
            case 'r': break;
            case 'b': case 'f': break;
            case 'u': {
                unsigned c = 0;
                for (int i = 1; i <= 4; i++) {
                    char h = p[i];
                    if (!h)
                        return 0;
                    c = c * 16 + (unsigned)(h <= '9' ? h - '0' : (h | 0x20) - 'a' + 10);
                }
                p += 4;
                if (c < 0x80)
                    out += (char)c;
                else if (c < 0x800) {
                    out += (char)(0xc0 | c >> 6);
                    out += (char)(0x80 | (c & 0x3f));
                } else {
                    out += (char)(0xe0 | c >> 12);
                    out += (char)(0x80 | ((c >> 6) & 0x3f));
                    out += (char)(0x80 | (c & 0x3f));
                }
                break;
            }
            case 0: return 0;
            default: out += *p;
            }
            p++;
        } else
            out += *p++;
    }
    if (*p != '"')
        return 0;
    p++;
    return 1;
}

static int parse_scalar(const char *&p, Value &v)
{
    char *end;
    if (*p == '"') {
        v.kind = 's';
        return parse_string(p, v.str);
    }
    if (!strncmp(p, "true", 4)) { v.kind = 'b'; v.num = 1; p += 4; return 1; }
    if (!strncmp(p, "false", 5)) { v.kind = 'b'; v.num = 0; p += 5; return 1; }
    if (!strncmp(p, "null", 4)) { v.kind = 0; p += 4; return 1; }
    v.num = strtod(p, &end);
    if (end == p)
        return 0;
    v.kind = 'n';
    p = end;
    return 1;
}

static int parse(const char *p, Message &m)
{
    m.n = 0;
    skip_ws(p);
    if (*p++ != '{')
        return 0;
    skip_ws(p);
    if (*p == '}')
        return 1;
    for (;;) {
        std::string key;
        Value &v = m.v[m.n];
        skip_ws(p);
        if (m.n == 16 || !parse_string(p, key))
            return 0;
        snprintf(v.key, sizeof v.key, "%s", key.c_str());
        skip_ws(p);
        if (*p++ != ':')
            return 0;
        skip_ws(p);
        v.count = 0;
        if (*p == '[') {
            p++;
            v.kind = 'a';
            skip_ws(p);
            while (*p != ']') {
                Value x;
                if (!parse_scalar(p, x))
                    return 0;
                if (x.kind == 's' && v.count < 24)
                    v.strs[v.count] = x.str;
                if (v.count < 32)
                    v.nums[v.count] = x.num;
                v.count++;
                skip_ws(p);
                if (*p == ',')
                    p++;
                else if (*p != ']')
                    return 0;
                skip_ws(p);
            }
            p++;
        } else if (!parse_scalar(p, v))
            return 0;
        m.n++;
        skip_ws(p);
        if (*p == ',') {
            p++;
            continue;
        }
        return *p == '}';
    }
}

/* The bot's next message: 1, or 0 if it has gone (or sent something that
   is not one). */
static int receive(Message &m)
{
    static char line[1 << 16];
    int program = program_now();
    for (;;) {
        int n;
        if (program < 0 || state[program] != BOT_RUNNING)
            return 0;
        n = host_bot_read_line(program, line, (int)sizeof line, -1);
        if (n < 0) {
            plat_log("bot %d: its program has gone (reading)\n", program + 1);
            state[program] = BOT_GONE;
            return 0;
        }
        if (n == 0)
            continue;               /* (an empty line) */
        if (parse(line, m))
            return 1;
        send(std::string("{\"type\":\"error\",\"error\":\"not a JSON object of the kind the game reads\",\"line\":") +
             std::to_string(n) + "}");
    }
}

/* ---- starting ---- */

static void stop(void)
{
    int i;
    bot_civ = -1;
    for (i = 0; i < PROGRAMS; i++)
        send_to(i, "{\"type\":\"end\"}");
    for (i = 0; i < PROGRAMS; i++)
        if (state[i] != BOT_OFF) {
            host_bot_close(i);
            state[i] = BOT_GONE;
        }
}

static int hot_seat(void)
{
    return game.multiplayer == 1;
}

EXTERN_C int bot_wanted(void)
{
    return (bot_command && *bot_command) || players.count > 0;
}

/* The program that plays the set-up's player seat (from 0), -1: a person. */
static int program_for_seat(int seat)
{
    if (seat >= 0 && seat < SEATS && players.v[seat])
        return __strcmpi(players.v[seat], "human") ? seat : -1;
    return bot_command && *bot_command ? SHARED : -1;
}

/* 1 if a person is among the players asked for (those without a program). */
EXTERN_C int bot_person_wanted(void)
{
    for (int i = 0; i == 0 || i < players.count; i++)
        if (program_for_seat(i) < 0)
            return 1;
    return 0;
}

/* The players of the game at the table: a bit for each civilization.
   (game.human_players is the one whose turn it is only, during it.) */
static unsigned table(void)
{
    return net.hotseat_human_players ? net.hotseat_human_players : (unsigned)game.human_players;
}

/* The place of a player's civilization, as noted in the set-up; in a saved
   game the players take the places left in the civilizations' order. */
static int seat_of(int civ)
{
    if (!hot_seat())
        return 0;
    if (!(seats_known & 1u << civ)) {
        unsigned taken = 0;
        int c, seat = 0;
        for (c = 1; c < CIV_SLOTS; c++)
            if (seats_known & 1u << c)
                taken |= 1u << seat_of_civ[c];
        for (c = 1; c < CIV_SLOTS; c++)
            if (((table() | 1u << civ) & ~seats_known) & 1u << c) {
                while (taken & 1u << seat)
                    seat++;
                seat_of_civ[c] = seat;
                taken |= 1u << seat;
                seats_known |= 1u << c;
                plat_log("bot: civilization %d is player %d\n", c, seat + 1);
            }
    }
    return seat_of_civ[civ];
}

/* Between two players' turns of a hot-seat game (the computer's turns too). */
static int between_turns(void)
{
    return game_session_active && hot_seat() && bot_civ < 0;
}

/* The program to talk to now: the player's whose turn it is; in a new game's
   set-up (--new, --hotseat) the one choosing its tribe, and for the game's
   own questions the first player's, or a person's if there is one.
   -1: a person's, or nobody's. */
static int program_now(void)
{
    if (game_session_active && (!game.multiplayer || hot_seat())) {
        if (!hot_seat())
            return program_for_seat(0);
        return bot_civ < 0 ? -1 : program_for_seat(seat_of(bot_civ));
    }
    if (game_session_active || !(start_setup() || !game.multiplayer))
        return -1;
    if (!hot_seat())
        return program_for_seat(0);
    if (setup_seat < 0)
        return bot_person_wanted() ? -1 : program_for_seat(0);
    return program_for_seat(setup_seat);
}

/* 1 if program number i runs, started now if it has not been. */
static int ready(int i)
{
    if (i < 0)
        return 0;
    if (state[i] == BOT_OFF) {
        const char *command = i == SHARED ? bot_command : players.v[i];
        static int at_exit;
        if (!host_bot_open(i, command)) {
            plat_log("bot %d: '%s' did not start\n", i + 1, command);
            state[i] = BOT_GONE;
            return 0;
        }
        plat_log("bot %d: '%s' started\n", i + 1, command);
        state[i] = BOT_RUNNING;
        if (!at_exit++)
            atexit(stop);
    }
    return state[i] == BOT_RUNNING;
}

/* 1 if a bot plays civ, in a hot-seat game in its turn; -1: if one plays
   now (started now if one is wanted). */
static int running_for(int civ)
{
    int i = program_now();
    int in_game = game_session_active && human_civ[0] >= 1 && human_civ[0] <= CIV_SLOTS - 1;
    if (i < 0 || (state[i] == BOT_OFF && !(in_game || start_setup())) || !ready(i))
        return 0;
    if (bot_civ < 0 && in_game && !hot_seat()) {
        bot_civ = human_civ[0];
        plat_log("bot: it plays civilization %d\n", bot_civ);
    }
    return civ < 0 || civ == bot_civ;
}

/* The hot-seat players left that a person plays (bots 0; one whose program
   has gone too), or a program (bots 1). */
static int players_left(int bots)
{
    int n = 0;
    for (int c = 1; c < CIV_SLOTS; c++)
        if (table() & 1u << c) {
            int i = program_for_seat(seat_of(c));
            n += (i >= 0 && state[i] != BOT_GONE) == bots;
        }
    return n;
}

/* 1 if a bot has part in this hot-seat game. */
EXTERN_C int bot_at_table(void)
{
    return bot_wanted() && game_session_active && hot_seat() && players_left(1) > 0;
}

/* 1 in a bot's turn whose map is not shown: with CIV2_HIDE_BOTS=1
   (--hide-bots), when a person is at the table. */
EXTERN_C int bot_turn_hidden(void)
{
    return hide_bots && *hide_bots && hot_seat() && running_for(-1) && players_left(0) > 0;
}

/* What everyone at the table sees, to every player's program, once each. */
static void send_all(const std::string &o)
{
    unsigned told = 0;
    for (int c = 1; c < CIV_SLOTS; c++)
        if (table() & 1u << c) {
            int i = program_for_seat(seat_of(c));
            if (i >= 0 && !(told & 1u << i) && ready(i))
                send_to(i, o);
            if (i >= 0)
                told |= 1u << i;
        }
    if (!table())                       /* (none left: the game's last words) */
        for (int i = 0; i < PROGRAMS; i++)
            send_to(i, o);
}

/* A hot-seat game's turns (game_play_loop): civ's begins, or -1 between two
   players' (the computer's turns and the turn's end). */
EXTERN_C void bot_player(int civ)
{
    if (hot_seat())
        bot_civ = civ;
}

/* The set-up's player seat (from 0) chooses its tribe (setup_choose_tribe);
   civ: the civilization chosen, -1 not yet; seat -1: nobody does. */
EXTERN_C void bot_note_seat(int seat, int civ)
{
    setup_seat = seat;
    if (seat == 0 && civ < 0)
        seats_known = 0;                /* (a new game's first) */
    if (civ >= 0 && civ < CIV_SLOTS) {
        for (int c = 0; c < CIV_SLOTS; c++)
            if (seat_of_civ[c] == seat)
                seats_known &= ~(1u << c);      /* (chosen before, and gone back on) */
        seat_of_civ[civ] = seat;
        seats_known |= 1u << civ;
    }
}

/* The main menu: the last game's programs ended, the next one's its own. */
EXTERN_C void bot_new_game(void)
{
    if (!bot_wanted())
        return;
    stop();
    for (int i = 0; i < PROGRAMS; i++)
        state[i] = BOT_OFF;
    hello_sent = 0;
    setup_seat = -1;
    seats_known = 0;
    net.hotseat_human_players = 0;
}

/* ---- the state ---- */

static const char *const gov_names[7] = {"Anarchy", "Despotism", "Monarchy", "Communism",
                                         "Fundamentalism", "Republic", "Democracy"};

/* The Game Options' and Graphic Options' check boxes (game.game_options),
   by name, in the menus' order. */
static const struct {
    const char *name;
    u32 bit;
} option_names[] = {
    {"sound", OPT_SOUND}, {"music", OPT_MUSIC}, {"always_wait", OPT_ALWAYS_WAIT}, {"autosave", OPT_AUTOSAVE},
    {"show_enemy_moves", OPT_SHOW_ENEMY_MOVES}, {"no_pause_enemy", OPT_NO_PAUSE_ENEMY},
    {"fast_piece_slide", OPT_FAST_PIECE_SLIDE}, {"instant_advice", OPT_INSTANT_ADVICE}, {"tutorial", OPT_TUTORIAL},
    {"move_with_mouse", OPT_MOVE_WITH_MOUSE}, {"enter_closes_city", OPT_ENTER_CLOSES_CITY},
    {"throne_room", OPT_THRONE_ROOM}, {"diplomacy_screen", OPT_DIPLOMACY_SCREEN},
    {"animated_heralds", OPT_ANIMATED_HERALDS}, {"pedia_advances", OPT_PEDIA_ADVANCES},
    {"high_council", OPT_HIGH_COUNCIL}, {"wonder_movies", OPT_WONDER_MOVIES},
};
#define OPTION_COUNT ((int)(sizeof option_names / sizeof option_names[0]))

/* The options on, by name. */
static void put_options(std::string &o)
{
    int n = 0;
    o += "[";
    for (int i = 0; i < OPTION_COUNT; i++)
        if (game.game_options & option_names[i].bit)
            put(o, "%s\"%s\"", n++ ? "," : "", option_names[i].name);
    o += "]";
}

static void send_hello(void)
{
    std::string o = "{\"type\":\"hello\",\"version\":2";
    int i;
    put(o, ",\"civ\":%d,\"seat\":%d,\"map\":{\"width\":%d,\"height\":%d,\"flat\":%s}", bot_civ,
        seat_of(bot_civ), map.width, map.height, map.flat ? "true" : "false");
    put(o, ",\"move_fragments\":%d", cosmic.road_move_mult);
    o += ",\"options\":";
    put_options(o);
    o += ",\"directions\":[";
    for (i = 0; i < 8; i++)
        put(o, "%s[%d,%d]", i ? "," : "", dir_dx_table_block.dir_dx_table[i], dir_dy_table_block.dir_dy_table[i]);
    o += "],\"city_squares\":[";
    for (i = 0; i < 21; i++)
        put(o, "%s[%d,%d]", i ? "," : "", dir_dy_table_block.city_tile_dx_table[i],
            dir_dy_table_block.city_tile_dy_table[i]);
    o += "],\"unit_types\":[";
    for (i = 0; i < UNIT_TYPE_COUNT; i++) {
        const UnitType &t = unit_types[i];
        put(o, "%s{\"id\":%d,\"name\":", i ? "," : "", i);
        put_name(o, t.name);
        put(o, ",\"attack\":%d,\"defense\":%d,\"move\":%d,\"hp\":%d,\"firepower\":%d,\"cost\":%d,"
               "\"hold\":%d,\"domain\":%d,\"role\":%d,\"requires\":%d,\"obsolete_by\":%d,\"flags\":%u}",
            t.attack, t.defense, t.move, t.hit_points, t.firepower, t.cost * cosmic.shield_box_rows,
            t.hold, t.domain, t.role, t.prerequisite, t.obsolete_by, (unsigned)t.flags);
    }
    o += "],\"improvements\":[";
    for (i = 1; i < IMP_COUNT; i++) {
        put(o, "%s{\"id\":%d,\"name\":", i > 1 ? "," : "", i);
        put_name(o, improvements[i].name);
        put(o, ",\"cost\":%d,\"upkeep\":%d,\"requires\":%d,\"wonder\":%s}",
            improvements[i].cost * cosmic.shield_box_rows, improvements[i].upkeep, improvements[i].preq,
            i >= IMP_FIRST_WONDER ? "true" : "false");
    }
    o += "],\"advances\":[";
    for (i = 0; i < ADV_COUNT; i++) {
        put(o, "%s{\"id\":%d,\"name\":", i ? "," : "", i);
        put_name(o, advances[i].name);
        put(o, ",\"requires\":[%d,%d],\"category\":%d,\"epoch\":%d}", advances[i].preq[0], advances[i].preq[1],
            advances[i].category, advances[i].epoch);
    }
    o += "],\"terrain\":[";
    for (i = 0; i < 11; i++) {
        const Terrain &t = terrain_types[i];
        put(o, "%s{\"id\":%d,\"name\":", i ? "," : "", i);
        put_name(o, t.name);
        put(o, ",\"move_cost\":%d,\"defense\":%d,\"food\":%d,\"shields\":%d,\"trade\":%d}", t.move_cost,
            t.defense, t.food, t.shields, t.trade);
    }
    o += "],\"governments\":[";
    for (i = 0; i < 7; i++)
        put(o, "%s\"%s\"", i ? "," : "", gov_names[i]);
    o += "]}";
    send(o);
}

/* The hello, once to each player. */
static void greet(void)
{
    if (bot_civ >= 0 && !(hello_sent & 1 << bot_civ)) {
        hello_sent |= 1 << bot_civ;
        send_hello();
    }
}

static int unit_ok(int u)
{
    return u >= 0 && u < game.num_units && units[u].id != 0 && units[u].owner == bot_civ;
}

static int city_ok(int c)
{
    return c >= 0 && c < game.num_cities && cities[c].id != 0 && cities[c].owner == bot_civ;
}

static void put_unit(std::string &o, int u)
{
    const Unit &x = units[u];
    put(o, "{\"index\":%d,\"id\":%d,\"type\":%d,\"x\":%d,\"y\":%d,\"moves_left\":%d,\"hp\":%d,"
           "\"veteran\":%s,\"orders\":%d,\"home_city\":%d",
        u, x.id, x.type, x.x, x.y, unit_moves_left(u), unit_max_hp(u) - x.damage,
        (x.flags & UNITF_VETERAN) ? "true" : "false", x.orders, unit_home(x));
    if (x.orders == ORDER_GOTO)
        put(o, ",\"goto\":[%d,%d]", x.goto_x, x.goto_y);
    if (x.flags & UNITF_AUTOMATED)
        o += ",\"automated\":true";
    o += "}";
}

static void put_city(std::string &o, int c)
{
    const City &x = cities[c];
    int i, first = 1;
    put(o, "{\"index\":%d,\"id\":%d,\"name\":", c, x.id);
    put_text(o, x.name);
    put(o, ",\"x\":%d,\"y\":%d,\"size\":%d,\"food_box\":%d,\"shield_box\":%d", x.x, x.y, x.size, x.food_box,
        x.shield_box);
    if (x.building >= 0)
        put(o, ",\"building\":{\"unit_type\":%d}", x.building);
    else
        put(o, ",\"building\":{\"improvement\":%d}", -x.building);
    put(o, ",\"food\":%d,\"shields\":%d,\"trade\":%d,\"science\":%d,\"tax\":%d,\"happy\":%d,\"unhappy\":%d",
        x.total_food, x.total_shields, x.trade, x.science, x.tax, x.happy, x.unhappy);
    put(o, ",\"disorder\":%s,\"celebrating\":%s,\"worked\":%u,\"specialists\":%u",
        (x.flags & CITYF_DISORDER) ? "true" : "false", (x.flags & CITYF_CELEBRATING) ? "true" : "false",
        (unsigned)(x.worked_tiles & 0xfffff), (unsigned)(x.worked_tiles >> 26));
    o += ",\"improvements\":[";
    for (i = 1; i < IMP_FIRST_WONDER; i++)
        if (city_has_improvement(c, i)) {
            put(o, "%s%d", first ? "" : ",", i);
            first = 0;
        }
    /* what the city can build: the city window's Change list
       (city_button_change_add_options), the same tests as build's */
    o += "],\"can_build\":{\"units\":[";
    first = 1;
    for (i = 0; i < UNIT_TYPE_COUNT; i++)
        if (civ_can_build_unit(x.owner, c, i)) {
            put(o, "%s%d", first ? "" : ",", i);
            first = 0;
        }
    o += "],\"improvements\":[";
    first = 1;
    for (i = 1; i < IMP_FIRST_WONDER; i++)
        if (city_can_build_improvement(x.owner, c, i)) {
            put(o, "%s%d", first ? "" : ",", i);
            first = 0;
        }
    for (i = 0; i < WONDER_COUNT; i++)
        if (civ_can_build_wonder(x.owner, i)) {
            put(o, "%s%d", first ? "" : ",", i + IMP_FIRST_WONDER);
            first = 0;
        }
    o += "]}}";
}

/* The attitude the Foreign Minister shows of civ a towards the player p:
   diplo_eval_ai_stance's cur_attitude, as the Minister makes it, and what
   that function changes put back (the treaties' flags and the AI's
   counters in civs, diplo_eval, the nearest unit's distance), as a
   human's report would change them only when opened; outside a meeting
   (opening_eval_active, under which it would also choose a government) */
static int attitude_towards(int a, int p)
{
    static Civ saved_civs[CIV_MAX];
    unsigned char saved_eval[sizeof diplo_eval];
    int saved_dist = dialog_text_font_obj_block.unit_nearest_dist, saved_opening = diplo_meeting.opening_eval_active,
        att;
    memcpy(saved_civs, civs, sizeof(Civ) * CIV_SLOTS);
    memcpy(saved_eval, &diplo_eval, sizeof diplo_eval);
    diplo_meeting.opening_eval_active = 0;
    diplo_eval_ai_stance(p, a);
    att = (int)diplo_eval.cur_attitude;
    diplo_meeting.opening_eval_active = saved_opening;
    memcpy(civs, saved_civs, sizeof(Civ) * CIV_SLOTS);
    memcpy(&diplo_eval, saved_eval, sizeof diplo_eval);
    dialog_text_font_obj_block.unit_nearest_dist = saved_dist;
    return att;
}

/* An other civilization, as the Foreign Minister's list shows it (its
   leader, attitude, treaty) and, with an embassy (or the Marco Polo's
   Embassy or the United Nations), its intelligence report: government,
   capital, gold, military units (below Prince), research, contacts,
   advances, the leader's character */
static void put_other(std::string &o, int c)
{
    u32 t = civs[bot_civ].treaties[c];
    int level = diplo_attitude_level(attitude_towards(c, bot_civ)), i, first;
    int intel = (t & TREATY_EMBASSY) || civ_has_wonder(bot_civ, WONDER_UNITED_NATIONS) ||
                civ_has_wonder(bot_civ, WONDER_MARCO_POLO) || game.reveal_map;
    put(o, "{\"civ\":%d,\"name\":", c);
    put_text(o, civ_name_plural(c));
    o += ",\"leader\":";
    put_text(o, civ_leader_name(c));
    o += ",\"leader_title\":";
    put_text(o, (const char *)(iptr)civ_leader_title(c));
    put(o, ",\"attitude\":%d,\"attitude_name\":", level);
    put_text(o, label_string(attitude_names[level]));
    put(o, ",\"war\":%s,\"ceasefire\":%s,\"peace\":%s,\"alliance\":%s,\"embassy\":%s",
        (t & TREATY_WAR) ? "true" : "false", (t & TREATY_CEASEFIRE) ? "true" : "false",
        (t & TREATY_PEACE) ? "true" : "false", (t & TREATY_ALLIANCE) ? "true" : "false",
        (t & TREATY_EMBASSY) ? "true" : "false");
    if (intel) {
        const Civ &x = civs[c];
        int capital = -1;
        for (i = 0; i < game.num_cities; i++)
            if (cities[i].id && cities[i].owner == c && city_has_improvement(i, IMP_PALACE)) {
                capital = i;
                break;
            }
        put(o, ",\"intel\":{\"government\":%d,\"gold\":%d,\"researching\":%d,\"capital\":", x.government, x.gold,
            x.researching);
        if (capital >= 0)
            put_text(o, cities[capital].name);
        else
            o += "null";
        if (game.difficulty < DIFF_PRINCE)
            put(o, ",\"military_units\":%d", x.num_military_units);
        put(o, ",\"character\":{\"attack\":%d,\"civilize\":%d,\"expand\":%d}", leaders[x.tribe].attack,
            leaders[x.tribe].civilize, leaders[x.tribe].expand);
        o += ",\"contacts\":[";
        first = 1;
        for (i = 1; i < CIV_SLOTS; i++) {
            u32 t2 = x.treaties[i];
            if (i == c || !(game.civs_alive & 1 << i) || !(t2 & TREATY_CONTACT))
                continue;
            put(o, "%s{\"civ\":%d,\"war\":%s,\"ceasefire\":%s,\"peace\":%s,\"alliance\":%s}", first ? "" : ",", i,
                (t2 & TREATY_WAR) ? "true" : "false", (t2 & TREATY_CEASEFIRE) ? "true" : "false",
                (t2 & TREATY_PEACE) ? "true" : "false", (t2 & TREATY_ALLIANCE) ? "true" : "false");
            first = 0;
        }
        o += "],\"advances\":[";
        first = 1;
        for (i = 0; i < ADV_COUNT; i++)
            if (civ_has_advance(c, i)) {
                put(o, "%s%d", first ? "" : ",", i);
                first = 0;
            }
        o += "]}";
    }
    o += "}";
}

static void put_civ(std::string &o)
{
    const Civ &x = civs[bot_civ];
    int i, first = 1;
    put(o, "{\"gold\":%d,\"tax\":%d,\"science\":%d,\"luxury\":%d,\"max_rate\":%d,\"government\":%d,"
           "\"researching\":%d,\"research_progress\":%d,\"research_cost\":%d,\"advances\":[",
        x.gold, x.tax_rate, x.science_rate, 10 - x.tax_rate - x.science_rate, civ_max_tax_rate(bot_civ),
        x.government, x.researching, x.research_progress, civ_research_cost(bot_civ));
    for (i = 0; i < ADV_COUNT; i++)
        if (civ_has_advance(bot_civ, i)) {
            put(o, "%s%d", first ? "" : ",", i);
            first = 0;
        }
    put(o, "],\"spaceship\":{\"exists\":%s,\"launched\":%s,\"arrival_year\":%d,\"parts\":[%d,%d,%d,%d,%d,%d]}}",
        (x.spaceship_flags & SHIP_EXISTS) ? "true" : "false", (x.spaceship_flags & SHIP_LAUNCHED) ? "true" : "false",
        x.spaceship_arrival_year, x.spaceship_parts[0], x.spaceship_parts[1], x.spaceship_parts[2],
        x.spaceship_parts[3], x.spaceship_parts[4], x.spaceship_parts[5]);
}

/* A square the player has seen: x, y, terrain (0-10), its special (0 none,
   1, 2), river (0/1), its improvements as the player saw them last (the
   Tile bits: 4 irrigation, 8 mine, 0x10 road, 0x20 railroad, 0x40 fortress,
   0x42 airbase, 0x80 pollution; 2 a city, 1 units), and a hut (0/1) as the
   map draws it (tile_has_hut).  0 (nothing written) if not seen. */
static int put_square(std::string &o, int x, int y, int first)
{
    Tile *t;
    if (!map_in_bounds(x, y) || !tile_visible_to(x, y, bot_civ))
        return 0;
    t = tile_at(x, y);
    put(o, "%s[%d,%d,%d,%d,%d,%d,%d]", first ? "" : ",", x, y, t->terrain & 0xf, tile_resource(x, y),
        (t->terrain & 0x80) ? 1 : 0, *known_at(x, y, bot_civ), tile_has_hut(x, y) ? 1 : 0);
    return 1;
}

/* Others' units where the player sees them (as the map draws them). */
static void put_seen_units(std::string &o)
{
    int first = 1;
    o += "[";
    for (int i = 0; i < game.num_units; i++) {
        const Unit &u = units[i];
        if (!u.id || u.owner == bot_civ || !map_in_bounds(u.x, u.y) || !tile_visible_to(u.x, u.y, bot_civ) ||
            !(u.visibility & 1 << bot_civ))
            continue;
        put(o, "%s{\"owner\":%d,\"type\":%d,\"x\":%d,\"y\":%d}", first ? "" : ",", u.owner, u.type, u.x, u.y);
        first = 0;
    }
    o += "]";
}

/* The squares within 2 of (x, y) (5 by 5 on the game's grid: what a unit
   there can have revealed), those seen. */
static void put_squares_near(std::string &o, int x, int y)
{
    int first = 1;
    o += "[";
    for (int du = -2; du <= 2; du++)
        for (int dv = -2; dv <= 2; dv++) {
            int x2 = map_wrap_x(x + du - dv), y2 = y + du + dv;     /* (u = (x + y) / 2, v = (y - x) / 2) */
            if (put_square(o, x2, y2, first))
                first = 0;
        }
    o += "]";
}

/* CIV2_BOT_STANDINGS=1: each turn, in the log (CIV2_HOOK_LOG), never to the bot: what each
   civilization alive has of the game's own score (civ_calc_score: its citizens, the happy added
   and the unhappy taken off, 20 a wonder, 5 a future technology; not the parts that are
   the world's, pollution, peace and barbarians), and its cities. To judge test games. */
static void log_standings(void)
{
    static const char *const on = getenv("CIV2_BOT_STANDINGS");
    int score[CIV_MAX] = {0}, count[CIV_MAX] = {0}, i;
    std::string o;
    if (!on || !*on)
        return;
    for (i = 0; i < game.num_cities; i++) {
        const City &x = cities[i];
        if (!x.id || x.owner < 1 || x.owner > CIV_SLOTS - 1)
            continue;
        score[(int)x.owner] += (int)x.size + (signed char)x.happy - (signed char)x.unhappy;
        count[(int)x.owner]++;
    }
    for (i = 0; i < WONDER_COUNT; i++) {
        int c = game.wonder_city[i];
        if (c >= 0 && c < game.num_cities && cities[c].id && cities[c].owner >= 1 && cities[c].owner <= CIV_SLOTS - 1)
            score[(int)cities[c].owner] += 20;
    }
    for (i = 1; i < CIV_SLOTS; i++)
        if (game.civs_alive >> i & 1)
            put(o, " %d:%d:%d", i, score[i] + civs[i].future_techs * 5, count[i]);
    plat_log("bot: standings %d%s\n", (int)game.turn, o.c_str());
}

/* A civilization's score, and what civ_calc_score changes put back (its
   spaceship's arrival year and flags, computed anew on the way). */
static int score_of(int civ)
{
    Civ saved = civs[civ];
    int score = civ_calc_score(civ);
    civs[civ] = saved;
    return score;
}

static void send_turn(const char *type)
{
    std::string o;
    int i, c, first;
    put(o, "{\"type\":\"%s\",\"turn\":%d,\"year\":%d,\"score\":%d,\"civ\":", type, game.turn, game.year,
        score_of(bot_civ));
    put_civ(o);
    o += ",\"others\":[";
    first = 1;
    for (c = 1; c < CIV_SLOTS; c++) {
        u32 t = civs[bot_civ].treaties[c];
        if (c == bot_civ || !(game.civs_alive & 1 << c) || !(t & TREATY_CONTACT))
            continue;
        if (!first)
            o += ",";
        put_other(o, c);
        first = 0;
    }
    o += "],\"units\":[";
    first = 1;
    for (i = 0; i < game.num_units; i++)
        if (unit_ok(i)) {
            if (!first)
                o += ",";
            put_unit(o, i);
            first = 0;
        }
    o += "],\"cities\":[";
    first = 1;
    for (i = 0; i < game.num_cities; i++)
        if (city_ok(i)) {
            if (!first)
                o += ",";
            put_city(o, i);
            first = 0;
        }
    o += "],\"seen_units\":";
    put_seen_units(o);
    o += ",\"seen_cities\":[";
    first = 1;
    for (i = 0; i < game.num_cities; i++) {
        const City &x = cities[i];
        if (!x.id || x.owner == bot_civ || !map_in_bounds(x.x, x.y) || !tile_visible_to(x.x, x.y, bot_civ))
            continue;
        put(o, "%s{\"owner\":%d,\"name\":", first ? "" : ",", x.owner);
        put_text(o, x.name);
        put(o, ",\"x\":%d,\"y\":%d,\"size\":%d}", x.x, x.y, x.revealed_size[bot_civ]);
        first = 0;
    }
    /* the wonders built, as the Wonders of the World report shows them:
       the city and its civilization, or lost (its city destroyed); not
       whether one has expired, which the report does not say */
    o += "],\"wonders\":[";
    first = 1;
    for (i = 0; i < WONDER_COUNT; i++) {
        int c2 = game.wonder_city[i];
        if (c2 == -1)
            continue;
        put(o, "%s{\"wonder\":%d,\"improvement\":%d", first ? "" : ",", i, i + IMP_FIRST_WONDER);
        if (c2 >= 0 && c2 < game.num_cities && cities[c2].id) {
            put(o, ",\"owner\":%d,\"city\":", cities[c2].owner);
            put_text(o, cities[c2].name);
            if (cities[c2].owner == bot_civ)
                put(o, ",\"city_index\":%d", c2);
            o += ",\"lost\":false}";
        } else
            o += ",\"owner\":-1,\"city\":null,\"lost\":true}";
        first = 0;
    }
    o += "],\"squares\":[";
    first = 1;
    for (int y = 0; y < map.height; y++)
        for (int x = y & 1; x < map.width; x += 2)     /* (x + y even: the squares) */
            if (put_square(o, x, y, first))
                first = 0;
    o += "]}";
    send(o);
}

/* ---- the game's questions and messages ---- */

static const char *button_name(u32 kind)
{
    return kind == DLG_BUTTON_OK ? "ok" : kind == DLG_BUTTON_CANCEL ? "cancel" : kind == DLG_BUTTON_HELP ? "help" : "?";
}

/* ---- the questions' sections and kinds (docs/BOTS.md, "Typed questions") ---- */

/* The text section each dialog was last loaded from (Dialog::load_text_section):
   a question's "section", the same in every language. */
static struct {
    const Dialog *d;
    char file[16], section[40];
} noted[16];
static int noted_next;
static const struct Ask *ask_now;            /* (the question being written) */

EXTERN_C void bot_note_dialog(const struct Dialog *d, const char *file, const char *section)
{
    int i;
    for (i = 0; i < 16 && noted[i].d != d; i++)
        ;
    if (i == 16) {
        i = noted_next;
        noted_next = (noted_next + 1) % 16;
    }
    noted[i].d = d;
    snprintf(noted[i].file, sizeof noted[i].file, "%s", file ? file : "");
    snprintf(noted[i].section, sizeof noted[i].section, "%s", section ? section : "");
    for (char *p = noted[i].file; *p; p++)      /* ("GAME", not "Game.txt") */
        if (*p == '.') {
            *p = 0;
            break;
        } else if (*p >= 'a' && *p <= 'z')
            *p = (char)(*p - 32);
}

static const char *section_of(const Dialog *d, const char **file)
{
    for (int i = 0; i < 16; i++)
        if (noted[i].d == d && noted[i].section[0]) {
            *file = noted[i].file;
            return noted[i].section;
        }
    return 0;
}

/* The questions a bot decides on, by section ("*": any ending): their
   "ask", what the dialog's option ids are ("advance", "government": the id
   is one), and each option's "role", by its place. */
static const struct Ask {
    const char *section, *ask, *ids, *roles, *extra;
} asks[] = {
    {"SIZEOFMAP", "world_size", "", "", ""},
    {"CUSTOMSIZE", "world_custom_size", "", "", ""},
    {"DIFFICULTY", "difficulty", "", "", ""},
    {"ENEMIES", "rivals", "", "", ""},
    {"ENEMIES2", "rivals", "", "", ""},
    {"BARBARITY", "barbarians", "", "", ""},
    {"RULES", "rules", "", "", ""},
    {"HOTSEAT2", "players", "", "", ""},
    {"GENDER", "gender", "", "", "seat"},
    {"TRIBE", "tribe", "", "", "seat"},
    {"NAME", "leader_name", "", "", "seat"},
    {"USESEED", "shuffle_map", "", "yes,no", ""},
    {"USESTARTLOC", "shuffle_starts", "", "yes,no", ""},
    {"NAMECITY", "city_name", "", "", ""},
    {"RESEARCH", "research", "advance", "", ""},
    {"RESEARCHGOAL", "research_goal", "advance", "", ""},
    {"PICKGOVT", "government", "government", "", ""},
    {"REVOLUTION", "revolution", "", "yes,no", ""},
    {"KEEPPLAYING", "keep_playing", "", "stop,continue", ""},
    {"LAUNCH", "launch", "", "cancel,launch", "chance"},
    {"COMPONENT", "spaceship_component", "", "propulsion,fuel", ""},
    {"MODULE", "spaceship_module", "", "habitation,life_support,solar", ""},
    {"EMISSARY", "audience", "", "grant,dismiss", "diplomacy"},
    {"PROPOSECEASE", "ceasefire", "", "accept,refuse", "diplomacy"},
    {"PROPOSEPEACE", "peace", "", "accept,refuse", "diplomacy"},
    {"PROPOSEALLIANCE", "alliance", "", "accept,refuse", "diplomacy"},
    {"GIVECASH", "ceasefire_for_gold", "", "refuse,accept", "diplomacy,gold"},
    {"GIVECIV", "ceasefire_for_advance", "", "refuse,accept", "diplomacy,advance"},
    {"GROVEL", "surrender", "", "refuse,accept", "diplomacy,gold"},
    {"CASHFORPEACE", "peace_for_gold", "", "refuse,accept", "diplomacy,gold"},
    {"TRIBUTE*", "tribute", "", "refuse,pay", "diplomacy,gold"},
    {"TAKECIV", "take_advance", "advance", "", ""},     /* (theirs: one to take; before TAKECIV*) */
    {"TAKECIV*", "demand_advance", "", "refuse,give", "diplomacy,advance"},
    {"SELLTECH*", "sell_advance", "", "refuse,pay", "diplomacy,gold,advance"},
    {"PERHAPSTHROWIN*", "sweetener", "", "refuse,pay", "diplomacy,gold"},
    {"EXCHANGE0", "exchange_advances", "", "refuse,accept", "diplomacy,advance"},
    {"EXCHANGE1", "exchange_advances", "", "refuse,accept", "diplomacy,advance"},
    /* (the talks' menu: options by id, some only now and then) */
    {"DIPLOMACY", "diplomacy_menu", "",
     "farewell,alliance,peace,ask_present,demand_tribute,withdraw_troops,end_alliance,offer,gift", "diplomacy,byid"},
    {"FAVORMENU", "proposal", "", "cancel,trade_advances,ask_war,swap_maps", "diplomacy"},
    {"SPYMENU", "diplomat_action", "", "embassy,investigate,steal,sabotage,poison,nuclear,incite", "byid"},
    {"ANNOY", "declare_war", "", "cancel,declare", "target"},
    {"ANNOYPEACE", "break_peace", "", "cancel,break", "target"},
    {"ANNOYCEASE", "break_ceasefire", "", "cancel,break", "target"},
    {"ANNOYVASSAL", "attack_recent_ally", "", "cancel,break", "target"},
};

static const Ask *ask_for(const char *section)
{
    if (!section)
        return 0;
    for (const Ask &a : asks) {
        size_t n = strlen(a.section);
        if (a.section[n - 1] == '*' ? !strncmp(section, a.section, n - 1) : !strcmp(section, a.section))
            return &a;
    }
    return 0;
}

/* The role of option number i (from 0) in roles ("accept,refuse"): its
   text into out, or 0. */
static const char *role_at(const char *roles, int i, char *out, int size)
{
    const char *p = roles;
    while (i-- > 0 && p && *p) {
        p = strchr(p, ',');
        if (p)
            p++;
    }
    if (!p || !*p)
        return 0;
    int n = (int)strcspn(p, ",");
    snprintf(out, (size_t)size, "%.*s", n < size - 1 ? n : size - 1, p);
    return out;
}

/* The advance named name (the text's %STRING argument), or -1. */
static int advance_named(const char *name)
{
    char b[260];
    for (int i = 0; i < ADV_COUNT; i++) {
        b[0] = 0;
        str_append_string_id(b, advances[i].name);
        if (b[0] && !__strcmpi(b, name))
            return i;
    }
    return -1;
}

/* The civilization named name (plural or adjective), or -1. */
static int civ_named(const char *name)
{
    for (int c = 1; c < CIV_SLOTS; c++)
        if (!__strcmpi(civ_name_plural(c), name) || !__strcmpi((const char *)(iptr)civ_get_adjective(c), name))
            return c;
    return -1;
}

/* The typed part of a question: "ask" and what goes with it. */
static void put_ask(std::string &o, const Ask *a)
{
    put(o, ",\"ask\":\"%s\"", a->ask);
    if (strstr(a->extra, "seat"))
        put(o, ",\"seat\":%d", setup_seat < 0 ? 0 : setup_seat);
    if (strstr(a->extra, "diplomacy") && diplo_meeting.ai_meeting_active) {
        int other = diplo_eval.attitude_target == bot_civ ? diplo_eval.attitude_civ : diplo_eval.attitude_target;
        if (other >= 1 && other < CIV_SLOTS)
            put(o, ",\"civ\":%d", other);
    }
    if (strstr(a->extra, "gold"))
        put(o, ",\"gold\":%d", (int)text_args.numbers[0]);
    if (strstr(a->extra, "chance"))
        put(o, ",\"chance\":%d", (int)text_args.numbers[0]);
    if (strstr(a->extra, "advance")) {
        int x = advance_named((const char *)text_args.strings[1]);
        int y = advance_named((const char *)text_args.strings[3]);
        if (x >= 0)
            put(o, ",\"advance\":%d", x);         /* (what they offer, or demand) */
        if (y >= 0 && !strcmp(a->ask, "exchange_advances"))
            put(o, ",\"for_advance\":%d", y);     /* (what they want for it) */
    }
    if (strstr(a->extra, "target")) {
        int c = civ_named((const char *)text_args.strings[1]);
        if (c >= 0)
            put(o, ",\"civ\":%d", c);
    }
}

/* The number of players, that of CIV2_PLAYER1, 2 ... (unless CIV2_BOT may
   play more), where the game has room for them: 1 if answered. */
static int answer_players(Dialog *d)
{
    const char *file, *section = section_of(d, &file);
    if (game_session_active || !hot_seat() || players.count < 2 || (bot_command && *bot_command) || !section ||
        strcmp(section, "HOTSEAT2"))
        return 0;
    for (DialogOption *opt = d->option_list; opt; opt = opt->next)
        if (opt->id == players.count - 2 && !(opt->flags & 1)) {
            d->result_extra = 0;
            d->result_id = (u32)opt->id;
            return 1;
        }
    plat_log("bot: no room for %d players among the civilizations chosen\n", players.count);
    return 0;
}

/* A modal dialog of the game, while a bot plays: 1 if the bot has answered
   it (result_id, result_extra, the checkboxes' and the text fields' as the
   dialog's own loop leaves them), 0 to show it. */
EXTERN_C int bot_dialog(struct Dialog *d, char *out_text)
{
    std::string o;
    DialogOption *opt;
    DialogLine *line;
    DialogEditField *edit;
    int i, has_cancel = 0, question, table_sees = between_turns() && bot_wanted(), shown = 0;
    Message m;
    if (answer_players(d))
        return 1;
    if (!table_sees && !running_for(-1))
        return 0;
    if (!table_sees)
        greet();
    for (i = 0; i < (int)d->std_button_count && i < 9; i++)
        if (d->buttons[i].kind == DLG_BUTTON_CANCEL)
            has_cancel = 1;
    question = d->option_count > 0 || d->edit_count > 0 || d->extra_button_count > 0 || has_cancel;
    o = question ? "{\"type\":\"question\"" : "{\"type\":\"message\"";
    {
        const char *file = 0, *section = section_of(d, &file);
        const Ask *a = ask_for(section);
        if (section)
            put(o, ",\"file\":\"%s\",\"section\":\"%s\"", file, section);
        if (question && a)
            put_ask(o, a);
        ask_now = question ? a : 0;
        /* (a spaceship's arrival: the bot's own, a victory) */
        if (!question && section && !strcmp(section, "CENTAURI") && turn_flags.spaceship_winner_civ == bot_civ)
            o += ",\"victory\":true";
        /* (a city taken: by whom, which; the bot's own or another's) */
        if (!question && section && !strncmp(section, "CITYCAPTURE", 11)) {
            put(o, ",\"civ\":%d,\"city\":", civ_named((const char *)text_args.strings[1]));
            put_text(o, (const char *)text_args.strings[0]);
        }
        /* (a person's civilization wiped out in a bot's turn: shown too) */
        if (!question && !table_sees && hot_seat() && game_session_active && section && !strcmp(section, "DESTROYED")) {
            int c = civ_named((const char *)text_args.strings[0]);
            if (c > 0 && (table() & 1u << c)) {
                int p = program_for_seat(seat_of(c));
                shown = p < 0 || state[p] == BOT_GONE;
            }
        }
    }
    o += ",\"title\":";
    put_text(o, (const char *)d->title_text);
    o += ",\"text\":[";
    for (line = d->line_list, i = 0; line; line = line->next, i++) {
        if (i)
            o += ",";
        put_text(o, line->text);
    }
    o += "]";
    if (question) {
        const char *kind = (d->style_flags & 0x1000) ? "choose" : (d->style_flags & 4) ? "check" : "";
        if (d->option_count > 0) {
            put(o, ",\"kind\":\"%s\",\"options\":[", *kind ? kind : "choose");
            for (opt = d->option_list, i = 0; opt; opt = opt->next, i++) {
                char role[24];
                put(o, "%s{\"id\":%d,", i ? "," : "", opt->id);
                if (ask_now && *ask_now->ids)
                    put(o, "\"%s\":%d,", ask_now->ids, opt->id);
                if (ask_now && role_at(ask_now->roles, strstr(ask_now->extra, "byid") ? opt->id : i, role, sizeof role))
                    put(o, "\"role\":\"%s\",", role);
                o += "\"text\":";
                put_text(o, opt->text);
                put(o, ",\"disabled\":%s,\"checked\":%s}", (opt->flags & 1) ? "true" : "false",
                    (opt->flags & 4) ? "true" : "false");
            }
            o += "]";
            if (d->selected_option)
                put(o, ",\"default\":%d", d->selected_option->id);
        }
        if (d->edit_count > 0) {
            o += ",\"fields\":[";
            for (edit = d->edit_field_list, i = 0; edit; edit = edit->next, i++) {
                if (i)
                    o += ",";
                o += "{\"label\":";
                put_text(o, edit->label);
                o += ",\"text\":";
                put_text(o, edit->buffer);
                o += "}";
            }
            o += "]";
        }
        o += ",\"buttons\":[";
        for (i = 0; i < (int)d->std_button_count && i < 9; i++)
            put(o, "%s\"%s\"", i ? "," : "", button_name(d->buttons[i].kind));
        for (i = 0; i < (int)d->extra_button_count && i < 6; i++) {
            if (i || d->std_button_count)
                o += ",";
            put_text(o, d->extra_button_labels[i]);
        }
        o += "]";
    }
    o += "}";
    /* (hot seat, between two players' turns: what everyone at the table
       sees, on the screen if a person is there; a question nobody's, its
       default) */
    if (table_sees) {
        if (!question)
            send_all(o);
        if (players_left(0))
            return 0;
        d->result_extra = 0;
        d->result_id = question && d->selected_option ? (u32)d->selected_option->id : 0;
        return 1;
    }
    d->result_extra = 0;
    if (!question) {
        d->result_id = 0;
        if (in_action) {
            if (!action_messages.empty())
                action_messages += ",";
            action_messages += o.substr(0, o.size() - 1) + "}";
        } else
            send(o);
        return !shown;
    }
    /* a name for the city being founded (found_city's "name") */
    if (choice_for_next >= 0 && d->option_count > 0) {
        for (opt = d->option_list; opt; opt = opt->next)
            if (opt->id == choice_for_next && !(opt->flags & 1)) {
                choice_for_next = -1;
                d->result_id = (u32)opt->id;
                return 1;
            }
    }
    if (name_for_city && d->edit_count == 1 && out_text) {
        snprintf(out_text, 256, "%s", name_for_city);
        name_for_city = 0;
        d->result_id = 0;
        return 1;
    }
    plat_log("bot: question (%d options, %d fields, style %x)\n", (int)d->option_count, (int)d->edit_count,
             (unsigned)d->style_flags);
    send(o);
    if (!receive(m)) {
        /* (gone: the dialog's default, Cancel if it has one) */
        d->result_id = has_cancel ? 0xffffffffu : d->selected_option ? (u32)d->selected_option->id : 0;
        return 1;
    }
    /* the fields' texts: "text" (one), "texts" (each); else as they are */
    edit = d->edit_field_list;
    if (d->edit_count == 1 && out_text)
        snprintf(out_text, 256, "%s", m.str("text") ? m.str("text") : edit && edit->buffer ? edit->buffer : "");
    else if (d->edit_count > 1) {
        const Value *t = m.get("texts");
        for (i = 0; i < (int)d->edit_count && i < 24; i++, edit = edit ? edit->next : 0)
            snprintf((char *)text_args.strings[i], sizeof text_args.strings[i], "%s",
                     t && t->kind == 'a' && i < t->count ? t->strs[i].c_str()
                     : edit && edit->buffer ? edit->buffer : "");
    }
    /* checkboxes: "checked": the ids checked (else as they are) */
    if (m.has("checked") && (d->style_flags & 4)) {
        const Value *c = m.get("checked");
        for (opt = d->option_list; opt; opt = opt->next) {
            opt->flags &= ~4u;
            for (i = 0; c->kind == 'a' && i < c->count && i < 32; i++)
                if ((int)c->nums[i] == opt->id)
                    opt->flags |= 4;
        }
    }
    /* "answer": an option's id, "ok", "cancel" or "default"; "button": an
       added button by its number (1, ...) */
    d->result_id = d->selected_option ? (u32)d->selected_option->id : 0;
    if (!(d->style_flags & 0x1000) && !(d->option_count > 0 && !(d->style_flags & 4)))
        d->result_id = 0;
    {
        const Value *a = m.get("answer");
        if (a && a->kind == 'n')
            d->result_id = (u32)(int)a->num;
        else if (a && a->kind == 's' && a->str == "cancel")
            d->result_id = 0xffffffffu;
        else if (a && a->kind == 's' && a->str == "ok")
            d->result_id = 0;
        if (m.num("button", 0) > 0 && m.num("button", 0) <= (int)d->extra_button_count)
            d->result_extra = (u32)m.num("button", 0);
    }
    return 1;
}

/* The game's tax rate window, for the bot's civilization: the rates over
   the government's most lowered to it (luxury first raising science, then
   taxes) and the bot told. */
EXTERN_C int bot_tax_rates(int civ)
{
    int most, tax, sci, lux;
    std::string o;
    if (!running_for(civ))
        return 0;
    most = civ_max_tax_rate(civ);
    tax = civs[civ].tax_rate;
    sci = civs[civ].science_rate;
    if (tax > most)
        tax = most;
    if (sci > most)
        sci = most;
    lux = 10 - tax - sci;
    while (lux > most) {
        if (sci < most)
            sci++;
        else if (tax < most)
            tax++;
        lux = 10 - tax - sci;
    }
    civs[civ].tax_rate = (u8)tax;
    civs[civ].science_rate = (u8)sci;
    for (int c = 0; c < game.num_cities; c++)
        if (cities[c].id && cities[c].owner == civ)
            city_recalc(c, 1);
    put(o, "{\"type\":\"message\",\"title\":\"Tax rates\",\"text\":[\"The rates are now at most %d0%%: "
           "tax %d0%%, luxury %d0%%, science %d0%%.\"]}", most, tax, lux, sci);
    send(o);
    return 1;
}

/* The game's victory screen (its text): for a bot, a message with
   "victory": true instead of the screen's click. 1 if sent. */
EXTERN_C int bot_victory(const char *text)
{
    std::string o;
    int table_sees = between_turns() && bot_wanted();
    if (!table_sees && !running_for(-1))
        return 0;
    plat_log("bot: victory\n");
    o = "{\"type\":\"message\",\"victory\":true,\"title\":\"Victory\",\"text\":[";
    put_text(o, text);
    o += "]}";
    if (table_sees) {
        send_all(o);
        return !players_left(0);
    }
    if (in_action) {
        if (!action_messages.empty())
            action_messages += ",";
        action_messages += o;
    } else
        send(o);
    return 1;
}

/* A scenario won by objectives (as its report has it): what it is for civ,
   0 a decisive victory, 1 a marginal one, 2 a draw, 3 a marginal defeat, 4 a
   decisive one; -1 in any other game. After civ's score, which reckons it. */
static int objectives_tier(int civ)
{
    if (!(game.game_flags & GAME_SCENARIO) || !(scenario.flags[0] & 2))
        return -1;
    return scenario.objective_civ && scenario.objective_civ != civ ? 4 - (int)civ_score.objective_outcome
                                                                  : (int)civ_score.objective_outcome;
}

/* The game over for civ, sent. won: 1 won, 0 lost, -1 neither (retired);
   retired or at a scenario's last turn, the objectives decide if it has any.
   (GAME_WON does not say it: the game sets it whenever it is over, a rival's
   spaceship arrived among them.) */
static void send_game_over(int civ, const char *kind, int reason, int won)
{
    static const char *const tiers[5] = {"decisive_victory", "marginal_victory", "draw", "marginal_defeat",
                                         "decisive_defeat"};
    std::string o;
    int score = score_of(civ), tier = reason == 5 ? objectives_tier(civ) : -1;
    const char *outcome = won > 0 ? "win" : won == 0 ? "loss" : "unknown";
    if (tier >= 0)
        outcome = tier < 2 ? "win" : tier == 2 ? "draw" : "loss";
    if (reason == 5 && (game.game_flags & GAME_SCENARIO) && scenario.max_turns > 0)
        kind = "deadline";
    put(o, "{\"type\":\"game_over\",\"reason\":\"%s\",\"won\":%s,\"outcome\":\"%s\",\"score\":%d,\"turn\":%d,\"year\":%d",
        kind, strcmp(outcome, "win") ? "false" : "true", outcome, score, (int)game.turn, (int)game.year);
    if (tier >= 0)
        put(o, ",\"tier\":\"%s\",\"objective_civ\":%d,\"objective_points\":%d,\"seat_points\":%d,"
               "\"thresholds\":[%d,%d,%d,%d]",
            tiers[tier], (int)scenario.objective_civ, (int)civ_score.objective_civ_value,
            (int)civ_score.civ_objective_value, (int)scenario.victory_thresholds[0],
            (int)scenario.marginal_victory_score, (int)scenario.marginal_defeat_score,
            (int)scenario.decisive_defeat_score);
    o += "}";
    send(o);
}

/* A hot-seat game over: reason 4 for civ alone, else for every player left,
   each with its own reason; retired, the highest score wins. */
static void hot_seat_over(int civ, int reason)
{
    int c, most = 0, player = bot_civ, winner = turn_flags.spaceship_winner_civ;
    for (c = 1; c < CIV_SLOTS; c++)
        if ((net.hotseat_human_players & 1 << c) && score_of(c) > most)
            most = score_of(c);
    for (c = 1; c < CIV_SLOTS; c++) {
        const char *kind = reason == 4 ? "defeat" : reason == 3 ? "conquest" : reason == 5 ? "retired"
                           : c == winner ? "spaceship" : "lost";
        int won = reason == 3 || (reason == 5 ? score_of(c) == most : reason < 3 && c == winner);
        if (reason == 4 ? c != civ : !(net.hotseat_human_players & 1 << c))
            continue;
        bot_civ = c;
        plat_log("bot: game over for %d (%s)\n", c, kind);
        send_game_over(c, kind, reason, won);
    }
    bot_civ = player;
}

/* A hot-seat player's civilization destroyed in another's turn
   (civ_check_destroyed): its game is over, and if the game makes a new
   civilization in its place, it is the computer's. */
EXTERN_C void bot_destroyed(int civ)
{
    if (!bot_at_table() || !(net.hotseat_human_players & 1 << civ))
        return;
    hot_seat_over(civ, 4);
    net.hotseat_human_players &= ~(1 << civ);
}

/* The game about to be over (game_handle_game_over, before its screens): a
   victory or the retirement is for everyone at the table, not the bot whose
   turn it is, when a person is there to see it. */
EXTERN_C void bot_game_ending(int reason)
{
    if (reason != 4 && bot_at_table() && players_left(0))
        bot_civ = -1;
}

/* The game over (game_handle_game_over's reason: 1 lost, 2 the spaceship,
   3 conquest, 4 defeated, 5 retired or the scenario's end): its score sent
   to the bot. 1 if sent (the score's windows then not shown). */
EXTERN_C int bot_game_over(int civ, int reason)
{
    static const char *const kinds[6] = {"", "spaceship", "lost", "conquest", "defeat", "retired"};  /* (2: a rival's spaceship arrived) */
    if (hot_seat() && bot_wanted()) {
        /* (the score's windows are a person's: its own defeat, or the end) */
        int p = reason == 4 && civ > 0 ? program_for_seat(seat_of(civ)) : -1;
        int screens = reason == 4 && civ > 0 ? p < 0 || state[p] == BOT_GONE : players_left(0) > 0;
        if (players_left(1))
            hot_seat_over(civ, reason);
        return !screens;
    }
    if (!running_for(civ))
        return 0;
    plat_log("bot: game over (%d)\n", reason);
    log_standings();
    send_game_over(civ, reason >= 0 && reason < 6 ? kinds[reason] : "", reason,
                   reason == 1 || reason == 3 ? 1 : reason == 2 || reason == 4 ? 0 : -1);
    return 1;
}

EXTERN_C int bot_playing(void)
{
    return between_turns() ? bot_wanted() && !players_left(0) : running_for(-1);
}

EXTERN_C int bot_city_notice(int city)
{
    return city >= 0 && city < game.num_cities && (hot_seat() ? bot_playing() : running_for(cities[city].owner));
}

/* ---- the actions ---- */

static std::string error;

static int fail(const char *why)
{
    error = why;
    return 0;
}

static int direction_to(int u, int x, int y)
{
    for (int d = 0; d < 8; d++)
        if (map_wrap_x(units[u].x + dir_dx_table_block.dir_dx_table[d]) == x &&
            units[u].y + dir_dy_table_block.dir_dy_table[d] == y)
            return d;
    return -1;
}

/* A unit's standing orders, as the human's turn carries them out when it
   comes to the unit (game_run_active_unit). */
static void carry_out_orders(int u)
{
    int id = units[u].id, spin;
    for (spin = 0; spin < 64 && unit_ok(u) && units[u].id == id && unit_is_selectable(u); spin++) {
        game.active_unit = (i16)u;
        if (units[u].flags & UNITF_AUTOMATED) {
            unit_continue_active_orders();
            if (spin > 20)
                unit_exhaust_moves(u);
        } else {
            int x = units[u].x, y = units[u].y, left = unit_moves_left(u);
            if (units[u].orders == ORDER_NONE || units[u].orders == ORDER_SLEEP || units[u].orders == ORDER_FORTIFIED)
                break;
            if (!unit_execute_orders(u))
                break;
            if (unit_ok(u) && units[u].id == id && units[u].x == x && units[u].y == y &&
                unit_moves_left(u) == left)
                break;          /* (nothing done: it waits for the player) */
        }
    }
    game.active_unit = -1;
}

static int unit_order(int u, const char *what)
{
    static const struct { const char *name; int order; } works[] = {
        {"road", ORDER_BUILD_ROAD}, {"irrigation", ORDER_IRRIGATE}, {"mine", ORDER_MINE},
        {"transform", ORDER_TRANSFORM}, {"airbase", ORDER_BUILD_AIRBASE}, {"fortress", ORDER_BUILD_FORTRESS},
        {"pollution", ORDER_CLEAN_POLLUTION},
    };
    game.active_unit = (i16)u;
    if (!strcmp(what, "fortify"))
        unit_cmd_fortify();
    else if (!strcmp(what, "sentry"))
        unit_cmd_sleep();
    else if (!strcmp(what, "disband"))
        unit_cmd_disband();
    else if (!strcmp(what, "unload"))
        unit_cmd_unload();
    else if (!strcmp(what, "home_city"))
        unit_cmd_home_city();
    else if (!strcmp(what, "pillage"))
        unit_cmd_pillage();
    else if (!strcmp(what, "automate"))
        unit_cmd_automate();
    else if (!strcmp(what, "found_city"))
        unit_cmd_build_city();
    else if (!strcmp(what, "airlift"))
        unit_cmd_airlift();
    else {
        for (unsigned i = 0; i < sizeof works / sizeof *works; i++)
            if (!strcmp(what, works[i].name)) {
                unit_cmd_terraform(works[i].order);
                return 1;
            }
        return fail("unknown work");
    }
    return 1;
}

static int do_goto(int u, int x, int y)
{
    int id = units[u].id, i;
    if (!map_in_bounds(x, y))
        return fail("not on the map");
    units[u].goto_x = (i16)x;
    units[u].goto_y = (i16)y;
    units[u].orders = ORDER_GOTO;
    if (bugfix_state(9))
        units[u].aux_timer = 0;         /* B9 (as the map's click) */
    for (i = 0; i < 64 && unit_ok(u) && units[u].id == id && units[u].orders == ORDER_GOTO &&
                unit_moves_left(u) > 0; i++) {
        int x0 = units[u].x, y0 = units[u].y, left = unit_moves_left(u);
        game.active_unit = (i16)u;
        unit_goto_step(u);
        if (unit_ok(u) && units[u].id == id && units[u].x == x0 && units[u].y == y0 && unit_moves_left(u) == left)
            break;
    }
    return 1;
}

/* The shields of a city's production when it changes, and the change (as
   the city window's Change). */
static int set_production(int c, int item)
{
    int civ = cities[c].owner, shields;
    if (item >= 0) {
        if (item >= UNIT_TYPE_COUNT || !civ_can_build_unit(civ, c, item))
            return fail("the city cannot build that unit");
    } else if (-item < IMP_FIRST_WONDER) {
        if (-item < 1 || !city_can_build_improvement(civ, c, -item))
            return fail("the city cannot build that improvement");
    } else if (-item >= IMP_COUNT || !civ_can_build_wonder(civ, -item - IMP_FIRST_WONDER))
        return fail("the city cannot build that wonder");
    cities[c].flags &= ~(CITYF_AUTOBUILD | CITYF_AUTO_UNITS_ONLY | CITYF_AUTO_IMPROVEMENTS_ONLY);
    city_save_build_state(c);
    shields = (int)city_shields_after_change(c, item);
    if (cities[c].building >= 0)
        civs[civ].units_in_production[cities[c].building]--;
    cities[c].building = (i8)item;
    if (item >= 0)
        civs[civ].units_in_production[item]++;
    cities[c].shield_box = (i16)shields;
    return 1;
}

/* Save the game as FILE (a name in the game's folder, or a path; .SAV if it
   has no extension): as the Save dialog saves it once a name is chosen,
   without the dialog and its message. */
static int save_game(const char *file)
{
    if (!file || !*file)
        return fail("\"file\": the saved game's name");
    if (strlen(file) > 240)
        return fail("the name is longer than the game takes");
    __chdir((i8 *)&game_dirs.home);         /* (as game_save_dialog: names in the game's folder) */
    if (save_write_game(file, 0) != 0)
        return fail("the game could not be saved there");
    return 1;
}

/* The files an action wrote (screenshot's), for its result. */
static std::string action_files;

/* A screenshot of the game's screen as FILE (.bmp if it has no extension;
   a name in CIV2_SHOT_DIR when that is set, else in the game's folder, or a
   path), and with HD graphics its frame in FILE's name with -hd. */
static int screenshot(const char *file)
{
    std::string path;
    const char *dir = getenv("CIV2_SHOT_DIR"), *slash, *dot;
    int r;
    if (!file || !*file)
        return fail("\"file\": the screenshot's name");
    if (strlen(file) > 1000)
        return fail("the name is too long");
    if (dir && *dir && file[0] != '/' && file[0] != '\\' && !(file[0] && file[1] == ':'))
        path = std::string(dir) + "/" + file;
    else
        path = file;
    slash = strrchr(path.c_str(), '/');
    dot = strrchr(slash ? slash : path.c_str(), '.');
    if (!dot)
        path += ".bmp";
    __chdir((i8 *)&game_dirs.home);         /* (a name with no folder: the game's) */
    r = plat_bot_screenshot(path.c_str());
    if (!r)
        return fail("the screenshot could not be written there");
    action_files = "[";
    put_text(action_files, path.c_str());
    if (r == 2) {
        size_t n = path.size();
        action_files += ",";
        put_text(action_files, (path.substr(0, n - 4) + "-hd" + path.substr(n - 4)).c_str());
    }
    action_files += "]";
    return 1;
}

/* Buy a city's production (as the city window's Buy). */
static int buy(int c)
{
    int civ = cities[c].owner, b = cities[c].building, left, price, cost;
    city_recalc(c, 0);
    if (b == -0x26)
        return fail("Capitalization cannot be bought");
    if (b < 0) {
        cost = improvements[-b].cost;
        left = int_clamp(cosmic.shield_box_rows * cost - cities[c].shield_box, 0, 999);
        price = -b > 0x22 ? left * 4 : left * 2;
    } else {
        cost = (char)unit_types[b].cost;
        left = int_clamp(cosmic.shield_box_rows * cost - cities[c].shield_box, 0, 999);
        price = left * left / 20 + left * 2;
    }
    if (cities[c].shield_box == 0)
        price *= 2;
    if (b >= 0 && (cities[c].flags & CITYF_DISORDER))
        return fail("a city in disorder cannot buy units");
    if (price > civs[civ].gold)
        return fail("not enough gold");
    civs[civ].gold -= price;
    cities[c].shield_box = (i16)(cosmic.shield_box_rows * cost);
    city_save_build_state(c);
    city_recalc(c, 1);
    return 1;
}

/* A square of a city worked or not (as a click on the city window's map):
   its citizen becomes an entertainer, or an entertainer works it. */
static int work_square(int c, int i, int work)
{
    if (i < 0 || i >= 20)
        return fail("a city's squares are 0 to 19 (20: the city's own)");
    city_recalc(c, 0);
    if (!work == !city_tile_worked(c, i))
        return 1;
    if (work) {
        if (city_calc.tile_flags[i])
            return fail("that square cannot be worked");
        if (city_calc.specialist_count == 0)
            return fail("no specialist to work it");
        city_set_tile_worked(c, i, 1);
        city_adjust_specialists(c, -1);
    } else {
        city_set_tile_worked(c, i, 0);
        city_adjust_specialists(c, 1);
    }
    city_recalc(c, 1);
    return 1;
}

static int specialist(int c, int i, int type)
{
    city_recalc(c, 0);
    if (i < 0 || i >= city_calc.specialist_count)
        return fail("no such specialist");
    if (type < 1 || type > 3)
        return fail("a specialist is 1 (entertainer), 2 (taxman) or 3 (scientist)");
    if (type != 1 && cities[c].size < 5)
        return fail("a city below size 5 has only entertainers");
    city_set_specialist_type(c, i, type);
    city_recalc(c, 1);
    return 1;
}

/* A paradrop (as the Orders menu's, then the click on the map). */
static int paradrop(int u, int x, int y)
{
    int x0 = units[u].x, y0 = units[u].y;
    if (!(unit_types[units[u].type].flags & UTYPE_PARADROP))
        return fail("the unit cannot paradrop");
    if (!map_in_bounds(x, y))
        return fail("not on the map");
    game.active_unit = (i16)u;
    if (units[u].moves_used || (units[u].flags & UNITF_PARADROPPED) ||
        !(tile_improvements(units[u].x, units[u].y) & TILE_CITY)) {
        unit_cmd_paradrop();            /* (the rules said, as a message) */
        return fail("not now: from a city, before it moves (see the messages)");
    }
    unit_paradrop(u, x, y);
    if (unit_ok(u) && units[u].x == x0 && units[u].y == y0)
        return fail("not dropped (see the messages)");
    return 1;
}

/* Talks with another civilization (as the Foreign Minister's emissary):
   the game's questions follow, as a human's talks. */
static int talk(int civ2)
{
    if (civ2 < 1 || civ2 > CIV_SLOTS - 1 || civ2 == bot_civ || !(game.civs_alive & 1 << civ2))
        return fail("no such civilization");
    if (!(civs[bot_civ].treaties[civ2] & TREATY_CONTACT) && !game.reveal_map &&
        game.wonder_city[WONDER_UNITED_NATIONS] == -1 && !civ_has_wonder(bot_civ, WONDER_MARCO_POLO))
        return fail("no contact with that civilization");
    if (scenario_events_loaded &&
        !((ScenarioEvents *)((i8 *)&unit_types_block.scenario_events))->check_negotiation(bot_civ, civ2))
        return fail("the scenario forbids talks with that civilization");
    diplo_set_treaty_flags(bot_civ, civ2, 0x401);
    diplo_ai_meet_player(bot_civ, civ2, -1, -1, 1);
    return 1;
}

static int rates(int tax, int sci)
{
    int most = civ_max_tax_rate(bot_civ), lux = 10 - tax - sci;
    if (tax < 0 || sci < 0 || lux < 0)
        return fail("the rates are tenths that add up to 10 at most");
    if (tax > most || sci > most || lux > most)
        return fail("a rate is over the government's most (max_rate)");
    civs[bot_civ].tax_rate = (u8)tax;
    civs[bot_civ].science_rate = (u8)sci;
    for (int c = 0; c < game.num_cities; c++)
        if (city_ok(c))
            city_recalc(c, 1);
    return 1;
}

/* The options: those in "set" on, those in "clear" off, by name
   (option_names), as the Game Options' and Graphic Options' OK sets them;
   music started or stopped as the menu does.  Not written to CIV2.DAT, as
   the menus do: a bot leaves the folder's preferences as they were (a game
   loaded, or a new one, takes CIV2.DAT's: set them again then). */
static int set_options(const Message &m)
{
    const Value *lists[2] = {m.get("set"), m.get("clear")};
    u32 bits[2] = {0, 0}, now;
    if (!lists[0] && !lists[1])
        return fail("\"set\" or \"clear\": lists of options' names");
    for (int k = 0; k < 2; k++) {
        const Value *l = lists[k];
        if (!l)
            continue;
        if (l->kind != 'a' || l->count > 24)
            return fail("\"set\" and \"clear\" are lists of options' names");
        for (int i = 0; i < l->count; i++) {
            int j = 0;
            while (j < OPTION_COUNT && strcmp(l->strs[i].c_str(), option_names[j].name))
                j++;
            if (j == OPTION_COUNT) {
                error = "no such option: " + l->strs[i];
                return 0;
            }
            bits[k] |= option_names[j].bit;
        }
    }
    if (bits[0] & bits[1])
        return fail("an option both in \"set\" and in \"clear\"");
    now = (game.game_options | bits[0]) & ~bits[1];
    if ((bits[1] & OPT_MUSIC) && (game.game_options & OPT_MUSIC))
        snd_cd_stop();
    if ((bits[0] & OPT_MUSIC) && !(game.game_options & OPT_MUSIC)) {
        snd_cd_mci_stop();
        snd_cd_close();
        snd_cd_open();
        snd_cd_detect_layout();
    }
    game.game_options = now;
    if (bits[0] & OPT_MUSIC)
        snd_sync_music_option();
    return 1;
}

/* One action: its result sent; 0 when the turn ends. */
static int act(const Message &m)
{
    const char *what = m.str("action");
    std::string o;
    int u = m.num("unit", -1), c = m.num("city", -1), ok, unit_id = 0, ends = 0, ux = 0, uy = 0;
    error.clear();
    action_messages.clear();
    action_files.clear();
    in_action = 1;
    moving_units_mode = 1;
    if (!what)
        ok = fail("no \"action\"");
    else if (!strcmp(what, "end_turn"))
        ok = 1, ends = 1;
    else if (!strcmp(what, "state")) {
        in_action = 0;
        send_turn("state");
        return 1;
    } else if (!strcmp(what, "save"))
        ok = save_game(m.str("file"));
    else if (!strcmp(what, "screenshot"))
        ok = screenshot(m.str("file"));
    else if (!strcmp(what, "options"))
        ok = set_options(m);
    else if (m.has("unit")) {
        if (!unit_ok(u))
            ok = fail("not a unit of the player's");
        else {
            unit_id = units[u].id;
            ux = units[u].x;
            uy = units[u].y;
            if (!strcmp(what, "move")) {
                const Value *to = m.get("to");
                int d = to && to->kind == 'a' && to->count == 2 ? direction_to(u, (int)to->nums[0], (int)to->nums[1]) : -1;
                if (d < 0)
                    ok = fail("\"to\" is not a square next to the unit");
                else if (unit_moves_left(u) <= 0)
                    ok = fail("the unit has no moves left");
                else {
                    units[u].orders = ORDER_NONE;
                    game.active_unit = (i16)u;
                    unit_move_dir(u, (uptr)d, 3);
                    ok = 1;
                }
            } else if (!strcmp(what, "goto")) {
                const Value *to = m.get("to");
                ok = to && to->kind == 'a' && to->count == 2 ? do_goto(u, (int)to->nums[0], (int)to->nums[1])
                                                             : fail("\"to\": [x, y]");
            } else if (!strcmp(what, "found_city")) {
                name_for_city = m.str("name");
                ok = unit_order(u, what);
                name_for_city = 0;
            } else if (!strcmp(what, "airlift")) {
                /* (the game asks for the city: "to_city" answers it) */
                choice_for_next = m.has("to_city") ? m.num("to_city", -1) : -1;
                ok = unit_order(u, what);
                choice_for_next = -1;
            } else if (!strcmp(what, "paradrop")) {
                const Value *to = m.get("to");
                ok = to && to->kind == 'a' && to->count == 2 ? paradrop(u, (int)to->nums[0], (int)to->nums[1])
                                                             : fail("\"to\": [x, y]");
            } else if (!strcmp(what, "wake")) {
                units[u].orders = ORDER_NONE;
                units[u].flags &= ~UNITF_AUTOMATED;
                ok = 1;
            } else
                ok = unit_order(u, what);
        }
    } else if (m.has("city")) {
        if (!city_ok(c))
            ok = fail("not a city of the player's");
        else if (!strcmp(what, "build")) {
            if (m.has("unit_type"))
                ok = set_production(c, m.num("unit_type", -1));
            else if (m.has("improvement"))
                ok = set_production(c, -m.num("improvement", 0));
            else
                ok = fail("\"unit_type\" or \"improvement\"");
        } else if (!strcmp(what, "buy"))
            ok = buy(c);
        else if (!strcmp(what, "work"))
            ok = work_square(c, m.num("square", -1), m.num("work", 1));
        else if (!strcmp(what, "specialist"))
            ok = specialist(c, m.num("index", -1), m.num("kind", 1));
        else if (!strcmp(what, "arrange")) {
            cities[c].worked_tiles = 0;
            city_recalc(c, 1);
            ok = 1;
        } else
            ok = fail("unknown city action");
    } else if (!strcmp(what, "rates"))
        ok = rates(m.num("tax", -1), m.num("science", -1));
    else if (!strcmp(what, "research")) {
        int a = m.num("advance", -1);
        if (a < 0 || a >= ADV_COUNT || !civ_can_research_advance(bot_civ, a))
            ok = fail("that advance cannot be researched now");
        else if (civs[bot_civ].researching >= 0 && civs[bot_civ].research_progress > 0 &&
                 civs[bot_civ].researching != a)
            ok = fail("research under way: the game asks for the next when it is done");
        else {
            civs[bot_civ].researching = (i16)a;
            ok = 1;
        }
    } else if (!strcmp(what, "talk"))
        ok = talk(m.num("civ", -1));
    else if (!strcmp(what, "spaceship")) {
        if (!civ_spaceship_exists(bot_civ))
            ok = fail("no spaceship");
        else {
            spaceship_status_dialog(bot_civ, 1);    /* (a question: its Launch button, while it can) */
            ok = 1;
        }
    } else if (!strcmp(what, "revolution")) {
        menu_revolution();
        ok = 1;
    } else
        ok = fail("unknown action");
    in_action = 0;
    moving_units_mode = 1;
    game.active_unit = -1;
    put(o, "{\"type\":\"result\",\"action\":");
    put_text(o, what ? what : "");
    put(o, ",\"ok\":%s", ok ? "true" : "false");
    if (!ok) {
        o += ",\"error\":";
        put_text(o, error.c_str());
    }
    if (unit_id) {
        int alive = u < game.num_units && units[u].id == unit_id && units[u].owner == bot_civ;
        o += ",\"unit\":";
        if (alive)
            put_unit(o, u);
        else
            o += "null";            /* (gone: lost, disbanded, a city founded) */
        /* what the action can have revealed: the squares around the unit
           (around where it was, if it is gone) */
        o += ",\"squares\":";
        put_squares_near(o, alive ? units[u].x : ux, alive ? units[u].y : uy);
    }
    if (!what || strcmp(what, "end_turn")) {
        o += ",\"seen_units\":";
        put_seen_units(o);
    }
    if (!action_files.empty())
        o += ",\"files\":" + action_files;
    if (what && !strcmp(what, "options")) {
        o += ",\"options\":";
        put_options(o);
    }
    if (m.has("city") && city_ok(c)) {
        o += ",\"city\":";
        put_city(o, c);
    }
    if (!what || strcmp(what, "end_turn")) {
        o += ",\"civ\":";
        put_civ(o);
    }
    o += ",\"messages\":[" + action_messages + "]}";
    action_messages.clear();
    plat_log("bot: %s %s\n", what ? what : "?", ok ? "done" : error.c_str());
    send(o);
    return !ends;
}

/* The player's turn, if a bot plays civ: 1 when it has (the human's
   game_player_move_loop not called); 0 for the human's turn. */
EXTERN_C int bot_play_turn(int civ)
{
    Message m;
    if (!running_for(civ))
        return 0;
    greet();
    player_turn_active = 1;
    moving_units_mode = 1;
    game.active_unit = -1;
    for (int u = 0; u < game.num_units && turn_loop.active; u++)
        if (unit_ok(u))
            carry_out_orders(u);
    log_standings();
    send_turn("turn");
    while (turn_loop.active && receive(m) && act(m))
        ;
    player_turn_active = 0;
    game.active_unit = -1;
    if (!running_for(civ)) {
        plat_log("bot: the turn left to the human player\n");
        return 0;
    }
    return 1;
}
