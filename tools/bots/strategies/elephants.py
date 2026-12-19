"""elephants: an early rush.  Polytheism (Ceremonial Burial and Horseback Riding before it:
three advances) and Monarchy, then no research: science at nothing, the taxes up, and every
city building Elephants (attack 4, two moves) once Polytheism is known, the empire grown to
six cities; veterans from the military cities; no soldiers kept for martial law.  A war with
three cities and six attackers, on the nearest civilization, before the others' defenders
outclass them; their cities, gold and advances taken (Diplomats steal too).  A city lost does
not end it: research resumes, along expand's line, once two cities have held against two
groups each, or after turn 180."""
from strategies.expand import *          # noqa: F401,F403 (the rest as expand plays it)
from strategies import expand

GOALS = ('Polytheism', 'Monarchy', 'Bronze Working')
TRADES_PER = 0                          # (no trade cities: no research to feed)
MARTIAL_LAW = False                     # (no soldiers kept for order: the shields go on Elephants)
WONDERS = ("Sun Tzu's War Academy", "King Richard's Crusade", 'Pyramids', 'Hanging Gardens')


def resumed(C):
    """Research again: the rush is over (a city lost is not the end of it: cities that held
    against two groups each, or turn 180)."""
    return len(C.hard) >= 2 or C.this_turn > 180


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
    """Six attackers: the war (whoever is nearest is the target, the bot's own choice)."""
    return C.GOAL == 'conquest' and n >= 3 and army >= 6


one_each = set()                        # (cities that have begun their Settlers)


def build(C, T, c, known, k):
    """Every city builds attackers once Polytheism is known (before, from four cities), unless
    it is building Settlers, Settlers are wanted (under six cities) or workers, or it is unhappy
    (a Temple first, by the bot's own rule); each city first builds one Settlers of its own at
    size 2, while there is a site within reach."""
    att = k['attacker']
    elephant = C.adv_id('Polytheism') in known
    if att is None or k['building_settlers'] or not k['upkeep_ok'] or k['improve']:
        return None
    if not elephant and k['n'] < 4:
        return None                     # (before Polytheism: the first cities grow)
    if k['expand'] and k['n'] < 6:
        return None                     # (six cities: the bot's own Settlers)
    if k['settlers'] and k['near_site'] and c['size'] >= 2 and c['id'] not in one_each:
        one_each.add(c['id'])           # (then one Settlers from each city, while there are sites:
        return ('unit_type', k['settlers']['id'])     # the empire grows with the army)
    if c['disorder'] or c['unhappy'] > c['happy']:
        return None
    return ('unit_type', att['id'])
