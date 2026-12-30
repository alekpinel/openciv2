// SOURCE src/game/bot.cpp hot_seat
// SOURCE src/game/bot.cpp bot_wanted
// SOURCE src/game/bot.cpp program_for_seat
// SOURCE src/game/bot.cpp bot_person_wanted
// SOURCE src/game/bot.cpp table
// SOURCE src/game/bot.cpp seat_of
// SOURCE src/game/bot.cpp between_turns
// SOURCE src/game/bot.cpp program_now
// SOURCE src/game/bot.cpp players_left
// SOURCE src/game/bot.cpp bot_at_table
// SOURCE src/game/bot.cpp send_all
// SOURCE src/game/bot.cpp bot_player
// SOURCE src/game/bot.cpp bot_note_seat
// SOURCE src/game/bot.cpp objectives_tier
// SOURCE src/game/bot.cpp send_game_over
// SOURCE src/game/bot.cpp hot_seat_over
// SOURCE src/game/bot.cpp bot_destroyed
// SOURCE src/game/bot.cpp bot_game_ending
// SOURCE src/game/bot.cpp bot_game_over
// A hot-seat game's bots (docs/BOTS.md): who is told that the game is over,
// and with which reason.  A civilization destroyed: its player alone, once,
// and it is a player no more; a victory or the retirement: every player left.
// Nothing here changes a single-player game.  And with which result: retired,
// nobody has won; a scenario's objectives decide at its last turn.  And a table
// of several programs and people: whose turn is whose, who sees what.
#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#define EXTERN_C extern "C"
#define GAME_SCENARIO 0x40
#define CIV_SLOTS 8
static struct { int multiplayer, turn, year, game_flags; unsigned human_players; } game;
static struct { unsigned char flags[2]; int max_turns, objective_civ, victory_thresholds[1], marginal_victory_score,
    marginal_defeat_score, decisive_defeat_score; } scenario;
static struct { int objective_outcome, objective_civ_value, civ_objective_value; } civ_score;
static void log_standings() {}
static struct { unsigned char hotseat_human_players; } net;
static struct { int spaceship_winner_civ; } turn_flags;
static int bot_civ = -1, setup_seat = -1, seat_of_civ[8], scores[8], bot_runs = 1, game_session_active = 1, in_setup;
static unsigned seats_known;
enum { BOT_OFF, BOT_RUNNING, BOT_GONE };
enum { SEATS = 7, SHARED = SEATS, PROGRAMS };
static int state[PROGRAMS];
static const char *bot_command = "bot";
static struct { const char *v[SEATS]; int count; } players;
static int __strcmpi(const char *a, const char *b) { return strcmp(a, b); }
static int start_setup() { return in_setup; }
static int ready(int i) { return i >= 0 && state[i] != BOT_GONE; }
struct Sent { int player; std::string text; int program; };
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
static int program_now(void);
static void send_to(int program, const std::string &o)
{
    if (program >= 0 && state[program] != BOT_GONE)
        sent.push_back({bot_civ, o, program});
}
static void send(const std::string &o) { send_to(program_now(), o); }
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
    bot_command = 0;
    bot_destroyed(3);
    assert(sent.empty() && net.hotseat_human_players == (1 << 1 | 1 << 3));
    // a single-player game's end, and who has won it: nobody when retired, nor
    // when a rival's spaceship arrived
    game.multiplayer = 0;
    bot_command = "bot";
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

    // a table of several: player 1 a program, 2 a person, 3 another program
    game.game_flags = 0;
    game.multiplayer = 1;
    bot_command = 0;
    players.v[0] = "one", players.v[1] = "human", players.v[2] = "three";
    players.count = 3;
    assert(bot_wanted() && bot_person_wanted());
    // the set-up: the game's questions the person's, each tribe its player's
    game_session_active = 0, in_setup = 1;
    bot_civ = -1;
    bot_note_seat(-1, -1);
    assert(program_now() == -1);
    bot_note_seat(0, -1);
    assert(program_now() == 0);
    bot_note_seat(0, 6);
    bot_note_seat(0, 5);                        // (gone back on: another tribe)
    bot_note_seat(1, -1);
    assert(program_now() == -1);
    bot_note_seat(1, 2);
    bot_note_seat(2, -1);
    assert(program_now() == 2);
    bot_note_seat(2, 6);
    assert(seat_of_civ[5] == 0 && seat_of_civ[2] == 1 && seat_of_civ[6] == 2);
    // (by the menus, without --hotseat: all of it a person's)
    in_setup = 0;
    assert(program_now() == -1);
    // no person: the game's questions the first program's
    in_setup = 1;
    players.v[1] = "two";
    bot_note_seat(-1, -1);
    assert(!bot_person_wanted() && program_now() == 0);
    players.v[1] = "human";

    // the turns
    game_session_active = 1, in_setup = 0;
    net.hotseat_human_players = 1 << 2 | 1 << 5 | 1 << 6;
    bot_player(5);
    assert(program_now() == 0 && !between_turns());
    bot_player(2);
    assert(program_now() == -1);
    bot_player(6);
    assert(program_now() == 2);
    assert(bot_at_table() && players_left(0) == 1 && players_left(1) == 2);
    // between two turns: every program told once
    bot_player(-1);
    sent.clear();
    send_all("x");
    assert(sent.size() == 2 && sent[0].program + sent[1].program == 2 && sent[0].player == -1);
    // a victory: each program told of its own player; the person's windows shown
    bot_player(5);
    bot_game_ending(3);
    assert(bot_civ == -1);
    sent.clear();
    assert(bot_game_over(5, 3) == 0);
    assert(sent.size() == 2 && sent[0].player == 5 && sent[0].program == 0 && sent[1].player == 6 && sent[1].program == 2);
    // a bot's own defeat: no windows; a person's: its own, no program told
    bot_player(5);
    bot_game_ending(4);
    assert(bot_civ == 5 && bot_game_over(5, 4) == 1);
    sent.clear();
    bot_player(2);
    assert(bot_game_over(2, 4) == 0 && sent.empty());
    // the person's civilization destroyed: only bots are left
    bot_destroyed(2);
    assert(sent.empty() && players_left(0) == 0 && players_left(1) == 2);
    // a program gone: its player is a person's again
    state[0] = BOT_GONE;
    assert(players_left(0) == 1 && players_left(1) == 1);
    state[0] = BOT_OFF;

    // a saved game loaded: the players in the civilizations' order
    seats_known = 0;
    net.hotseat_human_players = 1 << 3 | 1 << 4 | 1 << 7;
    assert(seat_of(7) == 2 && seat_of(3) == 0 && seat_of(4) == 1);
    // a player who joins later takes the next place
    net.hotseat_human_players |= 1 << 1;
    assert(seat_of(1) == 3 && seat_of(3) == 0 && program_for_seat(3) == -1);
    // CIV2_BOT plays the places not given
    bot_command = "bot";
    assert(program_for_seat(3) == SHARED && program_for_seat(1) == -1);
    puts("bot hot seat ok");
    return 0;
}
