#!/bin/sh
# A hot-seat game played by one bot (docs/BOTS.md, A hot-seat game): three
# players to the game's end, without a window, on the virtual clock
# (CIV2_FAST), one destroyed in its own first turn (tests/hotseat_bot.py, which
# checks what each player is told; make test-hotseat checks the session against
# the schema too).  Then the same game from a folder with none
# of the game's files, read from CIV2_GAME_FILES: the same session, and
# nothing written there.
# Runs inside the civ2-dev container:  tools/dk sh tests/hotseat_test.sh
# (make test-hotseat; needs the game's files)
cd "$(dirname "$0")/.." || exit 1
ROOT=$PWD
export EXE=${EXE:-civ2-linux32} CIV2_FAST=1 SDL_VIDEODRIVER=dummy CIV2_START=hotseat SEED=${SEED:-7}
export CIV2_BOT="python3 $ROOT/tests/hotseat_bot.py"
fail=0
play() {        # NAME: a game, its session and its result in run/hotseat-NAME.*
    rm -f "run/hotseat-$1.jsonl" "run/hotseat-$1.result"
    CIV2BOT_RECORD=$ROOT/run/hotseat-$1.jsonl CIV2_TEST_RESULT=$ROOT/run/hotseat-$1.result \
        TIMEOUT=${TIMEOUT:-300} sh tools/native-run.sh "" "$ROOT/run/hotseat-$1" > "run/hotseat-$1.log" 2>&1
    if grep -q '^HOTSEAT OK' "run/hotseat-$1.result" 2>/dev/null; then
        echo "PASS $1 ($(cut -c13- "run/hotseat-$1.result"))"
    else
        echo "FAIL $1: $(cat "run/hotseat-$1.result" 2>/dev/null || echo "no end; run/hotseat-$1.log")"; fail=1
    fi
}
play full
# (native-run.sh copies $CIV2_GAME and adds the harness's CIV2.DAT and CIV.INI)
files=${CIV2_GAME:-/civ2}
rm -rf /tmp/hotseat-files /tmp/hotseat-none; mkdir /tmp/hotseat-none
cp -r "$files" /tmp/hotseat-files && chmod -R u+w /tmp/hotseat-files
find /tmp/hotseat-files -maxdepth 1 -type d \( -iname kings -o -iname video -o -iname music \) -exec rm -rf {} +
list() { (cd /tmp/hotseat-files && find . -type f -exec cksum {} + | sort -k3); }
list > /tmp/hotseat-before
CIV2_GAME=/tmp/hotseat-none CIV2_GAME_FILES=/tmp/hotseat-files play shared
list > /tmp/hotseat-after
if cmp -s /tmp/hotseat-before /tmp/hotseat-after; then echo "PASS shared files untouched"; else echo "FAIL shared files changed"; fail=1; fi
if cmp -s run/hotseat-full.jsonl run/hotseat-shared.jsonl; then echo "PASS same game from the shared files"
else echo "FAIL the game from the shared files differs"; fail=1; fi
rm -rf /tmp/hotseat-files /tmp/hotseat-none /tmp/hotseat-before /tmp/hotseat-after
exit $fail
