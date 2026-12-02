// The player's game files in the browser's IndexedDB: the copy of their
// installed Civilization II made on the first visit, and what the game writes
// to it since (saved games, CIV.INI, CIV2.DAT ...).  Keys are paths relative
// to the game's folder ("SOUND/DIVINE.WAV"), values {data: Uint8Array, mtime}.

// A second store, meta, notes what the copy of the game had ('game':
// {names, at}: its paths, when it was made), so that the player's own files
// can be told from the game's (saves.js).

// A third, hd, kept the HD graphics' art of former versions, downloaded
// then (the art is the site's now: main.js clears it, to free its room).

const DB = 'OpenCiv2', FILES = 'files', META = 'meta', HD = 'hd';

function req(r) {
    return new Promise((resolve, reject) => {
        r.onsuccess = () => resolve(r.result);
        r.onerror = () => reject(r.error);
    });
}

// onBlocked: another tab of this site holds an older version of the store
// open (its page from before an update), so the upgrade waits for it
export async function openStore(onBlocked) {
    const open = indexedDB.open(DB, 3);
    open.onblocked = () => onBlocked && onBlocked();
    open.onupgradeneeded = (e) => {
        if (e.oldVersion < 1)
            open.result.createObjectStore(FILES);
        if (e.oldVersion < 2)
            open.result.createObjectStore(META);
        if (e.oldVersion < 3)
            open.result.createObjectStore(HD);
    };
    const db = await req(open);
    // (a newer page in another tab upgrades the store: this one lets it)
    db.onversionchange = () => db.close();
    const tx = (mode) => db.transaction(FILES, mode).objectStore(FILES);
    const forgetSizes = (t, keys) => {
        const m = t.objectStore(META), r = m.get('sizes');
        r.onsuccess = () => {
            const sizes = r.result;
            if (sizes && keys.some((k) => k in sizes)) {
                for (const k of keys)
                    delete sizes[k];
                m.put(sizes, 'sizes');
            }
        };
    };
    const done = (t) => new Promise((resolve, reject) => {
        t.oncomplete = () => resolve();
        t.onerror = t.onabort = () => reject(t.error);
    });
    return {
        async count() {
            return req(tx('readonly').count());
        },
        async keys() {
            return req(tx('readonly').getAllKeys());
        },
        async all() {
            const s = tx('readonly');
            const [keys, values] = await Promise.all([req(s.getAllKeys()), req(s.getAll())]);
            return keys.map((k, i) => [k, values[i]]);
        },
        // all(), but the files lazy(key) names (the game's movies and
        // music, most of its size) without their bytes: [key, {lazy: true,
        // size, mtime}], their sizes kept in meta 'sizes' ({key: [size,
        // mtime]}, each read once where it lacks one); the others' values
        // read a run of neighbouring keys at a time, as all() would
        async allButLazy(lazy) {
            const keys = await req(tx('readonly').getAllKeys());
            const out = [], runs = [];
            let run = null;
            for (const k of keys) {
                if (lazy(k)) {
                    run = null;
                    out.push([k, null]);
                } else {
                    if (!run)
                        runs.push(run = []);
                    run.push(k);
                    out.push([k, undefined]);
                }
            }
            const values = new Map();
            await Promise.all(runs.map(async (r) => {
                const v = await req(tx('readonly').getAll(IDBKeyRange.bound(r[0], r[r.length - 1])));
                r.forEach((k, i) => values.set(k, v[i]));
            }));
            const sizes = (await req(db.transaction(META, 'readonly').objectStore(META).get('sizes'))) || {};
            let added = false;
            for (const e of out) {
                if (e[1] !== null) {
                    e[1] = values.get(e[0]);
                    continue;
                }
                if (!sizes[e[0]]) {
                    const v = await req(tx('readonly').get(e[0]));
                    sizes[e[0]] = [v ? v.data.length : 0, v ? v.mtime : 0];
                    added = true;
                }
                e[1] = {lazy: true, size: sizes[e[0]][0], mtime: sizes[e[0]][1]};
            }
            if (added) {
                const t = db.transaction(META, 'readwrite');
                t.objectStore(META).put(sizes, 'sizes');
                await done(t);
            }
            return out;
        },
        // entries: [[path, Uint8Array, mtime]]
        // (a file written or removed: its size noted in meta 'sizes' forgotten)
        async putMany(entries) {
            const t = db.transaction([FILES, META], 'readwrite');
            const s = t.objectStore(FILES);
            for (const [k, data, mtime] of entries)
                s.put({data, mtime: mtime || Date.now()}, k);
            forgetSizes(t, entries.map((e) => e[0]));
            return done(t);
        },
        async remove(k) {
            const t = db.transaction([FILES, META], 'readwrite');
            t.objectStore(FILES).delete(k);
            forgetSizes(t, [k]);
            return done(t);
        },
        async clear() {
            const t = db.transaction([FILES, META], 'readwrite');
            t.objectStore(FILES).clear();
            t.objectStore(META).clear();
            return done(t);
        },
        async getMeta(k) {
            return req(db.transaction(META, 'readonly').objectStore(META).get(k));
        },
        async setMeta(k, v) {
            const t = db.transaction(META, 'readwrite');
            t.objectStore(META).put(v, k);
            return done(t);
        },
        async get(k) {
            return req(tx('readonly').get(k));
        },
        async hdClear() {
            const t = db.transaction(HD, 'readwrite');
            t.objectStore(HD).clear();
            return done(t);
        },
    };
}
