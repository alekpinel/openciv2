#!/usr/bin/env python3
"""A replay of a bot's game, from its recording (CIV2BOT_RECORD), as one HTML page:
the map turn by turn (the land as the bot had seen it, the cities, its units and
the others' it saw), the figures, the other civilizations and what happened (the
game's messages, the questions answered, the bot's own notes: Bot.note).

    python3 tools/bots/replay.py run/session.jsonl replay.html [--title TITLE]

The page is tools/bots/replay_page.html, the data put in it.  Standard library only.
"""
import argparse
import json
import os
import sys

ROUTINE = ('research', 'research_goal', 'city_name', 'take_advance')   # (not in the log)


def unit_class(t):
    if t['domain'] == 2 or t['domain'] == 1:
        return 3
    if t['role'] == 5:
        return 2
    if t['role'] == 6:
        return 4
    if t['role'] == 1 or (0 < t['attack'] <= t['defense']):
        return 1
    if t['attack'] > 0:
        return 0
    return 5


def build(path):
    hello = None
    turns, events = [], []
    names = {}
    seen_first = {}
    terrain = {}
    current = None
    for line in open(path):
        rec = json.loads(line)
        if rec['from'] == 'note':
            if current is not None:
                events.append([current, 'note', rec['text']])
            continue
        m = rec['message']
        kind = m.get('type')
        if rec['from'] == 'game' and kind == 'hello':
            hello = m
        elif rec['from'] == 'game' and kind == 'turn':
            current = m['turn']
            ut = hello['unit_types']
            for o in m['others']:
                names[o['civ']] = o['name']
            for s in m['squares']:
                p = (s[0], s[1])
                terrain[p] = s[2]
                seen_first.setdefault(p, current)
            civ = m['civ']
            turns.append({
                't': current, 'y': m['year'], 'g': civ['gold'], 'gov': civ['government'],
                'r': [civ['tax'], civ['science'], civ['luxury']], 'a': len(civ['advances']),
                'res': civ['researching'],
                'c': [[c['x'], c['y'], c['size'], c['name']] for c in m['cities']],
                'e': [[c['x'], c['y'], c['owner'], c['size'], c['name']] for c in m['seen_cities']],
                'u': [v for u in m['units'] for v in (u['x'], u['y'], unit_class(ut[u['type']]))],
                's': [v for u in m['seen_units'] for v in (u['x'], u['y'], u['owner'], unit_class(ut[u['type']]))],
                'o': [[o['civ'], 'war' if o['war'] else 'peace' if o['peace'] else 'cease-fire' if o['ceasefire']
                       else 'contact'] for o in m['others']],
                'n': len(m['units']),
            })
        elif rec['from'] == 'game' and kind == 'message' and current is not None:
            text = ' '.join(m.get('text', [])).strip()
            if text:
                events.append([current, 'victory' if m.get('victory') else 'message', text])
        elif rec['from'] == 'game' and kind == 'question' and current is not None and m.get('ask') \
                and m['ask'] not in ROUTINE:
            events.append([current, 'ask', m['ask'] + (' (%s)' % names.get(m['civ'], m['civ'])
                                                      if m.get('civ') is not None else '')])
        elif rec['from'] == 'game' and kind == 'game_over':
            events.append([current, 'end', 'Game over: %s, %s, score %d, %d' % (
                m['reason'], m.get('outcome', 'won' if m['won'] else 'lost'), m['score'], m['year'])])
    if hello is None or not turns:
        sys.exit('replay: no hello or no turns in ' + path)
    W, H = hello['map']['width'], hello['map']['height']
    cols = W // 2
    ter = [255] * (cols * H)
    first = [0] * (cols * H)
    for (x, y), k in terrain.items():
        i = y * cols + x // 2
        ter[i] = k
        first[i] = seen_first[(x, y)]
    me = hello['civ']
    return {
        'cols': cols, 'rows': H, 'me': me, 'ter': ter, 'first': first, 'turns': turns, 'events': events,
        'civs': {str(k): v for k, v in names.items()},
        'gov': hello['governments'], 'adv': [a['name'] for a in hello['advances']],
        'tname': [t['name'] for t in hello['terrain']],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('record')
    ap.add_argument('out')
    ap.add_argument('--title', default='Bot game replay')
    a = ap.parse_args()
    data = build(a.record)
    tpl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'replay_page.html')).read()
    js = json.dumps(data, separators=(',', ':')).replace('</', '<\\/')
    html = tpl.replace('__TITLE__', a.title.replace('<', '&lt;')).replace('__DATA__', js)
    open(a.out, 'w').write(html)
    print('replay: %d turns, %d events, %d KB -> %s' % (len(data['turns']), len(data['events']),
                                                          len(html) // 1024, a.out))


if __name__ == '__main__':
    main()
