/*
 * (port) A game started without its menus (docs/BOTS.md, "Starting a
 * game"): CIV2_START=new (the command line's --new) answers the main menu
 * with Start a New Game, CIV2_START=load:FILE (--load=FILE) with Load a
 * Game and its file dialog with FILE, CIV2_START=hotseat (--hotseat) with
 * Multiplayer Game, Hot Seat and Begin a New Hot Seat Game,
 * CIV2_START=scenario:CIV:FILE (--scenario=CIV:FILE) with Begin Scenario,
 * FILE played as civilization CIV (1 to 7); every question until the game has
 * begun then takes its default answer, as Enter would.  For a bot, or a
 * game to start straight away.
 */
#include <stdlib.h>
#include <string.h>
#include "game.h"

/* (read as the program starts: see bot.cpp's bot_command) */
static const char *const start_env = getenv("CIV2_START");
static int menu_done;
static int defaults;                    /* the questions take their defaults */
static char load_file[260];
static int hotseat_menus;               /* the menus left before a hot-seat game's set-up */
static int start_game_was_played;      /* (a game began) */

/* The civilization asked for in a scenario, until the game has begun; else 0. */
EXTERN_C int start_scenario_civ(void)
{
    if (!defaults || !start_env || strncmp(start_env, "scenario:", 9))
        return 0;
    return start_env[9] - '0';
}

EXTERN_C int start_main_menu_choice(void)
{
    if (menu_done && start_env && *start_env && bot_wanted() && !bot_person_wanted() && start_game_was_played) {
        plat_log("start: the bot's game has ended\n");
        exit(0);                        /* (the bot told: "end") */
    }
    bot_new_game();
    if (menu_done) {
        /* (the menu again: the game did not start; the player chooses) */
        if (defaults)
            plat_log("start: CIV2_START=%s: the game did not start\n", start_env);
        defaults = 0;
        return -1;
    }
    menu_done = 1;
    if (!start_env || !*start_env)
        return -1;
    if (!strcmp(start_env, "new")) {
        defaults = 1;
        return 0;                       /* Start a New Game */
    }
    if (!strcmp(start_env, "hotseat")) {
        defaults = 1;
        hotseat_menus = 2;
        return 5;                       /* Multiplayer Game */
    }
    if (!strncmp(start_env, "map:", 4) && start_env[4]) {
        snprintf(load_file, sizeof load_file, "%s", start_env + 4);
        defaults = 1;
        return 1;                       /* Play a Premade World */
    }
    if (!strncmp(start_env, "load:", 5) && start_env[5]) {
        snprintf(load_file, sizeof load_file, "%s", start_env + 5);
        defaults = 1;
        return 4;                       /* Load a Game */
    }
    if (!strncmp(start_env, "scenario:", 9) && start_env[9] >= '1' && start_env[9] <= '7' && start_env[10] == ':' &&
        start_env[11]) {
        snprintf(load_file, sizeof load_file, "%s", start_env + 11);
        defaults = 1;
        return 3;                       /* Begin Scenario */
    }
    plat_log("start: CIV2_START=%s: neither new, hotseat, map:FILE, scenario:CIV:FILE nor load:FILE\n", start_env);
    return -1;
}

EXTERN_C int start_file_dialog(char *out, int size)
{
    const char *f = load_file;
    if (!f[0])
        return 0;
    /* a path as the dialog gives it, the game's folder before a relative
       one (the game takes the folder up to the last backslash) */
    if (f[0] == '/' || f[0] == '\\' || (f[0] && f[1] == ':'))
        snprintf(out, (size_t)size, "%s", f);
    else
        snprintf(out, (size_t)size, "%s\\%s", (const char *)game_dirs.home, f);
    for (char *p = out; *p; p++)
        if (*p == '/' && p != out)
            *p = '\\';
    load_file[0] = 0;
    return 1;
}

EXTERN_C int start_setup(void)
{
    return defaults && !game_session_active && start_env &&
           (!strcmp(start_env, "new") || !strcmp(start_env, "hotseat") || !strncmp(start_env, "map:", 4));
}

EXTERN_C int start_dialog(struct Dialog *d, char *out_text)
{
    if (!defaults)
        return 0;
    if (start_setup() && hotseat_menus) {
        hotseat_menus--;
        d->result_extra = 0;
        d->result_id = 0;               /* Hot Seat, then Begin a New Hot Seat Game */
        return 1;
    }
    if (start_setup() && bot_wanted())
        return 0;                       /* (a new game's set-up: the bot's questions) */
    if (game_session_active) {
        start_game_was_played = 1;
        defaults = 0;                   /* (begun: the player's, or the bot's) */
        return 0;
    }
    d->result_extra = 0;
    d->result_id = d->selected_option ? (u32)d->selected_option->id : 0;
    if (out_text && d->edit_field_list && d->edit_field_list->buffer && d->edit_field_list->buffer != out_text)
        snprintf(out_text, 256, "%s", d->edit_field_list->buffer);
    return 1;
}
