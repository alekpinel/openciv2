#!/bin/sh
# A bot in a scenario (docs/BOTS.md): one of the game's own, The Alien Invasion,
# won by objectives, begun with CIV2_START=scenario:CIV:FILE as the
# civilization whose objectives count and as another, its last turn brought
# forward to the sixth (tests/scenario_bot.py, which checks what each is
# told); and the game ends there, without a window, on the virtual clock.
# Runs inside the civ2-dev container:  tools/dk sh tests/scenario_bot_test.sh
# (make test-scenario-bot; needs the game's files, with its SCENARIO folder)
cd "$(dirname "$0")/.." || exit 1
ROOT=$PWD
export EXE=${EXE:-civ2-linux32} CIV2_FAST=1 SDL_VIDEODRIVER=dummy SEED=${SEED:-7} CIV2_TEST_TURNS=6
export CIV2_BOT="python3 $ROOT/tests/scenario_bot.py"
scn=$(find "${CIV2_GAME:-/civ2}" -iname alien.scn | head -1)
if [ -z "$scn" ]; then echo "SKIP: no SCENARIO/ALIEN/ALIEN.SCN among the game's files"; exit 0; fi
rm -rf /tmp/scenario-game; cp -r "${CIV2_GAME:-/civ2}" /tmp/scenario-game && chmod -R u+w /tmp/scenario-game
short=$(dirname "/tmp/scenario-game/${scn#"${CIV2_GAME:-/civ2}"/}")/SHORT.SCN
python3 - "$scn" "$short" "$CIV2_TEST_TURNS" <<'PY' || exit 1
import struct, sys
d = bytearray(open(sys.argv[1], 'rb').read())
at = d.rindex(b'The Alien Invasion') + 80 + 6       # (its name, 80 bytes; the paradigm, the years; the last turn)
assert struct.unpack_from('<h', d, at)[0] == 150, 'not the scenario expected'
struct.pack_into('<h', d, at, int(sys.argv[3]))
open(sys.argv[2], 'wb').write(d)
PY
file=${short#/tmp/scenario-game/}
fail=0
for civ in 1 4; do
    rm -f "run/scenario-bot-$civ.jsonl" "run/scenario-bot-$civ.result"
    CIV2_START=scenario:$civ:$file CIV2_TEST_CIV=$civ CIV2_GAME=/tmp/scenario-game \
        CIV2BOT_RECORD=$ROOT/run/scenario-bot-$civ.jsonl CIV2_TEST_RESULT=$ROOT/run/scenario-bot-$civ.result \
        TIMEOUT=${TIMEOUT:-120} sh tools/native-run.sh "" "$ROOT/run/scenario-bot-$civ" > "run/scenario-bot-$civ.log" 2>&1
    if ! grep -q '^SCENARIO OK' "run/scenario-bot-$civ.result" 2>/dev/null; then
        echo "FAIL civilization $civ: $(cat "run/scenario-bot-$civ.result" 2>/dev/null || echo "no end; run/scenario-bot-$civ.log")"; fail=1
    elif ! grep -q "the bot's game has ended" "run/scenario-bot-$civ.log" "run/scenario-bot-$civ/hook.log" 2>/dev/null; then
        echo "FAIL civilization $civ: the game went on after the last turn"; fail=1
    else
        echo "PASS civilization $civ ($(cut -c14- "run/scenario-bot-$civ.result"))"
    fi
done
rm -rf /tmp/scenario-game
exit $fail
