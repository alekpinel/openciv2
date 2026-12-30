#!/bin/sh
# Hot-seat games whose players are each a person or a program of their own
# (CIV2_PLAYER1 ..., docs/BOTS.md, A hot-seat game): three programs to the
# game's end; two and a person, whose keys tests/players_person.txt presses.
# tests/players_bot.py checks what each program is told.  Without a window,
# all at once, each in a copy of the game's own.
# Runs inside the civ2-dev container:  tools/dk sh tests/players_test.sh
# (make test-players; needs the game's files)
cd "$(dirname "$0")/.." || exit 1
ROOT=$PWD
export SDL_VIDEODRIVER=dummy CIV2_START=hotseat CIV2_SEED=${SEED:-7}
exe=$ROOT/build/${EXE:-civ2-linux32}
bot() { echo "python3 $ROOT/tests/players_bot.py $2 $ROOT/run/players-$1-$2.result"; }
play() {        # NAME: a game, its log and its programs' in run/players-NAME.*
    dir=$(mktemp -d)
    cp -r "${CIV2_GAME:-/civ2}/." "$dir" && chmod -R u+w "$dir"
    find "$dir" -maxdepth 1 -type d \( -iname kings -o -iname video -o -iname music \) -exec rm -rf {} +
    cp harness/CIV2.DAT harness/CIV.INI "$dir"
    CIV2_HOOK_LOG=$ROOT/run/players-$1.hook timeout -k 5 "${TIMEOUT:-300}" "$exe" "$dir" > "run/players-$1.log" 2>&1
    rm -rf "$dir"
}
check() {       # NAME PLAYER
    if grep -q '^PLAYER OK' "run/players-$1-$2.result" 2>/dev/null; then
        echo "PASS $1, player $2 ($(cut -c12- "run/players-$1-$2.result"))"
    else
        echo "FAIL $1, player $2: $(cat "run/players-$1-$2.result" 2>/dev/null || echo "no end; run/players-$1.log")"; fail=1
    fi
}
fail=0
mkdir -p run/players-person
rm -f run/players-*.result run/players-person/*.bmp
(CIV2_FAST=1 CIV2_PLAYER1=$(bot each 1) CIV2_PLAYER2=$(bot each 2) CIV2_PLAYER3="python3 $ROOT/tools/bots/example.py"
 export CIV2_FAST CIV2_PLAYER1 CIV2_PLAYER2 CIV2_PLAYER3; play each) &
(CIV2_SCRIPT=$ROOT/tests/players_person.txt CIV2_SHOT_DIR=$ROOT/run/players-person CIV2_TEST_PERSON=1
 CIV2_PLAYER1=$(bot person 1) CIV2_PLAYER2=human CIV2_PLAYER3=$(bot person 3)
 export CIV2_SCRIPT CIV2_SHOT_DIR CIV2_TEST_PERSON CIV2_PLAYER1 CIV2_PLAYER2 CIV2_PLAYER3; play person) &
wait
check each 1; check each 2; check person 1; check person 3
exit $fail
