"""elephants: an early rush.  Polytheism (Ceremonial Burial and Horseback Riding before it:
three advances) and Monarchy, then no research: science at nothing, the taxes up, and every
city past the first few building Elephants (attack 4, two moves), veterans from the military
cities.  A war with four cities and six attackers, before the others' defenders outclass
them; their cities, gold and advances taken (Diplomats steal too).  Research resumes, along
expand's line, once the elephants stop winning: cities being lost, or a city that held
against two groups, or after turn 200."""
from strategies.expand import *          # noqa: F401,F403 (the rest as expand plays it)
from strategies import expand

GOALS = ('Polytheism', 'Monarchy', 'Bronze Working')
TRADES_PER = 0                          # (no trade cities: no research to feed)
WONDERS = ("Sun Tzu's War Academy", "King Richard's Crusade", 'Pyramids', 'Hanging Gardens')


def resumed(C):
    """Research again: the rush is over."""
    return C.losing or bool(C.hard) or C.this_turn > 200


def research_goals(C):
    return expand.research_goals(C) if resumed(C) else GOALS


def stopped(C):
    """All the rush's advances known, and the rush still on: no research."""
    known = getattr(C, 'last_known', set())
    return not resumed(C) and all(C.adv_id(g) in known for g in GOALS)


def rates(C, civ, tax, sci, lux):
    if not stopped(C):
        return tax, sci, lux
    most = civ['max_rate']
    tax = min(most, 10 - lux)
    return tax, 0, 10 - tax


def ready(C, n, army, near_home):
    return C.GOAL == 'conquest' and (n >= 4 or (n >= 3 and near_home)) and army >= 6


def build(C, T, c, known, k):
    """Every city past the first four builds attackers (Elephants once known), unless it is
    building Settlers, Settlers are wanted (under eight cities) or workers, or it is unhappy
    (a Temple first, by the bot's own rule)."""
    att = k['attacker']
    if att is None or k['n'] < 4 or k['building_settlers'] or not k['upkeep_ok'] or \
            (k['expand'] and k['n'] < 8) or k['improve']:
        return None
    if c['disorder'] or c['unhappy'] > c['happy']:
        return None
    return ('unit_type', att['id'])
