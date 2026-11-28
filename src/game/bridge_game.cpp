/*
 * (port) The bot bridge's game side (src/platform/bridge.c): the state as
 * JSON, from the player's civilization's side, with what the game waits
 * for and every civilization's names; the game's memory blocks, raw, in the
 * original's layout (civ2types.h); and the choices of the open dialog, made
 * as a double click on an option or a picture or a click on a button makes
 * them.
 */
#include <stdarg.h>
#include "auto_common.h"
#include "bridge.h"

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

void put_text(Json *j, const char *s)
{
    put(j, s, (int)strlen(s));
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

/* The dialog being run, if the game waits on it. */
Dialog *open_dialog(void)
{
    Dialog *d = dialog_state.active;
    if (!d || bridge_wait_kind() != BRIDGE_WAIT_MODAL)
        return NULL;
    if (!(d->style_flags & 0x20) || (d->style_flags & 0x408))
        return NULL;
    return d;
}

const char *dialog_kind(const Dialog *d)
{
    if (d->style_flags & 0x1000)
        return "list";
    if (d->style_flags & 4)
        return "checkbox";
    return d->option_count ? "radio" : "message";
}

int button_count(const Dialog *d)
{
    int n = (int)(d->std_button_count + d->extra_button_count);
    return n < 9 ? n : 9;
}

const char *button_label(const Dialog *d, int i)
{
    if (i < (int)d->std_button_count) {
        u32 kind = d->buttons[i].kind;
        return kind < 4 ? (const char *)dlg_style.button_labels[kind] : "";
    }
    i -= (int)d->std_button_count;
    return i < 6 ? d->extra_button_labels[i] : "";
}

/* The index of the option selected (radio: its button; list: its row); -1 none. */
int selected_index(Dialog *d)
{
    const DialogOption *o;
    int i;
    if (!(d->style_flags & 0x1004) && d->radio_group)
        return (int)((RadioGroup *)d->radio_group)->get_selected();
    for (o = d->option_list, i = 0; o; o = o->next, i++)
        if (o == d->selected_option)
            return i;
    return -1;
}

/* The dialog's pictures if they are to choose from (a unit among a tile's), else NULL. */
DialogSprite *choosable_sprites(const Dialog *d)
{
    return (d->style_flags & 0x20000) ? d->sprite_list : NULL;
}

void put_dialog(Json *j, Dialog *d)
{
    const DialogLine *line;
    const DialogOption *option;
    const DialogEditField *field;
    const DialogSprite *sprite;
    int i, selected = selected_index(d);
    put_text(j, "{\"title\":");
    put_string(j, (const char *)d->title_text);
    putf(j, ",\"kind\":\"%s\",\"lines\":[", dialog_kind(d));
    for (line = d->line_list, i = 0; line; line = line->next, i++) {
        put_text(j, i ? "," : "");
        put_string(j, line->text);
    }
    put_text(j, "],\"options\":[");
    for (option = d->option_list, i = 0; option; option = option->next, i++) {
        putf(j, "%s{\"index\":%d,\"id\":%d,\"text\":", i ? "," : "", i, (int)option->id);
        put_string(j, option->text);
        putf(j, ",\"disabled\":%s,\"checked\":%s,\"selected\":%s}", (option->flags & 1) ? "true" : "false",
             (option->flags & 4) ? "true" : "false", i == selected ? "true" : "false");
    }
    put_text(j, "],\"buttons\":[");
    for (i = 0; i < button_count(d); i++) {
        put_text(j, i ? "," : "");
        put_string(j, button_label(d, i));
    }
    put_text(j, "],\"sprites\":[");
    for (sprite = choosable_sprites(d), i = 0; sprite; sprite = sprite->next, i++) {
        putf(j, "%s{\"index\":%d,\"id\":%d,\"text\":", i ? "," : "", i, (int)sprite->id);
        put_string(j, sprite->label);
        putf(j, ",\"selected\":%s}", sprite == d->selected_sprite ? "true" : "false");
    }
    put_text(j, "],\"edit_fields\":[");
    for (field = d->edit_field_list, i = 0; field; field = field->next, i++) {
        putf(j, "%s{\"label\":", i ? "," : "");
        put_string(j, field->label);
        put_text(j, ",\"initial_text\":");
        put_string(j, field->buffer);
        put_text(j, "}");
    }
    put_text(j, "]}");
}

/* What the game waits for: the map's orders, a dialog, the city window, another window, or nothing yet. */
void put_input(Json *j)
{
    int kind = bridge_wait_kind();
    Dialog *d = open_dialog();
    int city = city_wnd.closed == 0 ? ((CityWindow *)((i8 *)&city_wnd.window))->get_city() : -1;
    putf(j, "{\"ready\":%s,\"kind\":", kind ? "true" : "false");
    if (d) {
        put_text(j, "\"dialog\",\"dialog\":");
        put_dialog(j, d);
    } else if (kind == BRIDGE_WAIT_MAP)
        putf(j, "\"map\",\"active_unit\":%d", game.active_unit);
    else if (kind == BRIDGE_WAIT_CITY)
        put_text(j, "\"city\"");
    else
        put_text(j, kind ? "\"window\"" : "\"none\"");
    putf(j, ",\"city_window\":%d}", city);
}

DialogOption *option_at(Dialog *d, int index)
{
    DialogOption *o = d->option_list;
    while (o && index-- > 0)
        o = o->next;
    return o;
}

}  // namespace

/* The state as JSON (malloc'd; the caller frees it). */
EXTERN_C char *bridge_state_json(void)
{
    Json j = {NULL, 0, 0};
    int c = game.player_civ;
    put_text(&j, "{\"ok\":true,\"input\":");
    put_input(&j);
    putf(&j, ",\"turn\":%d,\"year\":%d,\"player_civ\":%d,\"turn_civ\":%d,"
             "\"player_turn_active\":%s,\"active_unit\":%d,\"civs_alive\":%u,"
             "\"map\":{\"width\":%d,\"height\":%d,\"flat\":%s},\"civ\":",
         game.turn, game.year, c, game.turn_civ, player_turn_active ? "true" : "false", game.active_unit,
         (unsigned)game.civs_alive, map.width, map.height, map.flat ? "true" : "false");
    if (c >= 0 && c < 8)
        put_civ(&j, c);
    else
        put_text(&j, "null");
    put_text(&j, ",\"civs\":[");
    for (int i = 0; i < 8; i++) {
        putf(&j, "%s{\"id\":%d,\"name\":", i ? "," : "", i);
        put_string(&j, civ_name_plural(i));
        put_text(&j, ",\"adjective\":");
        put_string(&j, (const char *)(iptr)civ_adjective(i));
        put_text(&j, ",\"leader\":");
        put_string(&j, civ_leader_name(i));
        put_text(&j, "}");
    }
    put(&j, "]}", 2);
    return j.buf;
}

/* The memory block named block (game, civs, map, tiles, known, units, cities, view, city_clickmap,
   taxrate) in the original's layout: its start, and its size in *size; NULL if there is none.
   known: civilization civ's layer.  taxrate: the tax rate dialog, while it is open. */
EXTERN_C const void *bridge_memory(const char *block, int civ, int *size)
{
    *size = 0;
    if (!strcmp(block, "game")) {
        *size = (int)sizeof(GameState);
        return &game;
    }
    if (!strcmp(block, "civs")) {
        *size = 8 * (int)sizeof(Civ);
        return civs;
    }
    if (!strcmp(block, "taxrate")) {
        if (!taxrate_wnd.active || !taxrate_wnd.dlg)
            return NULL;
        *size = (int)sizeof(TaxRateDialog);
        return taxrate_wnd.dlg;
    }
    if (!strcmp(block, "units")) {
        *size = game.num_units * (int)sizeof(Unit);
        return units;
    }
    if (!strcmp(block, "cities")) {
        *size = game.num_cities * (int)sizeof(City);
        return cities;
    }
    if (!strcmp(block, "map")) {
        *size = (int)sizeof map;
        return &map;
    }
    if (!strcmp(block, "view")) {
        *size = (int)sizeof(MapView);
        return &map_views_block.map_view_recs[0];
    }
    if (!strcmp(block, "city_clickmap")) {
        *size = (int)sizeof(ClickMap);
        return &city_wnd.clickmap;
    }
    if (!map_data.allocated || map.area <= 0)
        return NULL;
    if (!strcmp(block, "tiles")) {
        *size = map.area * (int)sizeof(Tile);
        return map_data.tiles;
    }
    if (!strcmp(block, "known") && civ >= 1 && civ < 8) {
        *size = map.area;
        return map_data.known[civ];
    }
    return NULL;
}

/* The open dialog's option at index chosen (a double click on it), or its picture at index if it has
   pictures to choose from and no options; NULL or why not. */
EXTERN_C const char *bridge_choose(int index)
{
    Dialog *d = open_dialog();
    DialogOption *o;
    DialogSprite *sprite;
    int i;
    if (!d)
        return "no dialog";
    if (!d->option_list && choosable_sprites(d)) {
        for (sprite = choosable_sprites(d), i = 0; sprite && i < index; sprite = sprite->next, i++)
            ;
        if (index < 0 || !sprite)
            return "no such picture";
        dialog_on_sprite_click(300 + index);
        if (open_dialog() == d)
            dialog_sprite_on_dblclick();
        return NULL;
    }
    if (!(o = option_at(d, index)))
        return "no such option";
    if (o->flags & 1)
        return "option disabled";
    if (d->style_flags & 4)
        return "checkbox dialogs take keys";
    if (d->style_flags & 0x1000) {
        if (d->style_flags & 0x40000)
            return "this list takes keys";
        d->selected_option = o;
        dialog_listbox_on_dblclick();
    } else
        dialog_radio_on_dblclick(0, index);
    return NULL;
}

/* The open dialog's button at index clicked; NULL or why not. */
EXTERN_C const char *bridge_button(int index)
{
    Dialog *d = open_dialog();
    if (!d)
        return "no dialog";
    if (index < 0 || index >= button_count(d))
        return "no such button";
    dialog_on_button_click(100 + index);
    return NULL;
}
