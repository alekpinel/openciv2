/*
 * A bot's program (host.h, host_bot_*; docs/BOTS.md): started by the game
 * with a command line (the system's shell runs it), its standard input and
 * output pipes to the game, one JSON message a line each way
 * (src/game/bot.cpp).  Its standard error stays the game's (a bot's log).
 * One bot at a time.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "host.h"

#ifdef _WIN32
#include <windows.h>
static HANDLE to_bot = INVALID_HANDLE_VALUE, from_bot = INVALID_HANDLE_VALUE, process;
#else
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <unistd.h>
#include <sys/types.h>
#include <sys/wait.h>
static int to_bot = -1, from_bot = -1;
static pid_t pid = -1;
#endif

/* What has been read past the last line given. */
static char pending[1 << 16];
static int pending_n;

int HOST_API(host_bot_open)(const char *command)
{
    host_bot_close();
    pending_n = 0;
#ifdef _WIN32
    {
        SECURITY_ATTRIBUTES sa = {sizeof sa, NULL, TRUE};
        HANDLE in_r, in_w, out_r, out_w;
        STARTUPINFOA si;
        PROCESS_INFORMATION pi;
        char line[4096];
        if (!CreatePipe(&in_r, &in_w, &sa, 0))
            return 0;
        if (!CreatePipe(&out_r, &out_w, &sa, 0)) {
            CloseHandle(in_r);
            CloseHandle(in_w);
            return 0;
        }
        /* (the game's ends not inherited) */
        SetHandleInformation(in_w, HANDLE_FLAG_INHERIT, 0);
        SetHandleInformation(out_r, HANDLE_FLAG_INHERIT, 0);
        memset(&si, 0, sizeof si);
        si.cb = sizeof si;
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = in_r;
        si.hStdOutput = out_w;
        si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
        snprintf(line, sizeof line, "cmd.exe /c %s", command);
        if (!CreateProcessA(NULL, line, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
            CloseHandle(in_r);
            CloseHandle(in_w);
            CloseHandle(out_r);
            CloseHandle(out_w);
            return 0;
        }
        CloseHandle(pi.hThread);
        CloseHandle(in_r);
        CloseHandle(out_w);
        process = pi.hProcess;
        to_bot = in_w;
        from_bot = out_r;
        return 1;
    }
#else
    {
        int in[2], out[2];
        if (pipe(in))
            return 0;
        if (pipe(out)) {
            close(in[0]);
            close(in[1]);
            return 0;
        }
        signal(SIGPIPE, SIG_IGN);       /* (a bot gone: the write fails instead) */
        pid = fork();
        if (pid < 0) {
            close(in[0]);
            close(in[1]);
            close(out[0]);
            close(out[1]);
            return 0;
        }
        if (pid == 0) {
            dup2(in[0], 0);
            dup2(out[1], 1);
            close(in[0]);
            close(in[1]);
            close(out[0]);
            close(out[1]);
            execl("/bin/sh", "sh", "-c", command, (char *)NULL);
            _exit(127);
        }
        close(in[0]);
        close(out[1]);
        to_bot = in[1];
        from_bot = out[0];
        fcntl(to_bot, F_SETFD, FD_CLOEXEC);
        fcntl(from_bot, F_SETFD, FD_CLOEXEC);
        return 1;
    }
#endif
}

int HOST_API(host_bot_write)(const char *text, int n)
{
    int done = 0;
#ifdef _WIN32
    DWORD k;
    if (to_bot == INVALID_HANDLE_VALUE)
        return -1;
    while (done < n) {
        if (!WriteFile(to_bot, text + done, (DWORD)(n - done), &k, NULL))
            return -1;
        done += (int)k;
    }
#else
    if (to_bot < 0)
        return -1;
    while (done < n) {
        ssize_t k = write(to_bot, text + done, (size_t)(n - done));
        if (k < 0 && errno == EINTR)
            continue;
        if (k <= 0)
            return -1;
        done += (int)k;
    }
#endif
    return done;
}

/* More of the bot's output into pending: 1, 0 none yet (timeout), -1 gone. */
static int fill(int timeout_ms)
{
    int room = (int)sizeof pending - pending_n;
    if (room <= 0)
        return -1;                      /* (a line longer than all of it) */
#ifdef _WIN32
    {
        DWORD avail = 0, k, start = GetTickCount();
        if (from_bot == INVALID_HANDLE_VALUE)
            return -1;
        if (timeout_ms < 0) {
            /* (no timeout: ReadFile waits for the bot and returns what it
               has written, at once; not a poll with Sleep(1), which made
               each answer wait a millisecond or more) */
            if (!ReadFile(from_bot, pending + pending_n, (DWORD)room, &k, NULL) || !k)
                return -1;
            pending_n += (int)k;
            return 1;
        }
        for (;;) {
            if (!PeekNamedPipe(from_bot, NULL, 0, NULL, &avail, NULL))
                return -1;
            if (avail)
                break;
            if (timeout_ms >= 0 && (int)(GetTickCount() - start) >= timeout_ms)
                return 0;
            Sleep(1);
        }
        if (!ReadFile(from_bot, pending + pending_n, avail < (DWORD)room ? avail : (DWORD)room, &k, NULL) || !k)
            return -1;
        pending_n += (int)k;
        return 1;
    }
#else
    {
        struct pollfd p;
        ssize_t k;
        int r;
        if (from_bot < 0)
            return -1;
        p.fd = from_bot;
        p.events = POLLIN;
        do
            r = poll(&p, 1, timeout_ms);
        while (r < 0 && errno == EINTR);
        if (r == 0)
            return 0;
        if (r < 0)
            return -1;
        k = read(from_bot, pending + pending_n, (size_t)room);
        if (k <= 0)
            return -1;
        pending_n += (int)k;
        return 1;
    }
#endif
}

int HOST_API(host_bot_read_line)(char *buf, int size, int timeout_ms)
{
    for (;;) {
        char *nl = memchr(pending, '\n', (size_t)pending_n);
        int r;
        if (nl) {
            int len = (int)(nl - pending), copy = len < size - 1 ? len : size - 1;
            memcpy(buf, pending, (size_t)copy);
            if (copy > 0 && buf[copy - 1] == '\r')
                copy--;
            buf[copy] = 0;
            memmove(pending, nl + 1, (size_t)(pending_n - len - 1));
            pending_n -= len + 1;
            return copy;
        }
        r = fill(timeout_ms);
        if (r <= 0)
            return r == 0 ? -2 : -1;
    }
}

void HOST_API(host_bot_close)(void)
{
#ifdef _WIN32
    if (to_bot != INVALID_HANDLE_VALUE)
        CloseHandle(to_bot);
    if (from_bot != INVALID_HANDLE_VALUE)
        CloseHandle(from_bot);
    to_bot = from_bot = INVALID_HANDLE_VALUE;
    if (process) {
        if (WaitForSingleObject(process, 2000) == WAIT_TIMEOUT)
            TerminateProcess(process, 1);
        CloseHandle(process);
        process = NULL;
    }
#else
    if (to_bot >= 0)
        close(to_bot);
    if (from_bot >= 0)
        close(from_bot);
    to_bot = from_bot = -1;
    if (pid > 0) {
        int i, status;
        /* (its input closed it ends; else it is stopped) */
        for (i = 0; i < 200 && waitpid(pid, &status, WNOHANG) == 0; i++)
            usleep(10000);
        if (i == 200) {
            kill(pid, SIGTERM);
            waitpid(pid, &status, 0);
        }
        pid = -1;
    }
#endif
}
