// SOURCE src/auto/city_production.cpp city_process_production_caravan_dialog
// A Caravan built in a human's city: the dialog asking which goods it carries.
// Closed without a choice it returns -1; the original then took supplies[-1],
// the byte before the city's supplies, as the goods, and read their name out of
// the 16 commodity names.  Now the dialog is asked again, and only goods 0 to
// 15 are offered (a memory error of the original, docs/BUGS.md; from
// ymzuowei's fork, CIV2-B023).
#include <cassert>
#include <cstdio>
#include <cstring>
#include <vector>
#include "native.h"
#include "win32_types.h"
#include "civ2types.h"
typedef unsigned int uint;
typedef unsigned short ushort;
typedef unsigned char byte;
#include "civ2classes.h"
#include "enums.h"
static_assert(sizeof(void *) == 4, "run with a 32-bit compiler");

// The city: its supplies (goods 0 to 15; negative, a demand), and a byte
// before them that a read of supplies[-1] would take.
static struct {
    i16 x, y;
    i8 owner;
    char name[16];
    i8 before;
    i8 supplies[3];
} cities[1];
static struct { u8 counter; } units[1];
static struct { i32 zoom_requested; } city_calc;
static struct { i32 help_pressed; } dlg_input;
static struct { i32 string_ids[256]; } label_table;
static i32 commodity_names[16];
static char str_caravanbuilt[] = "CARAVANBUILT", str_caraconfirm[] = "CARACONFIRM",
            str_nofoodreport[] = "NOFOODREPORT";

static void mapviews_ensure_visible(int, int, int) {}
static void text_set_string_arg(int, const char *) {}
static int labels_read;
static int bad_label;
static void text_set_label_arg(int, i32 id)
{
    if (id < 100 || id > 115)
        bad_label = 1;          // (not one of the 16 names: read from outside the table)
}
static const char *label_string(i32 id)
{
    labels_read++;
    if (id != 0xc0 + 1000 && (id < 100 || id > 115))
        bad_label = 1;
    return "label";
}
static int popup_game(const char *) { return 0; }     // (the choice confirmed)
static void trade_commodity_cities_dialog(uptr, int) {}

// The dialog's answers, in turn; the options offered each time.
static std::vector<int> answers;
static size_t asked;
static std::vector<std::vector<int>> offered;
Dialog::Dialog(i32) { std::memset((void *)this, 0, sizeof *this); }
Dialog::~Dialog() {}
void Dialog::load_game_text(const char *) { offered.push_back({}); result_extra = 0; }
DialogOption *Dialog::add_option(const char *, int option_id, uint)
{
    offered.back().push_back(option_id);
    return 0;
}
i32 Dialog::show_modal(int) { return answers[asked++]; }

#include "production.inc"

int main()
{
    for (int i = 0; i < 16; i++)
        commodity_names[i] = 100 + i;
    label_table.string_ids[0xc0] = 0xc0 + 1000;
    cities[0].before = 77;                      // (not a commodity: supplies[-1])
    cities[0].supplies[0] = 3;                  // (goods 3: offered)
    cities[0].supplies[1] = 20;                 // (past the 16 names: not offered)
    cities[0].supplies[2] = -5;                 // (a demand: not offered)

    // Closed without a choice (-1), then goods 3 (slot 0).
    answers = {-1, 0};
    city_process_production_caravan_dialog(0, 1, 0);
    std::printf("asked %zu times; offered first time:", asked);
    for (int o : offered[0])
        std::printf(" %d", o);
    std::printf("; the caravan carries %d\n", units[0].counter);
    assert(asked == 2);                         // (asked again after -1)
    assert(offered[0] == std::vector<int>({0, 3}));   // (slot 0 and "no goods"; not 20, not -5)
    assert(units[0].counter == 3);
    assert(cities[0].supplies[0] == -3);        // (the city's goods taken, as the original)
    assert(cities[0].before == 77);
    assert(!bad_label);

    // A slot not offered (1: goods 20), then "no goods" (3).
    answers = {1, 3};
    asked = 0;
    offered.clear();
    city_process_production_caravan_dialog(0, 1, 0);
    assert(asked == 2);
    assert(units[0].counter == 0xff);
    assert(!bad_label);
    std::printf("a slot not offered: asked again; then no goods: counter %#x\n", units[0].counter);
    return 0;
}
