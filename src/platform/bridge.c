/*
 * Bridge for bots (civ2-mcp): a TCP server on CIV2_BRIDGE_PORT that takes
 * one JSON request per line and answers each with one JSON line.  Polled
 * from the idle loop (plat_idle); input goes through the replay's input
 * path, so the game handles it as a player's.  Only loopback peers are
 * kept, one at a time.
 *
 *   {"cmd":"ping"}
 *   {"cmd":"get_state"}                      the state (src/game/bridge_state.cpp)
 *   {"cmd":"key","keys":"KP_8 shift+F1"}     keys as the replay's `key`
 *   {"cmd":"click","x":X,"y":Y,"button":B}   B 1 left, 2 middle, 3 right
 *   {"cmd":"shot","name":"NAME"}             NAME.bmp in CIV2_SHOT_DIR, as the replay's `shot`
 *
 * Input requests are answered once their input has been delivered and the
 * game has run for SETTLE_US after it.
 *
 *   CIV2_BRIDGE_PORT=N     enables the bridge
 *   CIV2_BRIDGE_WINDOW=1   normal play with a window on the real clock;
 *                          otherwise headless on the virtual clock
 */
#include "plat.h"
#include "../host/host.h"

#define LOOPBACK 0x7f000001u
#define STEP_US (50 * 1000)
#define SETTLE_US (300 * 1000)
#define MAX_STEPS 256
#define LINE_MAX 4096

char *bridge_state_json(void);
void replay_key(const char *combo, int up);
void replay_click(int x, int y, int button);
void replay_shot(const char *name);

enum { STEP_KEYDOWN, STEP_KEYUP, STEP_CLICK };

typedef struct Step {
    int kind;
    char combo[48];
    int x, y, button;
} Step;

typedef struct Bridge {
    int listener;
    int client;
    char in[LINE_MAX];
    int in_len;
    char *out;
    int out_len, out_cap;
    Step steps[MAX_STEPS];
    int step_count, step_pos;
    int input_pending;              /* an input request waits for its steps */
    unsigned long long next_us;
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

/* The string value of "key" in a flat JSON object (no escapes); 0 if absent. */
static int json_string(const char *line, const char *key, char *out, int size)
{
    char pat[64];
    const char *p, *e;
    snprintf(pat, sizeof pat, "\"%s\"", key);
    if (!(p = strstr(line, pat)))
        return 0;
    p += strlen(pat);
    while (*p == ' ' || *p == ':')
        p++;
    if (*p++ != '"' || !(e = strchr(p, '"')))
        return 0;
    snprintf(out, (size_t)size, "%.*s", (int)(e - p), p);
    return 1;
}

/* The integer value of "key" in a flat JSON object; fallback if absent. */
static int json_int(const char *line, const char *key, int fallback)
{
    char pat[64];
    const char *p;
    snprintf(pat, sizeof pat, "\"%s\"", key);
    if (!(p = strstr(line, pat)))
        return fallback;
    p += strlen(pat);
    while (*p == ' ' || *p == ':')
        p++;
    return (*p == '-' || (*p >= '0' && *p <= '9')) ? atoi(p) : fallback;
}

static void add_step(int kind, const char *combo, int x, int y, int button)
{
    Step *s;
    if (bridge->step_count == MAX_STEPS)
        return;
    s = &bridge->steps[bridge->step_count++];
    s->kind = kind;
    snprintf(s->combo, sizeof s->combo, "%s", combo ? combo : "");
    s->x = x;
    s->y = y;
    s->button = button;
}

static void handle_request(const char *line)
{
    char cmd[32], arg[1024];
    if (!json_string(line, "cmd", cmd, sizeof cmd)) {
        reply_error("no cmd");
        return;
    }
    if (!strcmp(cmd, "ping")) {
        reply("{\"ok\":true}");
    } else if (!strcmp(cmd, "get_state")) {
        char *state = bridge_state_json();
        reply(state);
        free(state);
    } else if (!strcmp(cmd, "key")) {
        char *save = NULL, *k;
        if (!json_string(line, "keys", arg, sizeof arg)) {
            reply_error("no keys");
            return;
        }
        bridge->step_count = bridge->step_pos = 0;
        for (k = strtok_r(arg, " \t", &save); k; k = strtok_r(NULL, " \t", &save)) {
            add_step(STEP_KEYDOWN, k, 0, 0, 0);
            add_step(STEP_KEYUP, k, 0, 0, 0);
        }
        bridge->input_pending = 1;
    } else if (!strcmp(cmd, "click")) {
        bridge->step_count = bridge->step_pos = 0;
        add_step(STEP_CLICK, NULL, json_int(line, "x", 0), json_int(line, "y", 0), json_int(line, "button", 1));
        bridge->input_pending = 1;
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
    bridge->input_pending = 0;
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

/* Delivers due input steps; answers the request once they are all done. */
static void run_steps(void)
{
    while (bridge->step_pos < bridge->step_count && vclock_us >= bridge->next_us) {
        Step *s = &bridge->steps[bridge->step_pos++];
        if (s->kind == STEP_CLICK)
            replay_click(s->x, s->y, s->button);
        else
            replay_key(s->combo, s->kind == STEP_KEYUP);
        bridge->next_us = vclock_us + (bridge->step_pos < bridge->step_count ? STEP_US : SETTLE_US);
        return;
    }
    if (bridge->step_pos >= bridge->step_count && vclock_us >= bridge->next_us) {
        bridge->input_pending = 0;
        reply("{\"ok\":true}");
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
    while (!bridge->input_pending && (nl = memchr(bridge->in, '\n', (size_t)bridge->in_len))) {
        int n = (int)(nl - bridge->in) + 1;
        *nl = 0;
        handle_request(bridge->in);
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
        if (bridge->input_pending)
            run_steps();
        if (bridge->client >= 0)
            read_requests();
        if (bridge->client >= 0)
            flush_replies();
    }
    /* headless: let the machine rest now and then while nothing is asked */
    if (plat_replay && !(bridge->client >= 0 && bridge->input_pending) && ++bridge->idle_count >= 200) {
        bridge->idle_count = 0;
        host_delay_ms(1);
    }
    running = 0;
}
