// SOURCE src/platform/text.c name_is_utf8
// SOURCE src/platform/text.c plat_name_to_host
// SOURCE src/platform/text.c plat_name_from_host
// SOURCE src/platform/files.c resolve_component
// SOURCE src/platform/files.c resolve_name
// File names in the game's text code page given to the host as UTF-8, and
// back (PR #38: a French game's autosave, Cé_Auto.SAV with Windows-1252's
// 0xe9, failed every turn on macOS, which takes only UTF-8 names).  Names
// that are already UTF-8 (the host's own paths) and a UTF-8 translation's are
// kept; every single byte goes there and back; a host name the code page
// cannot write stays as it is.  A name is found as UTF-8 first, then as the
// game's own bytes (a save made on Linux before names were converted), and
// one found neither way is made in UTF-8.
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <dirent.h>
#include <fcntl.h>
#include <strings.h>
#include <sys/stat.h>
#include <unistd.h>
#include "utf8.h"
#include "../host/codepages.h"
int plat_text_utf8;
static const unsigned short *cp_table;  // (text.c's: the translation's code page, else NULL)
void plat_name_to_host(const char *in, char *out, size_t n);
void plat_name_from_host(const char *in, char *out, size_t n);
#include "production.inc"

static std::string to_host(const char *s)
{
    char out[600];
    plat_name_to_host(s, out, sizeof out);
    return out;
}

static std::string from_host(const char *s)
{
    char out[600];
    plat_name_from_host(s, out, sizeof out);
    return out;
}

static void touch(const std::string &path)
{
    int fd = open(path.c_str(), O_CREAT | O_WRONLY, 0644);
    assert(fd >= 0);
    close(fd);
}

int main()
{
    // the game's code page (Windows-1252) to UTF-8 and back
    assert(to_host("CIVIL0.SAV") == "CIVIL0.SAV");
    assert(to_host("C\xe9_Auto.SAV") == "C\xc3\xa9_Auto.SAV");
    assert(from_host("C\xc3\xa9_Auto.SAV") == "C\xe9_Auto.SAV");
    assert(to_host("\x80") == "\xe2\x82\xac");             // the euro sign
    assert(to_host("\x81") == "\xc2\x81");                 // a byte Windows-1252 leaves undefined
    assert(from_host("\xc2\x81") == "\x81");
    for (int b = 0x20; b < 0x100; b++) {
        char one[2] = {(char)b, 0};
        assert(from_host(to_host(one).c_str()) == one);
    }
    // the host's own names: already UTF-8, kept; one the code page cannot
    // write (Chinese), and bytes that are not UTF-8, kept as they are
    assert(to_host("/home/Jos\xc3\xa9/civ2") == "/home/Jos\xc3\xa9/civ2");
    assert(from_host("\xe4\xb8\xad.SAV") == "\xe4\xb8\xad.SAV");
    assert(from_host("C\xe9_Auto.SAV") == "C\xe9_Auto.SAV");
    // a translation in another code page (Latin-3: 0xa1 is H with stroke)
    cp_table = codepage_latin3;
    assert(to_host("\xa1") == "\xc4\xa6");
    assert(from_host("\xc4\xa6") == "\xa1");
    cp_table = NULL;
    // a UTF-8 translation: names are UTF-8 already
    plat_text_utf8 = 1;
    assert(to_host("\xe9") == "\xe9");
    assert(from_host("\xc3\xa9") == "\xc3\xa9");
    plat_text_utf8 = 0;

    // found in a folder: as UTF-8, else as the game's own bytes, any case
    char dir[] = "/tmp/civ2-names-XXXXXX";
    assert(mkdtemp(dir));
    std::string d = dir;
    touch(d + "/C\xe9_Auto.SAV");                          // made before: the game's bytes
    touch(d + "/\xc3\xa9t\xc3\xa9.SAV");                   // UTF-8
    char path[1200];
    snprintf(path, sizeof path, "%s", dir);
    assert(resolve_name(path, sizeof path, "c\xe9_auto.sav"));
    assert(path == d + "/C\xe9_Auto.SAV");
    snprintf(path, sizeof path, "%s", dir);
    assert(resolve_name(path, sizeof path, "\xe9t\xe9.sav"));
    assert(path == d + "/\xc3\xa9t\xc3\xa9.SAV");
    // both: the UTF-8 one (written since)
    touch(d + "/C\xc3\xa9_Auto.SAV");
    snprintf(path, sizeof path, "%s", dir);
    assert(resolve_name(path, sizeof path, "C\xe9_Auto.SAV"));
    assert(path == d + "/C\xc3\xa9_Auto.SAV");
    // neither: to be made, in UTF-8
    snprintf(path, sizeof path, "%s", dir);
    assert(!resolve_name(path, sizeof path, "Ma\xefs.SAV"));
    assert(path == d + "/Ma\xc3\xafs.SAV");
    snprintf(path, sizeof path, "%s", dir);
    assert(!resolve_name(path, sizeof path, "NONE.SAV"));
    assert(path == d + "/NONE.SAV");

    for (const char *f : {"/C\xe9_Auto.SAV", "/\xc3\xa9t\xc3\xa9.SAV", "/C\xc3\xa9_Auto.SAV"})
        unlink((d + f).c_str());
    rmdir(dir);
    return 0;
}
