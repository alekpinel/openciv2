// SOURCE src/game/bot.cpp hot_seat
// SOURCE src/game/bot.cpp bot_player
// SOURCE src/game/bot.cpp bot_note_seat
// SOURCE src/game/bot.cpp hot_seat_over
// SOURCE src/game/bot.cpp bot_destroyed
// A hot-seat game's bots (docs/BOTS.md): who is told that the game is over,
// and with which reason.  A civilization destroyed: its player alone, once,
// and it is a player no more; a victory or the retirement: every player left.
// Nothing here changes a single-player game.
#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <string>
#include <vector>
#define EXTERN_C extern "C"
static struct { int multiplayer, turn, year; } game;
static struct { unsigned char hotseat_human_players; } net;
static struct { int spaceship_winner_civ; } turn_flags;
static int bot_civ = -1, setup_seat, seat_of_civ[8], scores[8], bot_runs = 1;
struct Sent { int player; std::string text; };
static std::vector<Sent> sent;
static int score_of(int civ) { return scores[civ]; }
static int running_for(int) { return bot_runs; }
static void plat_log(const char *, ...) {}
static void put(std::string &o, const char *fmt, ...)
{
    char b[512];
    va_list a;
    va_start(a, fmt);
    vsnprintf(b, sizeof b, fmt, a);
    va_end(a);
    o += b;
}
static void send(const std::string &o) { sent.push_back({bot_civ, o}); }
#include "production.inc"

static bool said(size_t i, int player, const char *reason, bool won)
{
    std::string want = std::string("\"reason\":\"") + reason + "\",\"won\":" + (won ? "true" : "false");
    return i < sent.size() && sent[i].player == player && sent[i].text.find(want) != std::string::npos;
}

int main()
{
    // the seats, and whose turn it is
    game.multiplayer = 1;
    bot_note_seat(1, -1);
    assert(setup_seat == 1);
    bot_note_seat(1, 5);
    assert(seat_of_civ[5] == 1);
    bot_player(3);
    assert(bot_civ == 3);

    // civilizations 1, 3 and 5 are players; 5 destroyed in 3's turn
    net.hotseat_human_players = 1 << 1 | 1 << 3 | 1 << 5;
    scores[1] = 40, scores[3] = 90, scores[5] = 10, scores[2] = 500;    // (2: the computer's)
    bot_destroyed(5);
    assert(sent.size() == 1 && said(0, 5, "defeat", false));
    assert(net.hotseat_human_players == (1 << 1 | 1 << 3));
    assert(bot_civ == 3);                       // (still 3's turn)
    bot_destroyed(5);                           // once only
    bot_destroyed(2);                           // the computer's: nobody is told
    assert(sent.size() == 1);

    // the retirement: the best of the players left wins
    sent.clear();
    hot_seat_over(3, 5);
    assert(sent.size() == 2 && said(0, 1, "retired", false) && said(1, 3, "retired", true));

    // a player's spaceship: the others have lost; a rival's: all have
    sent.clear();
    turn_flags.spaceship_winner_civ = 1;
    hot_seat_over(1, 1);
    assert(sent.size() == 2 && said(0, 1, "spaceship", true) && said(1, 3, "lost", false));
    sent.clear();
    turn_flags.spaceship_winner_civ = 2;
    hot_seat_over(1, 2);
    assert(sent.size() == 2 && said(0, 1, "lost", false) && said(1, 3, "lost", false));

    // a single-player game: neither changes anything
    sent.clear();
    game.multiplayer = 0;
    bot_player(-1);
    assert(bot_civ == 3);
    bot_destroyed(3);
    assert(sent.empty() && net.hotseat_human_players == (1 << 1 | 1 << 3));

    // no bot in a hot-seat game: the same
    game.multiplayer = 1;
    bot_runs = 0;
    bot_destroyed(3);
    assert(sent.empty() && net.hotseat_human_players == (1 << 1 | 1 << 3));
    puts("bot hot seat ok");
    return 0;
}
