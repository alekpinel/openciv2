// What the browser version's drivers share (smoke.mjs, player.mjs): a
// stored .zip of the game's folder, build/web served on a local port (and
// the replay harness's files at /__test/), Chrome's headless shell over the
// DevTools protocol (no other dependency).

import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {readFileSync, writeFileSync, openSync, writeSync, closeSync, readdirSync, statSync, existsSync, mkdirSync, mkdtempSync, rmSync, statfsSync} from 'node:fs';
import {join, relative, extname, dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
export const WEB = process.env.CIV2_WEB || join(ROOT, 'build', 'web');
const CHROME = process.env.CHROME || join(ROOT, 'tools', 'toolchain', 'chrome-headless-shell', 'chrome-headless-shell');

// ---- a stored (uncompressed) .zip of the game's folder ----

const CRC = new Int32Array(256).map((_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++)
        c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c;
});
function crc32(b) {
    let c = -1;
    for (let i = 0; i < b.length; i++)
        c = CRC[(c ^ b[i]) & 0xff] ^ (c >>> 8);
    return (c ^ -1) >>> 0;
}
export function zipFolder(dir, out) {
    // (written file by file: the game's folder, some 600 MB with its Music
    // and Video, held in memory twice over had taken 1.3 GB)
    const fd = openSync(out, 'w'), central = [];
    let at = 0;
    const walk = (d) => {
        for (const name of readdirSync(d).sort()) {
            const p = join(d, name);
            if (statSync(p).isDirectory())
                walk(p);
            else {
                const data = readFileSync(p), fname = Buffer.from('Civ2/' + relative(dir, p).split('\\').join('/'));
                const crc = crc32(data);
                const h = Buffer.alloc(30);
                h.writeUInt32LE(0x04034b50, 0); h.writeUInt16LE(10, 4); h.writeUInt32LE(crc, 14);
                h.writeUInt32LE(data.length, 18); h.writeUInt32LE(data.length, 22); h.writeUInt16LE(fname.length, 26);
                const c = Buffer.alloc(46);
                c.writeUInt32LE(0x02014b50, 0); c.writeUInt16LE(20, 4); c.writeUInt16LE(10, 6); c.writeUInt32LE(crc, 16);
                c.writeUInt32LE(data.length, 20); c.writeUInt32LE(data.length, 24); c.writeUInt16LE(fname.length, 28);
                c.writeUInt32LE(at, 42);
                writeSync(fd, h); writeSync(fd, fname); writeSync(fd, data);
                central.push(c, fname);
                at += 30 + fname.length + data.length;
            }
        }
    };
    try {
        walk(dir);
        const cd = Buffer.concat(central), n = central.length / 2;
        const e = Buffer.alloc(22);
        e.writeUInt32LE(0x06054b50, 0); e.writeUInt16LE(n, 8); e.writeUInt16LE(n, 10);
        e.writeUInt32LE(cd.length, 12); e.writeUInt32LE(at, 16);
        writeSync(fd, cd); writeSync(fd, e);
        return n;
    } finally {
        closeSync(fd);
    }
}

// ---- the site ----

const TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.wasm': 'application/wasm', '.gz': 'application/gzip'};
// (files: path -> a file's path on disk or null, further files a test
// serves, e.g. web-parity.mjs's copy of the game at /__game/)
export function serve(files = null) {
    const server = createServer((req, res) => {
        const path = decodeURIComponent(new URL(req.url, 'http://x').pathname);
        const extra = files && files(path);
        if (extra) {
            res.writeHead(200, {'Content-Type': 'application/octet-stream'});
            res.end(readFileSync(extra));
            return;
        }
        // (a replay's files: /__test/NAME.txt, CIV2.DAT, CIV.INI from harness/)
        const base = path.startsWith('/__test/') ? join(ROOT, 'harness') : WEB;
        // (NAME.txt: harness/scripts/NAME.txt; DIR/NAME.txt: harness/DIR/NAME.txt)
        const rel = path.startsWith('/__test/') ?
            (path.endsWith('.txt') && !path.slice(8).includes('/') ? 'scripts/' : '') + path.slice(8) : path;
        const p = join(base, rel.replace(/\/$/, '/index.html'));
        if (!p.startsWith(base) || !existsSync(p) || statSync(p).isDirectory()) {
            res.writeHead(404).end();
            return;
        }
        res.writeHead(200, {'Content-Type': TYPES[extname(p)] || 'application/octet-stream'});
        res.end(readFileSync(p));
    });
    return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server)));
}

// ---- the test's work folder: run/web-tmp-* ----

// A work folder for a test (its .zip of the game, the browser's profile) in
// run/ (not /tmp: often a small tmpfs), with a .pid file naming the test's
// process: a later test removes the folders whose process has ended (a test
// killed before its finally), never one a running test uses.  Removed on
// SIGINT and SIGTERM too (the browsers killed first), as well as by the
// test's own finally (tmp.remove()).  Warns when the disk is nearly full:
// Chrome then evicts a page's storage (IndexedDB: the game's copy) unless it
// is persistent (browser(..., origin) grants that).
const LOW_DISK = 2.5e9;
const browsers = new Set();

function alive(pid) {
    try {
        process.kill(pid, 0);
    } catch (e) {
        if (e.code === 'ESRCH')
            return false;
    }
    try {   // (a pid reused by another program: not a test's)
        return /node/.test(readFileSync(`/proc/${pid}/cmdline`, 'latin1'));
    } catch {
        return true;   // (no /proc: trust kill)
    }
}

export function sweepTmp() {
    const run = join(ROOT, 'run');
    let removed = 0;
    for (const name of existsSync(run) ? readdirSync(run) : []) {
        if (!/^web-(tmp|player)-/.test(name))
            continue;
        const d = join(run, name);
        let pid = 0;
        try {
            pid = parseInt(readFileSync(join(d, '.pid'), 'latin1'), 10);
        } catch {
            // (no .pid: made before there were any, or by a test just
            // starting: left alone for a minute)
            try {
                if (Date.now() - statSync(d).mtimeMs < 60000)
                    continue;
            } catch {
                continue;
            }
        }
        if (pid && (pid === process.pid || alive(pid)))
            continue;
        rmSync(d, {recursive: true, force: true, maxRetries: 3, retryDelay: 100});
        removed++;
    }
    if (removed)
        console.log(`removed ${removed} work folder${removed > 1 ? 's' : ''} left by earlier tests (run/web-tmp-*)`);
}

export function diskWarning(dir = ROOT) {
    try {
        const s = statfsSync(dir);
        const free = s.bavail * s.bsize;
        if (free < LOW_DISK)
            console.log(`WARNING: only ${(free / 1e9).toFixed(1)} GB free on the disk of ${dir} (under ${LOW_DISK / 1e9} GB):` +
                        ' the browser may run out of space; make clean-run frees old run/ outputs');
        return free;
    } catch {
        return -1;
    }
}

export function tmpDir(prefix = 'web-tmp-') {
    diskWarning();
    sweepTmp();
    mkdirSync(join(ROOT, 'run'), {recursive: true});
    const path = mkdtempSync(join(ROOT, 'run', prefix));
    writeFileSync(join(path, '.pid'), String(process.pid));
    const remove = () => rmSync(path, {recursive: true, force: true, maxRetries: 10, retryDelay: 200});
    const onSignal = async (sig) => {
        const exits = [...browsers].map((p) => new Promise((r) => { p.once('exit', r); p.kill('SIGKILL'); }));
        // (the killed browsers' files closed first: at most a second)
        await Promise.race([Promise.all(exits), new Promise((r) => setTimeout(r, 1000))]);
        try { remove(); } catch {}
        process.exit(sig === 'SIGINT' ? 130 : 143);
    };
    process.once('SIGINT', onSignal);
    process.once('SIGTERM', onSignal);
    return {path, remove};
}

// ---- the browser, over the DevTools protocol ----

// origin (the served site's, e.g. http://127.0.0.1:PORT): its storage made
// persistent (durableStorage, as navigator.storage.persist() asks), so that
// Chrome does not evict the game's copy in IndexedDB when the disk is low.
// (gesture: the browser's own autoplay policy, sound only after a click or
// a key, as start.mjs checks the start screen's click; else sound at once)
export async function browser(profile, size = [1280, 800], origin = null, gesture = false) {
    const proc = spawn(CHROME, ['--headless', '--no-sandbox', '--disable-gpu', '--remote-debugging-port=0',
                                '--user-data-dir=' + profile, '--window-size=' + size.join(','),
                                ...(gesture ? [] : ['--autoplay-policy=no-user-gesture-required']),
                                'about:blank'], {stdio: ['ignore', 'ignore', 'pipe']});
    const port = await new Promise((resolve, reject) => {
        let err = '';
        proc.stderr.on('data', (d) => {
            err += d;
            const m = /DevTools listening on ws:\/\/[^:]+:(\d+)\//.exec(err);
            if (m)
                resolve(+m[1]);
        });
        proc.on('exit', () => reject(new Error('the browser stopped: ' + err)));
    });
    const pages = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const ws = new WebSocket(pages.find((p) => p.type === 'page').webSocketDebuggerUrl);
    await new Promise((r) => ws.addEventListener('open', r));
    let id = 0;
    const waiting = new Map(), listeners = [];
    ws.addEventListener('message', (m) => {
        const msg = JSON.parse(m.data);
        if (msg.id && waiting.has(msg.id)) {
            const [resolve, reject] = waiting.get(msg.id);
            waiting.delete(msg.id);
            msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
        } else if (msg.method)
            listeners.forEach((l) => l(msg));
    });
    const send = (method, params = {}) => new Promise((resolve, reject) => {
        waiting.set(++id, [resolve, reject]);
        ws.send(JSON.stringify({id, method, params}));
    });
    const exited = new Promise((r) => proc.on('exit', r));
    browsers.add(proc);
    proc.on('exit', () => browsers.delete(proc));
    if (origin)
        await send('Browser.grantPermissions', {permissions: ['durableStorage'], origin: origin.replace(/\/$/, '')});
    return {proc, send, on: (l) => listeners.push(l), close: async () => { ws.close(); proc.kill(); await exited; }};
}

// The page's start screen (main.js: showStart) waited for, then its Click to
// play clicked: the game starts (send: browser()'s; ms: how long to wait)
export async function clickPlay(send, ms = 60000) {
    const end = performance.now() + ms;
    while (performance.now() < end) {
        const r = await send('Runtime.evaluate', {returnByValue: true, expression:
            '(() => { const b = document.getElementById("play"); if (!window.civ2Start || !b || b.disabled) return false;' +
            ' b.click(); return true; })()'}).catch(() => null);
        if (r && r.result && r.result.value)
            return;
        await new Promise((r) => setTimeout(r, 100));
    }
    throw new Error('no start screen (its Click to play)');
}

// The page's picture: a hash of its canvas's pixels (every 7th), 0 before
// it has one.
export const FRAME = '(() => { const c = document.getElementById("screen"); if (!c || !c.width) return 0;' +
    ' const d = new Uint32Array(c.getContext("2d").getImageData(0, 0, c.width, c.height).data.buffer);' +
    ' let h = 0; for (let i = 0; i < d.length; i += 7) h = (h * 31 + d[i]) | 0; return h; })()';

// The tests' settle(quiet, most): the ms until the game's picture settled,
// -1 if it had not within `most` ms (sampled each `step` ms; evaluate: the
// page's).  Settled: the picture unchanged for `quiet` ms, or, for the last
// `quiet` ms, only flipping between the same two pictures and back again
// (two flips at least: a picture changed once and left is not settled), with the game in its own code (civ2Stats.busyMs,
// host.js) for at most a quarter of that time: the active unit blinking on
// the map, a caret, which never let the picture be still, settle() then
// waiting its whole `most`.  A game at work (building the world, a unit
// moving, a video, the computer players' turns) draws more than two
// pictures, or none, and is waited for as before.
export function settler(evaluate, step = 250) {
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    const sample = async () => {
        const v = await evaluate('[' + FRAME + ', (window.civ2Stats || {}).busyMs || 0]') || [0, 0];
        return {t: performance.now(), f: v[0], busy: v[1]};
    };
    return async (quiet, most) => {
        const start = performance.now();
        const hist = [await sample()];
        let since = start;
        while (performance.now() - start < most) {
            await sleep(step);
            const s = await sample(), prev = hist[hist.length - 1];
            hist.push(s);
            if (s.f !== prev.f)
                since = s.t;
            else if (s.t - since >= quiet)
                return Math.round(since - start);
            // (the samples of the last `quiet` ms, and the one before them)
            let j = hist.length - 1;
            while (j > 0 && s.t - hist[j].t < quiet)
                j--;
            if (s.t - hist[j].t < quiet)
                continue;
            hist.splice(0, j);
            const pics = new Set(hist.map((h) => h.f));
            let flips = 0;
            for (let k = 1; k < hist.length; k++)
                flips += hist[k].f !== hist[k - 1].f;
            const busy = (s.busy - hist[0].busy) / (s.t - hist[0].t);
            if (process.env.CIV2_SETTLE_LOG && pics.size === 2)
                console.log(`settle: two pictures, ${flips} flips, busy ${(busy * 100).toFixed(0)}% of the last ${Math.round(s.t - hist[0].t)} ms`);
            if (pics.size === 2 && flips >= 2 && busy <= 0.25)
                return Math.round(s.t - start);
        }
        if (process.env.CIV2_SETTLE_LOG) {
            const pics = new Set(hist.map((h) => h.f));
            console.log(`settle: ran out (${most} ms): ${pics.size} pictures in the last ${Math.round(hist[hist.length - 1].t - hist[0].t)} ms, ${hist.length} samples, ${new Error().stack.split('\n')[2].trim()}`);
        }
        return -1;
    };
}
