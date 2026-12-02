#!/bin/sh
# The game's objects in static data destroyed at exit (src/game/statics.cpp:
# game_statics_destruct), as when a player quits: no replay runs that
# (each ends as the original's recordings did, without them).  A few
# replays, each ended with exit(0) (CIV2_REPLAY_EXIT=1), on the
# AddressSanitizer build: each must end with status 0, have run the
# destructors, and touch no freed or unowned memory.
# Runs inside the civ2-dev container:  tools/dk sh tests/exit_test.sh [SCRIPT...]
# (make test-exit; needs the game's files, as the native suite does)
cd "$(dirname "$0")/.." || exit 1
python3 tools/build_native.py --target linux32asan > run/exit-build.log 2>&1 || {
    echo "exit_test: the ASan build failed (run/exit-build.log)"; exit 1; }
[ "$#" -gt 0 ] || set -- harness/scripts/setup.txt harness/scripts/saveload.txt harness/scripts/citywindow.txt harness/scripts/editors.txt
export EXE=civ2-linux32asan CIV2_REPLAY_EXIT=1
# leaks are not the question here (the game frees little at exit)
export ASAN_OPTIONS=detect_leaks=0:halt_on_error=0
fail=0
for s do
    n=$(basename "$s" .txt)
    rm -rf "run/exit-$n"
    TIMEOUT=${TIMEOUT:-900} sh tools/native-run.sh "$PWD/$s" "$PWD/run/exit-$n" > "run/exit-$n.log" 2>&1
    status=$?
    if [ "$status" -ne 0 ]; then
        echo "FAIL $n (exit status $status; run/exit-$n.log)"; fail=1
    elif grep -q 'ERROR: AddressSanitizer' "run/exit-$n.log"; then
        echo "FAIL $n (AddressSanitizer; run/exit-$n.log)"
        grep -A3 'ERROR: AddressSanitizer' "run/exit-$n.log" | head -8 | sed 's/^/    /'; fail=1
    elif ! tail -1 "run/exit-$n/hook.log" | grep -q 'statics: destroyed'; then
        # (the game's log: statics.cpp says so last)
        echo "FAIL $n (the objects in static data were not all destroyed; run/exit-$n/hook.log)"; fail=1
    else
        echo "PASS $n"
    fi
done
exit $fail
