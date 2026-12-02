#!/usr/bin/env python3
"""Freeciv's map scenarios as Civilization II maps (.MP) for Start on Premade World.

Freeciv (GPL-2.0-or-later) ships hand-made maps in data/scenarios/*.sav: the
Earth at three sizes and regions (Europe, the British Isles, France, ...).
This converts one into the .MP the game reads (src/auto/map.cpp: map_read
with is_scenario 1, map_load_dialog):

  14 bytes  MapHeader: width (doubled x), height, area, flat, seed,
            quarter_w, quarter_h
  42 bytes  the 21 tribes' start x (i16 each; -1: none)
  42 bytes  their start y
  area * 6  the squares (Tile): terrain (0x80 river), the rest 0 (the game
            clears them on load; landmasses are found at the game's start)

Freeciv's map is a grid of squares; Civilization II's a grid of diamonds,
each row offset by half a diamond, x doubled (a square at (x, y) has x + y
even).  The world keeps its shape: w diamonds a row and h rows cover 2w by h
squares' width, so h = 2 w ys / xs for Freeciv's xs by ys, and w h about the
tile count asked for (at most 10,000, the original's limit).  Each diamond
takes what most of the Freeciv squares under it are: land if at least half
of it is, then its commonest land; a river if one runs under its middle
(so rivers are about as many as Freeciv's).
Deep ocean is ocean; lakes are rivers on land (the game has neither).

Start positions: Freeciv names the nations each suits ("English#Briton");
each tribe (RULES.TXT's @LEADERS order) takes the first unused one naming one
of its peoples (TRIBES below), on the nearest land square; the tribes left
over take the positions left, those naming no nation first (a region's map
names its own peoples: Castile, Brittany); tribes still without one start
where the game chooses.

Built (python3 tools/freeciv_maps.py --build, which make own-assets runs,
so every build that packs or runs with OpenCiv2's assets): the maps pinned in
data/freeciv-maps.json (Freeciv's repository, a commit, each .sav's path,
SHA-256 and size; its COPYING) fetched once into the cache as
tools/build_own_assets.py fetches its files, and converted into
data/native/maps (NAME.MP, README.txt: each map's source and authors,
COPYING: the GPL), where Start on Premade World's dialog opens
(src/platform/filedlg.c).  Nothing is done when data/native/maps/.built
holds the digest of the pin and this file.

  freeciv_maps.py SAV OUT.MP [--tiles N] [--narrow-water-rivers] [--png PREVIEW.png]
  freeciv_maps.py --build [--force]
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIN = os.path.join(ROOT, 'data', 'freeciv-maps.json')
MAPS = os.path.join(ROOT, 'data', 'native', 'maps')

# Freeciv's classic terrain letters -> Civilization II terrain (0 desert,
# 1 plains, 2 grassland, 3 forest, 4 hills, 5 mountains, 6 tundra, 7 glacier,
# 8 swamp, 9 jungle, 10 ocean).
# Lakes ('+') are rivers on land (the game has no lakes); Inaccessible
# ('i', the land beyond a region's borders) is ocean.
TERRAIN = {'d': 0, 'p': 1, 'g': 2, 'f': 3, 'h': 4, 'm': 5, 't': 6, 'a': 7,
           's': 8, 'j': 9, ' ': 10, ':': 10, 'i': 10, '+': -1}
OCEAN, LAKE = 10, -1

# RULES.TXT @LEADERS order; each tribe's peoples as Freeciv's start
# positions may name them, best first.
TRIBES = [
    ('Romans', ['Roman', 'Italian', 'Latin', 'Etruscan']),
    ('Babylonians', ['Babylonian', 'Sumerian', 'Assyrian', 'Iraqi']),
    ('Germans', ['German', 'Germanic', 'Prussian', 'Austrian', 'Bavarian']),
    ('Egyptians', ['Egyptian', 'Egyptian Arab']),
    ('Americans', ['American']),
    ('Greeks', ['Greek', 'Hellenic', 'Macedonian']),
    ('Indians', ['Indian']),
    ('Russians', ['Russian', 'Soviet']),
    ('Zulus', ['Zulu', 'South African']),
    ('French', ['French']),
    ('Aztecs', ['Aztec', 'Mexican']),
    ('Chinese', ['Chinese', 'Han']),
    ('English', ['English', 'British']),
    ('Mongols', ['Mongol', 'Xiongnu']),
    ('Celts', ['Celtic', 'Irish', 'Scottish', 'Welsh', 'Gaulish', 'Breton', 'Briton']),
    ('Japanese', ['Japanese']),
    ('Vikings', ['Viking', 'Norwegian', 'Danish', 'Swedish']),
    ('Spanish', ['Spanish', 'Castilian', 'Iberian']),
    ('Persians', ['Persian', 'Iranian']),
    ('Carthaginians', ['Carthaginian', 'Phoenician', 'Numidian']),
    ('Sioux', ['Sioux', 'Lakota', 'Cheyenne', 'Apache']),
]


def parse_sav(path):
    """The .sav's size, wrap, terrain rows, river squares and start positions."""
    with open(path, encoding='utf-8', errors='replace') as f:
        lines = f.read().split('\n')
    settings, rows, ext, starts, extras, authors = {}, {}, {}, [], [], ''
    name = os.path.basename(path)
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith('name=') and name == os.path.basename(path):
            name = ln.split('"')[1] if '"' in ln else name
        elif ln.startswith('authors=') and '"' in ln:
            authors = ln.split('"')[1].replace('\\n', '; ')
        elif ln.startswith('extras_vector='):
            extras = [s.strip('"') for s in ln.split('=', 1)[1].split(',')]
        elif ln.startswith('"') and ln.count(',') >= 1:
            parts = ln.split(',')
            key = parts[0].strip('"')
            if key in ('xsize', 'ysize', 'wrap', 'topology'):
                settings[key] = parts[1].strip('"')
        elif ln[:1] == 't' and ln[1:5].isdigit() and ln[5:7] == '="':
            rows[int(ln[1:5])] = ln[7:-1]
        elif ln[:1] == 'e' and ln[1:3].isdigit() and ln[3:4] == '_' and ln[4:8].isdigit():
            ext.setdefault(int(ln[1:3]), {})[int(ln[4:8])] = ln[10:-1]
        elif ln.startswith('startpos={'):
            i += 1
            while not lines[i].startswith('}'):
                p = lines[i].split(',', 3)
                nations = p[3].strip().strip('"') if len(p) > 3 else ''
                starts.append((int(p[0]), int(p[1]), [n for n in nations.split('#') if n]))
                i += 1
        i += 1
    xs, ys = int(settings['xsize']), int(settings['ysize'])
    if settings.get('topology', ''):
        sys.exit('freeciv_maps: %s: topology %r (only square, non-iso maps)' % (path, settings['topology']))
    terrain = [[TERRAIN[rows[y][x]] for x in range(xs)] for y in range(ys)]
    shallow = [[rows[y][x] == ' ' for x in range(xs)] for y in range(ys)]
    river = [[False] * xs for _ in range(ys)]
    if 'River' in extras:
        k = extras.index('River')
        grp, bit = k // 4, 1 << (k % 4)
        for y in range(ys):
            row = ext[grp][y]
            for x in range(xs):
                river[y][x] = bool(int(row[x], 16) & bit)
    return {'name': name, 'authors': authors, 'xs': xs, 'ys': ys, 'wrap': 'WRAPX' in settings.get('wrap', ''),
            'terrain': terrain, 'shallow': shallow, 'river': river, 'starts': starts}


def narrow_water_rivers(sav):
    """Shallow ocean a square wide between land (France's map draws its
    rivers so: kept as sea they cut the country in pieces) as rivers on
    land; Gibraltar and the like stay sea on maps that don't ask for it
    (the pin's narrow_water_rivers)."""
    terr, xs, ys = sav['terrain'], sav['xs'], sav['ys']
    shallow = {(x, y) for y in range(ys) for x in range(xs) if sav['shallow'][y][x]}

    def land(x, y):
        return 0 <= x < xs and 0 <= y < ys and terr[y][x] not in (OCEAN, LAKE)
    for _ in range(2):
        lakes = [(x, y) for (x, y) in shallow if terr[y][x] == OCEAN and
                 any(land(x - dx, y - dy) and land(x + dx, y + dy) for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)))]
        for x, y in lakes:
            terr[y][x] = LAKE


def seam(sav):
    """A world that wraps turned so that its edge is where the least land is
    (Freeciv's large Earth has the Americas across it)."""
    terr, xs, ys = sav['terrain'], sav['xs'], sav['ys']
    k = min(range(xs), key=lambda x: (sum(terr[y][x] != OCEAN for y in range(ys)), x))
    if k:
        for key in ('terrain', 'shallow', 'river'):
            sav[key] = [row[k:] + row[:k] for row in sav[key]]
        sav['starts'] = [((x - k) % xs, y, n) for x, y, n in sav['starts']]


def convert(sav, tiles):
    if sav['wrap']:
        seam(sav)
    xs, ys, wrap = sav['xs'], sav['ys'], sav['wrap']
    # w diamonds a row, h rows: h = 2 w ys / xs, w h ~ tiles
    w = max(10, min(250, int(math.sqrt(tiles * xs / (2.0 * ys)))))
    h = max(20, min(250, int(round(2.0 * w * ys / xs))))
    while w * h > tiles:
        h -= 1
    W = 2 * w
    terr, riv = sav['terrain'], sav['river']

    def src(u, v):
        if wrap:
            u %= 1.0
        sx = min(xs - 1, max(0, int(u * xs)))
        sy = min(ys - 1, max(0, int(v * ys)))
        return sx, sy

    N = 6   # samples a side over the diamond
    out = []
    for y in range(h):
        row = []
        for i in range(w):
            x = 2 * i + (y & 1)
            cu, cv = (x + 0.5) / W, (y + 0.5) / h
            counts, land, n, lake = {}, 0, 0, 0
            for a in range(N):
                for b in range(N):
                    # a lattice over the diamond (rotated square)
                    s, t = (a + 0.5) / N - 0.5, (b + 0.5) / N - 0.5
                    du, dv = (s + t) / W, (s - t) / h
                    sx, sy = src(cu + du, cv + dv)
                    tt = terr[sy][sx]
                    if tt == LAKE:
                        lake += 1
                        continue
                    n += 1
                    if tt != OCEAN:
                        land += 1
                        counts[tt] = counts.get(tt, 0) + 1
            # a river where one (or a lake) is under its middle
            mx, my = src(cu, cv)
            river = riv[my][mx] or terr[my][mx] == LAKE
            if land and land * 2 >= n:
                t = max(sorted(counts), key=lambda k: counts[k])
                row.append(t | (0x80 if river else 0))
            else:
                row.append(OCEAN)
        out.append(row)

    def to_civ(fx, fy):
        u, v = (fx + 0.5) / xs, (fy + 0.5) / ys
        y = min(h - 1, max(0, int(v * h)))
        i = int(round((u * W - 0.5 - (y & 1)) / 2.0))
        i = i % w if wrap else min(w - 1, max(0, i))
        return 2 * i + (y & 1), y

    def nearest_land(x, y):
        best = None
        for yy in range(max(0, y - 6), min(h, y + 7)):
            for ii in range(w):
                xx = 2 * ii + (yy & 1)
                if out[yy][ii] & 0xf == OCEAN:
                    continue
                dx = abs(xx - x)
                if wrap:
                    dx = min(dx, W - dx)
                d = dx + abs(yy - y) * 1.0
                if d <= 8 and (best is None or d < best[0]):
                    best = (d, xx, yy)
        return best and best[1:]

    sx_list, sy_list = [-1] * 21, [-1] * 21
    used = set()
    starts = sav['starts']

    def place(t, k):
        p = nearest_land(*to_civ(starts[k][0], starts[k][1]))
        if p and p not in used:
            used.add(p)
            sx_list[t], sy_list[t] = p
            return True
        return False

    taken = set()
    for t, (_, peoples) in enumerate(TRIBES):
        for people in peoples:
            k = next((k for k, s in enumerate(starts) if k not in taken and people in s[2]), None)
            if k is not None:
                taken.add(k)
                if place(t, k):
                    break
    free = sorted((k for k in range(len(starts)) if k not in taken), key=lambda k: (bool(starts[k][2]), k))
    for t in range(21):
        while sx_list[t] < 0 and free:
            k = free.pop(0)
            taken.add(k)
            place(t, k)

    seed = 2 + int(hashlib.sha256(sav['name'].encode()).hexdigest(), 16) % 0x7ffd
    hdr = struct.pack('<hhhHHhh', W, h, w * h, 0 if wrap else 1, seed, (W + 3) >> 2, (h + 3) >> 2)
    data = hdr + struct.pack('<21h', *sx_list) + struct.pack('<21h', *sy_list)
    data += b''.join(bytes([t, 0, 0, 0, 0, 0]) for row in out for t in row)
    return data, out, w, h, list(zip(sx_list, sy_list))


COLOURS = {0: (226, 204, 140), 1: (176, 190, 80), 2: (80, 170, 60), 3: (30, 110, 40),
           4: (150, 130, 80), 5: (120, 110, 105), 6: (170, 180, 160), 7: (240, 245, 250),
           8: (90, 120, 100), 9: (40, 140, 90), 10: (40, 80, 170)}


def preview(path, out, w, h, starts):
    """A PNG of the map as the game lays it out (a diamond 2s by s a square;
    rivers blue dots, start positions red), with only the standard library."""
    import zlib
    s = 4
    iw, ih = 2 * w * s, h * s // 2 + s // 2
    px = [[(0, 0, 0)] * iw for _ in range(ih)]

    def dot(cx, cy, r, c):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                if 0 <= yy < ih and 0 <= xx < iw:
                    px[yy][xx] = c
    for y in range(h):
        for i in range(w):
            x = 2 * i + (y & 1)
            t = out[y][i]
            cx, cy = x * s + s, y * s // 2 + s // 2
            for dy in range(-s // 2, s // 2 + 1):
                half = s - 2 * abs(dy)
                for dx in range(-half, half + 1):
                    if 0 <= cy + dy < ih and 0 <= cx + dx < iw:
                        px[cy + dy][cx + dx] = COLOURS[t & 0xf]
            if t & 0x80:
                dot(cx, cy, 0, (60, 140, 255))
    for x, y in starts:
        if x >= 0:
            dot(x * s + s, y * s // 2 + s // 2, 2, (255, 0, 0))
    raw = b''.join(b'\0' + bytes(v for p in row for v in p) for row in px)

    def chunk(k, d):
        return struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', iw, ih, 8, 2, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


README = """Premade worlds for Start on Premade World: Freeciv's maps

Freeciv's hand-made maps (data/scenarios in https://github.com/freeciv/freeciv,
at commit {sha}), converted into Civilization II's .MP by OpenCiv2's
tools/freeciv_maps.py: the terrain, rivers and start positions, the squares
turned into the game's diamonds.  Their authors are Freeciv's; like Freeciv,
they are under the GNU General Public License, version 2 or later (COPYING).

{maps}"""


def ensure(force=False, dest=MAPS):
    """--build: data/native/maps made from the pin, unless it is up to date."""
    raw = open(PIN, 'rb').read()
    me = open(os.path.abspath(__file__), 'rb').read()
    digest = hashlib.sha256(raw + me).hexdigest()[:16]
    stamp = os.path.join(dest, '.built')
    if not force and os.path.exists(stamp) and open(stamp).read().strip() == digest and \
            os.path.exists(os.path.join(dest, 'README.txt')):
        print('data/native/maps: Freeciv\'s maps up to date (%s)' % digest, flush=True)
        return
    pin = json.loads(raw)
    if len(pin['sha']) != 40 or any(c not in '0123456789abcdef' for c in pin['sha']):
        sys.exit('freeciv_maps: data/freeciv-maps.json\'s sha is not a full commit id')
    for name, f in list(pin['maps'].items()) + list(pin['notices'].items()):
        if '..' in f['path'].split('/') or '/' in name or name.startswith('.') or len(f['sha256']) != 64:
            sys.exit('freeciv_maps: data/freeciv-maps.json\'s %s is not as it should be' % name)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from build_own_assets import fetch
    os.makedirs(dest, exist_ok=True)
    for old in os.listdir(dest):
        os.remove(os.path.join(dest, old))
    lines = []
    for name, f in sorted(pin['maps'].items()):
        sav = parse_sav(fetch(pin, f))
        if f.get('narrow_water_rivers'):
            narrow_water_rivers(sav)
        data, out, w, h, starts = convert(sav, min(10000, sav['xs'] * sav['ys']))
        with open(os.path.join(dest, name), 'wb') as o:
            o.write(data)
        lines.append('%-12s %s, %d x %d squares, %d start positions (%s)\n  by %s\n'
                     % (name, sav['name'], w, h, sum(1 for x, _ in starts if x >= 0), f['path'], sav['authors']))
    for name, f in pin['notices'].items():
        shutil.copy(fetch(pin, f), os.path.join(dest, name))
    with open(os.path.join(dest, 'README.txt'), 'w') as o:
        o.write(README.format(sha=pin['sha'], maps='\n'.join(lines)))
    with open(stamp, 'w') as o:
        o.write(digest + '\n')
    print('data/native/maps: %d of Freeciv\'s maps converted' % len(lines), flush=True)


def main():
    if '--build' in sys.argv[1:]:
        ensure('--force' in sys.argv[1:])
        return
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('sav')
    ap.add_argument('out')
    ap.add_argument('--tiles', type=int, default=0, help="the map's squares (default: as many as the .sav's, at most 10000)")
    ap.add_argument('--narrow-water-rivers', action='store_true', help='shallow ocean a square wide between land as rivers')
    ap.add_argument('--png')
    a = ap.parse_args()
    sav = parse_sav(a.sav)
    if a.narrow_water_rivers:
        narrow_water_rivers(sav)
    tiles = a.tiles or min(10000, sav['xs'] * sav['ys'])
    data, out, w, h, starts = convert(sav, min(tiles, 10000))
    with open(a.out, 'wb') as f:
        f.write(data)
    if a.png:
        preview(a.png, out, w, h, starts)
    placed = sum(1 for x, _ in starts if x >= 0)
    if placed < 21:
        print('  (no start position: %s)' % ', '.join(TRIBES[t][0] for t, (x, _) in enumerate(starts) if x < 0))
    land = sum(1 for r in out for t in r if t & 0xf != OCEAN)
    print('%s: %s, %dx%d (%d squares, %d%% land), %d start positions'
          % (a.out, sav['name'], w, h, w * h, 100 * land // (w * h), placed))


if __name__ == '__main__':
    main()
