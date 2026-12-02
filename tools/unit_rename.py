#!/usr/bin/env python3
"""Gives the recorded unit tests' cases of a function that is gone (merged
into another that does the same, or renamed) to the function that now does
it: rewrites the function's symbol in each case of tests/unit/*.gz (nothing
else of a case changes, so the cases after it are as they were).

    python3 tools/unit_rename.py OLD=NEW ...

OLD and NEW: ELF symbols (mangled), as tests/unit_run.c looks them up; NEW
must be a function of build/civ2-linux32 with the same arguments.  Prints
how many cases each pair moved.  `make test` then runs them as NEW's.
"""
import glob
import gzip
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from unit_coverage import REGIONS   # noqa: E402


def case_names(d):
    """(offset of the name's length, name) of each case in a file's bytes."""
    i = 12
    u = lambda: struct.unpack_from('<I', d, i)[0]
    while i < len(d):
        assert u() == 0x45534143
        i += 4
        at = i
        n = u(); i += 4
        yield at, d[i:i + n].decode()
        i += n + 8                          # call, flags
        words = u(); i += 4 + 12 * words
        win = u(); i += 8 + win
        if win:
            runs = u(); i += 4
            for _ in range(runs):
                i += 8 + struct.unpack_from('<I', d, i + 4)[0]
        i += 4 + 4 * REGIONS                # rand calls, sizes
        for part in range(2):
            for _ in range(REGIONS):
                runs = u(); i += 4
                for _ in range(runs):
                    i += 8 + struct.unpack_from('<I', d, i + 4)[0]
            if part == 0:
                i += 8                      # return value, edx


def main():
    pairs = dict(a.split('=', 1) for a in sys.argv[1:])
    if not pairs:
        sys.exit(__doc__)
    exe = os.path.join(ROOT, 'build', 'civ2-linux32')
    syms = set(l.split()[-1] for l in subprocess.run(['nm', exe], capture_output=True, text=True,
                                                    check=True).stdout.splitlines() if l.strip())
    for new in pairs.values():
        if new not in syms:
            sys.exit('%s: not a function of %s' % (new, exe))
    moved = dict.fromkeys(pairs, 0)
    for path in sorted(glob.glob(os.path.join(ROOT, 'tests', 'unit', '*.gz'))):
        d = gzip.open(path).read()
        out, last = [], 0
        for at, name in case_names(d):
            if name in pairs:
                new = pairs[name].encode()
                out += [d[last:at], struct.pack('<I', len(new)), new]
                last = at + 4 + len(name.encode())
                moved[name] += 1
        if out:
            out.append(d[last:])
            with gzip.GzipFile(path, 'wb', compresslevel=9, mtime=0) as f:
                f.write(b''.join(out))
    for old, n in moved.items():
        print('%s -> %s: %d cases' % (old, pairs[old], n))


if __name__ == '__main__':
    main()
