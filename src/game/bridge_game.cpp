/*
 * (port) The bot bridge's game side (src/platform/bridge.c): the state as
 * JSON, from the player's civilization's side, with what the game waits
 * for; and the choices of the open dialog, made as a double click on an
 * option or a click on a button makes them.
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

void put_dialog(Json *j, Dialog *d)
{
    const DialogLine *line;
    const DialogOption *option;
    const DialogEditField *field;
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
    if (c >= 0 && c < 8) {
        put_civ(&j, c);
        put_text(&j, ",\"units\":");
        put_units(&j, c);
        put_text(&j, ",\"cities\":");
        put_cities(&j, c);
    } else
        put_text(&j, "null,\"units\":[],\"cities\":[]");
    put(&j, "}", 1);
    return j.buf;
}

/* The open dialog's option at index chosen (a double click on it); NULL or why not. */
EXTERN_C const char *bridge_choose(int index)
{
    Dialog *d = open_dialog();
    DialogOption *o;
    if (!d)
        return "no dialog";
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
