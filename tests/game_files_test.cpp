// SOURCE src/platform/files.c resolve_component
// SOURCE src/platform/files.c resolve_name
// SOURCE src/platform/files.c in_dir
// SOURCE src/platform/files.c game_root
// SOURCE src/platform/files.c other_path
// SOURCE src/platform/files.c plat_set_files_dir
// SOURCE src/platform/files.c own_path
// SOURCE src/platform/files.c files_path
// SOURCE src/platform/files.c synth_path
// SOURCE src/platform/files.c plat_host_path
// SOURCE src/platform/files.c win_path_of_host
// SOURCE src/platform/files.c plat_chdir
// SOURCE src/platform/files.c plat_getcwd
// SOURCE src/platform/files.c wild_match
// SOURCE src/platform/files.c find_next
// SOURCE src/platform/files.c FindFirstFileA
// SOURCE src/platform/files.c dialog_folder
// SOURCE src/platform/files.c profile_path
// SOURCE src/platform/files.c profile_get
// SOURCE src/platform/files.c WritePrivateProfileStringA
// CIV2_GAME_FILES (docs/BOTS.md): a file the game folder lacks is read from
// that folder, and nothing is written there: not in a scenario's folder only
// it has, with the game in that folder or with its full path, nor through a
// folder the file dialogs remembered in its CIV.INI.
#include <cassert>
#include <cctype>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
#include <string>
#include <dirent.h>
#include <sys/stat.h>
#include <unistd.h>

// (C's void * to any pointer)
struct Any {
    void *p;
    template <class T> operator T *() const { return (T *)p; }
};
static Any any_calloc(size_t n, size_t size) { return {calloc(n, size)}; }
static Any any_realloc(void *p, size_t n) { return {realloc(p, n)}; }

#ifdef _WIN32
// (paths from the current drive's root, as the module sees a host's)
static char *host_getcwd(char *out, size_t n) {
    char dir[1024];
    if (!getcwd(dir, sizeof dir))
        return nullptr;
    snprintf(out, n, "%s", dir + 2);
    for (char *p = out; *p; p++)
        if (*p == '\\')
            *p = '/';
    return out;
}
#define getcwd host_getcwd
#define mkdir(path, mode) mkdir(path)
#endif

typedef const char *LPCSTR;
typedef unsigned DWORD;
typedef int WINBOOL;
typedef void *HANDLE;
struct FILETIME { DWORD dwLowDateTime, dwHighDateTime; };
struct WIN32_FIND_DATAA { DWORD dwFileAttributes, nFileSizeLow; FILETIME ftLastWriteTime; char cFileName[260]; };
typedef WIN32_FIND_DATAA *LPWIN32_FIND_DATAA;
#define WINAPI
#define API_TRACE() ((void)0)
#define FILE_ATTRIBUTE_DIRECTORY 0x10
#define FILE_ATTRIBUTE_ARCHIVE 0x20
#define ERROR_FILE_NOT_FOUND 2
#define INVALID_HANDLE_VALUE ((HANDLE)(intptr_t)-1)
#define OBJ_FIND 0
#define LONG_WIN_PATH 48

struct Find { DIR *d; char dir[1024]; char other[1200]; int second; char pattern[260]; };
static char plat_game_dir[1024], plat_win_dir[1024], plat_files_dir[1024];
static DWORD last_error;
static int hd_art;

static HANDLE obj_new(int, void *p) { return p; }
static int plat_audit_on() { return 0; }
static void plat_log(const char *, ...) {}
static void audit_path(const char *, const char *, int) {}
static void plat_fatal(const char *, ...) { abort(); }
static void plat_name_to_host(const char *s, char *out, size_t n) { snprintf(out, n, "%s", s); }
static void plat_name_from_host(const char *s, char *out, size_t n) { snprintf(out, n, "%s", s); }
// OpenCiv2's own: a sound MADE.WAV, a picture MADE.GIF
static int sound_fallback(const char *name, char *host, size_t n) {
    snprintf(host, n, "own sound");
    return !strcmp(name, "MADE.WAV");
}
static int synth_file(const char *name, char *host, size_t n) {
    snprintf(host, n, "own picture");
    return !strcmp(name, "MADE.GIF");
}

#define calloc any_calloc
#define realloc any_realloc
#include "production.inc"
#undef calloc
#undef realloc

static std::string base;    // the test's folder: game/, orig/ in it

static void put(const std::string &path, const char *text) {
    FILE *f = fopen((base + path).c_str(), "wb");
    assert(f);
    fputs(text, f);
    fclose(f);
}

static std::string get(const std::string &path) {
    char buf[1024];
    FILE *f = fopen((base + path).c_str(), "rb");
    if (!f)
        return "(none)";
    size_t n = fread(buf, 1, sizeof buf, f);
    fclose(f);
    std::string s;
    for (size_t i = 0; i < n; i++)      // (line ends as the host's text files have them)
        if (buf[i] != '\r')
            s += buf[i];
    return s;
}

static bool there(const std::string &path) {
    struct stat st;
    return stat((base + path).c_str(), &st) == 0;
}

static std::string host(const std::string &win, int create) {
    char out[1024];
    plat_host_path(win.c_str(), out, sizeof out, create);
    std::string s = out;
    return s.compare(0, base.size(), base) ? s : s.substr(base.size());
}

static std::set<std::string> list(const char *spec) {
    std::set<std::string> names;
    WIN32_FIND_DATAA fd;
    Find *f = (Find *)FindFirstFileA(spec, &fd);
    if (f == INVALID_HANDLE_VALUE)
        return names;
    do
        assert(names.insert(fd.cFileName).second);     // (each once)
    while (find_next(f, &fd));
    if (f->d)
        closedir(f->d);
    free(f);
    return names;
}

static std::string ini(const char *key) {
    char v[256] = "";
    return profile_get("CIV.INI", "OpenCiv2", key, v, sizeof v) ? v : "(none)";
}

int main() {
    char cwd[1024], name[64], win[1024];
    assert(getcwd(cwd, sizeof cwd));
    snprintf(name, sizeof name, "/files%d", (int)getpid());
    base = std::string(cwd) + name;
    for (const char *d : {"", "/game", "/orig", "/orig/Sound", "/orig/Scenario", "/orig/Scenario/Rome"})
        assert(mkdir((base + d).c_str(), 0777) == 0);
    for (const char *f : {"/orig/RULES.TXT", "/orig/MADE.GIF", "/orig/Sound/MADE.WAV", "/orig/Sound/OTHER.WAV",
                          "/orig/Scenario/Rome/ROME.SCN"})
        put(f, "original");
    const char *INI = "[OpenCiv2]\nFileFolder=Z:\\else\\where\nGraphics=Classic\nMapFolder = Z:\\else\n";
    put("/orig/CIV.INI", INI);
    snprintf(plat_game_dir, sizeof plat_game_dir, "%s/game", base.c_str());
    snprintf(plat_win_dir, sizeof plat_win_dir, "%s/game", base.c_str());
    assert(chdir(plat_game_dir) == 0);

    // without it: the game folder only
    plat_set_files_dir(nullptr);
    assert(host("RULES.TXT", 0) == "/game/RULES.TXT");
    assert(host("MADE.GIF", 0) == "own picture");
    assert(list("*.TXT").empty());

    // from the game folder, "." and ".." and a slash at the end taken out
    plat_set_files_dir("./../orig/");
    assert(base + "/orig" == plat_files_dir);

    // read there, written in the game folder; what is there first
    assert(host("RULES.TXT", 0) == "/orig/RULES.TXT");
#ifndef _WIN32      // (there the host finds any case itself)
    assert(host("rules.txt", 0) == "/orig/RULES.TXT");
#endif
    assert(host("RULES.TXT", 1) == "/game/RULES.TXT");
    put("/game/RULES.TXT", "own");
    assert(host("RULES.TXT", 0) == "/game/RULES.TXT");
    assert(host("NEITHER.TXT", 0) == "/game/NEITHER.TXT");

    // pictures and sounds as from the game folder: with HD graphics OpenCiv2's sounds first
    assert(host("MADE.GIF", 0) == "/orig/MADE.GIF");
    assert(host("Sound\\MADE.WAV", 0) == "/orig/Sound/MADE.WAV");
    hd_art = 1;
    assert(host("Sound\\MADE.WAV", 0) == "own sound");
    assert(host("Sound\\OTHER.WAV", 0) == "/orig/Sound/OTHER.WAV");

    // a scenario's folder, with the game in it: the path the game sees is its own folder's
    assert(plat_chdir("Scenario\\Rome") == 0);
    assert(plat_getcwd(win, sizeof win));
    assert(host(std::string(win) + "\\ROME.SCN", 0) == "/orig/Scenario/Rome/ROME.SCN");
    assert(host(std::string(win) + "\\ROME.SCN", 1) == "/game/Scenario/Rome/ROME.SCN");
    assert(list("*.SCN") == std::set<std::string>{"ROME.SCN"});
    assert(there("/game/Scenario/Rome"));       // (made to write in)
    assert(host("AUTO.SAV", 1) == "/game/Scenario/Rome/AUTO.SAV");
    put("/game/Scenario/Rome/AUTO.SAV", "own");
    assert(host("AUTO.SAV", 0) == "/game/Scenario/Rome/AUTO.SAV");
    // both folders' files, each once
    put("/game/Scenario/Rome/ROME.SCN", "own");
    assert(list("*.S*") == (std::set<std::string>{"AUTO.SAV", "ROME.SCN"}));
    assert(chdir(plat_game_dir) == 0);
    assert(list("Scenario\\Rome\\*.S*") == (std::set<std::string>{"AUTO.SAV", "ROME.SCN"}));

    // the original's own full path
    std::string full = "Z:" + base + "/orig/Scenario/Rome/NEW.SAV";
    assert(host(full, 1) == "/game/Scenario/Rome/NEW.SAV");
    // a folder neither has is not made
    assert(host("Nowhere\\NEW.SAV", 1) == "/game/Nowhere/NEW.SAV" && !there("/game/Nowhere"));

    // CIV.INI: its settings, but for the dialogs' folders
    assert(ini("Graphics") == "Classic" && ini("FileFolder") == "(none)" && ini("MapFolder") == "(none)");
    assert(WritePrivateProfileStringA("OpenCiv2", "Scale", "2", "CIV.INI"));
    assert(get("/game/CIV.INI") == "[OpenCiv2]\nGraphics=Classic\nScale=2\n");
    assert(WritePrivateProfileStringA("OpenCiv2", "FileFolder", "Z:\\mine", "CIV.INI"));
    assert(ini("FileFolder") == "Z:\\mine");    // (its own, kept)
    assert(WritePrivateProfileStringA("OpenCiv2", "Scale", "3", "CIV.INI"));
    assert(ini("FileFolder") == "Z:\\mine" && ini("Scale") == "3");

    // the original as it was
    assert(get("/orig/CIV.INI") == INI);
    assert(list(("Z:" + base + "/orig/Scenario/Rome/*.SAV").c_str()).size() == 1);      // (the game folder's)
    assert(!there("/orig/Scenario/Rome/AUTO.SAV") && get("/orig/Scenario/Rome/ROME.SCN") == "original");

    // a game folder inside it is the game's
    snprintf(plat_game_dir, sizeof plat_game_dir, "%s/orig/Scenario", base.c_str());
    assert(chdir(plat_game_dir) == 0);
    plat_set_files_dir("..");
    assert(host("NEW.SAV", 1) == "/orig/Scenario/NEW.SAV");
    assert(host("RULES.TXT", 0) == "/orig/RULES.TXT");
    assert(chdir(cwd) == 0);
    return 0;
}
