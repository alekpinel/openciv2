/*
 * Bridge for bots (civ2-mcp): a TCP server on CIV2_BRIDGE_PORT that takes
 * one JSON request per line and answers each with one JSON line.  Polled
 * from the idle loop (plat_idle); input goes through the replay's input
 * path, so the game handles it as a player's.  Only loopback peers are
 * kept, one at a time.
 *
 *   {"cmd":"ping"}
 *   {"cmd":"get_state"}                      the state (src/game/bridge_game.cpp)
 *   {"cmd":"key","keys":"KP_8 shift+F1"}     keys as the replay's `key`
 *   {"cmd":"type","text":"Rome"}             text as the replay's `type`
 *   {"cmd":"click","x":X,"y":Y,"button":B,"hold":"shift"}
 *                                            B 1 left, 2 middle, 3 right; hold: keys held down meanwhile
 *   {"cmd":"choose","option":N}              the open dialog's option N (0-based)
 *   {"cmd":"button","button":N}              the open dialog's button N (0-based)
 *   {"cmd":"wait"}                           nothing; answered as input is
 *   {"cmd":"file","name":"NAME"}             the next file dialog answered with NAME in the game folder
 *   {"cmd":"shot","name":"NAME"}             NAME.bmp in CIV2_SHOT_DIR, as the replay's `shot`
 *   {"cmd":"windows"}                        the windows and their controls, through the window API only
 *   {"cmd":"memory","block":"B","civ":C}     memory block B (game, civs, map, tiles, known, units, cities, view,
 *                                            city_clickmap, taxrate), raw, as base64;
 *                                            known: civilization C's layer; taxrate: the open tax rate dialog
 *
 * Input requests are answered once the input has been delivered and the
 * game waits for input again (src/include/bridge.h), with "ready": true, or
 * after "timeout_ms" of real time (default 60000) with "ready": false.
 *
 *   CIV2_BRIDGE_PORT=N     enables the bridge
 *   CIV2_BRIDGE_WINDOW=1   normal play with a window on the real clock;
 *                          otherwise headless on the virtual clock
 */
#include "plat.h"
#include "../host/host.h"
#include "../include/bridge.h"

#define LOOPBACK 0x7f000001u
#define STEP_US (50 * 1000)
#define SETTLE_US (100 * 1000)
#define GRACE_US (250 * 1000)
#define DEFAULT_TIMEOUT_MS 60000
#define MAX_STEPS 256
#define MAX_WAITS 32
#define LINE_MAX 4096

char *bridge_state_json(void);
const char *bridge_choose(int index);
const char *bridge_button(int index);
const void *bridge_memory(const char *block, int civ, int *size);
void replay_key(const char *combo, int up);
void replay_type(const char *text);
void replay_click(int x, int y, int button);
void replay_shot(const char *name);

enum { STEP_KEYDOWN, STEP_KEYUP, STEP_TYPE, STEP_CLICK };
/* AWAIT_INPUT: an input request's answer; AWAIT_WAIT_POINT: a request that
   needs the game at a wait (get_state, choose, button), asked elsewhere, run
   at the next wait or after GRACE_US of game time. */
enum { AWAIT_NONE, AWAIT_INPUT, AWAIT_WAIT_POINT };

typedef struct Step {
    int kind;
    char text[256];
    int x, y, button;
} Step;

typedef struct Wait {
    int kind;
    int depth;          /* plat_send_depth() at the wait */
} Wait;

typedef struct Bridge {
    int listener;
    int client;
    char in[LINE_MAX];
    int in_len;
    char *out;
    int out_len, out_cap;
    Step steps[MAX_STEPS];
    int step_count, step_pos;
    int awaiting;                   /* AWAIT_*: a request waits for the game to wait for input */
    char deferred[LINE_MAX];        /* AWAIT_WAIT_POINT's request */
    unsigned long long next_us;     /* virtual clock: next step, or the earliest answer */
    uint64_t deadline_us;           /* real clock: the answer given anyway */
    Wait waits[MAX_WAITS];
    int wait_count;                 /* may exceed MAX_WAITS: those are not kept */
    int idle_count;
} Bridge;

static Bridge *bridge;

int plat_bridge_requested(void)
{
    const char *p = getenv("CIV2_BRIDGE_PORT");
    return p && atoi(p) > 0;
}

int plat_bridge_headless(void)
{
    const char *w = getenv("CIV2_BRIDGE_WINDOW");
    return plat_bridge_requested() && !(w && *w && strcmp(w, "0"));
}

void bridge_init(void)
{
    int port, s;
    if (!plat_bridge_requested())
        return;
    port = atoi(getenv("CIV2_BRIDGE_PORT"));
    s = host_net_tcp_open(port);
    if (s < 0 || host_net_tcp_listen(s, 1) != 0) {
        plat_log("bridge: cannot listen on port %d\n", port);
        if (s >= 0)
            host_net_close(s);
        return;
    }
    bridge = calloc(1, sizeof *bridge);
    bridge->listener = s;
    bridge->client = -1;
    plat_log("bridge: listening on port %d\n", port);
}

/* ---- the game's waits for input ---- */

void bridge_wait_enter(int kind)
{
    if (!bridge)
        return;
    if (bridge->wait_count < MAX_WAITS) {
        bridge->waits[bridge->wait_count].kind = kind;
        bridge->waits[bridge->wait_count].depth = plat_send_depth();
    }
    bridge->wait_count++;
}

void bridge_wait_leave(void)
{
    if (bridge && bridge->wait_count > 0)
        bridge->wait_count--;
}

int bridge_wait_kind(void)
{
    const Wait *w;
    if (!bridge || bridge->wait_count < 1 || bridge->wait_count > MAX_WAITS)
        return BRIDGE_WAIT_NONE;
    w = &bridge->waits[bridge->wait_count - 1];
    return w->depth == plat_send_depth() ? w->kind : BRIDGE_WAIT_NONE;
}

/* ---- requests ---- */

static void out_append(const char *p, int n)
{
    if (bridge->out_len + n > bridge->out_cap) {
        bridge->out_cap = (bridge->out_len + n) * 2;
        bridge->out = realloc(bridge->out, (size_t)bridge->out_cap);
    }
    memcpy(bridge->out + bridge->out_len, p, (size_t)n);
    bridge->out_len += n;
}

static void reply(const char *json)
{
    out_append(json, (int)strlen(json));
    out_append("\n", 1);
}

static void reply_error(const char *message)
{
    char buf[256];
    snprintf(buf, sizeof buf, "{\"ok\":false,\"error\":\"%s\"}", message);
    reply(buf);
}

static void put_utf8(char **o, const char *end, unsigned c)
{
    char b[4];
    int n = 0, i;
    if (c < 0x80)
        b[n++] = (char)c;
    else if (c < 0x800) {
        b[n++] = (char)(0xc0 | c >> 6);
        b[n++] = (char)(0x80 | (c & 0x3f));
    } else {
        b[n++] = (char)(0xe0 | c >> 12);
        b[n++] = (char)(0x80 | ((c >> 6) & 0x3f));
        b[n++] = (char)(0x80 | (c & 0x3f));
    }
    for (i = 0; i < n && *o < end; i++)
        *(*o)++ = b[i];
}

/* Where the value of "key" begins in a flat JSON object; NULL if absent. */
static const char *json_value(const char *line, const char *key)
{
    char pat[64];
    const char *p = line;
    snprintf(pat, sizeof pat, "\"%s\"", key);
    while ((p = strstr(p, pat))) {
        p += strlen(pat);
        while (*p == ' ')
            p++;
        if (*p == ':') {
            p++;
            while (*p == ' ')
                p++;
            return p;
        }
    }
    return NULL;
}

/* The value of "key", a string, in a flat JSON object, as UTF-8; 0 if absent. */
static int json_string(const char *line, const char *key, char *out, int size)
{
    char *o = out, *end = out + size - 1;
    const char *p = json_value(line, key);
    if (!p || *p++ != '"')
        return 0;
    for (; *p && *p != '"'; p++) {
        if (*p != '\\') {
            if (o < end)
                *o++ = *p;
            continue;
        }
        switch (*++p) {
        case 'n': put_utf8(&o, end, '\n'); break;
        case 't': put_utf8(&o, end, '\t'); break;
        case 'u': {
            unsigned c = 0;
            int i;
            for (i = 0; i < 4 && isxdigit((unsigned char)p[1]); i++, p++)
                c = c * 16 + (unsigned)(isdigit((unsigned char)p[1]) ? p[1] - '0' : (tolower(p[1]) - 'a' + 10));
            put_utf8(&o, end, c);
            break;
        }
        case 0: p--; break;
        default: put_utf8(&o, end, (unsigned char)*p); break;
        }
    }
    *o = 0;
    return *p == '"';
}

/* The value of "key", an integer, in a flat JSON object; fallback if absent. */
static int json_int(const char *line, const char *key, int fallback)
{
    const char *p = json_value(line, key);
    return p && (*p == '-' || (*p >= '0' && *p <= '9')) ? atoi(p) : fallback;
}

static void add_step(int kind, const char *text, int x, int y, int button)
{
    Step *s;
    if (bridge->step_count == MAX_STEPS)
        return;
    s = &bridge->steps[bridge->step_count++];
    s->kind = kind;
    snprintf(s->text, sizeof s->text, "%s", text ? text : "");
    s->x = x;
    s->y = y;
    s->button = button;
}

/* The answer waits until the steps are delivered and the game waits for input. */
static void await_game(const char *line)
{
    int timeout = json_int(line, "timeout_ms", DEFAULT_TIMEOUT_MS);
    bridge->awaiting = AWAIT_INPUT;
    bridge->next_us = vclock_us + SETTLE_US;
    bridge->deadline_us = host_time_us() + (uint64_t)(timeout > 0 ? timeout : 0) * 1000;
}

static void reply_state(void)
{
    char *state = bridge_state_json();
    reply(state);
    free(state);
}

/* ---- the windows, as the window API shows them to any program ---- */

#define MAX_WINDOW_DEPTH 4

static void out_str(const char *s)
{
    out_append(s, (int)strlen(s));
}

static void out_text(const char *text)
{
    char buf[8];
    const unsigned char *p;
    out_str("\"");
    for (p = (const unsigned char *)text; *p; p++) {
        if (*p == '"' || *p == '\\') {
            buf[0] = '\\';
            buf[1] = (char)*p;
            out_append(buf, 2);
        } else if (*p < 0x20 || *p >= 0x80) {
            snprintf(buf, sizeof buf, "\\u%04x", *p);
            out_str(buf);
        } else {
            out_append((const char *)p, 1);
        }
    }
    out_str("\"");
}

/* Memory block block (bridge_memory) as base64. */
static void reply_memory(const char *block, int civ)
{
    static const char digits[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    int size, i;
    const unsigned char *p = bridge_memory(block, civ, &size);
    if (!p) {
        reply_error("no such memory block");
        return;
    }
    out_str("{\"ok\":true,\"data\":\"");
    for (i = 0; i < size; i += 3) {
        unsigned v = (unsigned)p[i] << 16 | (i + 1 < size ? (unsigned)p[i + 1] << 8 : 0) |
                     (i + 2 < size ? p[i + 2] : 0);
        char quad[4] = {digits[v >> 18], digits[(v >> 12) & 63],
                        i + 1 < size ? digits[(v >> 6) & 63] : '=', i + 2 < size ? digits[v & 63] : '='};
        out_append(quad, 4);
    }
    out_str("\"}\n");
}

/* first and its next siblings, visible ones only, with their children. */
static void out_windows(HWND first, int depth)
{
    char text[256], cls[64], buf[128];
    RECT r;
    HWND h;
    int n = 0;
    out_str("[");
    for (h = first; h; h = GetWindow(h, GW_HWNDNEXT)) {
        if (!IsWindowVisible(h))
            continue;
        if (GetWindowTextA(h, text, sizeof text) <= 0)
            text[0] = '\0';
        if (GetClassNameA(h, cls, sizeof cls) <= 0)
            cls[0] = '\0';
        GetWindowRect(h, &r);
        out_str(n++ ? ",{\"title\":" : "{\"title\":");
        out_text(text);
        out_str(",\"class\":");
        out_text(cls);
        snprintf(buf, sizeof buf, ",\"rect\":[%ld,%ld,%ld,%ld],\"enabled\":%s,\"children\":",
                 (long)r.left, (long)r.top, (long)r.right, (long)r.bottom, IsWindowEnabled(h) ? "true" : "false");
        out_str(buf);
        if (depth < MAX_WINDOW_DEPTH)
            out_windows(GetWindow(h, GW_CHILD), depth + 1);
        else
            out_str("[]");
        out_str("}");
    }
    out_str("]");
}

static void reply_windows(void)
{
    out_str("{\"ok\":true,\"windows\":");
    out_windows(FindWindowA(NULL, NULL), 0);
    out_str("}\n");
}

/* may_defer: a request that needs the game at a wait may wait for one. */
static void handle_request(const char *line, int may_defer)
{
    char cmd[32], arg[1024];
    const char *err;
    bridge->step_count = bridge->step_pos = 0;
    if (!json_string(line, "cmd", cmd, sizeof cmd)) {
        reply_error("no cmd");
    } else if (may_defer && bridge_wait_kind() == BRIDGE_WAIT_NONE &&
               (!strcmp(cmd, "get_state") || !strcmp(cmd, "choose") || !strcmp(cmd, "button"))) {
        snprintf(bridge->deferred, sizeof bridge->deferred, "%s", line);
        bridge->awaiting = AWAIT_WAIT_POINT;
        bridge->next_us = vclock_us + GRACE_US;
    } else if (!strcmp(cmd, "ping")) {
        reply("{\"ok\":true}");
    } else if (!strcmp(cmd, "get_state")) {
        reply_state();
    } else if (!strcmp(cmd, "windows")) {
        reply_windows();
    } else if (!strcmp(cmd, "memory")) {
        if (!json_string(line, "block", arg, sizeof arg)) {
            reply_error("no block");
            return;
        }
        reply_memory(arg, json_int(line, "civ", -1));
    } else if (!strcmp(cmd, "key")) {
        char *save = NULL, *k;
        if (!json_string(line, "keys", arg, sizeof arg)) {
            reply_error("no keys");
            return;
        }
        for (k = strtok_r(arg, " \t", &save); k; k = strtok_r(NULL, " \t", &save)) {
            add_step(STEP_KEYDOWN, k, 0, 0, 0);
            add_step(STEP_KEYUP, k, 0, 0, 0);
        }
        await_game(line);
    } else if (!strcmp(cmd, "type")) {
        if (!json_string(line, "text", arg, sizeof arg)) {
            reply_error("no text");
            return;
        }
        add_step(STEP_TYPE, arg, 0, 0, 0);
        await_game(line);
    } else if (!strcmp(cmd, "click")) {
        char *save = NULL, *k;
        int held = json_string(line, "hold", arg, sizeof arg);
        if (held)
            for (k = strtok_r(arg, " \t", &save); k; k = strtok_r(NULL, " \t", &save))
                add_step(STEP_KEYDOWN, k, 0, 0, 0);
        add_step(STEP_CLICK, NULL, json_int(line, "x", 0), json_int(line, "y", 0), json_int(line, "button", 1));
        if (held && json_string(line, "hold", arg, sizeof arg))
            for (k = strtok_r(arg, " \t", &save); k; k = strtok_r(NULL, " \t", &save))
                add_step(STEP_KEYUP, k, 0, 0, 0);
        await_game(line);
    } else if (!strcmp(cmd, "choose") || !strcmp(cmd, "button")) {
        err = cmd[0] == 'c' ? bridge_choose(json_int(line, "option", -1)) : bridge_button(json_int(line, "button", -1));
        if (err)
            reply_error(err);
        else
            await_game(line);
    } else if (!strcmp(cmd, "wait")) {
        await_game(line);
    } else if (!strcmp(cmd, "file")) {
        if (!json_string(line, "name", arg, sizeof arg) || strpbrk(arg, "/\\:") || !arg[0]) {
            reply_error("no valid name");
            return;
        }
        replay_set_file(arg);
        reply("{\"ok\":true}");
    } else if (!strcmp(cmd, "shot")) {
        if (!json_string(line, "name", arg, sizeof arg) || strpbrk(arg, "/\\:") || !arg[0]) {
            reply_error("no valid name");
            return;
        }
        replay_shot(arg);
        reply("{\"ok\":true}");
    } else {
        reply_error("unknown cmd");
    }
}

static void drop_client(void)
{
    host_net_close(bridge->client);
    bridge->client = -1;
    bridge->in_len = bridge->out_len = 0;
    bridge->step_count = bridge->step_pos = 0;
    bridge->awaiting = AWAIT_NONE;
    plat_log("bridge: client gone\n");
}

static void accept_client(void)
{
    uint32_t ip = 0;
    int c = host_net_tcp_accept(bridge->listener, &ip);
    if (c < 0)
        return;
    if (ip != LOOPBACK || bridge->client >= 0) {
        host_net_close(c);
        return;
    }
    bridge->client = c;
    plat_log("bridge: client connected\n");
}

/* Delivers the next due step; answers once all are done and the game waits for input. */
static void run_awaited(void)
{
    if (bridge->awaiting == AWAIT_WAIT_POINT) {
        if (bridge_wait_kind() != BRIDGE_WAIT_NONE || vclock_us >= bridge->next_us) {
            bridge->awaiting = AWAIT_NONE;
            handle_request(bridge->deferred, 0);
        }
        return;
    }
    if (vclock_us < bridge->next_us)
        return;
    if (bridge->step_pos < bridge->step_count) {
        Step *s = &bridge->steps[bridge->step_pos++];
        if (s->kind == STEP_CLICK)
            replay_click(s->x, s->y, s->button);
        else if (s->kind == STEP_TYPE)
            replay_type(s->text);
        else
            replay_key(s->text, s->kind == STEP_KEYUP);
        bridge->next_us = vclock_us + (bridge->step_pos < bridge->step_count ? STEP_US : SETTLE_US);
        return;
    }
    if (bridge_wait_kind() != BRIDGE_WAIT_NONE || host_time_us() >= bridge->deadline_us) {
        if (bridge_wait_kind() == BRIDGE_WAIT_NONE) {
            int i;
            plat_log("bridge: timed out at depth %d, waits", plat_send_depth());
            for (i = 0; i < bridge->wait_count && i < MAX_WAITS; i++)
                plat_log(" %d@%d", bridge->waits[i].kind, bridge->waits[i].depth);
            plat_log("\n");
        }
        bridge->awaiting = AWAIT_NONE;
        reply(bridge_wait_kind() != BRIDGE_WAIT_NONE ? "{\"ok\":true,\"ready\":true}" : "{\"ok\":true,\"ready\":false}");
    }
}

static void read_requests(void)
{
    char *nl;
    int r = host_net_tcp_recv(bridge->client, bridge->in + bridge->in_len,
                              LINE_MAX - 1 - bridge->in_len);
    if (r == 0 || r == -2) {
        drop_client();
        return;
    }
    if (r > 0)
        bridge->in_len += r;
    while (!bridge->awaiting && (nl = memchr(bridge->in, '\n', (size_t)bridge->in_len))) {
        int n = (int)(nl - bridge->in) + 1;
        *nl = 0;
        handle_request(bridge->in, 1);
        memmove(bridge->in, bridge->in + n, (size_t)(bridge->in_len - n));
        bridge->in_len -= n;
    }
    if (bridge->in_len == LINE_MAX - 1) {
        reply_error("request too long");
        bridge->in_len = 0;
    }
}

static void flush_replies(void)
{
    while (bridge->out_len > 0) {
        int r = host_net_tcp_send(bridge->client, bridge->out, bridge->out_len);
        if (r == -2) {
            drop_client();
            return;
        }
        if (r <= 0)
            return;
        memmove(bridge->out, bridge->out + r, (size_t)(bridge->out_len - r));
        bridge->out_len -= r;
    }
}

/* Called when the game is idle. */
void bridge_poll(void)
{
    static int running;
    if (!bridge || running)
        return;
    running = 1;
    if (bridge->client < 0)
        accept_client();
    if (bridge->client >= 0) {
        if (bridge->awaiting)
            run_awaited();
        if (bridge->client >= 0)
            read_requests();
        if (bridge->client >= 0)
            flush_replies();
    }
    /* headless: let the machine rest now and then while it waits for input */
    if (plat_replay && bridge_wait_kind() != BRIDGE_WAIT_NONE && ++bridge->idle_count >= 200) {
        bridge->idle_count = 0;
        host_delay_ms(1);
    }
    running = 0;
}
