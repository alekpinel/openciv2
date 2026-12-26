#!/usr/bin/env python3
"""A bot for OpenCiv2 that plays to win by conquest (docs/BOTS.md).

With --new (CIV2_START=new) it chooses the game: a small world, Chieftain,
three civilizations, villages only (CONQ_WORLD=Normal or Large,
CONQ_CIVS=4 to 7 and CONQ_LEVEL=1 to 5, Warlord to Deity, choose
others).  Then:

- settlers found cities while there are good sites;
- research follows a list of goals (Monarchy, Currency, Writing, Feudalism,
  Monotheism, Invention, Gunpowder ... Mobile Warfare), each by its path;
- Monarchy, then Fundamentalism (Communism with CONQ_OFF=fundy);
- each city keeps a defender (two near the enemy), the best kind known: an
  older one is replaced, then disbanded;
- the cities away from the front build Libraries, MarketPlaces, Harbors,
  Universities, Aqueducts and Banks, the capital wonders (Michelangelo's,
  Leonardo's, Sun Tzu's, King Richard's), once there are attackers enough;
- one war at a time: peace with the others, the nearest civilization the
  target; peace when losing (cities lost), a surrender accepted;
- talks to trade advances with those at peace, Diplomats to steal them;
- attackers march on the target's nearest city and attack when the odds
  are fair (or several are there together);
- with no enemy left to reach by land, two ships explore the seas, and the
  attackers gather in a port, board ships and land next to an enemy city.

    CIV2_BOT="python3 tools/bots/conqueror.py" build/OpenCiv2 --new

Standard library only; what it does goes to its standard error.
"""
import importlib
import json
import re
import os
import random
import sys

from civ2bot import Ask, Bot, EndTurn, Role, answer_id, answer_role, option_with

rules = {}
rand = random.Random(7)
me = None
W = H = 0
_env = os.environ
LEVEL = int(_env.get('CONQ_LEVEL', '0'))
# (the changes since 2026-12-17 that can be turned off, to find which one made a game worse:
# CONQ_OFF=groups,roads,special,spacing,courthouse,diplomats,navigation,workers,tiles,sites,
# opening,capital,campaign,content,wonders,scouts,swarm)
OFF = set(x for x in _env.get('CONQ_OFF', '').split(',') if x)
# the set-up's answers, by option id: world 0 small, 1 normal, 2 large;
# difficulty 0 Chieftain to 5 Deity; rivals: 7 - the civilizations;
# barbarians 0 villages only
WORLD_SIZES = {'Small': 0, 'Normal': 1, 'Large': 2}
SETUP = {Ask.WORLD_SIZE: WORLD_SIZES.get(_env.get('CONQ_WORLD', 'Small'), 0),
         Ask.DIFFICULTY: LEVEL,     # 0 Chieftain ... 5 Deity
         Ask.RIVALS: 7 - int(_env.get('CONQ_CIVS', '3')),
         Ask.BARBARIANS: 0}
class _Self:
    """The bot as the strategy sees it: its state, read when asked."""
    def __getattr__(self, k):
        return globals()[k]


SELF = _Self()
# the strategy: what differs between ways to play (tools/bots/strategies, CONQ_STRATEGY)
STRATEGY = _env.get('CONQ_STRATEGY', 'expand')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
S = importlib.import_module('strategies.' + STRATEGY)
GOAL = _env.get('CONQ_GOAL', S.GOAL)          # conquest or space
WANT_GOV = list(S.WANT_GOV)
if GOAL == 'space':
    WANT_GOV = ['Republic', 'Monarchy']
elif 'fundy' in OFF:
    WANT_GOV = [g for g in WANT_GOV if g != 'Fundamentalism']
log_turn = 0
DEBUG = _env.get('CONQ_DEBUG')


def log(*a):
    print('conqueror:', *a, file=sys.stderr, flush=True)
    BOT.note(' '.join(str(x) for x in a))         # (in the recording: a replay's events)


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


def defends(t):
    """A unit type that guards cities: the rules' role 1 (Phalanx, Musketeers, Riflemen ...)."""
    return t['domain'] == 0 and t['role'] == 1 or (t['role'] not in (5, 6, 7) and t['domain'] == 0
                                                   and 0 < t['attack'] <= t['defense'])


def attacks(t):
    return t['domain'] == 0 and t['role'] == 0 and t['attack'] > t['defense']


def defence_value(t):
    return t['defense'] * t['hp'] * t['firepower']


def attack_value(t):
    return t['attack'] * t['hp'] * t['firepower'] * (1.3 if t['move'] > 3 else 1)


def best_attacker(known, skip=()):
    c = [t for t in land_soldiers(known) if attacks(t) and t['id'] not in skip]
    return max(c, key=lambda t: (attack_value(t), -t['cost']), default=None)


def cheapest_soldier(known, skip=()):
    """The cheapest unit that keeps martial law (a soldier: Warriors, Phalanx ...)."""
    c = [t for t in land_soldiers(known) if defends(t) and t['id'] not in skip and t['attack'] > 0
         and t['name'] != 'Fanatics']
    return min(c, key=lambda t: (t['cost'], -defence_value(t)), default=None)


def best_defender(known, skip=()):
    # (Fanatics: Fundamentalism's only)
    c = [t for t in land_soldiers(known) if defends(t) and t['id'] not in skip and
         (t['name'] != 'Fanatics' or this_gov == 'Fundamentalism')]
    return max(c, key=lambda t: (defence_value(t), -t['cost']), default=None)


# ---- the map: x doubled, squares where x + y is even ----

def dist(a, b):
    dx = abs(a[0] - b[0])
    if not rules['map']['flat']:
        dx = min(dx, W - dx)
    return (dx + abs(a[1] - b[1])) // 2


def wrap(p):
    return (p[0] % W if not rules['map']['flat'] else p[0], p[1])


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


NAVY_GOALS = ('Map Making', 'Navigation', 'Magnetism')
DEFENCE_GOALS = ('Feudalism', 'Gunpowder', 'Conscription')      # (losing: these first)


def path_to(name, known):
    """The advances still needed for name, itself included."""
    by = {a['id']: a for a in rules['advances']}
    out, todo = set(), [adv_id(name)]
    while todo:
        a = todo.pop()
        if a is None or a < 0 or a in known or a in out or a not in by:
            continue
        out.add(a)
        todo.extend(by[a]['requires'])
    return out


def research_choice(q, known):
    """The option to research: by its advance (the option's "advance")."""
    best, score = None, None
    by = {a['id']: a for a in rules['advances']}
    offered = {o['advance']: o['id'] for o in q['options'] if not o.get('disabled') and o.get('advance') in by}
    if GOAL == 'conquest':
        main = tuple(S.research_goals(SELF))
        goals = (DEFENCE_GOALS if losing or truce() else ()) + (NAVY_GOALS if need_navy else ()) + main
        for g in goals:
            path = path_to(g, known)
            here = [a for a in offered if a in path]
            if here:
                return offered[min(here, key=lambda a: (by[a]['epoch'], a))]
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


PEACE_ASKS = (Ask.CEASEFIRE, Ask.PEACE, Ask.CEASEFIRE_FOR_GOLD, Ask.CEASEFIRE_FOR_ADVANCE, Ask.PEACE_FOR_GOLD)
WAR_ASKS = (Ask.DECLARE_WAR, Ask.BREAK_PEACE, Ask.BREAK_CEASEFIRE, Ask.ATTACK_RECENT_ALLY)


struck = set()               # (the civilizations we declared war on)


def would_break(civ):
    """War declared, or a treaty broken, with civ (None: whoever is asked about)."""
    return ready and not losing and not truce(civ) and civ not in peace_with and \
        (civ is None or target_civ is None or civ == target_civ)


def conquest_answer(q):
    """The conquest's diplomacy: war on the target only; peace when losing."""
    ask, civ = q.get('ask'), q.get('civ')
    if ask == Ask.SURRENDER:
        return answer_role(q, Role.ACCEPT)          # (all their gold and advances)
    if ask in PEACE_ASKS:
        yes = losing or not ready or truce(civ) or civ in peace_with or \
            (civ is not None and target_civ is not None and civ != target_civ)
        if LEVEL >= 5 and civ == target_civ and civ in struck and not losing:
            yes = False                     # (Deity: our war, fought through: no cease-fire)
        return answer_role(q, Role.ACCEPT if yes else Role.REFUSE)
    if ask in WAR_ASKS:
        yes = would_break(civ)
        if yes and (civ if civ is not None else target_civ) is not None:
            struck.add(civ if civ is not None else target_civ)      # (a war of ours)
        return answer_role(q, (Role.DECLARE if ask == Ask.DECLARE_WAR else Role.BREAK) if yes else Role.CANCEL)
    if ask == Ask.TRIBUTE:
        return answer_role(q, Role.PAY if losing and q.get('gold', 0) <= last_gold else Role.REFUSE)
    if ask == Ask.DEMAND_ADVANCE:
        return answer_role(q, Role.GIVE if losing else Role.REFUSE)
    if ask == Ask.SELL_ADVANCE:
        return answer_role(q, Role.PAY if q.get('gold', 0) <= last_gold * 0.6 else Role.REFUSE)
    if ask == Ask.EXCHANGE_ADVANCES:
        return answer_role(q, Role.ACCEPT)
    if ask == Ask.AUDIENCE:
        return answer_role(q, Role.GRANT)
    if ask == Ask.ALLIANCE or ask == Ask.SWEETENER:
        return answer_role(q, Role.REFUSE)
    if ask == Ask.DIPLOMACY_MENU:
        # (the talks' plan: peace, an offer to trade advances; then farewell)
        while talk_plan:
            role = talk_plan.pop(0)
            if option_with(q, role=role):
                return answer_role(q, role)
        return answer_role(q, Role.FAREWELL)
    if ask == Ask.PROPOSAL:
        for role in proposal + [Role.TRADE_ADVANCES]:
            if option_with(q, role=role):
                return answer_role(q, role)
    if ask == Ask.DIPLOMAT_ACTION:
        for role in (Role.STEAL, Role.EMBASSY):
            if option_with(q, role=role):
                log('diplomat:', role)
                return answer_role(q, role)
    return None


def answer(q, known=()):
    """A question's answer, by its "ask" and its options' roles."""
    ask = q.get('ask')
    if q.get('section') == 'FATIGUE' and option_with(q, id=1):
        return answer_id(1)                 # (tired: they rest, not attack at part strength)
    if q.get('section') == 'CARAVANMENU':
        for o in q.get('options', []):
            if not o.get('disabled') and 'wonder' in o.get('text', '').lower():
                log('caravan: helps build the wonder')
                return answer_id(o['id'])
    if q.get('section') == 'DISBAND' and option_with(q, id=1):
        return answer_id(1)                 # ("Really disband?": yes, the bot chose it)
    if q.get('section') == 'GHOSTTOWN' and option_with(q, id=0):
        log('Settlers about to finish in a city of size 1: held off')
        return answer_id(0)                 # (not the city disbanded)
    if GOAL == 'conquest' and ask:
        a = conquest_answer(q)
        if a is not None:
            if ask not in (Ask.DIPLOMACY_MENU, Ask.PROPOSAL):
                log('talks:', ask, 'with', q.get('civ'), '->', a)
            return a
    if ask in SETUP and option_with(q, id=SETUP[ask]):
        return answer_id(SETUP[ask])
    if ask in (Ask.RESEARCH, Ask.RESEARCH_GOAL, Ask.TAKE_ADVANCE) and rules:
        a = research_choice(q, known)
        if a is not None:
            log('take:' if ask == Ask.TAKE_ADVANCE else 'research:', rules['advances'][a]['name'])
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


destroyed = set()            # (the civilizations destroyed, by their names)


def on_message(msg):
    text = ' '.join(msg.get('text', []))
    m = re.search(r'\) completes (.+?)\.', text)
    if m and rules.get('improvements'):
        k = imp_id(m.group(1))
        if k is not None and rules['improvements'][k - 1]['wonder']:
            wonders_gone[k] = True          # (built elsewhere: not to be begun)
    if re.search(r'civilization destroyed by', text):
        destroyed.add(text.split(' civilization')[0])
    if msg.get('city') and msg.get('civ') is not None:
        taken_by[msg['city']] = msg['civ']          # (note_captures: who took it)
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
        log('GAME OVER:', g['reason'], {'win': 'won', 'loss': 'lost'}.get(g.get('outcome'), 'not won'), 'score', g['score'],
            'turn', g['turn'], 'year', g['year'])


BOT = Conqueror()


moved = {}                   # unit index -> its square after its last action this turn


def act(known=(), quiet=False, **action):
    r = BOT.act(action)
    if r['ok'] and action.get('action') in ('move', 'goto') and 'unit' in action:
        moved[action['unit']] = (r['unit']['x'], r['unit']['y']) if r.get('unit') else None
    if DEBUG or (not r['ok'] and not quiet):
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

    def site_value(self, p):
        """A city's squares by the food they can give: grassland and the ocean (2 with a
        Harbor) most, plains, a river or a special more; hills, forest little, mountains none."""
        v = 0
        for dx, dy in rules['city_squares']:
            q = ((p[0] + dx) % W if not rules['map']['flat'] else p[0] + dx, p[1] + dy)
            s = self.squares.get(q)
            if not 0 <= q[1] < H:
                continue
            if s is None:
                v += 0.7                    # (unseen: about the average)
            else:
                v += SITE_FOOD.get(s[2], 0) + (0.5 if s[4] else 0) + (0.7 if s[3] else 0)
        if 'sites' not in OFF and p in self.squares:
            # (a new city lives on its own square and its best two or three: food there first)
            centre, best = self.first_food(p)
            v += 2 * (centre - 2) + 1.5 * sum(f - 1.5 for f in best)
            if 'shields' not in OFF:
                v += self.first_shields(p)
        return v

    def first_shields(self, p):
        """A site's worth in shields: a new city makes Settlers as fast as it makes forty shields,
        not as it grows: the best three squares that feed their own citizen or nearly."""
        def give(q):
            s = self.squares.get(q)
            if s is None:
                return 0
            f, h, _ = full_yield(s, False)
            return min(h, 3) * (1 if f >= 2 else 0.6 if f >= 1 else 0.2)
        ring = sorted((give(wrap((p[0] + dx, p[1] + dy))) for dx, dy in rules['city_squares'][:20]
                       if 0 <= p[1] + dy < H), reverse=True)
        return 2 * sum(ring[:3])

    def first_food(self, p):
        """The food of a city's own square there, and of its three best squares."""
        def food(q):
            s = self.squares.get(q)
            return 0 if s is None else SPECIALS[(s[2], s[3])][0] if (s[2], s[3]) in SPECIALS \
                else rules['terrain'][s[2]]['food']
        ring = sorted((food(wrap((p[0] + dx, p[1] + dy))) for dx, dy in rules['city_squares'][:20]
                       if 0 <= p[1] + dy < H), reverse=True)
        s = self.squares.get(p)
        return food(p) + (1 if s and s[2] in (0, 1, 2, 4) else 0), ring[:3]

    def city_site_ok(self, p):
        if not self.land(p) or p in self.enemy_units:
            return False
        if self.squares[p][2] in (5, 6, 7) or not 3 <= p[1] < H - 3:     # (nor near the poles)
            return False
        if 'sites' not in OFF:
            # (not where a new city cannot grow: a forest among hills)
            centre, best = self.first_food(p)
            if self.squares[p][2] in (3, 8, 9) or centre + (best[0] if best else 0) < 3:
                return False
        cities = list(self.my_cities) + list(self.enemy_cities)
        # (small cities close together, a square between: more of them, more shields and science,
        # each easier to keep calm)
        spacing, site_min = (S.CITY_SPACING, S.SITE_MIN)
        if 'spacing' in OFF or len(self.my_cities) < S.FIRST_SPREAD:
            spacing, site_min = (3, 12)     # (the first cities on the best sites, apart: the
            #                                 close ones fill in around them)
        if not (all(dist(p, c) >= spacing for c in cities) and all(dist(p, c) >= 5 for c in self.enemy_cities)):
            return False
        return self.site_value(p) >= site_min      # (the average square: about 0.8)

    def frontier(self, cont=None):
        """Seen land squares next to unseen ones (on a continent)."""
        out = []
        for p in self.squares:
            if self.land(p) and (cont is None or self.cont.get(p) == cont) and \
                    any(n not in self.squares for n in neighbours(p)):
                out.append(p)
        return out

    def foes(self):
        """The civilizations to fight: those at war with us, and the target."""
        f = {o['civ'] for o in self.t['others'] if o['war']}
        if destroyed:
            # (late: a civilization never met (one that rose again where another fell, its
            # Settlers wandering) is the last in the way of the conquest)
            met = {o['civ'] for o in self.t['others']}
            f |= {e['owner'] for us in self.enemy_units.values() for e in us if e['owner'] not in met}
            f |= {c['owner'] for c in self.enemy_cities.values() if c['owner'] not in met}
            f |= {civ for _, civ in foe_seen.values() if civ not in met}      # (seen lately)
        if target_civ is not None and ready and (target_civ in f or would_break(target_civ)):
            f.add(target_civ)           # (a treaty with it only if it would be broken: else every
                                        # attack asks, is called off, and the move is lost)
        if truce() and target_civ not in {o['civ'] for o in self.t['others'] if o['war']}:
            f.discard(target_civ)       # (the cease-fire made: kept)
        return f

    def sea_frontier(self):
        """Seen ocean next to unseen squares, nearer the land first."""
        return [p for p in self.squares if self.ocean(p) and any(n not in self.squares for n in neighbours(p))]


# (a site's squares: desert, plains, grassland, forest, hills, mountains, tundra, glacier,
# swamp, jungle, ocean)
SITE_FOOD = {0: 0.2, 1: 1, 2: 1.4, 3: 0.4, 4: 0.6, 5: 0, 6: 0.3, 7: 0, 8: 0.2, 9: 0.3, 10: 1}

unbuildable = set()          # (unit types a city refused, until a new advance)
last_known = set()


this_year = -4000
this_gov = 'Despotism'
n_cities = 0                 # (our cities, this turn)
n_ports = 0                  # (of them on the sea)
last_parts = [0] * 6         # (the spaceship's parts, as the turn said)
last_arrival = 0             # (its arrival, launched now)


MAX_CITIES = int(_env.get('CONQ_MAX_CITIES', S.MAX_CITIES or 255))     # (no limit but good sites: the game's is 255 in all)
losing = False               # (cities lost lately: peace sought, defence first)
ready = False                # (cities and an army enough for a war)
target_civ = None            # (the one civilization at war with, by choice)
last_gold = 0
talk_plan = []               # (the talks' menu, in order: answer())
talked = {}                  # civ -> the turn last talked with
talks_held = {}              # civ -> the talks held with it
proposal = []                # (the offer made in talks: maps or advances)
city_history = []            # (turn, cities)
stolen = set()               # (cities a Diplomat stole from)


# ---- the war's account: cities lost and taken, by civilization ----

captures = []                # (turn, 'lost' or 'took', civ, square): cities changing hands
_last_cities = None          # (ours: square -> name; theirs: square -> owner), last turn
taken_by = {}                # city name -> the civilization that took it (the game's message)
peace_with = set()           # (a second front: peace sought with these)
truce_until = -1             # (the target winning: a cease-fire until this turn)
truce_attacker = None        # (... or until a better attacker than this is known)


def note_captures(t):
    """Cities that changed hands since the last turn (seen in the turn, in any language).
    A city lost is out of sight: its captor is the civilization whose units stood next to
    it the turn before (filled in later if the city is seen again)."""
    global _last_cities
    mine = {(c['x'], c['y']): c['name'] for c in t['cities']}
    theirs = {(c['x'], c['y']): c['owner'] for c in t['seen_cities']}
    near = {}
    for u in t['seen_units']:
        for q in [(u['x'], u['y'])] + neighbours((u['x'], u['y'])):
            if q in mine:
                near.setdefault(q, set()).add(u['owner'])
    if _last_cities is not None:
        was_mine, was_theirs, was_near = _last_cities
        for p in was_mine:
            if p not in mine:
                civ = theirs.get(p)
                if civ is None:
                    civ = taken_by.get(was_mine[p])
                if civ is None and len(was_near.get(p, ())) == 1:
                    civ = next(iter(was_near[p]))
                captures.append((t['turn'], 'lost', civ, p))
        for p in mine:
            if p in was_theirs:
                captures.append((t['turn'], 'took', was_theirs[p], p))
        known = dict(was_theirs)
        known.update(theirs)
        theirs = {p: o for p, o in known.items() if p not in mine}
    taken_by.clear()
    for i, (tt, k, c, p) in enumerate(captures):
        if k == 'lost' and c is None and p in theirs:
            captures[i] = (tt, k, theirs[p], p)
    _last_cities = (mine, theirs, near)


def counted(kind, now, civ=all, turns=30):
    return sum(1 for tt, k, c, _ in captures if k == kind and tt > now - turns and (civ is all or c == civ))


def truce(civ=None):
    """A cease-fire with the target while it is winning."""
    return target_civ is not None and (civ is None or civ == target_civ) and this_turn < truce_until


def war_account(T, best):
    """Losing (everyone at once), a second front, the target winning: what the war needs now."""
    global losing, truce_until, truce_attacker
    now = T.t['turn']
    most = max(k for tt, k in city_history if tt >= now - 30)
    was = losing
    losing = GOAL == 'conquest' and counted('lost', now) >= max(2, most // 10)
    if losing != was:
        log('losing' if losing else 'no longer losing')
    # a second front: a civilization not the target taking our cities, or its attackers at them
    peace_with.clear()
    for tt, k, c, _ in captures:
        if k == 'lost' and tt > now - 30 and c is not None and c != target_civ:
            peace_with.add(c)
    war = {o['civ'] for o in T.t['others'] if o['war']}
    for p, us in T.enemy_units.items():
        for e in us:
            if e['owner'] in war and e['owner'] != target_civ and attacks(rules['unit_types'][e['type']]) \
                    and any(dist(p, c) <= 1 for c in T.my_cities):
                peace_with.add(e['owner'])
    # the target winning: a cease-fire, until defenders and better attackers
    # (not with an army that outnumbers theirs: two attackers or more for each of our cities, and
    # more than they were seen with; a city lost to a raid then is retaken, and the war goes on)
    army = sum(1 for u in T.units if attacks(rules['unit_types'][u['type']]) and not is_defender(u))
    theirs = sum(1 for us in T.enemy_units.values() for e in us if e['owner'] == target_civ)
    strong = army >= 2 * len(T.my_cities) and army >= 3 * theirs
    if LEVEL >= 5 and not losing:
        return                              # (Deity: the war fought through, no cease-fire)
    if target_civ is not None and now >= truce_until and not strong and \
            counted('lost', now, target_civ) - counted('took', now, target_civ) >= 2:
        truce_until = now + 20
        truce_attacker = best['id'] if best else None
        log('the war with civilization', target_civ, 'goes badly: a cease-fire sought until turn', truce_until)
    if truce() and best and best['id'] != truce_attacker:
        truce_until = now                   # (a stronger attacker: the war resumes)
        log('a better attacker,', best['name'], ': the war resumes')


this_turn = 0


def choose_target(T):
    """The civilization to fight: the one whose cities are nearest ours by land."""
    global target_civ
    if not T.my_cities or not T.enemy_cities:
        target_civ = None
        return
    best = {}
    for p, c in T.enemy_cities.items():
        d = min(dist(p, m) for m in T.my_cities) + (0 if T.cont.get(p) in T.home else 40)
        d += 60 if c['owner'] in peace_with else 0      # (a second front: peace, not a target)
        best[c['owner']] = min(best.get(c['owner'], 999), d)
    # (kept until its cities are gone, unless another is much nearer)
    if target_civ in best and best[target_civ] <= min(best.values()) + 10:
        return
    new = min(best, key=best.get)
    if new != target_civ:
        log('target: civilization', new)
    target_civ = new


def diplomacy(T, known):
    """Talks: peace with all but the target (with it too when losing); advances traded."""
    turn = T.t['turn']
    for o in T.t['others']:
        civ = o['civ']
        urgent = (civ in peace_with or truce(civ)) and o['war']
        blind = 'scouts' not in OFF and not any(c['owner'] == civ for c in T.enemy_cities.values())
        if turn - talked.get(civ, -99) < (3 if urgent else 6 if blind else 12):
            continue
        plan = []
        if o['war'] and (losing or not ready or civ != target_civ or truce(civ)):
            plan = [Role.PROPOSE_PEACE]
        elif not o['war'] and civ != target_civ:
            plan = ([Role.PROPOSE_PEACE] if o['ceasefire'] else []) + [Role.OFFER]
        elif not o['war'] and civ == target_civ and (losing or truce() or blind):
            plan = [Role.OFFER]
        if not plan:
            continue
        talked[civ] = turn
        talks_held[civ] = talks_held.get(civ, 0) + 1
        # (an offer: world maps swapped one time in two, advances traded the other)
        proposal[:] = [Role.SWAP_MAPS if blind or talks_held[civ] % 2 else Role.TRADE_ADVANCES]
        talk_plan[:] = plan
        log('talks with', o['name'], plan)
        act(known, action='talk', civ=civ)
        talk_plan[:] = []
        return                      # (one a turn)


def imp_ok(T, c, known, name):
    """('improvement', id) if the city can build name now, else None."""
    i = imp_id(name)
    if i is None or i in c['improvements']:
        return None
    if refused.get((c['id'], i), -99) > T.t['turn'] - 8:
        return None
    imp = rules['improvements'][i - 1]
    if imp['requires'] >= 0 and imp['requires'] not in known:
        return None
    return ('improvement', i)


forge_ids = set()            # (the military cities: veteran attackers, made at home elsewhere)
trade_ids = set()            # (the trade cities: every trade improvement)


def site_potential(T, c):
    """(shields, trade) a city's squares could give: hills, forest, mountains and specials
    for shields; the ocean, rivers, the grassland, plains and desert a road gives trade, and
    specials for trade."""
    sh = tr = 0
    for dx, dy in rules['city_squares'][:20]:
        s = T.squares.get(wrap((c['x'] + dx, c['y'] + dy)))
        if not s:
            continue
        ter = rules['terrain'][s[2]]
        sh += ter['shields'] + (2 if s[2] == 4 else 0) + (1 if s[3] and s[2] in (3, 4, 5) else 0)
        tr += ter.get('trade', 0) + (1 if s[4] else 0) + (1 if s[2] in (0, 1, 2) else 0) + \
            (1 if s[3] and s[2] in (0, 10) else 0)
    return sh, tr


def special_cities(T):
    """The military cities (one for each eight cities) and the trade cities (one for each ten),
    from ten cities and a city taken (before, every city's shields go on the first war's
    soldiers: Barracks and Libraries early cost the first attack, docs/BOTS.md), chosen away
    from the front: by what they make now and what their squares could give. Kept while they
    are ours."""
    global forge_ids, trade_ids
    cs = {x['id']: x for x in T.t['cities']}
    n = len(cs)
    started = bool(forge_ids or trade_ids) or 'special' in OFF or \
        (n >= S.SPECIAL_FROM and any(k == 'took' for _, k, _, _ in captures))
    if GOAL != 'conquest' or n < 6 or not started:
        forge_ids, trade_ids = set(), set()
        return

    def ok(i):
        return i in cs and not near_enemy(T, (cs[i]['x'], cs[i]['y']), 7)
    # (kept while ours: enemy units passing near would otherwise move the role about, and the
    # Barracks and Library built for it would be wasted)
    forge_ids = {i for i in forge_ids if i in cs}
    trade_ids = {i for i in trade_ids if i in cs and i not in forge_ids}
    pot = {i: site_potential(T, cs[i]) for i in cs if ok(i)}
    free = [i for i in pot if i not in forge_ids and i not in trade_ids]
    if 'special' in OFF:
        return
    while S.FORGES_PER and len(forge_ids) < max(1, n // S.FORGES_PER) and free:
        i = max(free, key=lambda i: (2 * cs[i]['shields'] + pot[i][0], i))
        forge_ids.add(i)
        free.remove(i)
        log('military city:', cs[i]['name'])
    while S.TRADES_PER and len(trade_ids) < max(1, n // S.TRADES_PER) and free:
        i = max(free, key=lambda i: (2 * cs[i]['trade'] + pot[i][1], i))
        trade_ids.add(i)
        free.remove(i)
        log('trade city:', cs[i]['name'])


TRADE_ORDER = (('Library', 0), ('MarketPlace', 0), ('Harbor', 0), ('Courthouse', 0), ('Aqueduct', 7),
               ('University', 0), ('Bank', 0), ('Sewer System', 11), ('Stock Exchange', 0), ('Research Lab', 0))


def rehome(T, known):
    """The military cities' attackers made at home in a city they are in that keeps fewer units
    than its government supports free: the military cities' shields go on new ones."""
    free = {'Republic': 0, 'Democracy': 0, 'Fundamentalism': 10}.get(this_gov, 3)
    if not forge_ids or not free:
        return
    by_index = {x['index']: x for x in T.t['cities']}
    forges = {x['index'] for x in T.t['cities'] if x['id'] in forge_ids}
    kept = {}
    for u in T.units:
        kept[u['home_city']] = kept.get(u['home_city'], 0) + 1
    for u in T.units:
        here = T.my_cities.get((u['x'], u['y']))
        if not here or u['home_city'] not in forges or here['index'] in forges or \
                not attacks(rules['unit_types'][u['type']]) or kept.get(here['index'], 0) >= free or \
                here['index'] not in by_index:
            continue
        r = act(known, action='home_city', unit=u['index'])
        if r['ok']:
            kept[here['index']] = kept.get(here['index'], 0) + 1
            kept[u['home_city']] -= 1
            u['home_city'] = here['index']


def relieve(T, known):
    """A unit standing in another city of ours than the one that keeps it up is made at home there
    if its city pays for it and that one would keep it free, or if its city can hardly pay
    (the game disbands what it cannot) and that one easily can."""
    free = {'Republic': 0, 'Democracy': 0, 'Fundamentalism': 10}.get(this_gov, 3)
    by_index = {x['index']: x for x in T.t['cities']}
    kept = {}
    for u in T.units:
        kept[u['home_city']] = kept.get(u['home_city'], 0) + 1
    left = lambda i: spare_shields(by_index[i], kept.get(i, 0))
    for u in sorted(T.units, key=lambda v: (left(v['home_city']) if v['home_city'] in by_index else 99, v['index'])):
        here, home = T.my_cities.get((u['x'], u['y'])), u['home_city']
        if not here or home not in by_index or here['index'] == home or here['index'] not in by_index or \
                kept[home] <= free or rules['unit_types'][u['type']]['role'] in (5, 7):
            continue
        i = here['index']
        if not (kept.get(i, 0) < free and here['id'] not in forge_ids or left(home) <= 1 and left(i) >= 4):
            continue
        r = act(known, action='home_city', unit=u['index'])
        if r['ok']:
            kept[i] = kept.get(i, 0) + 1
            kept[home] -= 1
            u['home_city'] = i


def trade_build(T, c, known):
    """The trade city's next trade improvement (its growth too: Harbor, Aqueduct, Sewer)."""
    for name, size in TRADE_ORDER:
        if c['size'] >= size and (name != 'Harbor' or T.coastal((c['x'], c['y']))):
            w = imp_ok(T, c, known, name)
            if w:
                return w
    return None


def econ_build(T, c, known):
    """A conquest city's improvement, if it is worth one now."""
    size, coastal = c['size'], T.coastal((c['x'], c['y']))
    trade = c['trade']
    palace = imp_id('Palace')
    capital = next(((x['x'], x['y']) for x in T.t['cities'] if palace in x['improvements']), None)
    far = capital is not None and dist(capital, (c['x'], c['y'])) >= 8 and this_gov != 'Communism' and \
        'courthouse' not in OFF
    for name, ok in (('Courthouse', far and size >= 3),   # (far from the capital: its trade lost to corruption)
                     ('Temple', size >= 5), ('Harbor', coastal and size >= 2), ('Library', trade >= 3),
                     ('MarketPlace', trade >= 7), ('Granary', size >= 6),
                     ('Aqueduct', size >= 7), ('Colosseum', size >= 8 and c['unhappy'] >= c['happy']),
                     ('University', size >= 6), ('Courthouse', size >= 6), ('Bank', size >= 7),
                     ('Cathedral', size >= 10 and c['unhappy'] >= c['happy']),
                     ('Factory', c['shields'] >= 12), ('Sewer System', size >= 11), ('Power Plant', c['shields'] >= 15)):
        if ok:
            w = imp_ok(T, c, known, name)
            if w:
                return w
    return None


def is_wonder(k):
    return k is not None and k > 0 and rules['improvements'][k - 1]['wonder']


def haul(T, u, known):
    """A caravan: to the wonder city, its shields added there (the game asks on arrival:
    answer()); none: it waits in a city."""
    at = (u['x'], u['y'])
    w = wonder_city(T)
    if w is None or not is_wonder(w['building'].get('improvement')):
        if at in T.my_cities:
            if u['orders'] not in (2, 3):
                act(known, action='sentry', unit=u['index'])
        elif T.my_cities and u['orders'] != 11:
            act(known, action='goto', unit=u['index'], to=list(min(T.my_cities, key=lambda c: dist(c, at))))
        return
    wp = (w['x'], w['y'])
    if at == wp:
        # (built there, or kept moving: out and back in, the question then asked)
        for n in neighbours(at):
            if T.land(n) and not T.enemy_units.get(n):
                act(known, action='move', unit=u['index'], to=list(n))
                return
        return
    if dist(at, wp) == 1:
        act(known, action='move', unit=u['index'], to=list(wp))
    elif u['orders'] != 11 or tuple(u['goto']) != wp:
        act(known, action='goto', unit=u['index'], to=list(wp))


def winning(T):
    """The war being won: cities taken lately, more than lost, and no cease-fire sought."""
    now = T.t['turn']
    took = counted('took', now, turns=50)
    return not losing and not truce() and took >= 2 and took > counted('lost', now, turns=50)


def wonder_city(T):
    """The city building our wonder: the one under way, else the best producing one away from
    the front; None with fewer than five cities, or at war unless it is being won (a wonder
    begun is finished)."""
    for x in T.t['cities']:
        if is_wonder(x['building'].get('improvement')):
            return x
    if (T.at_war and not winning(T)) or len(T.t['cities']) < 5:
        return None
    ok = [x for x in T.t['cities'] if not near_enemy(T, (x['x'], x['y']), 7)]
    return max(ok, key=lambda x: (x['shields'], x['size'])) if ok else None


def unrest(n, size=4):
    """The unhappy citizens to expect in a city of a size with n cities, before Temples, soldiers and
    wonders (the game's rule for a human: fewer content citizens the harder the level, and one more
    unhappy in each city for every so many cities, by the level and the government; none
    under Communism).  Rules' own: 7 content, riot factor 14."""
    if this_gov == 'Fundamentalism':
        return 0
    k = max(1, ({'Monarchy': 3, 'Republic': 4, 'Democracy': 5}.get(this_gov, 2)) * (14 - 2 * LEVEL) // 2)
    empire = 0 if this_gov == 'Communism' else max(0, (n - k / 2) / k)
    return max(0, size - 6 + LEVEL) + empire


calm_city = [None]          # (the city building the wonders that calm every city)


def calm_wonder(T, known):
    """(city id, wonder id) to build now for the citizens of every city, or None: the Hanging
    Gardens (one more happy in each city), then Michelangelo's Chapel (a Cathedral in each), in
    the city making most shields away from the enemy, which keeps at it until it is finished."""
    if 'content' in OFF or GOAL != 'conquest' or len(T.my_cities) < 4 or unrest(max(12, len(T.my_cities))) < 2:
        return None
    have = {i for c in T.t['cities'] for i in c['improvements']}
    for name in ('Hanging Gardens', "Michelangelo's Chapel"):
        k = imp_id(name)
        if k in have or wonders_gone.get(k):
            continue
        by = {c['id']: c for c in T.t['cities']}
        at = by.get(calm_city[0])
        if at is not None and (at['building'].get('improvement') == k or
                               'wonders' not in OFF and imp_ok(T, at, known, name) and not at['disorder'] and
                               3 * at['shields'] >= max(c['shields'] for c in T.t['cities'])):
            return at['id'], k          # (the same city, its shields kept from one to the next)
        can = [c for c in T.t['cities'] if imp_ok(T, c, known, name) and not c['disorder'] and
               not is_wonder(c['building'].get('improvement'))]
        away = [c for c in can if not near_enemy(T, (c['x'], c['y']), 7)] or can
        if away:
            calm_city[0] = max(away, key=lambda c: (c['shields'], c['size']))['id']
            return calm_city[0], k
    return None


def wonder_build(T, c, known):
    """The wonder the wonder city builds (one at a time)."""
    cur = c['building'].get('improvement')
    if is_wonder(cur) and not wonders_gone.get(cur):
        return ('improvement', cur)
    # (Deity: the others ahead in advances; the Great Library gives those two of them know)
    for n in S.wonders(SELF):
        w = imp_ok(T, c, known, n)
        if w and not wonders_gone.get(w[1]):
            return w
    return None


wonders_gone = {}            # (wonders built elsewhere: the build refused)


def note_wonders_gone(T):
    """A wonder ours builds with its shields all there, not finished: another civilization's
    (the game moves its own cities off it, not a human's; the shields would pile up)."""
    if 'wonders' not in OFF:
        for w in T.t.get('wonders', []):        # (the game's list of those built, ours too)
            if not wonders_gone.get(w['improvement']):
                wonders_gone[w['improvement']] = True
                log(rules['improvements'][w['improvement'] - 1]['name'], 'built in', w['city'], 'by', w['owner'])
    for x in T.t['cities']:
        k = x['building'].get('improvement')
        if is_wonder(k) and not wonders_gone.get(k) and x['shield_box'] >= rules['improvements'][k - 1]['cost']:
            wonders_gone[k] = True
            log(rules['improvements'][k - 1]['name'], 'built elsewhere: not finished in', x['name'])


def wanted_defenders(T, c, martial=True):
    """The units a city keeps: its defenders (martial=False), and at Deity those keeping
    martial law."""
    at = (c['x'], c['y'])
    front = near_enemy(T, at, 7)
    # (deep inside our land: one; near the enemy: two)
    n = 2 if front or (T.at_war and c['size'] >= 6 and near_enemy(T, at, 12)) else 1
    if at == getattr(T, 'stage', None):
        n += 1 if 'convoy' in OFF else 3    # (the gathering city: some to go with each group)
    n += 1 if losing and front and c['size'] >= 5 else 0
    if 'capital' not in OFF and imp_id('Palace') in c['improvements'] and T.t['turn'] > 60:
        n = max(n, 4 if front else 3)       # (the capital: lost, the empire's trade goes to corruption)
    if martial and getattr(S, 'MARTIAL_LAW', True) and \
            (LEVEL >= 5 or 'content' not in OFF and unrest(len(T.my_cities), c['size']) >= 1) and this_gov in ('Monarchy', 'Communism') and \
            c['size'] >= (3 if 'content' in OFF else 1):
        # (Deity: martial law, each unit calming an unhappy citizen: at the front three; inside,
        # as many as there are unhappy citizens or entertainers to calm)
        if front and c['size'] >= 3:
            n = max(n, 3)
        else:
            have = len(getattr(T, 'garrison', {}).get(at, []))
            n = max(n, min(3, have + c['unhappy'] + c['specialists']))
    return n


def play(t):
    global log_turn, last_known, this_year, last_arrival, last_gold
    this_year = t["year"]
    last_arrival = t['civ']['spaceship']['arrival_year']
    last_parts[:] = t['civ']['spaceship']['parts']
    last_gold = t['civ']['gold']
    T = Turn(t)
    snap = _env.get('CONQ_SNAP')
    if snap and t['turn'] % 25 == 0:
        with open('%s/snap_%03d.json' % (snap, t['turn']), 'w') as f:
            json.dump(t, f)
    if set(t['civ']['advances']) != last_known:
        last_known = set(t['civ']['advances'])
        unbuildable.clear()
    civ = t['civ']
    known = T.known
    # losing: two cities (or a third of them) lost in thirty turns
    n = len(t['cities'])
    global n_cities, n_ports
    n_cities = n
    note_wonders_gone(T)
    n_ports = sum(1 for c in T.my_cities if T.coastal(c))
    city_history.append((t['turn'], n))
    del city_history[:-60]
    global this_turn
    this_turn = t['turn']
    moved.clear()
    note_captures(t)
    if GOAL == 'conquest':
        war_account(T, best_attacker(known))
    T.at_war = any(o['war'] for o in t['others'])
    global ready
    army = sum(1 for u in T.units if attacks(rules['unit_types'][u['type']]))
    # (at war with six cities; with four when an enemy city is near ours)
    near_home = any(T.cont.get(p) in T.home and min((dist(p, m) for m in T.my_cities), default=99) <= 12
                    for p in T.enemy_cities)
    ready = S.ready(SELF, n, army, near_home)
    if GOAL == 'conquest':
        choose_target(T)
    if t['turn'] - log_turn >= 10 or t['turn'] < 3:
        log_turn = t['turn']
        log('turn', t['turn'], 'year', t['year'], 'gold', civ['gold'], 'cities', n,
            'units', len(t['units']), 'advances', len(known), 'enemy cities known', len(T.enemy_cities),
            'others', [(o['name'], 'war' if o['war'] else 'peace' if o['peace'] else 'cease' if o['ceasefire'] else '-')
                       for o in t['others']],
            'target', target_civ, 'government', rules['governments'][civ['government']])
    # government: Monarchy, then Fundamentalism, or Communism (space: the Republic)
    gov = rules['governments'][civ['government']]
    global this_gov
    this_gov = gov
    if GOAL == 'space':
        if gov in ('Despotism', 'Monarchy') and adv_id('The Republic') in known:
            log('revolution')
            act(known, action='revolution')
        elif gov == 'Despotism' and adv_id('Monarchy') in known:
            log('revolution')
            act(known, action='revolution')
    elif (gov == 'Despotism' and (adv_id('Monarchy') in known or adv_id('Communism') in known)) or \
            (gov == 'Monarchy' and adv_id('Communism') in known and not losing) or \
            (gov in ('Despotism', 'Monarchy', 'Communism') and 'Fundamentalism' in WANT_GOV and
             adv_id('Fundamentalism') in known and not losing):
        log('revolution')
        act(known, action='revolution')
    if GOAL == 'conquest':
        diplomacy(T, known)
    # a city in disorder (or about to be): workers made entertainers until it is calm (in
    # disorder it makes no shields, so never finishes the Temple that would calm it)
    for c in t['cities']:
        if c['disorder'] or c['unhappy'] > c['happy']:
            calm(T, c, known)
        elif c['specialists'] > 0:
            to_work(T, c, known)
    if 'tiles' not in OFF:
        place_workers(T, known)
    # rates: science high, tax enough; luxury when a city still riots
    riots = sum(1 for c in t['cities'] if c['unhappy'] > c['happy'])     # (disorder at the turn's end)
    most = civ['max_rate']
    lux = min(4, civ['luxury'] + 2) if riots > max(1, n // 6) else max(0, civ['luxury'] - 1)
    if LEVEL >= 5:
        # (Deity: entertainers in a third of the cities: luxuries up, to put them back to work)
        idle = sum(1 for c in t['cities'] if c['specialists'] > 0)
        if idle > n // 3:
            lux = max(lux, min(2, civ['luxury'] + 1))     # (at most 20%: science its share)
        elif idle >= n // 6 and riots <= max(1, n // 6):
            lux = max(lux, civ['luxury'])   # (kept)
    tax = 3 if civ['gold'] > 150 else 5 if civ['gold'] < 40 else 4
    if GOAL == 'space':
        tax = 3 if civ['gold'] > 100 else 4
    tax = min(tax, most)
    sci = min(most, 10 - tax - lux)
    lux = 10 - tax - sci
    if lux > most:
        tax = min(most, tax + lux - most)
        lux = 10 - tax - sci
    tax, sci, lux = S.rates(SELF, civ, tax, sci, lux)
    if (tax, sci) != (civ['tax'], civ['science']) and lux <= most:
        act(known, action='rates', tax=tax, science=sci)

    note_enemy(T)
    global hard_attacker
    b = best_attacker(known)
    if hard and (hard_attacker is None or b and b['id'] != hard_attacker['id']):
        log('better attackers: the cities that held tried again')
        hard.clear()
        held.clear()
    T.no_assault = set()                # (cities not to be stormed this turn)
    T.walks = {}                        # enemy city -> the steps by land to it
    T.target_city = siege_target(T) if GOAL == 'conquest' else None
    T.advances = {}                     # (square, city) -> the group there goes on this turn
    T.committed = {}                    # enemy city -> our attackers marching on it
    for v in T.units:
        if v['id'] in marching and v['orders'] == 11 and tuple(v['goto']) in T.enemy_cities:
            T.committed[tuple(v['goto'])] = T.committed.get(tuple(v['goto']), 0) + 1
    T.scouting = []                     # (the goals of the attackers looking for the enemy)
    T.hunting = []                      # (the enemy units hunted, no city of theirs left)
    T.stage = None
    if T.target_city:
        mine = [c for c in T.my_cities if T.cont.get(c) == T.cont.get(T.target_city)]
        T.stage = min(mine, key=lambda c: march(T, c, T.target_city)) if mine else None
    attacker = best_attacker_against(T, known, skip=unbuildable)
    defender = best_defender(known, skip=unbuildable)
    # (the opening: no enemy near, few cities: Warriors defend (the second explores))
    T.calm = not any(near_enemy(T, c, 10) for c in T.my_cities)
    warriors = utype('Warriors')
    if T.calm and n < 6 and warriors and can_have(warriors, known) and warriors['id'] not in unbuildable:
        defender = warriors
    settlers = utype('Settlers')
    engineers = utype('Engineers')
    settler_ids = {x['id'] for x in (settlers, engineers) if x}
    worker = engineers if engineers and can_have(engineers, known) and engineers['id'] not in unbuildable else settlers
    if settlers and not can_have(settlers, known) and worker is engineers:
        settlers = engineers                # (Settlers obsolete (Explosives): Engineers found the cities)
    n_settlers = sum(1 for u in T.units if u['type'] in settler_ids)
    homed = {}                          # city id -> the settlers it feeds
    for u in T.units:
        if u['type'] in settler_ids:
            homed[u['home_city']] = homed.get(u['home_city'], 0) + 1
    roads = road_plan(T, known) if GOAL == 'conquest' and T.at_war else []
    diplomat = next((x for x in (utype('Spy'), utype('Diplomat')) if x and can_have(x, known)
                     and x['id'] not in unbuildable), None)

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
    # (not within three squares of the others' units: settlers going there alone were lost)
    T.sites = [p for p in T.squares if T.cont.get(p) in T.home and T.city_site_ok(p)
               and not any(dist(p, e) <= 3 for e in T.enemy_units)] if T.my_cities else []
    claimed = set()
    garrison = {}                       # city -> its defenders, the best first
    for v in T.units:
        if is_defender(v) and (v['x'], v['y']) in T.my_cities:
            garrison.setdefault((v['x'], v['y']), []).append(v)
    for g in garrison.values():
        g.sort(key=lambda v: (-defence_value(rules['unit_types'][v['type']]) * (1.5 if v['veteran'] else 1), v['index']))
    T.garrison = garrison
    special_cities(T)
    rehome(T, known)
    if 'support' not in OFF:
        relieve(T, known)
    need = {p: wanted_defenders(T, c) - len(garrison.get(p, [])) for p, c in T.my_cities.items()}
    for v in T.units:                   # (those on their way)
        if is_defender(v) and v['orders'] == 11 and tuple(v['goto']) in need:
            need[tuple(v['goto'])] -= 1
    alive = {u['id'] for u in T.units}
    worker_ids.intersection_update(alive)
    crew.intersection_update(alive)
    workers = [u for u in T.units if u['type'] in settler_ids and (u.get('automated') or u['id'] in worker_ids)]
    if 'workers' not in OFF and n >= (6 if 'opening' not in OFF else 3):
        # (some of the Settlers kept for the land from the third city on, whatever sites are
        # left: else all of them found cities, and nothing the cities work is ever improved)
        for u in T.units:
            if len(workers) >= workers_kept(n):
                break
            if u['type'] in settler_ids and u['id'] not in worker_ids and u['id'] not in crew and \
                    not u.get('automated') and u['orders'] in (-1, 3) and (u['x'], u['y']) in T.my_cities:
                worker_ids.add(u['id'])
                workers.append(u)
    for u in workers[workers_wanted(n) + 2:]:
        if (u['x'], u['y']) in T.my_cities:
            log('too many workers: one disbanded in', T.my_cities[(u['x'], u['y'])].get('name'))
            act(known, action='disband', unit=u['index'])
            worker_ids.discard(u['id'])
    # (the road to the war: the gathering city's own settlers build it)
    for u in T.units:
        if roads and u['type'] in settler_ids and (u['x'], u['y']) == T.stage and u['id'] not in worker_ids \
                and u['id'] not in crew and not u.get('automated') and u['orders'] == -1 and \
                len(crew) < (2 if len(roads) > 6 else 1):
            crew.add(u['id'])
            log('road crew: from', T.my_cities[T.stage].get('name'), 'toward', T.enemy_cities[T.target_city]['name'],
                len(roads), 'squares')
    for k in list(crew):
        if not roads:
            crew.discard(k)
            worker_ids.add(k)               # (the road done: the land's work)
    jobs = land_jobs(T, known)
    taken = {tuple(u['goto']) for u in T.units if u['orders'] == 11 and (u['id'] in worker_ids or u['id'] in crew)}
    taken |= {(u['x'], u['y']) for u in T.units if 4 <= u['orders'] <= 10}
    choose_explorers(T, known)
    used |= sea_scout_turn(T, known)
    guard_ids = sorted(u['id'] for u in T.units if is_guard(u))
    stations = guard_stations(T)
    # (the groups' escorts last: they go where their attackers are by then)
    for u in sorted(T.units, key=lambda u: 2 if u['id'] in escorts and 'instep' not in OFF else u['type'] not in settler_ids):
        if u['moves_left'] <= 0 or u.get('automated') or u['id'] in used:
            continue
        if u['id'] in explorers:
            if explorers[u['id']] == 'rider':
                board(T, u, known)
            else:
                explore(T, u, known, toward=target_civ if explorers[u['id']] == 'target' else None)
            continue
        if u['id'] in crew:
            work(T, u, known, {q: ('road', i) for i, q in enumerate(roads)}, taken)
            continue
        if is_guard(u):
            k = guard_ids.index(u['id'])
            guard_ship(T, u, known, stations[k % len(stations)] if stations else None)
            continue
        if u['id'] in worker_ids:
            work(T, u, known, jobs, taken)
            continue
        at = (u['x'], u['y'])
        ut = rules['unit_types'][u['type']]
        if ut['domain'] != 0 or T.at_sea(u):
            if ut['domain'] == 2 and u['orders'] == -1 and not need_navy:
                act(known, action='sentry', unit=u['index'])
            continue
        if u['type'] in settler_ids:
            settle(T, u, known, claimed)
            continue
        if ut['role'] == 6:
            spy(T, u, known)
            continue
        if ut['role'] == 7:
            haul(T, u, known)
            continue
        if is_defender(u):
            guard(T, u, ut, known, garrison, need, defender)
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
    # (those founding cities; the automated ones work the land)
    # (the workers, Engineers counting two: they work twice as fast)
    working = sum(2 if engineers and u['type'] == engineers['id'] else 1 for u in T.units
                  if u['type'] in settler_ids and (u.get('automated') or u['id'] in worker_ids))
    settlers_coming = n_settlers - working - len(crew) + sum(1 for c in t['cities'] if c['building'].get('unit_type') in settler_ids)
    spies = sum(1 for u in T.units if rules['unit_types'][u['type']]['role'] == 6) + \
        sum(1 for c in t['cities'] if 'unit_type' in c['building'] and rules['unit_types'][c['building']['unit_type']]['role'] == 6)
    steal_from = steal_targets(T)
    army = sum(1 for u in T.units if attacks(rules['unit_types'][u['type']]))
    army_ok = army >= max(3, n // 2) and not losing
    # (the siege: attackers proper, not the Alpine Troops on guard)
    siege = sum(1 for u in T.units if attacks(rules['unit_types'][u['type']]) and not is_defender(u))
    # (an enemy city near: an army early, from every other city)
    rush = GOAL == 'conquest' and n >= 4 and near_home and army < max(6, n // 2) and not truce()
    wcity = wonder_city(T) if GOAL == 'conquest' else None
    supported = {}                      # city index -> the units it keeps up
    for u in T.units:
        supported[u['home_city']] = supported.get(u['home_city'], 0) + 1
    caravan = next((u for u in rules['unit_types'] if u['role'] == 7 and can_have(u, known)
                    and u['id'] not in unbuildable), None)
    caravans = sum(1 for u in T.units if rules['unit_types'][u['type']]['role'] == 7) + sum(
        1 for x in t['cities'] if 'unit_type' in x['building'] and rules['unit_types'][x['building']['unit_type']]['role'] == 7)
    temple = imp_id('Temple')
    walls = imp_id('City Walls')
    gold = civ['gold']
    sea_coming = [c['id'] for c in t['cities'] if 'unit_type' in c['building'] and
                  rules['unit_types'][c['building']['unit_type']]['domain'] == 2]
    warship = warship_type(known) if GOAL == 'conquest' else None
    guards = sum(1 for u in T.units if is_guard(u)) + sum(
        1 for c in t['cities'] if 'unit_type' in c['building'] and is_guard({'type': c['building']['unit_type']}))
    calming = calm_wonder(T, known)
    T.others_war = any(o['war'] or o['ceasefire'] for o in t['others'])
    # (the capital lost: a new Palace in the city making most shields, away from the enemy)
    no_palace = None
    if t['cities'] and not any(imp_id('Palace') in c['improvements'] for c in t['cities']):
        under = [c for c in t['cities'] if c['building'].get('improvement') == imp_id('Palace')]
        no_palace = max(under or t['cities'], key=lambda c: (not near_enemy(T, (c['x'], c['y']), 7), c['shields'], c['size']))['id']
    # (the opening: every city with a defender builds Settlers, before Temples, workers or
    # wonders, until twelve cities, or the sites are taken)
    opening = 'opening' not in OFF and GOAL == 'conquest' and \
        n < (12 if 'swarm' in OFF else 24) and t['turn'] < (150 if 'swarm' in OFF else 200) and not losing
    for c in t['cities']:
        at = (c['x'], c['y'])
        b = c['building']
        cur = ('unit_type', b['unit_type']) if 'unit_type' in b else ('improvement', b.get('improvement'))
        building_settlers = cur[0] == 'unit_type' and cur[1] in settler_ids
        if building_settlers:
            settlers_coming -= 1
        front = near_enemy(T, at, 7)
        # (another unit kept up: shields to spare after those it has, or few units yet; else the
        # game disbands it, or another, at once)
        upkeep_ok = spare_shields(c, supported.get(c['index'], 0)) >= 2 or supported.get(c['index'], 0) < 3
        g = garrison.get(at, [])
        if g and defence_value(rules['unit_types'][g[-1]['type']]) * 1.6 > defence_value(defender or {'defense': 0, 'hp': 0, 'firepower': 0}):
            upgrading.pop(c['id'], None)
        need_def = defender and len(g) < wanted_defenders(T, c)
        # (a better defender than the worst there: built, the old one then disbanded)
        # (a few cities at a time, the front first)
        # (all at once away from the front; at it, a few at a time: its builds are soldiers)
        # (not the cheap units keeping martial law inside)
        martial_only = LEVEL >= 5 and not front and len(g) > wanted_defenders(T, c, martial=False)
        # (swarm: only within twelve squares of the enemy: inside, the shields go on attackers)
        upgrade = defender and g and not martial_only and \
            ('swarm' in OFF or front or near_enemy(T, at, 12)) and \
            defence_value(rules['unit_types'][g[-1]['type']]) * 1.6 <= defence_value(defender) and \
            (not front or upgrading.get(c['id'], -99) > t['turn'] - 10 or
             sum(1 for k in upgrading.values() if k > t['turn'] - 10) < max(2, n // 4))
        # (a few at a time: the cities grow and build the rest meanwhile)
        room = len(T.sites) or (2 if any(T.frontier(k) for k in T.home if k) else 0)
        surplus = food_surplus(c, homed)
        # (from cities that can spare the citizen and the food: they grow back soon)
        # (two food to spare: the new settlers fed too, with one left (one, they starved in a bad turn))
        spare = (c['size'] >= 3 and surplus >= 2) or (c['size'] >= 5 and surplus >= 1) or \
            (n < 4 and settlers_after_growth(c, settlers, surplus))      # (the first cities)
        # (a site near enough for the settlers to go to, as settle() chooses; else they would
        # only join the workers, and be disbanded if there are enough)
        near_site = any(dist(p, at) <= 15 and T.cont.get(p) == T.cont.get(at) for p in T.sites) or \
            (len(T.my_cities) < 8 and any(dist(p, at) <= 12 for p in T.frontier(T.cont.get(at))))
        expand = settlers and room and near_site and len(T.my_cities) + settlers_coming < MAX_CITIES and \
            settlers_coming < min(room, 2 + n // 4) and not at_war_near(T, at) and spare
        improve = worker and working + settlers_coming < workers_wanted(n) and c['size'] >= 3 and \
            surplus >= 1 and len(T.my_cities) >= 4
        if 'workers' not in OFF and worker and n >= (6 if 'opening' not in OFF else 3) and working + settlers_coming < workers_kept(n) and \
                c['size'] >= 2 and surplus >= 1 and not at_war_near(T, at):
            improve = True                  # (the land's own: from size 2, before anything but defence)
        road = worker and roads and at == T.stage and c['size'] >= 3 and \
            len(crew) + sum(1 for i, k in crew_coming.items() if k > t['turn'] - 15 and i != c['id']) < \
            (2 if len(roads) > 6 else 1)
        harbor = imp_ok(T, c, known, 'Harbor') if c['size'] >= 3 and not (T.at_war and front) and \
            sum(1 for dx, dy in rules['city_squares'] if T.ocean(wrap((at[0] + dx, at[1] + dy)))) >= 5 else None
        want = None
        scout = scout_type(known) if explorers_missing else None
        if scout and not (cur == ('unit_type', scout['id']) and scout_coming.get(c['id'], -99) > t['turn'] - 15) and \
                sum(1 for k in scout_coming.values() if k > t['turn'] - 15) >= explorers_missing:
            scout = None                    # (enough under way)
        ship = sea_ship_wanted(T, known) if T.coastal(at) and c['size'] >= 3 and not front and \
            scout_port_ok(T, at) else None
        own = None if need_def else S.build(SELF, T, c, known, {
            'attacker': attacker, 'defender': defender, 'front': front, 'upkeep_ok': upkeep_ok,
            'temple': temple, 'building_settlers': building_settlers, 'cur': cur, 'n': n,
            'expand': expand, 'improve': improve and working + settlers_coming < workers_wanted(n) // 2,
            'settlers': settlers, 'near_site': near_site and room and not at_war_near(T, at) and
            len(T.my_cities) + settlers_coming < MAX_CITIES})
        if opening and settlers and not own and not front and not (need_def and not g) and near_site and room and \
                not at_war_near(T, at) and settlers_coming < max(2, min(len(T.sites) or 2, n + 1)) and \
                not (c['disorder'] or c['unhappy'] > c['happy']) and \
                settlers_after_growth(c, settlers, surplus) and (c['size'] >= 2 or surplus >= 1):
            own = ('unit_type', settlers['id'])      # (the opening: Settlers from every city)
        if not own and not need_def and 'campaign' not in OFF and (LEVEL >= 5 or 'swarm' not in OFF) and \
                GOAL == 'conquest' and attacker and \
                upkeep_ok and not losing and n >= (12 if 'swarm' in OFF else 8) and not building_settlers and \
                c['shields'] >= (3 if 'swarm' in OFF else 2) and land_targets and \
                (army < 3 * n // 2 + 6 if 'swarm' in OFF else siege < 2 * n + 6) and c['index'] % 3 and \
                not (c['disorder'] or c['unhappy'] > c['happy']) and c['specialists'] == 0:
            own = ('unit_type', attacker['id'])      # (an enemy in reach by land: two cities of three make
            #                                          attackers, until the army is one)
        if 'scouts' not in OFF and scout and not T.enemy_cities and not front and n >= 3 and not need_def and \
                c['shields'] >= 2 and not (calming and calming[0] == c['id']):
            own = ('unit_type', scout['id'])         # (before more Settlers: the enemy to be found)
            if scout_coming.get(c['id'], -99) <= t['turn'] - 15:
                scout_coming[c['id']] = t['turn']
        if 'chapel' not in OFF and calming and calming[0] != c['id'] and caravan and not need_def and not front and \
                c['index'] % 2 and c['shields'] >= 2 and not c['disorder']:
            # (every second city away from the enemy: a Caravan to the wonder that calms every city,
            # as many as it lacks; one city alone makes one in sixty turns)
            w = next(x for x in t['cities'] if x['id'] == calming[0])
            wp = (w['x'], w['y'])
            lacks = rules['improvements'][calming[1] - 1]['cost'] - w['shield_box']
            mine = cur == ('unit_type', caravan['id'])
            if T.cont.get(at) == T.cont.get(wp) and dist(at, wp) <= 14 and \
                    (caravans - mine) * caravan['cost'] < lacks:
                own = ('unit_type', caravan['id'])
                caravans += not mine
        if calming and calming[0] == c['id'] and (not need_def or g and 'wonders' not in OFF):
            own = ('improvement', calming[1])        # (every city's citizens: before all but a defender)
        if 'capital' not in OFF and n >= 3:
            if no_palace == c['id']:
                own = ('improvement', imp_id('Palace'))
            elif not own and not need_def and walls and walls not in c['improvements'] and T.others_war and \
                    (front and c['size'] >= 2 and len(g) >= 2 or
                     imp_id('Palace') in c['improvements'] and near_enemy(T, at, 12)):
                own = ('improvement', walls) if imp_ok(T, c, known, 'City Walls') else None
        if own:
            want = own                      # (the strategy's)
        elif need_def:
            want = ('unit_type', defender['id'])
            # (no enemy known within twelve squares while the empire grows: Warriors do, at half a
            # Phalanx's shields; a Settlers costs two)
            inland = 'warriors' not in OFF and GOAL == 'conquest' and n < 40 and not near_enemy(T, at, 12) and \
                not (imp_id('Palace') in c['improvements'] and len(g) >= 1)
            if len(g) >= wanted_defenders(T, c, martial=False) or inland:
                cheap = cheapest_soldier(known, skip=unbuildable)
                if cheap:
                    want = ('unit_type', cheap['id'])       # (martial law only: the cheapest)
        elif scout and not front:
            want = ('unit_type', scout['id'])          # (one to explore)
            if scout_coming.get(c['id'], -99) <= t['turn'] - 15:
                scout_coming[c['id']] = t['turn']
        elif ship and (not sea_coming or cur == ('unit_type', ship['id'])):
            want = ('unit_type', ship['id'])           # (a ship to explore the seas, carrying an explorer)
            sea_coming.append(t['turn'])
        elif temple and temple not in c['improvements'] and \
                ((LEVEL >= 5 and c['size'] >= 2) or      # (Deity: citizens born unhappy; a Temple early)
                 ((c['disorder'] or c['unhappy'] >= max(1, c['happy']) or c['specialists'] > 0) and c['size'] >= 3)):
            want = ('improvement', temple)
        elif c['id'] in trade_ids and trade_build(T, c, known):
            want = trade_build(T, c, known)               # (the trade city: no settlers, no soldiers)
        elif c['id'] in forge_ids and attacker and imp_ok(T, c, known, 'Barracks'):
            want = imp_ok(T, c, known, 'Barracks')        # (the military city: veterans)
        elif c['id'] in forge_ids and attacker:
            want = ('unit_type', attacker['id'])          # (made at home in other cities: rehome())
        elif need_navy and at == T.port and ship_wanted(T, known) and GOAL == 'conquest':
            want = ('unit_type', ship_wanted(T, known)['id'])   # (before settlers: the port is the biggest city)
        elif building_settlers and c['size'] >= 2 and (expand or improve or road):
            want = cur                      # (settlers under way, still wanted)
        elif road:
            want = ('unit_type', worker['id'])           # (to build the road to the war)
            crew_coming[c['id']] = t['turn']
        elif rush and attacker and upkeep_ok and c['index'] % 2 == 0 and c['shields'] >= 2 and not building_settlers:
            want = ('unit_type', attacker['id'])         # (the war early: the enemy is near)
        elif harbor:
            want = harbor                   # (the ocean's squares: 2 food, not 1)
        elif improve and working + settlers_coming < max(workers_wanted(n) // 2,
                                                         workers_kept(n) if 'workers' not in OFF else 0):
            want = ('unit_type', worker['id'])           # (too few workers: before more cities)
        elif expand:
            want = ('unit_type', settlers['id'])
        elif improve:
            want = ('unit_type', worker['id'])           # (to improve the land, automated)
        elif upgrade:
            want = ('unit_type', defender['id'])
            upgrading.setdefault(c['id'], t['turn'])
        elif warship and (guards < guards_wanted(T) or cur == ('unit_type', warship['id'])) and \
                T.coastal(at) and c['size'] >= 5 and \
                c['shields'] >= 6 and not front:
            want = ('unit_type', warship['id'])          # (the coast guarded against their ships)
            guards += 1
        elif diplomat and spies < (2 if 'diplomats' in OFF else min(6, len(steal_from))) and not losing and \
                c['size'] >= 3 and (front if 'diplomats' in OFF else True) and \
                any(T.cont.get(p) == T.cont.get(at) and dist(p, at) <= 12 for p in steal_from):
            want = ('unit_type', diplomat['id'])
            spies += 1
        elif at == T.stage and army_ok and imp_ok(T, c, known, 'Barracks') and c['shields'] >= 4:
            want = imp_ok(T, c, known, 'Barracks')     # (veterans: half as strong again)
        elif T.at_war and walls and walls not in c['improvements'] and c['size'] >= 5 and front:
            want = ('improvement', walls)
        elif GOAL == 'space':
            want = space_build(T, c, known) or (cur if cur[0] == 'improvement' and cur[1] else None)
        elif wcity is not None and c['id'] == wcity['id'] and (army_ok or not T.at_war) and \
                wonder_build(T, c, known):
            want = wonder_build(T, c, known)
        elif caravan and wcity is not None and c['id'] != wcity['id'] and (not T.at_war or winning(T)) and \
                not front and \
                T.cont.get(at) == T.cont.get((wcity['x'], wcity['y'])) and \
                dist(at, (wcity['x'], wcity['y'])) <= 10 and c['shields'] >= 3 and \
                (caravans < 4 or cur == ('unit_type', caravan['id'])):
            want = ('unit_type', caravan['id'])         # (to help build the wonder)
            caravans += 1
        elif not front and (army_ok or c['index'] % 2) and econ_build(T, c, known):
            # (half the cities away from the front build them while the army grows)
            want = econ_build(T, c, known)
        elif attacker and upkeep_ok:
            want = ('unit_type', attacker['id'])
        elif attacker:
            # (no shields to keep another unit up: an improvement instead)
            want = econ_build(T, c, known) or next(
                (w for w in (imp_ok(T, c, known, n) for n in (
                    'Granary', 'Library', 'MarketPlace', 'Harbor', 'Courthouse', 'City Walls', 'Aqueduct',
                    'Capitalization')) if w), None)
        if want is None:
            continue
        if want[0] == 'unit_type' and want[1] in settler_ids:
            settlers_coming += 1
        # keep what is under way when still worth having (shields lost by a change)
        if not need_def and want != cur and c['shield_box'] > 0:
            if cur[0] == 'unit_type' and want[0] == 'unit_type' and want[1] not in settler_ids and cur[1] is not None \
                    and cur[1] >= 0:
                cu = rules['unit_types'][cur[1]]
                if cu['id'] not in unbuildable and can_have(cu, known) and attacks(cu):
                    want = cur
            elif cur[0] == 'improvement' and cur[1] and cur[1] not in c['improvements'] and \
                    want[0] == 'unit_type' and want[1] not in settler_ids and not (T.at_war and front):
                want = cur              # (an improvement finished before soldiers)
        if want != cur:
            kind, k = want
            r = act(known, action='build', city=c['index'], **{kind: k})
            if not r['ok'] and kind == 'improvement':
                refused[(c['id'], k)] = t['turn']
                if rules['improvements'][k - 1]['wonder']:
                    wonders_gone[k] = True
            elif not r['ok'] and kind == 'unit_type' and rules['unit_types'][k]['domain'] == 2:
                pass                        # (a ship: the city not on the coast)
            elif not r['ok'] and kind == 'unit_type':
                unbuildable.add(k)
                alt = best_attacker(known, skip=unbuildable) or best_defender(known, skip=unbuildable)
                if alt:
                    act(known, action='build', city=c['index'], unit_type=alt['id'])
        # gold: a missing defender bought; spare gold buys soldiers, improvements (or spaceship parts)
        sparts = (imp_id('SS Structural'), imp_id('SS Component'), imp_id('SS Module'), imp_id('Apollo Program'))
        a_wonder = want[0] == 'improvement' and want[1] and rules['improvements'][want[1] - 1]['wonder']
        unhappy_temple = want == ('improvement', temple) and temple and (c['disorder'] or c['specialists'] > 0
                                                                          or c['unhappy'] > c['happy'])
        # (the first cities: Settlers bought when the gold covers them, the city at size 2 or more
        # (never finished at size 1); expansion is what the opening waits for)
        if want[0] == 'unit_type' and want[1] in settler_ids and n < (12 if opening else 8) and c['size'] >= 2 and \
                not c['disorder'] and gold >= buy_price(rules['unit_types'][want[1]], c) + 20 and \
                want == cur:
            r = act(known, action='buy', city=c['index'])
            if r['ok']:
                gold = r['civ']['gold']
                log('Settlers bought in', c['name'])
            continue
        if calming and calming[0] == c['id'] and want == ('improvement', calming[1]) and 'wonders' not in OFF and \
                want == cur and c['shield_box'] >= rules['improvements'][calming[1] - 1]['cost'] // 2 and \
                gold >= wonder_price(c, calming[1]) + 20:
            r = act(known, action='buy', city=c['index'])        # (the wonder that calms every city: bought)
            if r['ok']:
                gold = r['civ']['gold']
                log('wonder bought in', c['name'])
            continue
        if ((need_def and gold >= 60) or no_palace == c['id'] and gold >= 100 or want == ('improvement', walls) and front and gold >= 80) or (unhappy_temple and gold >= 80) or (upgrade and want == ('unit_type', defender['id']) and gold > 200) or (gold > (150 if losing else 400) and want[0] == 'unit_type'
                                         and want[1] not in settler_ids) or \
                (GOAL == 'conquest' and gold > 300 and want[0] == 'improvement' and not a_wonder) or \
                (GOAL == 'space' and gold > 300 and want[0] == 'improvement' and want[1] in sparts):
            r = act(known, action='buy', city=c['index'])
            if r['ok']:
                gold = r['civ']['gold']
    # (again once the units have moved: one gone from a city under Monarchy or Communism, its
    # martial law goes with it, and the city would riot at the turn's end)
    for c in t['cities']:
        fresh = refresh_city(c, known)
        if fresh and (fresh['disorder'] or fresh['unhappy'] > fresh['happy']):
            c.update(fresh)
            calm(T, c, known)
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


upgrading = {}               # city id -> the turn it began a better defender


def settlers_after_growth(c, settlers, surplus):
    """Settlers can be begun: the city is size 2 or more, or (size 1) will be before they are
    finished, a turn to spare (finished at size 1 the game would take the shields, or the city)."""
    if c['size'] >= 2:
        return True
    if not settlers or surplus <= 0:
        return False
    grow = ((c['size'] + 1) * 10 - c['food_box']) / surplus       # (the food box: 10 a size)
    build = (settlers['cost'] - c['shield_box']) / max(1, c['shields'])
    return build > grow + 1


def calm(T, c, known):
    """Entertainers (the squares giving least food left first) until a city's happy citizens
    are as many as its unhappy ones."""
    was = c['unhappy'] - c['happy']
    for _ in range(c['size']):
        if c['happy'] >= c['unhappy']:
            break
        worked = [k for k in range(20) if c['worked'] >> k & 1]
        if not worked:
            break

        def food(k):
            dx, dy = rules['city_squares'][k]
            s = T.squares.get(wrap((c['x'] + dx, c['y'] + dy)))
            return (rules['terrain'][s[2]]['food'] + s[3], rules['terrain'][s[2]]['shields']) if s else (0, 0)
        r = act(known, action='work', city=c['index'], square=min(worked, key=food), work=False)
        if not r['ok'] or not r.get('city'):
            break
        c.update(r['city'])
    if was > 0:
        log('calmed', c['name'], ': entertainers', c['specialists'], ', unhappy', c['unhappy'], 'happy', c['happy'])


def square_yield(T, c, k):
    """(food, shields, trade) of a city's square k, as far as the bot knows it."""
    dx, dy = rules['city_squares'][k]
    s = T.squares.get(wrap((c['x'] + dx, c['y'] + dy)))
    if not s:
        return None
    ter = rules['terrain'][s[2]]
    return (ter['food'] + s[3], ter['shields'], ter.get('trade', 0))


# the squares with a special: (terrain, special) -> (food, shields, trade), the game's rules
SPECIALS = {(0, 1): (3, 1, 0), (0, 2): (0, 4, 0), (1, 1): (1, 3, 0), (1, 2): (3, 1, 0),
            (3, 1): (3, 2, 0), (3, 2): (1, 2, 3), (4, 1): (1, 2, 0), (4, 2): (1, 0, 4),
            (5, 1): (0, 1, 6), (5, 2): (0, 4, 0), (6, 1): (3, 1, 0), (6, 2): (2, 0, 3),
            (7, 1): (1, 1, 4), (7, 2): (0, 4, 0), (8, 1): (1, 4, 0), (8, 2): (3, 0, 4),
            (9, 1): (1, 0, 4), (9, 2): (4, 0, 1), (10, 1): (3, 0, 2), (10, 2): (2, 2, 3)}
not_worked = {}              # (city id, square 0-19) -> the turn it could not be worked


def shield_grass(x, y):
    """Whether a grassland square has its shield, by the game's rule (its place alone)."""
    return ((-((x + y) >> 1) - x) & 2) == 0


def full_yield(s, harbor):
    """(food, shields, trade) of a seen square as a city works it: its terrain or special, the
    river, irrigation, mine and road, the government (every other grassland has a shield: half)."""
    ter = rules['terrain'][s[2]]
    f, h, t = SPECIALS.get((s[2], s[3]), (ter['food'], ter['shields'], ter['trade']))
    if s[2] == 2:
        h = 0.5 if 'shields' in OFF else 1 if shield_grass(s[0], s[1]) else 0
    imp = s[5]
    if s[2] != 10:
        if s[4]:
            t += 1
        if imp & 0x4 and s[2] in IRRIGABLE:
            f += 1
        elif imp & 0x8:
            h += 3 if s[2] == 4 else 1
        if imp & 0x30 and s[2] in (0, 1, 2):
            t += 1
    elif harbor:
        f += 1
    if this_gov == 'Despotism':
        f, h, t = (v - 1 if v >= 3 else v for v in (f, h, t))
    elif this_gov in ('Republic', 'Democracy') and t:
        t += 1
    if imp & 0x80:
        f, h, t = f / 2, h / 2, t / 2
    return f, h, t


def place_workers(T, known):
    """The squares each city works: food to grow first (two to spare in a small city, one when
    the citizens are unhappy), then shields and trade.  Left to the game, a new city works a
    forest and does not grow."""
    now = T.t['turn']
    owned = {}
    for c in T.t['cities']:
        for k in range(20):
            if c['worked'] >> k & 1:
                dx, dy = rules['city_squares'][k]
                owned[wrap((c['x'] + dx, c['y'] + dy))] = c['id']
    homed, kept = {}, {}
    for u in T.units:
        kept[u['home_city']] = kept.get(u['home_city'], 0) + 1
        if rules['unit_types'][u['type']]['role'] == 5:
            homed[u['home_city']] = homed.get(u['home_city'], 0) + 1
    harbor_id = imp_id('Harbor')
    for c in T.t['cities']:
        if c['disorder'] or c['unhappy'] > c['happy']:
            continue
        ys = {}
        for k in range(20):
            dx, dy = rules['city_squares'][k]
            q = wrap((c['x'] + dx, c['y'] + dy))
            s = T.squares.get(q)
            if s is None or q in T.enemy_units or q in T.my_cities or q in T.enemy_cities or \
                    owned.get(q, c['id']) != c['id'] or not_worked.get((c['id'], k), -99) > now - 8:
                continue
            ys[k] = full_yield(s, harbor_id in c['improvements'])
        cur = {k for k in range(20) if c['worked'] >> k & 1}
        if not cur or not cur <= set(ys):
            continue
        surplus = food_surplus(c, homed) - sum(ys[k][0] for k in cur)     # (the centre's, less what is eaten)
        # (the shields its units cost, less those its centre makes: with fewer the game disbands one)
        owed = 0 if 'support' in OFF else \
            c['shields'] - spare_shields(c, kept.get(c['index'], 0)) - (c['shields'] - sum(ys[k][1] for k in cur))
        steps = (4, 3 if c['size'] < 3 else 2, 1.2, 0.6)
        if c['specialists'] > 0:
            steps = (3, 0.6, 0.4, 0.3)      # (growth brings only another entertainer)
        elif 'feed' not in OFF and GOAL == 'conquest' and len(T.my_cities) >= 8 and c['size'] < 8 and \
                c['unhappy'] < max(1, c['happy'] + (c['size'] > 3)):
            # (room for more citizens, and content: four to spare, a citizen in ten turns and not
            # in thirty; each works another square)
            steps = (4, 3, 2.6, 2.4)

        b = c['building'].get('unit_type')
        settling = 'shields' not in OFF and GOAL == 'conquest' and b is not None and b >= 0 and \
            rules['unit_types'][b]['role'] == 5 and c['size'] <= 5 and \
            not c['specialists']
        centre_h = c['shields'] - sum(ys[k][1] for k in cur)
        units = kept.get(c['index'], 0)

        def worth(ks):
            if settling:
                # (Settlers take a citizen and forty shields: what is slower counts, the food that
                # grows a citizen back or the shields; the other a little)
                f = surplus + sum(ys[k][0] for k in ks)
                h = centre_h + sum(ys[k][1] for k in ks)
                h -= c['shields'] - spare_shields(c, units)
                if f < 0 or h < 0:
                    return 40 * min(f, 0) + 20 * min(h, 0)
                need = max(1, 10 * min(c['size'] + 1, 3) - c['food_box']) if c['size'] < 2 else 20
                food, work = f / need, h / 40
                return 300 * min(food, work) + 40 * (food + work) + 0.6 * sum(ys[k][2] for k in ks)
            f = surplus + sum(ys[k][0] for k in ks)
            v = 6 * f if f < 0 else sum(min(1, max(0, f - i)) * steps[min(i, 3)] for i in range(12))
            h = sum(ys[k][1] for k in ks)
            return v - 5 * max(0, owed - h) * (owed > 0) + 1.5 * h + 0.9 * sum(ys[k][2] for k in ks)
        best, was = set(cur), worth(cur)
        top = was
        for _ in range(12):
            swap = max(((worth(best - {a} | {b}), -a, -b) for a in best for b in ys if b not in best), default=None)
            if swap is None or swap[0] <= top + 1e-6:
                break
            top = swap[0]
            best = best - {-swap[1]} | {-swap[2]}
        if top < was + 0.5:
            continue
        for a, b in zip(sorted(cur - best), sorted(best - cur, key=lambda k: -sum(ys[k]))):
            r = act(known, quiet=True, action='work', city=c['index'], square=a, work=False)
            if not r['ok']:
                break
            r = act(known, quiet=True, action='work', city=c['index'], square=b, work=True)
            if not r['ok']:                 # (an enemy there, or another civilization's square)
                not_worked[(c['id'], b)] = now
                r = act(known, quiet=True, action='work', city=c['index'], square=a, work=True)
            if r.get('city'):
                c.update(r['city'])


def buy_price(ut, c):
    """A unit's price to buy now, as the game asks (twice as much with nothing yet built)."""
    left = max(0, ut['cost'] - c['shield_box'])
    price = left * left // 20 + left * 2
    return price * 2 if c['shield_box'] == 0 else price


def wonder_price(c, k):
    """A wonder's price to buy now: four gold a shield left."""
    return 4 * max(0, rules['improvements'][k - 1]['cost'] - c['shield_box'])


def spare_shields(c, units):
    """A city's shields after its units' upkeep ("shields" is all it makes): one a unit beyond
    those its government keeps up free."""
    free = {'Republic': 0, 'Democracy': 0, 'Fundamentalism': 10}.get(this_gov, 3)
    return c['shields'] - max(0, units - free)


def refresh_city(c, known):
    """The city as it is now (its units gone or come): a square it works asked to be worked,
    which changes nothing; None if it works none."""
    k = next((k for k in range(20) if c['worked'] >> k & 1), None)
    if k is None:
        return None
    # (the squares rearranged by the game since: it fails, and the city is still given)
    r = act(known, quiet=True, action='work', city=c['index'], square=k, work=True)
    return r.get('city')


def to_work(T, c, known):
    """Entertainers back on the land (the best squares first, food then shields) while the
    city stays calm: one that makes it unhappy is an entertainer again."""
    free = [k for k in range(20) if not c['worked'] >> k & 1 and square_yield(T, c, k)]
    free.sort(key=lambda k: square_yield(T, c, k), reverse=True)
    back = 0
    for k in free:
        if c['specialists'] <= 0:
            break
        # (quiet: a square another city works, or no entertainer after all, is no news)
        r = act(known, quiet=True, action='work', city=c['index'], square=k, work=True)
        if not r['ok'] and 'specialist' in r.get('error', ''):
            break                           # (none left, whatever the turn's start said)
        if not r['ok'] or not r.get('city'):
            continue                        # (worked by another city, or an enemy there)
        # (with a margin: a unit leaving, or luxuries lowered, would tip it into disorder)
        n = r['city']
        if n['disorder'] or n['unhappy'] > n['happy'] or (n['unhappy'] and n['unhappy'] == n['happy']):
            r2 = act(known, action='work', city=c['index'], square=k, work=False)
            if r2['ok'] and r2.get('city'):
                c.update(r2['city'])
            break
        c.update(r['city'])
        back += 1
    if back:
        log('back to work in', c['name'], ':', back, ', entertainers', c['specialists'])


def food_surplus(c, homed):
    """A city's food each turn after its citizens and the settlers it feeds."""
    per = 2 if this_gov in ('Republic', 'Democracy') else 1
    return c['food'] - 2 * c['size'] - per * homed.get(c['index'], 0)


# ---- the land's work: our own workers (not the game's automation) ----

worker_ids = set()           # (settlers improving the land)
no_work = {}                 # (square, work) -> the turn it could not be done there
IRRIGABLE = (0, 1, 2, 4, 6)  # (desert, plains, grassland, hills, tundra)


def land_jobs(T, known):
    """The work wanted on our cities' squares: pollution cleaned (any), then irrigation of
    the squares worked and roads on the worked grassland, plains and desert (trade), then
    mines on the worked hills no water reaches.
    square -> (work, rank)."""
    jobs = {}
    bridges = adv_id('Bridge Building') in known
    for c in T.t['cities']:
        for k, (dx, dy) in enumerate(rules['city_squares'][:20]):
            q = wrap((c['x'] + dx, c['y'] + dy))
            s = T.squares.get(q)
            if s is None or s[2] == 10 or q in T.enemy_units or q in T.my_cities:
                continue
            imp, worked = s[5], c['worked'] >> k & 1
            if imp & 0x80:
                job = ('pollution', 0)
            elif not worked:
                continue
            elif not imp & 0x30 and s[2] in (0, 1, 2) and (bridges or not s[4]) and \
                    ('roads' not in OFF or imp & 0xc or s[2] not in IRRIGABLE):
                job = ('road', 1)                   # (first: trade, and the army's way)
            elif not imp & 0xc and s[2] in IRRIGABLE and \
                    ('workers' in OFF or this_gov != 'Despotism' or s[2] != 2) and \
                    (s[4] or any(T.ocean(n) or n in T.my_cities or (n in T.squares and (T.squares[n][4] or T.squares[n][5] & 4))
                                 for n in neighbours(q))):
                job = ('irrigation', 1)
            elif not imp & 0xc and s[2] == 4:
                job = ('mine', 2)                   # (hills no water reaches: shields)
            else:
                continue
            if no_work.get((q, job[0]), -99) > T.t['turn'] - 30:
                continue
            if q not in jobs or job[1] < jobs[q][1]:
                jobs[q] = job
    # (then roads joining each city to its nearest on the same land: the army moves a square for a
    # third of a move)
    mine = list(T.my_cities) if 'roads' not in OFF else []
    for a in mine:
        near = [b for b in mine if b != a and T.cont.get(b) == T.cont.get(a) and dist(a, b) <= 8]
        if not near:
            continue
        b = min(near, key=lambda b: (dist(a, b), b))
        if (b, a) in _joined_pairs(T):
            continue
        _joined_pairs(T).add((a, b))
        for q in land_path(T, a, b)[1:-1]:
            s = T.squares.get(q)
            if s is None or s[5] & 0x30 or (s[4] and not bridges) or q in T.enemy_units:
                continue
            if no_work.get((q, 'road'), -99) > T.t['turn'] - 30:
                continue
            if q not in jobs:
                jobs[q] = ('road', 2)
    return jobs


def _joined_pairs(T):
    return T.__dict__.setdefault('_joined', set())


def work(T, u, known, jobs, taken):
    """A worker: the job where it stands, else to the nearest (the most wanted first)."""
    at = (u['x'], u['y'])
    if 4 <= u['orders'] <= 10:
        return                              # (at work)
    if at in jobs:
        kind = jobs[at][0]
        r = act(known, action=kind, unit=u['index'])
        v = r.get('unit')
        if not r['ok'] or (v and not 4 <= v['orders'] <= 10 and v['moves_left'] > 0):
            no_work[(at, kind)] = T.t['turn']   # (not possible here: no water, a river...)
        else:
            taken.add(at)
            return
    if u['orders'] == 11 and tuple(u['goto']) in jobs:
        return
    free = [q for q in jobs if q not in taken and q != at and T.cont.get(q) == T.cont.get(at)]
    if not free:
        if at not in T.my_cities and T.my_cities:
            act(known, action='goto', unit=u['index'], to=list(min(T.my_cities, key=lambda c: dist(c, at))))
        elif u['orders'] != 3:
            act(known, action='sentry', unit=u['index'])
        return
    g = min(free, key=lambda q: dist(q, at) + 4 * jobs[q][1])
    taken.add(g)
    act(known, action='goto', unit=u['index'], to=list(g))


# ---- the road to the war ----

crew = set()                 # (settlers building the road from the gathering city)
crew_coming = {}             # city id -> the turn it began one


def land_path(T, a, b):
    """The quickest way by land from a to b (roads followed): its squares, a first."""
    import heapq
    best, prev = {a: 0}, {}
    todo = [(0, a)]
    while todo:
        c, p = heapq.heappop(todo)
        if p == b:
            break
        if c > best[p]:
            continue
        for q in neighbours(p):
            s = T.squares.get(q)
            if s is None or s[2] == 10 or (q in T.enemy_cities and q != b):
                continue
            step = 1 if s[5] & 0x30 else 3 * rules['terrain'][s[2]]['move_cost']
            if c + step < best.get(q, 1 << 30):
                best[q] = c + step
                prev[q] = p
                heapq.heappush(todo, (c + step, q))
    if b not in prev:
        return []
    path = [b]
    while path[-1] != a:
        path.append(prev[path[-1]])
    return path[::-1]


def road_plan(T, known):
    """The squares still without a road on the way from the gathering city to the city
    attacked, stopping two short of it (and of the enemy's other cities)."""
    if not T.stage or not T.target_city or dist(T.stage, T.target_city) <= 3:
        return []
    bridges = adv_id('Bridge Building') in known
    out = []
    path = land_path(T, T.stage, T.target_city)
    if len(path) > 2 * dist(T.stage, T.target_city) + 4:
        return []                           # (the way by land goes far round: no road)
    for q in path:
        s = T.squares[q]
        if q in T.my_cities or s[5] & 0x30 or q in T.enemy_units or (s[4] and not bridges) or \
                any(dist(q, c) <= 2 for c in T.enemy_cities) or no_work.get((q, 'road'), -99) > T.t['turn'] - 30:
            continue
        out.append(q)
    return out


# ---- the sea scout: a ship exploring the seas, landing an explorer on other lands ----

sea_scout = {}               # 'ship': its id, 'goal': where it sails, 'tried': goals out of reach


def coast_bound(t):
    return bool(t['flags'] & 0x20)          # (a Trireme: kept beside the land)


def seas(T):
    """The seen seas: ocean square -> its sea (joined by seen ocean), and each sea's unseen
    edge (squares beside unseen ones)."""
    if getattr(T, '_seas', None) is None:
        body, edge = {}, {}
        for p in T.squares:
            if T.ocean(p) and p not in body:
                k = len(edge)
                edge[k] = 0
                todo = [p]
                body[p] = k
                while todo:
                    q = todo.pop()
                    if any(n not in T.squares for n in neighbours(q)):
                        edge[k] += 1
                    for n in neighbours(q):
                        if n not in body and T.ocean(n):
                            body[n] = k
                            todo.append(n)
        T._seas = (body, edge)
    return T._seas


def scout_port_ok(T, at):
    """A city on the sea with the most unseen edge (not a lake)."""
    body, edge = seas(T)
    if not edge:
        return False
    best = max(edge, key=edge.get)
    return edge[best] > 0 and any(body.get(n) == best for n in neighbours(at))


def sea_ship_wanted(T, known):
    """A ship to build for the sea scout, if none (or a Trireme, once a ship that can cross the
    open sea can be built): with four cities, while unseen sea is left."""
    if GOAL != 'conquest' or len(T.my_cities) < 4 or not T.sea_frontier():
        return None
    t = best_ship(known)
    if not t:
        return None
    have = next((x for x in ships(T) if x['id'] == sea_scout.get('ship')), None)
    if have and not (coast_bound(rules['unit_types'][have['type']]) and not coast_bound(t)):
        return None
    if have and any(x['type'] == t['id'] and x['id'] not in missions for x in ships(T)):
        return None                         # (the better one built: it takes over)
    return t


def sea_path(T, start, goals, coast):
    """The shortest way over the seen sea from start to the nearest of goals (beside the land
    for a Trireme): its squares after start, or []."""
    prev = {start: None}
    todo = [start]
    for p in todo:
        if p in goals and p != start:
            path = []
            while p != start:
                path.append(p)
                p = prev[p]
            return path[::-1]
        for n in neighbours(p):
            if n not in prev and T.ocean(n) and n not in T.enemy_units and \
                    (not coast or any(T.land(m) for m in neighbours(n))):
                prev[n] = p
                todo.append(n)
    return []


def sail(T, ship, path, known):
    """The ship moved along path, a square at a time, while it has moves."""
    for q in path:
        r = act(known, action='move', unit=ship['index'], to=list(q))
        v = r.get('unit')
        if not r['ok'] or not v or (v['x'], v['y']) != q:
            return False
        ship['x'], ship['y'] = q
        if v['moves_left'] <= 0:
            break
    return True


def sea_scout_turn(T, known):
    """The sea scout's moves; the ids it used (its ship and the explorer aboard)."""
    mine = ships(T)
    ids = {s['id']: s for s in mine}
    old = ids.get(sea_scout.get('ship'))
    if old and coast_bound(rules['unit_types'][old['type']]) and not cargo(T, old):
        better = [s for s in mine if s['id'] not in missions and not coast_bound(rules['unit_types'][s['type']])
                  and rules['unit_types'][s['type']]['hold'] > 0]
        if better:
            log('sea scout: a', rules['unit_types'][better[0]['type']]['name'], 'replaces the Trireme')
            act(known, action='disband', unit=old['index'])
            ids.pop(old['id'])
            mine = [s for s in mine if s['id'] != old['id']]
            sea_scout['ship'] = better[0]['id']
            sea_scout['tried'] = set()
    if sea_scout.get('ship') not in ids:
        if sea_scout.get('ship') is not None:
            log('the sea scout lost')
        free = [s for s in mine if s['id'] not in missions and rules['unit_types'][s['type']]['hold'] > 0]
        sea_scout.clear()
        if not free:
            return set()
        sea_scout['ship'] = free[0]['id']
        sea_scout['tried'] = set()
        log('sea scout:', rules['unit_types'][free[0]['type']]['name'])
    ship = ids[sea_scout['ship']]
    st = rules['unit_types'][ship['type']]
    at = (ship['x'], ship['y'])
    used = {ship['id']}
    if T.t['turn'] % 20 == 0:
        log('sea scout:', st['name'], 'at', at, 'moves', ship['moves_left'], 'orders', ship['orders'],
            'goal', sea_scout.get('goal'), 'port', sea_scout.get('port'), 'alone', bool(sea_scout.get('alone')),
            'tried', len(sea_scout.get('tried', ())))
    if ship['moves_left'] <= 0:
        return used
    aboard = [v for v in cargo(T, ship) if explorers.get(v['id']) == 'rider']
    used |= {v['id'] for v in cargo(T, ship)}
    rider = next((v for v in T.units if explorers.get(v['id']) == 'rider'), None)
    if aboard:
        # (other land, with huts or unseen land, beside: the explorer lands)
        for q in neighbours(at):
            k = T.cont.get(q)
            if T.land(q) and k not in T.home and q not in T.enemy_units and q not in T.enemy_cities and \
                    (k is None or exploring_left(T, {k})):
                r = act(known, action='move', unit=aboard[0]['index'], to=list(q))
                if r['ok'] and r['unit'] and (r['unit']['x'], r['unit']['y']) == q:
                    explorers[aboard[0]['id']] = 'abroad'
                    log('explorer landed on other land at', q)
                    sea_scout['goal'] = None
                    break
    elif rider and not T.at_sea(rider):
        # (to fetch the explorer: beside the nearest port to it the ship can reach (a city on
        # other water, a lake or another sea, is none); none: the ship explores without it)
        rp = (rider['x'], rider['y'])
        coast = coast_bound(st)
        for port in sorted((c for c in T.my_cities if T.coastal(c) and T.cont.get(c) == T.cont.get(rp)),
                           key=lambda c: dist(c, rp))[:6]:
            berths = {n for n in neighbours(port) if T.ocean(n) and n not in T.enemy_units}
            if at in berths:
                sea_scout['port'] = port
                sea_scout.setdefault('waiting', T.t['turn'])
                if T.t['turn'] - sea_scout['waiting'] < 6:
                    return used             # (waiting for it, beside its port)
                break                       # (six turns, and it has not come aboard)
            path = sea_path(T, at, berths, coast)
            if path:
                sea_scout['port'] = port
                sail(T, ship, path, known)
                return used
        log('sea scout: no port it can reach near the explorer: it explores alone')
        explorers.pop(rider['id'], None)
        sea_scout.pop('port', None)
        sea_scout['alone'] = True           # (until another ship takes over)
    # (exploring: the nearest unseen sea it can reach, its own way (the game's Go To takes a
    # Trireme nowhere far); other land first; a Trireme keeps beside the coast)
    tried = sea_scout.setdefault('tried', set())
    coast = coast_bound(st)
    # (the polar seas too: a Trireme can follow the ice to other land; a goal it cannot reach
    # is given up below, after six turns no nearer)
    f = {p for p in T.sea_frontier() if 2 <= p[1] < H - 2 and p not in tried
         and (not coast or any(T.land(n) for n in neighbours(p)))}
    other = {p for p in f if any(T.land(n) and T.cont.get(n) not in T.home for n in neighbours(p))}
    path = sea_path(T, at, other, coast) or sea_path(T, at, f, coast)
    if not path:
        if not f:
            return used
        log('sea scout: no unseen sea within reach')
        if T.my_cities and ship['orders'] != 3:
            act(known, action='sentry', unit=ship['index'])
        return used
    goal = path[-1]
    best = sea_scout.get('best')
    if not best or best[0] != goal or len(path) < best[1]:
        sea_scout['best'] = (goal, len(path), T.t['turn'])
    elif T.t['turn'] - best[2] >= 6:
        tried.add(goal)                     # (no nearer in six turns: ice, a strait it cannot pass)
        sea_scout.pop('best', None)
    sea_scout['goal'] = goal
    if not sail(T, ship, path, known):
        tried.add(goal)
    return used


def board(T, u, known):
    """The explorer riding the sea scout: to its port, then aboard."""
    at = (u['x'], u['y'])
    ship = next((s for s in ships(T) if s['id'] == sea_scout.get('ship')), None)
    port = sea_scout.get('port')
    if not ship or not port:
        return
    sp = (ship['x'], ship['y'])
    if dist(at, sp) <= 1 and T.ocean(sp):
        r = act(known, action='move', unit=u['index'], to=list(sp))
        if r['ok'] and r['unit'] and (r['unit']['x'], r['unit']['y']) == sp:
            act(known, action='sentry', unit=u['index'])
            log('explorer aboard the sea scout')
    elif at != port and not (u['orders'] == 11 and tuple(u['goto']) == port):
        act(known, action='goto', unit=u['index'], to=list(port))


def workers_wanted(n):
    """Settlers (Engineers) improving the land: one for each two cities, twenty-four at most
    (roads to build: trade, and the army's way)."""
    if 'roads' in OFF:
        return min(16, max(2, n // 3))
    return min(24, max(2, n // 2))


def charge_turns(ut):
    """How far an old defender goes to charge: by its worth, at least 5 turns' travel,
    a turn more for each 4 shields it cost (Pikemen 5, Musketeers 7, Alpine Troops 12)."""
    return max(5, ut['cost'] // 4)


def travel(T, start, ut, budget):
    """Squares reachable from start within budget move fragments (the seen land: terrain,
    roads a third of a move, railroads free): square -> cost."""
    import heapq
    frag = rules['move_fragments']
    best = {start: 0}
    todo = [(0, start)]
    while todo:
        c, p = heapq.heappop(todo)
        if c > best.get(p, 1 << 30):
            continue
        for q in neighbours(p):
            s = T.squares.get(q)
            if s is None or s[2] == 10:
                continue
            here = T.squares.get(p)
            both = (here[5] if here else 0) & s[5] if len(s) > 5 else 0
            step = 0 if both & 0x20 else 1 if both & 0x10 else rules['terrain'][s[2]]['move_cost'] * frag
            step = min(step, ut['move']) if step else 0     # (a unit can always take one step)
            if c + step <= budget and c + step < best.get(q, 1 << 30):
                best[q] = c + step
                if q not in T.enemy_units and q not in T.enemy_cities:
                    heapq.heappush(todo, (c + step, q))
    return best


def charge(T, u, known):
    """An old defender's last use: an attack on an enemy it can reach (luck, or their turn
    wasted). True if sent."""
    at = (u['x'], u['y'])
    ut = rules['unit_types'][u['type']]
    foes = T.foes()
    enemy = {p for p, us in T.enemy_units.items() if any(e['owner'] in foes for e in us)}
    if not enemy:
        return False
    reach = travel(T, at, ut, charge_turns(ut) * ut['move'])
    near = [p for p in enemy if p in reach]
    if not near:
        return False
    g = min(near, key=lambda p: reach[p])
    log('charge:', ut['name'], 'at', g, '(%d turns away)' % -(-reach[g] // ut['move']))
    act(known, action='move' if dist(g, at) <= 1 else 'goto', unit=u['index'], to=list(g))
    return True


# ---- the explorer: one unit, all game, to the huts and the unseen land ----

explorers = {}               # unit id -> 'home' (our continent), 'target' (the target's land),
                             # 'rider' (to board the sea scout), 'abroad' (landed overseas)
explorers_missing = 0        # (explorers wanted and not had: built)
scout_coming = {}            # city id -> the turn it began a scout


def huts(T, cont):
    return [p for p, s in T.squares.items() if len(s) > 6 and s[6] and T.cont.get(p) == cont
            and p not in T.enemy_units and p not in T.enemy_cities]


def exploring_left(T, conts=None):
    return any(huts(T, k) or T.frontier(k) for k in (conts if conts is not None else T.home) if k)


def target_frontier(T):
    """Unseen land near the target's cities, on our continents: where its other cities may be."""
    if target_civ is None:
        return []
    theirs = [p for p, c in T.enemy_cities.items() if c['owner'] == target_civ and T.cont.get(p) in T.home]
    return [p for k in T.home if k for p in T.frontier(k) if any(dist(p, c) <= 10 for c in theirs)]


def scout_type(known):
    """What to build to explore: an Explorer, else a fast attacker, else Warriors."""
    for name in ('Explorer',):
        t = utype(name)
        if t and can_have(t, known) and t['id'] not in unbuildable:
            return t
    fast = [t for t in land_soldiers(known) if attacks(t) and t['move'] > rules['move_fragments']
            and t['id'] not in unbuildable]
    if fast:
        return min(fast, key=lambda t: t['cost'])
    t = utype('Warriors')
    return t if t and can_have(t, known) else None


def choose_explorers(T, known):
    """Explorers: two on our continent early (the huts), one later; one toward the target's
    land while it is unseen; one to ride the sea scout to other lands."""
    global explorers_missing
    alive = {u['id']: u for u in T.units}
    named = lambda u: rules['unit_types'][u['type']]['name']
    for k in list(explorers):
        if k not in alive:
            del explorers[k]
            continue
        u = alive[k]
        kind = explorers[k]
        left = exploring_left(T, {T.cont.get((u['x'], u['y']))}) if kind == 'abroad' and not T.at_sea(u) else \
            bool(target_frontier(T)) if kind == 'target' else exploring_left(T) if kind == 'home' else \
            sea_scout.get('ship') in alive
        if not left:
            del explorers[k]
            if named(u) == 'Explorer':
                act(known, action='disband', unit=u['index'])      # (nothing left to see)
    want = []
    if exploring_left(T):
        # (three until an enemy city is known: no war is won before)
        want += ['home'] * (3 if 'scouts' not in OFF and not T.enemy_cities and len(T.my_cities) >= 3 else
                            2 if T.t['turn'] < 100 and len(T.my_cities) >= 3 else 1)
    if target_frontier(T):
        want.append('target')
    if sea_scout.get('ship') in alive and not sea_scout.get('alone') and \
            not any(v in ('rider', 'abroad') for v in explorers.values()):
        want.append('rider')
    for v in explorers.values():
        if v in want:
            want.remove(v)
    explorers_missing = len(want)
    if not want:
        return
    on_land = [u for u in T.units if rules['unit_types'][u['type']]['domain'] == 0 and not T.at_sea(u)
               and u['id'] not in marching and u['id'] not in escorts and u['id'] not in explorers]
    cands = [u for u in on_land if named(u) == 'Explorer'] or \
        [u for u in on_land if attacks(rules['unit_types'][u['type']])
         and rules['unit_types'][u['type']]['move'] > rules['move_fragments']] or \
        [u for u in on_land if named(u) == 'Warriors' and u['orders'] not in (1, 2)]
    cands.sort(key=lambda u: (-rules['unit_types'][u['type']]['move'], u['index']))
    for kind, u in zip(want, cands):
        explorers[u['id']] = kind
        explorers_missing -= 1
        log('explorer (%s):' % kind, named(u))


def explore(T, u, known, toward=None):
    """The nearest hut, else the nearest unseen land (toward the target's cities: their land)."""
    at = (u['x'], u['y'])
    here = T.cont.get(at)
    h = huts(T, here) if toward is None else []
    if h:
        g = min(h, key=lambda p: dist(p, at))
    else:
        f = [p for p in (target_frontier(T) if toward is not None else T.frontier(here))
             if p not in T.enemy_cities and not any(dist(p, c) <= 1 for c in T.enemy_cities)
             and T.cont.get(p) == here]
        if not f:
            return
        if u['orders'] == 11 and tuple(u['goto']) in f:
            return
        g = min(f, key=lambda p: dist(p, at) + rand.random() * 3)
    if u['orders'] == 11 and tuple(u['goto']) == g:
        return
    act(known, action='goto', unit=u['index'], to=list(g))


def workers_kept(n):
    """The Settlers kept for the land before more cities are founded: one for each two and a
    half cities."""
    return min(20, max(1, 2 * n // 5))


def settle(T, u, known, claimed):
    """Settlers: a city founded on a good site, or the land improved (automated)."""
    at = (u['x'], u['y'])
    if u['orders'] not in (-1, 11):
        return
    if len(T.my_cities) < MAX_CITIES and T.city_site_ok(at) and T.cont.get(at) in T.home | {None} or \
            (not T.my_cities and T.land(at)):
        r = act(known, action='found_city', unit=u['index'])
        if r['ok'] and r['unit'] is None:
            T.my_cities[at] = {'x': at[0], 'y': at[1]}
            return
    if len(T.my_cities) >= MAX_CITIES:
        worker_ids.add(u['id'])
        return
    if u['orders'] == 11:
        g = tuple(u['goto'])
        if T.city_site_ok(g):
            claimed.add(g)
            return
    sites = [p for p in T.sites if p not in claimed and dist(p, at) <= 15 and T.cont.get(p) == T.cont.get(at)
             and T.city_site_ok(p)]
    if sites:
        g = min(sites, key=lambda p: dist(p, at) - T.site_value(p) / 4)
        claimed.add(g)
        act(known, action='goto', unit=u['index'], to=list(g))
        return
    # no site known: toward unseen land, while there is some near
    f = [p for p in T.frontier(T.cont.get(at)) if p not in claimed and dist(p, at) <= 12]
    if f and len(T.my_cities) < 8:
        g = min(f, key=lambda p: dist(p, at) + rand.random())
        claimed.add(g)
        act(known, action='goto', unit=u['index'], to=list(g))
    else:
        worker_ids.add(u['id'])             # (no site: it improves the land)


def guard(T, u, ut, known, garrison, need, defender):
    """A defender: fortified in a city that needs it; an old one disbanded once replaced."""
    at = (u['x'], u['y'])
    g = escorts.get(u['id'])
    if g is not None:
        # (with a group: beside the city it attacks, fortified; home once it is taken)
        if g not in T.enemy_cities:
            del escorts[u['id']]
        else:
            if 'convoy' not in OFF:
                escort(T, u, known, g)
            elif dist(at, g) <= 1:
                if u['orders'] not in (1, 2):
                    act(known, action='fortify', unit=u['index'])
            elif not (u['orders'] == 11 and tuple(u['goto']) == g):
                act(known, action='goto', unit=u['index'], to=list(g))
            return
    if at in T.my_cities:
        g = garrison.get(at, [])
        keep = len(g) + min(0, need.get(at, 0))      # (the city's wanted number)
        rank = next((i for i, v in enumerate(g) if v['index'] == u['index']), 0)
        if rank < keep:
            if u['orders'] not in (1, 2):
                act(known, action='fortify', unit=u['index'])
            return
        # surplus here: disbanded if old, else to a city short of defenders
        if defender and defence_value(ut) * 1.6 <= defence_value(defender) and charge(T, u, known):
            g[:] = [v for v in g if v['index'] != u['index']]
            need[at] = need.get(at, 0) + 1
            return
        if defender and defence_value(ut) * 1.6 <= defence_value(defender):
            log('disband', ut['name'], 'in', T.my_cities[at].get('name'))
            r = act(known, action='disband', unit=u['index'])
            if r['ok']:
                g[:] = [v for v in g if v['index'] != u['index']]
                need[at] = need.get(at, 0) + 1
                return
        short = [p for p, k in need.items() if k > 0 and T.cont.get(p) == T.cont.get(at) and dist(p, at) <= 15]
        if short:
            p = min(short, key=lambda p: dist(p, at))
            need[p] -= 1
            need[at] = need.get(at, 0) + 1
            act(known, action='goto', unit=u['index'], to=list(p))
            return
        if u['orders'] not in (1, 2):
            act(known, action='fortify', unit=u['index'])
        return
    if u['orders'] == 11:
        return
    if defender and defence_value(ut) * 1.6 <= defence_value(defender):
        if not charge(T, u, known):
            act(known, action='disband', unit=u['index'])
        return
    short = [p for p, k in need.items() if k > 0 and T.cont.get(p) == T.cont.get(at)]
    mine = [p for p in T.my_cities if T.cont.get(p) == T.cont.get(at)]
    if short or mine:
        p = min(short or mine, key=lambda p: dist(p, at))
        if p in need:
            need[p] -= 1
        act(known, action='goto', unit=u['index'], to=list(p))


def steal_targets(T):
    """Enemy cities (at war with us) not stolen from yet: each gives one advance."""
    foes = T.foes()
    return [p for p, e in T.enemy_cities.items() if p not in stolen and e['owner'] in foes]


def spy(T, u, known):
    """A Diplomat (or Spy): to the nearest enemy city not stolen from, one to each city."""
    at = (u['x'], u['y'])
    here = T.cont.get(at)
    going = T.__dict__.setdefault('spy_goals', set())
    cities = [p for p in steal_targets(T) if T.cont.get(p) == here]
    cities = [p for p in cities if p not in going] or cities
    if not cities:
        if at not in T.my_cities and u['orders'] != 11 and T.my_cities:
            act(known, action='goto', unit=u['index'], to=list(min(T.my_cities, key=lambda c: dist(c, at))))
        return
    g = min(cities, key=lambda p: dist(p, at))
    going.add(g)
    if dist(g, at) <= 1:
        stolen.add(g)
        log('diplomat enters', T.enemy_cities[g]['name'])
        act(known, action='move', unit=u['index'], to=list(g))
        return
    if not (u['orders'] == 11 and tuple(u['goto']) == g):
        act(known, action='goto', unit=u['index'], to=list(g))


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
    mine = [s for s in ships(T) if s['id'] != sea_scout.get('ship')]
    coming = sum(1 for c in T.t['cities'] if 'unit_type' in c['building'] and
                 rules['unit_types'][c['building']['unit_type']]['domain'] == 2)
    # (exploring: two ships, and one more once a better ship than the first can be had)
    want = 2
    if mine and t['move'] > max(rules['unit_types'][s['type']]['move'] for s in mine):
        want = len(mine) + 1 if len(mine) < 4 else 0
    return t if len(mine) + coming < want else None


def overseas_targets(T):
    """Their cities over the sea; no city of theirs known anywhere, their units on other land."""
    foes = T.foes()
    out = [c for c, e in T.enemy_cities.items() if T.cont.get(c) not in T.home and e['owner'] in foes]
    if not out and not T.enemy_cities:
        out = [p for p, us in T.enemy_units.items() if T.land(p) and T.cont.get(p) not in T.home
               and any(e['owner'] in foes for e in us)]
        if not out:
            # (out of sight now: where they were seen, these fifty turns)
            out = [p for p, (_, civ) in foe_seen.items() if civ in foes and T.land(p)
                   and T.cont.get(p) not in T.home]
    return out


def target_name(T, p):
    """A landing's target, for the log: the city's name, else where their units were."""
    return T.enemy_cities[p]['name'] if p in T.enemy_cities else 'their units at %s' % (p,)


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
    by_speed = [s for s in by_speed if s['id'] != sea_scout.get('ship') and not is_guard(s)]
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
            log('no way to', target_name(T, m['target']), ': another landing')
            far2 = [c for c in far if c not in bad] or far
            m['target'] = min(far2, key=lambda c: dist(c, at))
            lf = landing_for(T, m['target'])
            if lf:
                m['landing'], m['shore'] = lf
            m['stuck'] = 0
        if m['phase'] == 'sail':
            if m['target'] not in far:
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
                                log('landed', rules['unit_types'][v['type']]['name'], 'at', shore, 'near', target_name(T, m['target']))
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
                log('sails with', len(load), 'units for', target_name(T, m['target']))
                r = act(known, action='goto', unit=ship['index'], to=list(m['landing']))
                if not r['ok']:
                    log('no way by sea to', m['landing'])
                    m['phase'] = 'gather'
    return used


# ---- the coast guard: warships once the others' ships are about ----

def warship_type(known):
    c = [t for t in rules['unit_types'] if t['domain'] == 2 and t['hold'] == 0 and t['attack'] >= 4
         and can_have(t, known) and t['id'] not in unbuildable and t['cost'] > 0]
    return max(c, key=lambda t: (t['attack'] + t['defense'], -t['cost']), default=None)


def is_guard(u):
    t = rules['unit_types'][u['type']]
    return t['domain'] == 2 and t['hold'] == 0 and t['attack'] >= 4


def guards_wanted(T):
    """None while no ship of theirs was seen in fifty turns; then one, and one more for each
    five coastal cities, six at most."""
    if not ships_seen:
        return 0
    return min(6, 1 + sum(1 for c in T.my_cities if T.coastal(c)) // 5)


def guard_stations(T):
    """Our coastal cities, those nearest where their ships were seen first."""
    coast = [c for c in T.my_cities if T.coastal(c)]
    if not ships_seen:
        return coast
    return sorted(coast, key=lambda c: min(dist(c, p) for p in ships_seen))


def guard_ship(T, u, known, station):
    """A warship: an enemy ship beside it attacked when the odds are fair; else to its station."""
    at = (u['x'], u['y'])
    ut = rules['unit_types'][u['type']]
    foes = T.foes()
    near = [n for n in neighbours(at) if T.ocean(n) and any(e['owner'] in foes for e in T.enemy_units.get(n, []))]
    for n in sorted(near, key=lambda n: -odds(T, ut, u, n)):
        if odds(T, ut, u, n) >= 1:
            log('warship attacks at', n)
            if act(known, action='move', unit=u['index'], to=list(n))['ok']:
                return
    if station and at != station:
        if not (u['orders'] == 11 and tuple(u['goto']) == station):
            act(known, action='goto', unit=u['index'], to=list(station))
    elif u['orders'] not in (1, 2, 3):
        act(known, action='sentry', unit=u['index'])


def is_defender(v):
    return defends(rules['unit_types'][v['type']])


def near_enemy(T, at, d=6):
    return any(dist(at, c) <= d for c in T.enemy_cities) or any(dist(at, p) <= 3 for p in T.enemy_units)


def at_war_near(T, at):
    return any(dist(at, p) <= 3 for p in T.enemy_units)


GROUP = 6
marching = set()             # (attackers set off together for an enemy city)
escorts = {}                 # defender id -> the city its group went for


# ---- the enemy's defenders, as seen ----

seen_in_city = {}            # city square -> the unit types last seen there
seen_by_civ = {}             # civ -> the unit types of theirs seen defending
held = {}                    # city square -> groups sent against it
hard = set()                 # (cities that held: left until better attackers)
hard_attacker = None         # (the attacker kind they held against)


gathering = {}               # our city -> the turn a group began gathering there
foe_seen = {}                # square -> (turn, civ): where the others' units and cities were seen
seen_count = {}              # enemy city -> the units last seen in it
ships_seen = {}              # square -> the turn the others' ships were seen there (50 turns)


def note_enemy(T):
    """What defends their cities: remembered from what was seen."""
    now = T.t['turn']
    for p, us in T.enemy_units.items():
        foe_seen[p] = (now, us[0]['owner'])
        if p in T.enemy_cities:
            seen_count[p] = len(us)
    for p, c in T.enemy_cities.items():
        foe_seen[p] = (now, c['owner'])
    for p, us in T.enemy_units.items():
        if any(rules['unit_types'][e['type']]['domain'] == 2 for e in us):
            ships_seen[p] = now
    for p in [p for p, k in ships_seen.items() if k < now - 50]:
        del ships_seen[p]
    for p in [p for p, (k, _) in foe_seen.items() if k < now - 50]:
        del foe_seen[p]
    for p, us in T.enemy_units.items():
        types = {e['type'] for e in us if defends(rules['unit_types'][e['type']])}
        if not types:
            continue
        if p in T.enemy_cities:
            seen_in_city[p] = types
        for e in us:
            if e['type'] in types:
                seen_by_civ.setdefault(e['owner'], set()).add(e['type'])
    for p in list(seen_in_city):
        if p not in T.enemy_cities and p in T.squares and p not in T.enemy_units:
            seen_in_city.pop(p, None)       # (taken, or gone)


def mounted(t):
    """Pikemen defend half as well again against these: land, two moves, 10 hit points."""
    return t['domain'] == 0 and t['move'] == 2 * rules['move_fragments'] and t['hp'] == 10


def defence_against(T, att, et, n, veteran=False):
    """et's defence at n against att (the game's: terrain, fortified, walls, Pikemen, veteran)."""
    s = T.squares.get(n)
    d = et['defense'] * ((rules['terrain'][s[2]]['defense'] + s[4]) if s else 2) / 2
    city = T.enemy_cities.get(n)
    if city:
        d *= 1.5                                # (fortified)
        if city['size'] > 8 and not att['flags'] & 0x40:
            d *= 2                              # (City Walls likely: three times, not fortified)
    if et['flags'] & 0x400 and mounted(att):
        d *= 1.5
    if veteran:
        d *= 1.5
    return d * et['hp'] * et['firepower']


def expected_defenders(T, n):
    """The unit types expected to defend n: seen there, else seen with its owner, else ours of the age."""
    out = {e['type'] for e in T.enemy_units.get(n, [])}
    if n not in T.enemy_cities:
        return list(out)
    # (a city: what is seen there now, and the defenders seen there before;
    # none: those seen with its owner, else ours of the age)
    out |= seen_in_city.get(n, set())
    if not any(defends(rules['unit_types'][k]) for k in out):
        owner = T.enemy_cities[n]['owner']
        if seen_by_civ.get(owner):
            out |= seen_by_civ[owner]
        else:
            d = best_defender(T.known)
            if d:
                out.add(d['id'])
    return list(out)


def odds(T, ut, u, n, veteran=None):
    """Our attack against the best defender expected at n (a ratio: over 1, ours the stronger)."""
    best = max((defence_against(T, ut, rules['unit_types'][k], n)
                for k in expected_defenders(T, n)), default=0)
    vet = u['veteran'] if u else bool(veteran)
    mine = ut['attack'] * (u['hp'] if u else ut['hp']) * ut['firepower'] * (1.5 if vet else 1)
    return mine / best if best else 9


def worn_down(T, u, n):
    """How much of the best defender expected at n our unit u wears down before it falls (1: all of
    it), by the game's battle: each round both roll, up to their strengths, and the lower loses the
    other's firepower in hit points."""
    ut = rules['unit_types'][u['type']]
    a = ut['attack'] * (1.5 if u['veteran'] else 1)
    worst = 1
    for k in expected_defenders(T, n):
        et = rules['unit_types'][k]
        d = defence_against(T, ut, et, n) / max(1, et['hp'] * et['firepower'])
        if d <= 0:
            continue
        win = a / (2 * d) if a < d else 1 - d / (2 * a)
        falls_after = u['hp'] / max(1, et['firepower'])             # (rounds lost)
        worst = min(worst, falls_after * win / (1 - win) * ut['firepower'] / et['hp'])
    return worst


assault = {}                 # city -> the turn all our attackers beside it go in


def all_out(T, n):
    """An enemy city our attackers beside it can take together this turn, though none has fair odds
    alone: what each wears down adds up, for the defenders heal only between turns.  Forty-four
    Catapults stood a hundred turns beside a city, waiting for better odds."""
    if 'mass' in OFF or n not in T.enemy_cities:
        return False
    if assault.get(n) == T.t['turn']:
        return True                         # (begun: carried through)
    if n in T.no_assault:
        return False
    ours = [u for u in T.units if dist((u['x'], u['y']), n) == 1 and siege_unit(u) and
            u['moves_left'] >= rules['move_fragments']]
    there = max(len(T.enemy_units.get(n, [])), seen_count.get(n, 0), 2 + T.enemy_cities[n]['size'] // 3)
    if len(ours) >= 4 and sum(worn_down(T, u, n) for u in ours) >= 1.1 * there:
        assault[n] = T.t['turn']
        log('all', len(ours), 'attack', T.enemy_cities[n]['name'], '(%d defenders expected)' % there)
        return True
    T.no_assault.add(n)
    return False


def siege_target(T):
    """The enemy city the next group goes for: the target's nearest on our land (not one that held)."""
    foes = T.foes()
    c = [p for p, e in T.enemy_cities.items() if e['owner'] in foes and T.cont.get(p) in T.home
         and not truce(e['owner'])]     # (no offensive against the target in a truce)
    easy = [p for p in c if p not in hard] or c
    if not easy or not T.my_cities:
        return None
    return min(easy, key=lambda p: min(march(T, m, p) for m in T.my_cities))


def group_needed(T, g, ut):
    """Attackers enough to take g in one go: by the defenders expected there and our odds
    against them (more after a group failed)."""
    import math
    c = T.enemy_cities.get(g, {})
    # (only one or two of a city's units are seen at a time: at least two, and one more for
    # each three of its size)
    n = max(len(T.enemy_units.get(g, [])), seen_count.get(g, 0), 2 + c.get('size', 4) // 3)
    o = odds(T, ut, None, g)
    if 'whole' not in OFF:
        # (by the game's battle: as many as wear down every defender in one turn, and a few more)
        one = worn_down(T, {'type': ut['id'], 'hp': ut['hp'], 'veteran': False}, g)
        return max(3, min(40, math.ceil(n * max(1.5, 1.15 / max(one, 0.05)) * (1 + 0.25 * held.get(g, 0)))))
    per = 1.5 if o >= 1.5 else 2 if o >= 1 else 3 if o >= 0.6 else 4
    return max(3, min(24, math.ceil(n * per * (1 + 0.5 * held.get(g, 0)))))


def foe_hints(T, cont):
    """Where the foes were seen lately on a continent: the way to their land."""
    foes = T.foes()
    return [p for p, (k, civ) in foe_seen.items() if civ in foes and T.cont.get(p) == cont]


def best_attacker_against(T, known, skip=()):
    """The attacker to build: the strongest against the defenders of the city to take next."""
    g = T.target_city
    if g is None:
        return best_attacker(known, skip)
    c = [t for t in land_soldiers(known) if attacks(t) and t['id'] not in skip]
    return max(c, key=lambda t: (odds(T, t, None, g), -t['cost']), default=None)


def siege_unit(v):
    return attacks(rules['unit_types'][v['type']]) and not is_defender(v)


def advance(T, at, g):
    """A group at a square goes on toward g: always, but for the last step, beside the city, where
    it waits for six in ten of the attackers g needs (six turns at most).  The same answer for all
    of the group this turn."""
    if (at, g) not in T.advances:
        ok = True
        if dist(at, g) == 2:
            near = [v for v in T.units if siege_unit(v) and dist((v['x'], v['y']), at) <= 1]
            ut = rules['unit_types'][near[0]['type']] if near else None
            since = halted.setdefault((at, g), T.t['turn'])
            ok = ut is None or 10 * len(near) >= 6 * group_needed(T, g, ut) or T.t['turn'] - since >= 6
            if ok:
                halted.pop((at, g), None)
        T.advances[(at, g)] = ok
    return T.advances[(at, g)]


halted = {}                  # (square, city) -> the turn a group stopped there for more


def escort(T, u, known, g):
    """A group's defender stays on its attackers' square (most of them, within five squares, with no
    other escort there), and goes on with them.  A stack beaten in the open is lost whole, and a
    Catapult or Cannon alone hardly defends itself."""
    # (where each is now, not where it was as the turn began: else the attackers go on, their escort
    # stays, and the next turn they go back to it)
    now = (lambda v: (v['x'], v['y'])) if 'instep' in OFF else (lambda v: moved.get(v['index'], (v['x'], v['y'])))
    at = now(u)
    if at is None:
        return
    guns, others = {}, {}
    for v in T.units:
        p = now(v)
        if p is None:
            continue
        if v['id'] in marching and siege_unit(v) and p not in T.my_cities and dist(p, at) <= 5 and \
                T.cont.get(p) == T.cont.get(at):
            guns[p] = guns.get(p, 0) + 1
        elif v['id'] in escorts and v['id'] != u['id']:
            others[p] = others.get(p, 0) + 1
    want = {p: k - 6 * others.get(p, 0) for p, k in guns.items()}
    best = max(want, key=lambda p: (want[p], -dist(p, at)), default=None)
    if at in guns and (best is None or want[at] >= 1 or want[best] < 1):
        best = at
    if best is not None and best != at and want[best] >= 1:
        if not (u['orders'] == 11 and tuple(u['goto']) == best):
            act(known, action='goto', unit=u['index'], to=list(best))
        return
    # (its attackers here stand still: it does not go ahead of them)
    halt = 'instep' not in OFF and at in guns and not any(
        now(v) == at and v['orders'] == 11 and v['id'] in marching and siege_unit(v) for v in T.units)
    if halt or dist(at, g) <= 1 or not advance(T, at, g) or best is None and at not in T.my_cities and dist(at, g) <= 3:
        if u['orders'] not in (1, 2):
            act(known, action='fortify', unit=u['index'])
    elif not (u['orders'] == 11 and tuple(u['goto']) == g):
        act(known, action='goto', unit=u['index'], to=list(g))


def with_escort(T, u, at, known):
    """An attacker marching in the open: with a defender on its square it goes on (False), or
    waits for the rest before the last step; without one, to the nearest escort within four
    squares, else back to a city of ours within five to go with the next group."""
    g = tuple(u['goto']) if u['orders'] == 11 and tuple(u['goto']) in T.enemy_cities else None
    if any((v['x'], v['y']) == at and is_defender(v) for v in T.units):
        g = g or min((c for c, e in T.enemy_cities.items() if e['owner'] in T.foes() and
                      T.cont.get(c) == T.cont.get(at)), key=lambda c: dist(c, at), default=None)
        if g and not advance(T, at, g):
            if u['orders'] not in (1, 2):
                act(known, action='fortify', unit=u['index'])
            return True
        return False
    same = lambda p: T.cont.get(p) == T.cont.get(at)
    to = min(((v['x'], v['y']) for v in T.units if v['id'] in escorts and same((v['x'], v['y'])) and
              dist((v['x'], v['y']), at) <= 4), key=lambda p: dist(p, at), default=None)
    if to is None:
        to = min((c for c in T.my_cities if same(c) and dist(c, at) <= 5), key=lambda c: dist(c, at), default=None)
        if to is not None:
            marching.discard(u['id'])
    if to is None:
        return False
    if not (u['orders'] == 11 and tuple(u['goto']) == to):
        act(known, action='goto', unit=u['index'], to=list(to))
    return True


def neutral_ground(T):
    """(squares, squares beside them) of the units of civilizations we are not at war with: ours
    cannot enter the first, nor go from one of the second to another (their zone of control).
    Seventeen Crusaders stood forty turns before two such Pikemen."""
    foes = T.foes()
    shut = {p for p, us in T.enemy_units.items() if us and all(e['owner'] not in foes for e in us)}
    return shut, {q for p in shut for q in neighbours(p)}


def march(T, a, g):
    """The squares to walk by land from a to the city at g (as the crow flies when no way over
    the land we know is found): a city of ours just across the water is no place to set off."""
    if 'overland' in OFF:
        return dist(a, g)
    if g not in T.walks:
        steps, edge, here = {g: 0}, [g], T.cont.get(g)
        shut, zone = neutral_ground(T) if 'around' not in OFF else (set(), set())
        while edge:
            new = []
            for p in edge:
                for q in neighbours(p):
                    if q not in steps and T.cont.get(q) == here and q not in T.enemy_cities and \
                            q not in shut and not (p in zone and q in zone and p not in T.my_cities and
                                                   q not in T.my_cities):
                        steps[q] = steps[p] + 1
                        new.append(q)
            edge = new
        T.walks[g] = steps
    return T.walks[g].get(a, 60 + dist(a, g))


still = {}                   # unit id -> (its square, the turn it came there)
laned = set()                # (units led along the land's way, square by square)


def go(T, u, known, g):
    """An attacker sent to g by land.  The game's Go To heads straight for it and gives up in a
    bay or on a cape (forty-six Catapults stood ninety turns on one): where the way winds, or a
    unit has stood two turns in the open, it is led along the way march() found, four squares at a
    time."""
    at = (u['x'], u['y'])
    if 'lane' not in OFF and 'overland' not in OFF:
        far = march(T, at, g)               # (60 and more: no way known)
        stood = T.t['turn'] - still.get(u['id'], (at, T.t['turn']))[1]
        if at not in T.my_cities and stood >= 2 or far >= dist(at, g) + 4:
            laned.add(u['id'])
        if dist(at, g) <= 2 or far >= 60:
            laned.discard(u['id'])
        if u['id'] in laned:
            steps, q = T.walks[g], at
            for _ in range(4):
                q = min((n for n in neighbours(q) if n in steps),
                        key=lambda n: (steps[n], bool(T.enemy_units.get(n))), default=q)
            if u['orders'] != 11 or tuple(u['goto']) != q or stood >= 2:
                act(known, action='goto', unit=u['index'], to=list(q))
            return
    act(known, action='goto', unit=u['index'], to=list(g))


def beaten(T, n, r):
    """After an attack on a square in the open that we survived: no enemy is left there (a stack
    beaten in the open is lost whole).  Not attacked again this turn: the next of ours would walk
    onto the empty square and stand there alone."""
    if 'cleared' not in OFF and r.get('unit') and n not in T.enemy_cities:
        T.enemy_units.pop(n, None)


def attack(T, u, ut, known):
    at = (u['x'], u['y'])
    if still.get(u['id'], (None,))[0] != at:
        still[u['id']] = (at, T.t['turn'])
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
    # next to an enemy: attack where the odds are fair (or several of ours are there)
    foes = T.foes()
    near = [n for n in neighbours(at) if (n in T.enemy_cities and T.enemy_cities[n]['owner'] in foes)
            or any(e['owner'] in foes for e in T.enemy_units.get(n, []))]
    for n in sorted(near, key=lambda n: -odds(T, ut, u, n)):
        with_us = sum(1 for v in T.units if dist((v['x'], v['y']), n) <= 1 and attacks(rules['unit_types'][v['type']]))
        if odds(T, ut, u, n) >= 0.9 or (with_us >= 3 and odds(T, ut, u, n) >= 0.4) or all_out(T, n):
            r = act(known, action='move', unit=u['index'], to=list(n))
            if r['ok']:
                beaten(T, n, r)
                return
    # (waiting for more beside it, fortified; beside a city that held, three stay to block it
    # and the others go on)
    def blockers(n):
        return sorted(v['index'] for v in T.units if dist((v['x'], v['y']), n) <= 1
                      and attacks(rules['unit_types'][v['type']]))[:3]
    if any(n not in hard or u['index'] in blockers(n) for n in near):
        if u['orders'] not in (1, 2):
            act(known, action='fortify', unit=u['index'])
        return
    if 'convoy' not in OFF and u['id'] in marching and at not in T.my_cities and with_escort(T, u, at, known):
        return
    here = T.cont.get(at)
    targets = [c for c, e in T.enemy_cities.items() if T.cont.get(c) == here and e['owner'] in foes
               and not truce(e['owner'])]
    targets = [c for c in targets if c not in hard] or targets
    if targets:
        # (several sieges at once: a city with enough on their way is left to them)
        open_ = [c for c in targets if T.committed.get(c, 0) < 1.5 * group_needed(T, c, ut)] or targets
        # (the nearest, a weak one before a strong one: an attacker more is a square farther)
        g = min(open_, key=lambda c: march(T, at, c) + (group_needed(T, c, ut) if 'whole' not in OFF and
                                                        u['id'] not in marching else 0))
        if u['orders'] == 11 and tuple(u['goto']) == g:
            return
        # (together: they gather in our city nearest it, and set off in a group)
        mine = [c for c in T.my_cities if T.cont.get(c) == here]
        stage = min(mine, key=lambda c: march(T, c, g)) if mine else None
        if u['id'] not in marching and stage and march(T, stage, g) < march(T, at, g):
            if u['orders'] != 11 or tuple(u['goto']) != stage:
                go(T, u, known, stage)
            return
        if u['id'] not in marching and at == stage:
            group = [v for v in T.units if (v['x'], v['y']) == at and attacks(rules['unit_types'][v['type']])
                     and v['hp'] * 2 >= rules['unit_types'][v['type']]['hp']]
            # (the whole group the city needs: one sent short is beaten a few at a time; after
            # fifteen turns' waiting, three-quarters of it)
            needed = group_needed(T, g, ut)
            since = gathering.setdefault(at, T.t['turn'])
            short_ok = T.t['turn'] - since >= 15 and len(group) >= max(3, (3 * needed + 3) // 4)
            if 'groups' in OFF or LEVEL < 5 and 'whole' in OFF:  # (below Deity all the free ones, if fewer: an early
                #                               strike before their defenders grow beats a full
                #                               group later; at Deity a short one is beaten)
                free = sum(1 for v in T.units if attacks(rules['unit_types'][v['type']]) and v['id'] not in marching
                           and v['hp'] * 2 >= rules['unit_types'][v['type']]['hp'])
                short_ok = len(group) >= min(needed, max(3, free))
            if len(group) < needed and not short_ok:
                if u['orders'] not in (1, 2):
                    act(known, action='fortify', unit=u['index'])
                return
            if 'convoy' not in OFF and T.t['turn'] - since < 25 and \
                    not any((v['x'], v['y']) == at and is_defender(v) and v['id'] not in escorts and k >= 1
                            for k, v in enumerate(w for w in T.units if (w['x'], w['y']) == at and is_defender(w))):
                if u['orders'] not in (1, 2):       # (no defender to go with them yet)
                    act(known, action='fortify', unit=u['index'])
                return
            gathering.pop(at, None)
            # (a city two groups have not taken: left until better attackers)
            held[g] = held.get(g, 0) + 1
            if held[g] > 2:
                global hard_attacker
                hard.add(g)
                hard_attacker = best_attacker(T.known)
                log(T.enemy_cities[g]['name'], 'held against two groups: another city first')
                others = [c for c in targets if c not in hard]
                if others:
                    g = min(others, key=lambda c: dist(c, at))
            log('a group of', len(group), 'sets off for', T.enemy_cities[g]['name'],
                '(%d wanted)' % group_needed(T, g, ut))
            for v in group:
                marching.add(v['id'])
            T.committed[g] = T.committed.get(g, 0) + len(group)
            # (a defender goes with them: the group in the open defends at its strength)
            spare = [v for v in T.units if (v['x'], v['y']) == at and is_defender(v) and v['id'] not in escorts]
            spare.sort(key=lambda v: -defence_value(rules['unit_types'][v['type']]))
            keep = wanted_defenders(T, T.my_cities[at]) - 1     # (the city's own, the escort apart)
            if 'convoy' not in OFF:
                keep = min(keep - 2, len(spare) - 1)            # (one at least goes)
            # (one for each five attackers: a big group in the open is the enemy's target)
            for e in spare[max(0, keep):max(0, keep) + max(1, len(group) // (5 if 'convoy' in OFF else 4))]:
                escorts[e['id']] = g
                act(known, action='goto', unit=e['index'], to=list(g))
        marching.add(u['id'])
        go(T, u, known, g)
        return
    prey = [p for p, us in T.enemy_units.items() if T.cont.get(p) == here and p not in T.enemy_cities
             and any(e['owner'] in foes for e in us)]
    if prey and not T.enemy_cities:
        # (no city left: their units hunted, four to each)
        free = [p for p in prey if sum(1 for q in T.hunting if q == p) < 4] or prey
        g = min(free, key=lambda p: dist(p, at))
        T.hunting.append(g)
        if not (u['orders'] == 11 and tuple(u['goto']) == g):
            act(known, action='goto', unit=u['index'], to=list(g))
        return
    f = T.frontier(here) if not (T.port and overseas_targets(T)) else []
    if f:
        # nothing known to attack here: find the enemy. A few go to the unseen land nearest
        # where foes were seen (two to a place, six in all); the others wait in our city
        # nearest it
        hints = foe_hints(T, here) if T.at_war or target_civ is not None else []
        def score(p):
            return (2 * min(dist(p, h) for h in hints) if hints else 0) + dist(p, at) / 2
        def free(p):
            return len(T.scouting) < 6 and sum(1 for q in T.scouting if dist(p, q) <= 3) < 2
        g = tuple(u['goto']) if u['orders'] == 11 else None
        if g in f and free(g) and (not hints or score(g) <= min(score(p) for p in f) + 8):
            T.scouting.append(g)
            return                          # (on its way)
        goal = next((p for p in sorted(f, key=score) if free(p)), None)
        if goal:
            T.scouting.append(goal)
            act(known, action='goto', unit=u['index'], to=list(goal))
            return
        mine = [c for c in T.my_cities if T.cont.get(c) == here]
        if hints and mine:
            rally = min(mine, key=lambda c: min(dist(c, h) for h in hints))
            if at != rally:
                if g != rally:
                    act(known, action='goto', unit=u['index'], to=list(rally))
            elif u['orders'] not in (1, 2, 3):
                act(known, action='sentry', unit=u['index'])
        elif at not in T.my_cities and mine and g not in T.my_cities:
            act(known, action='goto', unit=u['index'], to=list(min(mine, key=lambda c: dist(c, at))))
        return
    if u['orders'] == 11:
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
