// SOURCE src/game/bot.cpp hot_seat
// SOURCE src/game/bot.cpp bot_player
// SOURCE src/game/bot.cpp bot_note_seat
// SOURCE src/game/bot.cpp objectives_tier
// SOURCE src/game/bot.cpp send_game_over
// SOURCE src/game/bot.cpp hot_seat_over
// SOURCE src/game/bot.cpp bot_destroyed
// SOURCE src/game/bot.cpp bot_game_over
// A hot-seat game's bots (docs/BOTS.md): who is told that the game is over,
// and with which reason.  A civilization destroyed: its player alone, once,
// and it is a player no more; a victory or the retirement: every player left.
// Nothing here changes a single-player game.  And with which result: retired,
// nobody has won; a scenario's objectives decide at its last turn.
#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#define EXTERN_C extern "C"
#define GAME_SCENARIO 0x40
#define CIV_SLOTS 8
static struct { int multiplayer, turn, year, game_flags; } game;
static struct { unsigned char flags[2]; int max_turns, objective_civ, victory_thresholds[1], marginal_victory_score,
    marginal_defeat_score, decisive_defeat_score; } scenario;
static struct { int objective_outcome, objective_civ_value, civ_objective_value; } civ_score;
static void log_standings() {}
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

static bool has(size_t i, const char *key, const char *value)
{
    return sent[i].text.find(std::string("\"") + key + "\":\"" + value + "\"") != std::string::npos;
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
    // a single-player game's end, and who has won it: nobody when retired, nor
    // when a rival's spaceship arrived
    game.multiplayer = 0;
    bot_runs = 1;
    struct { int reason; const char *kind; bool won; const char *outcome; } ends[] = {
        {1, "spaceship", true, "win"}, {2, "lost", false, "loss"}, {3, "conquest", true, "win"},
        {4, "defeat", false, "loss"}, {5, "retired", false, "unknown"}};
    for (auto &e : ends) {
        sent.clear();
        assert(bot_game_over(3, e.reason) == 1);
        assert(sent.size() == 1 && said(0, 3, e.kind, e.won) && has(0, "outcome", e.outcome) && !has(0, "tier", "draw"));
    }

    // a scenario's last turn: without objectives nobody has won; with them,
    // the tier, turned round for the others when one civilization's count
    game.game_flags = GAME_SCENARIO;
    game.turn = scenario.max_turns = 80;
    sent.clear();
    bot_game_over(3, 5);
    assert(said(0, 3, "deadline", false) && has(0, "outcome", "unknown"));
    scenario.flags[0] = 2;
    static const char *const tiers[5] = {"decisive_victory", "marginal_victory", "draw", "marginal_defeat", "decisive_defeat"};
    static const char *const outcomes[5] = {"win", "win", "draw", "loss", "loss"};
    for (int counts = 0; counts < 5; counts++)
        for (int t = 0; t < 5; t++) {
            int mine = counts && counts != 3 ? 4 - t : t;
            scenario.objective_civ = counts;
            civ_score.objective_outcome = t;
            sent.clear();
            bot_game_over(3, 5);
            assert(said(0, 3, "deadline", mine < 2) && has(0, "outcome", outcomes[mine]) && has(0, "tier", tiers[mine]));
        }
    // (a conquest there is a conquest)
    sent.clear();
    bot_game_over(3, 3);
    assert(said(0, 3, "conquest", true) && !has(0, "tier", tiers[4]));
    puts("bot hot seat ok");
    return 0;
}
