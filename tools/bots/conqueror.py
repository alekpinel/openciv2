#!/usr/bin/env python3
"""A bot for OpenCiv2 that plays to win by conquest (docs/BOTS.md).

With --new (CIV2_START=new) it chooses the game: a small world, Chieftain,
three civilizations, villages only (CONQ_WORLD=Normal or Large,
CONQ_CIVS=4 to 7 and CONQ_LEVEL=1 to 5, Warlord to Deity, choose
others).  Then: settlers found cities up to a
dozen, each city keeps a fortified defender, research goes to the advances
that bring better soldiers (and Monarchy, then a revolution), and the rest
of the production is attackers, which explore until an enemy city is known
and then march on the nearest one and attack what stands next to them.
When no enemy is left to reach by land, two ships explore the seas, and the
attackers gather in a port, board ships and land next to an enemy city.

    CIV2_BOT="python3 tools/bots/conqueror.py" build/OpenCiv2 --new

Standard library only; what it does goes to its standard error.
"""
import json
import os
import random
import sys

from civ2bot import Ask, Bot, EndTurn, Role, answer_id, answer_role, option_with

rules = {}
rand = random.Random(7)
me = None
W = H = 0
_env = os.environ
# the set-up's answers, by option id: world 0 small, 1 normal, 2 large;
# difficulty 0 Chieftain to 5 Deity; rivals: 7 - the civilizations;
# barbarians 0 villages only
WORLD_SIZES = {'Small': 0, 'Normal': 1, 'Large': 2}
SETUP = {Ask.WORLD_SIZE: WORLD_SIZES.get(_env.get('CONQ_WORLD', 'Small'), 0),
         Ask.DIFFICULTY: int(_env.get('CONQ_LEVEL', '0')),     # 0 Chieftain ... 5 Deity
         Ask.RIVALS: 7 - int(_env.get('CONQ_CIVS', '3')),
         Ask.BARBARIANS: 0}
GOAL = _env.get('CONQ_GOAL', 'conquest')      # conquest or space
TARGET_CITIES = 12
WANT_GOV = ['Monarchy', 'Communism']
if GOAL == 'space':
    WANT_GOV = ['Republic', 'Monarchy']
log_turn = 0
DEBUG = _env.get('CONQ_DEBUG')


def log(*a):
    print('conqueror:', *a, file=sys.stderr, flush=True)


# ---- rules ----

def utype(name):
    for t in rules['unit_types']:
        if t['name'] == name:
            return t
    return None


def adv_id(name):
    for a in rules['advances']:
        if a['name'] == name:
            return a['id']
    return None


def imp_id(name):
    for i in rules['improvements']:
        if i['name'].lower() == name.lower():       # (the rules' MarketPlace)
            return i['id']
    return None


def can_have(t, known):
    # requires -1: nothing; -2: never (the rules' placeholders, Extra Ship ...)
    return (t['requires'] == -1 or t['requires'] in known) and (t['obsolete_by'] < 0 or t['obsolete_by'] not in known)


def land_soldiers(known):
    return [t for t in rules['unit_types'] if t['domain'] == 0 and t['role'] not in (5, 6, 7)
            and t['cost'] > 0 and can_have(t, known) and not t['name'].startswith('Extra')]


def best_attacker(known, skip=()):
    c = [t for t in land_soldiers(known) if t['attack'] > t['defense'] and t['id'] not in skip]
    return max(c, key=lambda t: (t['attack'] * t['hp'] * t['firepower'] * (1.3 if t['move'] > 3 else 1), -t['cost']),
               default=None)


def best_defender(known, skip=()):
    c = [t for t in land_soldiers(known) if t['defense'] >= t['attack'] and t['id'] not in skip]
    return max(c, key=lambda t: (t['defense'] * t['hp'] * t['firepower'], -t['cost']), default=None)


# ---- the map: x doubled, squares where x + y is even ----

def dist(a, b):
    dx = abs(a[0] - b[0])
    if not rules['map']['flat']:
        dx = min(dx, W - dx)
    return (dx + abs(a[1] - b[1])) // 2


def neighbours(p):
    out = []
    for dx, dy in rules['directions']:
        x, y = p[0] + dx, p[1] + dy
        if not rules['map']['flat']:
            x %= W
        if 0 <= y < H:
            out.append((x, y))
    return out


# ---- questions ----

RESEARCH_BONUS = {'Monarchy': 400, 'Bronze Working': 60, 'Ceremonial Burial': 80, 'Code of Laws': 90,
                  'Alphabet': 70, 'Warrior Code': 50, 'Horseback Riding': 60, 'Iron Working': 60,
                  'Mathematics': 70, 'Feudalism': 150, 'Currency': 40, 'Writing': 40,
                  'The Wheel': 50, 'Bridge Building': 60, 'Monotheism': 120, 'Philosophy': 60,
                  'Gunpowder': 300, 'Conscription': 250, 'Leadership': 200, 'Metallurgy': 150,
                  'Communism': 120, 'Tactics': 200, 'Machine Tools': 200, 'Mobile Warfare': 250}


NAVY_BONUS = {'Map Making': 500, 'Seafaring': 120, 'Navigation': 250, 'Magnetism': 200,
              'Physics': 60, 'Amphibious Warfare': 150, 'Industrialization': 120}
need_navy = False            # (no enemy reachable by land: ships wanted)


SPACE_ADVANCES = ('Space Flight', 'Plastics', 'Superconductor')
_space_path = None


def space_path():
    """The advances on the way to a spaceship."""
    global _space_path
    if _space_path is None:
        by = {a['id']: a for a in rules['advances']}
        todo = [adv_id(n) for n in SPACE_ADVANCES]
        _space_path = set()
        while todo:
            a = todo.pop()
            if a is None or a < 0 or a in _space_path or a not in by:
                continue
            _space_path.add(a)
            todo.extend(by[a]['requires'])
    return _space_path


def research_choice(q, known):
    """The option to research: by its advance (the option's "advance")."""
    best, score = None, None
    by = {a['id']: a for a in rules['advances']}
    for o in q['options']:
        if o.get('disabled') or o.get('advance') not in by:
            continue
        a = by[o['advance']]
        if GOAL == 'space':
            s = (1000 if a['id'] in space_path() else 0) + (300 if a['name'] in ('Monarchy', 'The Republic') else 0)
            s -= a['epoch'] * 50
        else:
            s = RESEARCH_BONUS.get(a['name'], 0) + (NAVY_BONUS.get(a['name'], 0) if need_navy else 0)
        for t in rules['unit_types']:
            if t['requires'] == a['id'] and t['domain'] == 0 and GOAL == 'conquest':
                s += t['attack'] * 10 + t['defense'] * 5
        s -= a['epoch'] * 5
        if score is None or s > score:
            best, score = o['id'], s
    return best


# what the bot says to the others: conquest wants war, space peace
WAR_ANSWERS = {Ask.CEASEFIRE: Role.REFUSE, Ask.PEACE: Role.REFUSE, Ask.ALLIANCE: Role.REFUSE,
               Ask.TRIBUTE: Role.REFUSE, Ask.SWEETENER: Role.REFUSE, Ask.SELL_ADVANCE: Role.REFUSE,
               Ask.DEMAND_ADVANCE: Role.REFUSE, Ask.EXCHANGE_ADVANCES: Role.ACCEPT,
               Ask.CEASEFIRE_FOR_GOLD: Role.REFUSE, Ask.CEASEFIRE_FOR_ADVANCE: Role.REFUSE,
               Ask.SURRENDER: Role.REFUSE, Ask.PEACE_FOR_GOLD: Role.REFUSE, Ask.DECLARE_WAR: Role.DECLARE,
               Ask.BREAK_PEACE: Role.BREAK, Ask.BREAK_CEASEFIRE: Role.BREAK, Ask.ATTACK_RECENT_ALLY: Role.BREAK}
PEACE_ANSWERS = {Ask.CEASEFIRE: Role.ACCEPT, Ask.PEACE: Role.ACCEPT, Ask.ALLIANCE: Role.REFUSE,
                 Ask.SWEETENER: Role.REFUSE, Ask.SELL_ADVANCE: Role.REFUSE, Ask.DEMAND_ADVANCE: Role.GIVE,
                 Ask.EXCHANGE_ADVANCES: Role.ACCEPT,
                 Ask.CEASEFIRE_FOR_GOLD: Role.ACCEPT, Ask.CEASEFIRE_FOR_ADVANCE: Role.ACCEPT,
                 Ask.SURRENDER: Role.ACCEPT, Ask.PEACE_FOR_GOLD: Role.ACCEPT, Ask.DECLARE_WAR: Role.CANCEL,
                 Ask.BREAK_PEACE: Role.CANCEL, Ask.BREAK_CEASEFIRE: Role.CANCEL, Ask.ATTACK_RECENT_ALLY: Role.CANCEL}


def answer(q, known=()):
    """A question's answer, by its "ask" and its options' roles."""
    ask = q.get('ask')
    if ask in SETUP and option_with(q, id=SETUP[ask]):
        return answer_id(SETUP[ask])
    if ask in (Ask.RESEARCH, Ask.RESEARCH_GOAL) and rules:
        a = research_choice(q, known)
        if a is not None:
            log('research:', rules['advances'][a]['name'])
            return answer_id(a)
    if ask == Ask.GOVERNMENT:
        for g in WANT_GOV:
            o = option_with(q, government=rules['governments'].index(g))
            if o:
                log('government:', g)
                return answer_id(o['id'])
    if ask == Ask.REVOLUTION:
        return answer_role(q, Role.YES)
    if ask == Ask.KEEP_PLAYING:
        return answer_role(q, Role.STOP)
    if ask == Ask.LAUNCH and GOAL == 'space':
        chance = q.get('chance', 0)
        # (late: the flight from now would arrive near the game's end, 2020)
        late = last_arrival >= 2005 or this_year >= 1990
        log('spaceship: %s (%d%% likely)' % ('launch' if chance >= 80 or late else 'not yet', chance))
        return answer_role(q, Role.LAUNCH if chance >= 80 or late else Role.CANCEL)
    if ask in (Ask.SPACESHIP_COMPONENT, Ask.SPACESHIP_MODULE):
        # the kind there are fewest of (the turn's counts: those built since added)
        p = list(last_parts)
        kinds = [(Role.PROPULSION, 1), (Role.FUEL, 2)] if ask == Ask.SPACESHIP_COMPONENT else \
            [(Role.HABITATION, 3), (Role.LIFE_SUPPORT, 4), (Role.SOLAR, 5)]
        role, i = min(kinds, key=lambda k: p[k[1]])
        last_parts[i] += 1
        log('spaceship:', role)
        return answer_role(q, role)
    if ask == Ask.TRIBUTE and GOAL == 'space':
        return answer_role(q, Role.PAY if q.get('gold', 0) <= 100 else Role.REFUSE)
    answers = PEACE_ANSWERS if GOAL == 'space' else WAR_ANSWERS
    if ask in answers:
        log('talks:', ask, 'with', q.get('civ'), '->', answers[ask])
        return answer_role(q, answers[ask])
    # the spaceship's report: its own Launch button
    if GOAL == 'space' and 'Launch' in [b.strip() for b in q.get('buttons', [])]:
        own = [b.strip() for b in q['buttons'] if b.strip() not in ('ok', 'cancel', 'help')]
        log('spaceship: LAUNCH')
        return {'button': own.index('Launch') + 1}
    if DEBUG and (q.get('options') or q.get('fields')):
        log('question:', q.get('section'), q.get('title'), '-> default')
    return {}


def on_message(msg):
    text = ' '.join(msg.get('text', []))
    if msg.get('victory'):
        log('VICTORY:', text)
    if msg.get('section') in ('DESTROYED', 'CIVDESTROYED') or 'destroyed' in text or 'capture' in text:
        log('message:', text[:160])


class Conqueror(Bot):
    known = ()

    def on_hello(self, hello):
        global me, W, H
        rules.update(hello)
        me = hello['civ']
        snap = _env.get('CONQ_SNAP')
        if snap:
            with open(snap + '/hello.json', 'w') as f:
                json.dump(hello, f)
        W, H = hello['map']['width'], hello['map']['height']
        log('playing civilization', me, 'on a map of', W // 2, 'x', H)

    def on_turn(self, turn):
        self.known = set(turn['civ']['advances'])
        play(turn)

    def on_question(self, q):
        return answer(q, self.known)

    def on_message(self, m):
        on_message(m)

    def on_game_over(self, g):
        log('GAME OVER:', g['reason'], 'won' if g['won'] else 'lost', 'score', g['score'],
            'turn', g['turn'], 'year', g['year'])


BOT = Conqueror()


def act(known=(), **action):
    r = BOT.act(action)
    if DEBUG or not r['ok']:
        u = r.get('unit')
        log('  ', action, 'ok' if r['ok'] else 'FAILED: ' + r.get('error', ''),
            '-> at', (u['x'], u['y']) if u else None, 'orders', u['orders'] if u else None)
    return r


# ---- a turn ----

class Turn:
    def __init__(self, t):
        self.t = t
        self.known = set(t['civ']['advances'])
        self.squares = {(s[0], s[1]): s for s in t['squares']}
        self.my_cities = {(c['x'], c['y']): c for c in t['cities']}
        self.enemy_cities = {(c['x'], c['y']): c for c in t['seen_cities']}
        self.enemy_units = {}
        for u in t['seen_units']:
            self.enemy_units.setdefault((u['x'], u['y']), []).append(u)
        self.units = t['units']
        self.cont = {}
        n = 0
        for p in self.squares:
            if self.land(p) and p not in self.cont:
                n += 1
                todo = [p]
                self.cont[p] = n
                while todo:
                    q = todo.pop()
                    for r in neighbours(q):
                        if r not in self.cont and self.land(r):
                            self.cont[r] = n
                            todo.append(r)
        self.home = {self.cont.get(c) for c in self.my_cities}

    def ocean(self, p):
        s = self.squares.get(p)
        return s is not None and s[2] == 10

    def coastal(self, p):
        return any(self.ocean(n) for n in neighbours(p))

    def at_sea(self, u):
        return self.ocean((u['x'], u['y'])) and rules['unit_types'][u['type']]['domain'] == 0

    def land(self, p):
        s = self.squares.get(p)
        return s is not None and s[2] != 10

    def city_site_ok(self, p):
        if not self.land(p) or p in self.enemy_units:
            return False
        if self.squares[p][2] in (6, 7, 8):     # (no cities on the poor squares: glacier, hills?, ...)
            pass
        cities = list(self.my_cities) + list(self.enemy_cities)
        return all(dist(p, c) >= 3 for c in cities) and all(dist(p, c) >= 5 for c in self.enemy_cities)

    def frontier(self, cont=None):
        """Seen land squares next to unseen ones (on a continent)."""
        out = []
        for p in self.squares:
            if self.land(p) and (cont is None or self.cont.get(p) == cont) and \
                    any(n not in self.squares for n in neighbours(p)):
                out.append(p)
        return out

    def sea_frontier(self):
        """Seen ocean next to unseen squares, nearer the land first."""
        return [p for p in self.squares if self.ocean(p) and any(n not in self.squares for n in neighbours(p))]


unbuildable = set()          # (unit types a city refused, until a new advance)
last_known = set()


this_year = -4000
last_parts = [0] * 6         # (the spaceship's parts, as the turn said)
last_arrival = 0             # (its arrival, launched now)


def play(t):
    global log_turn, last_known, this_year, last_arrival
    this_year = t["year"]
    last_arrival = t['civ']['spaceship']['arrival_year']
    last_parts[:] = t['civ']['spaceship']['parts']
    T = Turn(t)
    snap = __import__('os').environ.get('CONQ_SNAP')
    if snap and t['turn'] % 25 == 0:
        with open('%s/snap_%03d.json' % (snap, t['turn']), 'w') as f:
            json.dump(t, f)
    if set(t['civ']['advances']) != last_known:
        last_known = set(t['civ']['advances'])
        unbuildable.clear()
    civ = t['civ']
    known = T.known
    if t['turn'] - log_turn >= 10 or t['turn'] < 3:
        log_turn = t['turn']
        log('turn', t['turn'], 'year', t['year'], 'gold', civ['gold'], 'cities', len(t['cities']),
            'units', len(t['units']), 'enemy cities known', len(T.enemy_cities),
            'others', [(o['name'], 'war' if o['war'] else 'peace' if o['peace'] else '-') for o in t['others']],
            'government', rules['governments'][civ['government']])
    # government: a revolution once Monarchy (or Communism) is known
    gov = rules['governments'][civ['government']]
    if GOAL == 'space':
        if gov in ('Despotism', 'Monarchy') and adv_id('The Republic') in known:
            log('revolution')
            act(known, action='revolution')
        elif gov == 'Despotism' and adv_id('Monarchy') in known:
            log('revolution')
            act(known, action='revolution')
    elif gov == 'Despotism' and (adv_id('Monarchy') in known or adv_id('Communism') in known):
        log('revolution')
        act(known, action='revolution')
    # research, if nothing yet
    if civ['researching'] < 0:
        pass  # (the game asks)
    # a city in disorder: its citizens arranged by the game (entertainers)
    for c in t['cities']:
        if c['disorder']:
            r = act(known, action='arrange', city=c['index'])
            if r['ok'] and r.get('city'):
                c.update(r['city'])
    # rates: science high, tax enough; luxury when a city still riots
    riots = sum(1 for c in t['cities'] if c['unhappy'] > c['happy'])     # (disorder at the turn's end)
    most = civ['max_rate']
    lux = min(4, civ['luxury'] + 2) if riots else max(0, civ['luxury'] - 1)
    tax = 3 if civ['gold'] > 150 else 5 if civ['gold'] < 40 else 4
    if GOAL == 'space':
        tax = 3 if civ['gold'] > 100 else 4
    tax = min(tax, most)
    sci = min(most, 10 - tax - lux)
    lux = 10 - tax - sci
    if lux > most:
        tax = min(most, tax + lux - most)
        lux = 10 - tax - sci
    if (tax, sci) != (civ['tax'], civ['science']) and lux <= most:
        act(known, action='rates', tax=tax, science=sci)

    attacker = best_attacker(known, skip=unbuildable)
    defender = best_defender(known, skip=unbuildable)
    settlers = utype('Settlers')
    engineers = utype('Engineers')
    settler_ids = {x['id'] for x in (settlers, engineers) if x}
    n_settlers = sum(1 for u in T.units if u['type'] in settler_ids)

    # ---- the navy: ships, and the units they carry ----
    global need_navy
    land_targets = any(T.cont.get(c) in T.home for c in T.enemy_cities)
    land_frontier = any(T.frontier(c) for c in T.home if c)
    # (ships once nothing is left to attack by land: the land still unseen
    # may be out of reach, near the poles)
    need_navy = not land_targets and bool(T.my_cities) and (not land_frontier or t['turn'] > 120)
    T.port = None
    if need_navy:
        T.port = choose_port(T)
    used = navy(T, known) if need_navy and GOAL == 'conquest' else set()

    # ---- units ----
    claimed = set()
    for u in sorted(T.units, key=lambda u: u['type'] not in settler_ids):
        if u['moves_left'] <= 0 or u.get('automated') or u['id'] in used:
            continue
        at = (u['x'], u['y'])
        ut = rules['unit_types'][u['type']]
        if ut['domain'] != 0 or T.at_sea(u):
            if ut['domain'] == 2 and u['orders'] == -1 and not need_navy:
                act(known, action='sentry', unit=u['index'])
            continue
        if u['type'] in settler_ids:
            if u['orders'] not in (-1, 11):
                continue
            if len(T.my_cities) < TARGET_CITIES and T.city_site_ok(at):
                r = act(known, action='found_city', unit=u['index'])
                if r['ok'] and r['unit'] is None:
                    T.my_cities[at] = {'x': at[0], 'y': at[1]}
                    continue
            if len(T.my_cities) >= TARGET_CITIES:
                act(known, action='automate', unit=u['index'])
                continue
            if u['orders'] == 11:
                g = tuple(u['goto'])
                if T.city_site_ok(g):
                    claimed.add(g)
                    continue
            sites = [p for p in T.squares if T.city_site_ok(p) and p not in claimed and dist(p, at) <= 15
                     and T.cont.get(p) == T.cont.get(at)]
            if sites:
                g = min(sites, key=lambda p: (dist(p, at) + (0 if T.squares[p][2] in (1, 2, 3) else 2)))
                claimed.add(g)
                act(known, action='goto', unit=u['index'], to=list(g))
                continue
            # no site known: toward unseen land
            f = [p for p in T.frontier() if p not in claimed]
            if f:
                g = min(f, key=lambda p: dist(p, at) + rand.random())
                claimed.add(g)
                act(known, action='goto', unit=u['index'], to=list(g))
            else:
                act(known, action='automate', unit=u['index'])
            continue
        role_defender = ut['defense'] >= ut['attack']
        if role_defender and at in T.my_cities and GOAL == 'conquest':
            # more than two defenders in a city: the others explore and fight
            others = [v for v in T.units if (v['x'], v['y']) == at and v['index'] != u['index'] and is_defender(v)
                      and (v['orders'] in (1, 2) or v['index'] < u['index'])]
            if len(others) >= 2:
                role_defender = False
        if role_defender:
            if at in T.my_cities:
                here = [v for v in T.units if (v['x'], v['y']) == at and rules['unit_types'][v['type']]['defense'] >= rules['unit_types'][v['type']]['attack'] and v['index'] != u['index'] and v['orders'] in (1, 2)]
                if len(here) < 2 and u['orders'] not in (1, 2):
                    act(known, action='fortify', unit=u['index'])
                    continue
                if u['orders'] in (1, 2):
                    continue
            # to a city without a defender
            empty = [c for c in T.my_cities if not any((v['x'], v['y']) == c and rules['unit_types'][v['type']]['defense'] >= rules['unit_types'][v['type']]['attack'] for v in T.units)]
            if empty and u['orders'] != 11:
                act(known, action='goto', unit=u['index'], to=list(min(empty, key=lambda c: dist(c, at))))
                continue
            if at not in T.my_cities and u['orders'] != 11 and T.my_cities:
                act(known, action='goto', unit=u['index'], to=list(min(T.my_cities, key=lambda c: dist(c, at))))
            continue
        # an attacker
        if GOAL == 'space':
            if at not in T.my_cities and u['orders'] != 11 and T.my_cities:
                act(known, action='goto', unit=u['index'], to=list(min(T.my_cities, key=lambda c: dist(c, at))))
            elif at in T.my_cities and u['orders'] not in (1, 2):
                act(known, action='fortify', unit=u['index'])
            continue
        attack(T, u, ut, known)

    # ---- cities: a city keeps what it builds until it is done ----
    at_war = any(o['war'] for o in t['others'])
    settlers_coming = n_settlers + sum(1 for c in t['cities'] if settlers and c['building'].get('unit_type') == settlers['id'])
    temple = imp_id('Temple')
    walls = imp_id('City Walls')
    barracks = imp_id('Barracks')
    gold = civ['gold']
    for c in t['cities']:
        at = (c['x'], c['y'])
        here = [v for v in T.units if (v['x'], v['y']) == at]
        defenders = [v for v in here if is_defender(v)]
        b = c['building']
        cur = ('unit_type', b['unit_type']) if 'unit_type' in b else ('improvement', b.get('improvement'))
        need_def = defender and len(defenders) < (2 if at_war and c['size'] >= 3 else 1)
        if need_def:
            want = ('unit_type', defender['id'])
        elif (c['disorder'] or c['unhappy'] > c['happy']) and temple and temple not in c['improvements']:
            want = ('improvement', temple)
        elif need_navy and at == T.port and ship_wanted(T, known) and GOAL == 'conquest':
            want = ('unit_type', ship_wanted(T, known)['id'])   # (before settlers: the port is the biggest city)
        elif cur[0] == 'unit_type' and cur[1] in settler_ids and c['size'] >= 2:
            want = cur                      # (settlers under way)
        elif settlers and len(T.my_cities) >= TARGET_CITIES and c['size'] >= 4 and \
                settlers_coming < len(T.my_cities) // 3:
            want = ('unit_type', settlers['id'])       # (to improve the land, automated)
            settlers_coming += 1
        elif settlers and len(T.my_cities) + settlers_coming < TARGET_CITIES and \
                (c['size'] >= 3 or (c['size'] >= 2 and len(T.my_cities) < 4)) and not at_war_near(T, at):
            want = ('unit_type', settlers['id'])
            settlers_coming += 1
        elif GOAL == 'space' and space_build(T, c, known):
            want = space_build(T, c, known)
        elif at_war and walls and walls not in c['improvements'] and c['size'] >= 5 and near_enemy(T, at):
            want = ('improvement', walls)
        elif attacker and GOAL == 'conquest':
            want = ('unit_type', attacker['id'])
        elif GOAL == 'space' and cur[0] == 'improvement' and cur[1]:
            want = cur
        else:
            continue
        # keep a unit under way that is still worth having (no shields lost)
        # (an attacker of an older kind: finished, not changed)
        if cur[0] == 'unit_type' and want[0] == 'unit_type' and not need_def and want[1] not in settler_ids:
            cu = rules['unit_types'][cur[1]] if cur[1] is not None and cur[1] >= 0 else None
            if cu and cu['id'] not in unbuildable and can_have(cu, known) and cu['role'] not in (5,) \
                    and cu['attack'] > cu['defense'] and cu['domain'] == 0 and c['shield_box'] > 0:
                want = cur
        if want != cur:
            kind, n = want
            r = act(known, action='build', city=c['index'], **{kind: n})
            if not r['ok'] and kind == 'improvement':
                refused[(c['id'], n)] = t['turn']
            elif not r['ok'] and kind == 'unit_type' and rules['unit_types'][n]['domain'] == 2:
                pass                        # (a ship: the city not on the coast)
            elif not r['ok'] and kind == 'unit_type':
                unbuildable.add(n)
                alt = best_attacker(known, skip=unbuildable) or best_defender(known, skip=unbuildable)
                if alt:
                    act(known, action='build', city=c['index'], unit_type=alt['id'])
        # gold: a missing defender bought; spare gold buys soldiers (or spaceship parts)
        sparts = (imp_id('SS Structural'), imp_id('SS Component'), imp_id('SS Module'), imp_id('Apollo Program'))
        if (need_def and gold >= 60) or (gold > 400 and want[0] == 'unit_type' and want[1] not in settler_ids) or \
                (GOAL == 'space' and gold > 300 and want[0] == 'improvement' and want[1] in sparts):
            r = act(known, action='buy', city=c['index'])
            if r['ok']:
                gold = r['civ']['gold']
    # the spaceship: launched once it can be (its question: answer())
    if GOAL == 'space':
        sp = civ['spaceship']
        p = sp['parts']
        # (its report every third turn: the launch question says the chance)
        if sp['exists'] and not sp['launched'] and p[1] + p[2] >= 2 and p[3] + p[4] + p[5] >= 3 \
                and t['turn'] % 3 == 0:
            act(known, action='spaceship')
        if sp['launched'] and t['turn'] % 10 == 0:
            log('spaceship on its way: arrives', sp['arrival_year'])


refused = {}                 # (city id, improvement) -> turn refused


SCIENCE_ORDER = ('Library', 'Marketplace', 'Granary', 'Harbor', 'University', 'Aqueduct', 'Bank',
                 'Factory', 'Research Lab', 'Power Plant', 'Sewer System', 'Mass Transit')


def space_build(T, c, known):
    """A space game's production for a city: improvements, the Apollo Program, the parts."""
    turn = T.t['turn']
    def ok(name):
        i = imp_id(name)
        if i is None or i in c['improvements']:
            return None
        if refused.get((c['id'], i), -99) > turn - 8:
            return None
        imp = rules['improvements'][i - 1]
        if imp['requires'] >= 0 and imp['requires'] not in known:
            return None
        return ('improvement', i)
    sp = T.t['civ']['spaceship']
    p = sp['parts']
    if not sp['launched'] and adv_id('Space Flight') in known:
        big = max(T.t['cities'], key=lambda x: x['size'])
        if c['id'] == big['id'] and ok('Apollo Program') and not sp['exists']:
            return ok('Apollo Program')
        # the parts, built and under way in all the cities: structurals
        # first (a component or module counts only once they connect it)
        names = {imp_id(n): n for n in ('SS Structural', 'SS Component', 'SS Module')}
        alloc = T.__dict__.setdefault('space_alloc', {x['id']: names.get(x['building'].get('improvement'))
                                                       for x in T.t['cities']})
        alloc.pop(c['id'], None)
        have = {'SS Structural': p[0], 'SS Component': p[1] + p[2], 'SS Module': p[3] + p[4] + p[5]}
        for n in alloc.values():
            if n:
                have[n] += 1
        # (then pairs of components, each pair four more structurals: the
        # flight shorter, and each year over 15 of it costs 1% of the chance)
        for name, target, adv in (('SS Structural', 8, None), ('SS Component', 2, 'Plastics'),
                                  ('SS Module', 3, 'Superconductor'), ('SS Structural', 16, None),
                                  ('SS Component', 6, 'Plastics'), ('SS Structural', 24, None),
                                  ('SS Component', 10, 'Plastics'), ('SS Structural', 32, None),
                                  ('SS Component', 16, 'Plastics')):
            if have[name] < target and (adv is None or adv_id(adv) in known) and ok(name):
                alloc[c['id']] = name
                return ok(name)
    # (content citizens first: a city in disorder makes nothing)
    if c['size'] >= 5 and (c['disorder'] or c['unhappy'] >= c['happy']):
        for name in ('Temple', 'Marketplace', 'Colosseum', 'Cathedral'):
            w = ok(name)
            if w:
                return w
    for name in SCIENCE_ORDER:
        w = ok(name)
        if w:
            return w
    return None


# ---- the navy ----

missions = {}                # ship id -> {'phase', 'target', 'landing', 'shore', 'waited'}


def ships(T):
    return [u for u in T.units if rules['unit_types'][u['type']]['domain'] == 2]


def best_ship(known):
    c = [t for t in rules['unit_types'] if t['domain'] == 2 and t['hold'] > 0 and can_have(t, known)
         and t['id'] not in unbuildable and t['cost'] > 0]
    return max(c, key=lambda t: (t['hold'] >= 3, t['move'], t['hold'], -t['cost']), default=None)


def ship_wanted(T, known):
    """The ship the port should build, if one is wanted."""
    t = best_ship(known)
    if not t:
        return None
    mine = ships(T)
    coming = sum(1 for c in T.t['cities'] if 'unit_type' in c['building'] and
                 rules['unit_types'][c['building']['unit_type']]['domain'] == 2)
    # (exploring: two ships, and one more once a better ship than the first can be had)
    want = 2
    if mine and t['move'] > max(rules['unit_types'][s['type']]['move'] for s in mine):
        want = len(mine) + 1 if len(mine) < 4 else 0
    return t if len(mine) + coming < want else None


def overseas_targets(T):
    return [c for c in T.enemy_cities if T.cont.get(c) not in T.home]


def choose_port(T):
    """The coastal city of ours the ships sail from: the nearest to the enemy over the sea."""
    ports = [c for c in T.my_cities if T.coastal(c)]
    if not ports:
        return None
    far = overseas_targets(T)
    if far:
        return min(ports, key=lambda c: min(dist(c, e) for e in far))
    return min(ports, key=lambda c: (-T.my_cities[c].get('size', 0), c))


def landing_for(T, target):
    """An ocean square next to a land square next to target: (ocean, shore)."""
    best = None
    for shore in neighbours(target):
        if not T.land(shore) or shore in T.enemy_cities or shore in T.enemy_units:
            continue
        for sea in neighbours(shore):
            if T.ocean(sea) and sea not in T.enemy_units:
                k = 0 if T.squares[shore][2] in (4, 5) else 1      # (hills or forest: better defended)
                if best is None or k < best[0]:
                    best = (k, sea, shore)
    return (best[1], best[2]) if best else None


def cargo(T, ship):
    at = (ship['x'], ship['y'])
    return [v for v in T.units if (v['x'], v['y']) == at and rules['unit_types'][v['type']]['domain'] == 0]


def navy(T, known):
    """Moves the ships (and the units they carry); the ids of the units moved."""
    used = set()
    port = T.port
    alive = {s['id'] for s in ships(T)}
    for k in list(missions):
        if k not in alive:
            log('a ship lost')
            del missions[k]
    far = overseas_targets(T)
    explorers = 0
    goals = [m.get('goal') for m in missions.values() if m.get('phase') == 'explore' and m.get('goal')]
    # (the fastest ships explore)
    by_speed = sorted(ships(T), key=lambda s: -rules['unit_types'][s['type']]['move'])
    for ship in by_speed:
        st = rules['unit_types'][ship['type']]
        at = (ship['x'], ship['y'])
        used.add(ship['id'])
        m = missions.setdefault(ship['id'], {'phase': 'gather', 'waited': 0})
        if st['hold'] <= 0:
            continue
        load = cargo(T, ship)
        for v in load:
            used.add(v['id'])
        # no target over the sea known: two ships explore
        if not far and not load:
            if explorers >= 2:
                if port and at != port and ship['orders'] != 11:
                    act(known, action='goto', unit=ship['index'], to=list(port))
                continue
            explorers += 1
            m['phase'] = 'explore'
            if ship['orders'] == 11 and m.get('goal') and m['goal'] in T.sea_frontier():
                continue
            tried = m.setdefault('tried', set())
            if m.get('goal') and at != m['goal'] and ship['orders'] != 11:
                tried.add(m['goal'])        # (out of reach: not tried again)
            others = [q for q in goals if q != m.get('goal')]
            f = [p for p in T.sea_frontier() if 2 <= p[1] < H - 2 and all(dist(p, q) > 2 for q in tried)
                 and all(dist(p, q) > 12 for q in others)]      # (not where the other explorer goes)
            if not f:
                continue
            g = min(f, key=lambda p: dist(p, at) + (0 if any(T.land(n) for n in neighbours(p)) else 3) + rand.random())
            m['goal'] = g
            goals.append(g)
            r = act(known, action='goto', unit=ship['index'], to=list(g))
            if not r['ok']:
                m['goal'] = None
            continue
        if m['phase'] == 'explore':
            m['phase'] = 'gather'
        # sailing to a landing (stuck three turns: another landing, another city)
        m['stuck'] = m.get('stuck', 0) + 1 if m.get('last_at') == at else 0
        m['last_at'] = at
        if m['phase'] == 'sail' and m['stuck'] >= 3:
            bad = m.setdefault('bad', set())
            bad.add(m['target'])
            log('no way to', T.enemy_cities.get(m['target'], {}).get('name'), ': another landing')
            far2 = [c for c in far if c not in bad] or far
            m['target'] = min(far2, key=lambda c: dist(c, at))
            lf = landing_for(T, m['target'])
            if lf:
                m['landing'], m['shore'] = lf
            m['stuck'] = 0
        if m['phase'] == 'sail':
            if m['target'] not in T.enemy_cities:
                m['phase'] = 'gather' if not load else 'sail'
                if far:
                    m['target'] = min(far, key=lambda c: dist(c, at))
                    lf = landing_for(T, m['target'])
                    if lf:
                        m['landing'], m['shore'] = lf
                        m['phase'] = 'sail'
            if m['phase'] == 'sail':
                if at == m['landing'] or dist(at, m['shore']) <= 1:
                    # land: each unit aboard steps ashore
                    shore = m['shore'] if dist(at, m['shore']) <= 1 else None
                    if shore is None or not T.land(shore):
                        cand = [n for n in neighbours(at) if T.land(n) and n not in T.enemy_units and n not in T.enemy_cities]
                        shore = min(cand, key=lambda n: dist(n, m['target'])) if cand else None
                    if shore:
                        for v in load:
                            r = act(known, action='move', unit=v['index'], to=list(shore))
                            if r['ok']:
                                log('landed', rules['unit_types'][v['type']]['name'], 'at', shore, 'near', T.enemy_cities.get(m['target'], {}).get('name'))
                    m['phase'] = 'gather'
                    m['waited'] = 0
                elif ship['orders'] != 11:
                    r = act(known, action='goto', unit=ship['index'], to=list(m['landing']))
                    if not r['ok']:
                        log('no way by sea to', m['landing'])
                        m['phase'] = 'gather'
                continue
        # gathering: to the boarding square next to the port; the units board
        if not port:
            continue
        boarding = [n for n in neighbours(port) if T.ocean(n) and n not in T.enemy_units]
        if not boarding:
            continue
        board = min(boarding, key=lambda n: min((dist(n, e) for e in far), default=0))
        if at != board:
            if not load and at != port and ship['orders'] != 11:
                act(known, action='goto', unit=ship['index'], to=list(board))
            elif at == port:
                act(known, action='move', unit=ship['index'], to=list(board))
            elif ship['orders'] != 11:
                act(known, action='goto', unit=ship['index'], to=list(board))
            continue
        # on the boarding square: the port's waiting attackers step aboard
        room = st['hold'] - len(load)
        waiting = [v for v in T.units if (v['x'], v['y']) == port and v['id'] not in used and
                   rules['unit_types'][v['type']]['domain'] == 0 and not is_defender(v) and
                   rules['unit_types'][v['type']]['role'] not in (5, 6, 7) and v['moves_left'] > 0]
        for v in waiting[:max(0, room)]:
            r = act(known, action='move', unit=v['index'], to=list(board))
            if r['ok'] and r['unit'] and (r['unit']['x'], r['unit']['y']) == board:
                load.append(v)
                used.add(v['id'])
                act(known, action='sentry', unit=v['index'])
        m['waited'] += 1
        full = len(load) >= st['hold'] or (load and m['waited'] > 6)
        if full and far:
            m['target'] = min(far, key=lambda c: dist(c, at))
            lf = landing_for(T, m['target'])
            if lf:
                m['landing'], m['shore'] = lf
                m['phase'] = 'sail'
                m['stuck'] = 0
                log('sails with', len(load), 'units for', T.enemy_cities[m['target']]['name'])
                r = act(known, action='goto', unit=ship['index'], to=list(m['landing']))
                if not r['ok']:
                    log('no way by sea to', m['landing'])
                    m['phase'] = 'gather'
    return used


def is_defender(v):
    vt = rules['unit_types'][v['type']]
    return vt['defense'] >= vt['attack'] and vt['role'] not in (5, 6, 7) and vt['domain'] == 0


def near_enemy(T, at, d=6):
    return any(dist(at, c) <= d for c in T.enemy_cities) or any(dist(at, p) <= 3 for p in T.enemy_units)


def at_war_near(T, at):
    return any(dist(at, p) <= 3 for p in T.enemy_units)


def attack(T, u, ut, known):
    at = (u['x'], u['y'])
    if u['hp'] * 2 < ut['hp']:
        # wounded: rest in a city
        if at in T.my_cities:
            if u['orders'] not in (1, 2):
                act(known, action='fortify', unit=u['index'])
            return
        if T.my_cities and u['orders'] != 11:
            act(known, action='goto', unit=u['index'], to=list(min(T.my_cities, key=lambda c: dist(c, at))))
        return
    if u['orders'] in (1, 2, 3) and at in T.my_cities:
        pass  # (woken below when there is somewhere to go)
    # next to an enemy: attack the weakest-looking (a city first)
    for n in neighbours(at):
        if n in T.enemy_cities or n in T.enemy_units:
            if n in T.enemy_units and all(e['owner'] == me for e in T.enemy_units[n]):
                continue
            r = act(known, action='move', unit=u['index'], to=list(n))
            if r['ok']:
                return
    here = T.cont.get(at)
    targets = [c for c in T.enemy_cities if T.cont.get(c) == here]
    if targets:
        g = min(targets, key=lambda c: dist(c, at))
        if u['orders'] == 11 and tuple(u['goto']) == g:
            return
        act(known, action='goto', unit=u['index'], to=list(g))
        return
    if u['orders'] == 11:
        return
    f = T.frontier(here) if not (T.port and overseas_targets(T)) else []
    if f:
        # nothing known here: explore (some stay home)
        if at in T.my_cities and sum(1 for v in T.units if (v['x'], v['y']) == at) <= 2:
            return
        g = min(f, key=lambda p: dist(p, at) + rand.random())
        act(known, action='goto', unit=u['index'], to=list(g))
        return
    # nothing more by land: to the port the ships sail from
    port = T.port
    if port and T.cont.get(port) == here:
        if at != port:
            act(known, action='goto', unit=u['index'], to=list(port))
        elif u['orders'] != 3:
            act(known, action='sentry', unit=u['index'])


if __name__ == '__main__':
    BOT.run()
