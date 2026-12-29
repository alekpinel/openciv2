/*
 * More than eight civilizations (a big game): the types of the fields that
 * have a place or a bit for each civilization.
 *
 * The records (Civ, Unit, City, Tile, GameState) keep the original's layout:
 * they are saved, sent and compared as they are.  Civilizations 0-7 are in
 * the record, as ever; in a big game 8-21 are in tables beside
 * (src/game/bigcivs.cpp), found by the record's place in its own table.  The
 * code indexes and masks as before.  In a normal game (big_game 0) nothing
 * but the record is read or written, whatever the index: the original reads
 * a place past a row's end here and there (treaties[8] is attitude[0]).
 */
#ifndef BIGCIVS_H
#define BIGCIVS_H

#define CIV_BASE 8          /* the civilizations a record has room for, the barbarians (0) included */
#define CIV_MAX 22          /* the most in a big game: the barbarians and the 21 tribes */
#define CIV_MORE (CIV_MAX - CIV_BASE)

extern int big_game;
extern int civ_count;        /* CIV_SLOTS */

/* The bits 8-21 of the mask at this place; a scratch one for a place in none
   of the tables (a copy of a record on the stack). */
unsigned &civ_mask_high(const void *mask);
/* A list of 28 masks on the stack (the wonders' builders) with bits 8-21 too. */
void civ_mask_list(const void *masks);
/* The places 8-21 of the row at this place in a civs[] or cities[] record. */
int civ_row_owner(const void *row);
int city_row_owner(const void *row);

#pragma pack(push, 1)

/* A bit for each civilization, in a byte. */
struct CivMask {
    unsigned char low;
    operator unsigned() const { return big_game ? low | civ_mask_high(this) : low; }
    CivMask &operator=(unsigned v)
    {
        low = (unsigned char)v;
        if (big_game)
            civ_mask_high(this) = v & ~255u;
        return *this;
    }
    CivMask &operator=(const CivMask &m) { return *this = (unsigned)m; }
    CivMask &operator|=(unsigned v) { return *this = *this | v; }
    CivMask &operator&=(unsigned v) { return *this = *this & v; }
};

/* A place for each civilization in a civs[] record (TAG: which field). */
template <class T, int TAG> struct CivRow {
    T low[CIV_BASE];
    inline static T high[CIV_MAX + 1][CIV_MORE];
    T &operator[](int civ) { return civ < CIV_BASE || !big_game ? ((T *)this)[civ] : high[civ_row_owner(this)][civ - CIV_BASE]; }
    const T &operator[](int civ) const { return const_cast<CivRow &>(*this)[civ]; }
};

/* The same in a cities[] record (City.revealed_size). */
template <class T> struct CityRow {
    T low[CIV_BASE];
    inline static T high[2002][CIV_MORE];       /* (CITIES_MAX + 2) */
    T &operator[](int civ) { return civ < CIV_BASE || !big_game ? ((T *)this)[civ] : high[city_row_owner(this)][civ - CIV_BASE]; }
    const T &operator[](int civ) const { return const_cast<CityRow &>(*this)[civ]; }
};

/* The same in a table there is one of (TAG: which). */
template <class T, int TAG> struct CivTab {
    T low[CIV_BASE];
    inline static T high[CIV_MORE];
    T &operator[](int civ) { return civ < CIV_BASE || !big_game ? ((T *)this)[civ] : high[civ - CIV_BASE]; }
    const T &operator[](int civ) const { return civ < CIV_BASE || !big_game ? ((T *)this)[civ] : high[civ - CIV_BASE]; }
};

/* A number for each civilization at a place that isn't a table of its own. */
template <int TAG> i32 &civ_word(void *base, int civ)
{
    static i32 high[CIV_MORE];
    return civ < CIV_BASE || !big_game ? ((i32 *)base)[civ] : high[civ - CIV_BASE];
}

/* A sample of the power graph. */
int graph_row_of(const void *row);
struct GraphRow {
    signed char low[CIV_BASE];
    inline static signed char high[151][CIV_MORE];
    signed char &operator[](int civ) { return civ < CIV_BASE || !big_game ? ((signed char *)this)[civ] : high[graph_row_of(this)][civ - CIV_BASE]; }
};

#pragma pack(pop)

/* The game's tables for so many civilizations (8, or up to CIV_MAX: a big game). */
void civs_for_game(int count);

/* Whose a square is (-1 nobody's), and the civilization whose city has it in
   its radius (0 none): four and three bits in the square, a table beside in
   a big game. */
struct Tile;
#define CIV_NOBODY (big_game ? -1 : 0xf)     /* no owner, to tile_owner_put */
int tile_owner_of(const Tile *tile);
void tile_owner_put(Tile *tile, int civ);
int tile_radius_of(const Tile *tile);
void tile_radius_put(Tile *tile, int civ);
void tiles_unowned(void);

/* The tribes' colours: the rules' (1-7), each tribe its own in a big game;
   and the flags, portraits and colours 8-21, made from the first eight. */
void leader_color_read(int leader);
void civ_looks_load(void);

/* The number of rivals: more than seven civilizations a big game. */
void setup_big_game(int num_enemies);
int setup_big_choice(int num_enemies);
int big_game_asked(void);
struct CasualtyEntry &casualty_at(int civ, int i);      /* the losses, 300 for each civilization */
int civ_edge_color(int civ, int usual);
int big_game_offered(void);     /* whether the new game's dialogs offer it */
void big_probe(int);
void big_meet_probe(int);

/* A big game's saved parts: 1 after the header, 2 after the cities. */
#define SAVE_BIG 0x42           /* the version its files say */
int bigcivs_file(FILE *file, int part, int write);

/* A rank among the seven of a normal game (7 the strongest) in the running one. */
#define RANK(n) ((n) * (CIV_SLOTS - 1) / 7)
#endif
