"""turtle: a few big cities, science first, then war with far better units.  Cities three
squares apart on the best sites, twelve at most; every city builds the trade improvements
(Library, MarketPlace, University, Bank ...), the science wonders first; Monarchy, then the
Republic; research along science's line to Machine Tools (Artillery) and Mobile Warfare (Armor).
No war of its own until Artillery is known and there are twelve attackers: then the bot's own
wars, one civilization after another until none is left, its cities building soldiers."""
from strategies.expand import *          # noqa: F401,F403 (the rest as expand plays it)

WANT_GOV = ('Republic', 'Monarchy')
CITY_SPACING = 3
SITE_MIN = 12
MAX_CITIES = 12
FORGES_PER = 0
TRADES_PER = 0
GOALS = ('Bronze Working', 'Monarchy', 'Currency', 'Writing', 'Literacy', 'The Republic', 'Philosophy',
         'Astronomy', 'University', 'Feudalism', 'Banking', 'Invention', 'Gunpowder', 'Theory of Gravity',
         'Navigation', 'Physics', 'Economics', 'Railroad', 'Sanitation', 'Electricity', 'Conscription',
         'The Corporation', 'Refining', 'Electronics', 'Machine Tools', 'Tactics', 'Mobile Warfare',
         'Computers', 'Robotics')
WONDERS = ('Great Library', "Copernicus' Observatory", 'Colossus', "Isaac Newton's College",
           'Hanging Gardens', "Michelangelo's Chapel", "Leonardo's Workshop", 'Pyramids')


def research_goals(C):
    return GOALS


def striking(C):
    """Artillery known: the war."""
    return C.adv_id('Machine Tools') in getattr(C, 'last_known', set())


def ready(C, n, army, near_home):
    return C.GOAL == 'conquest' and striking(C) and army >= 12


def build(C, T, c, known, k):
    """Before the war, the trade improvements (and City Walls at the front); then the bot's own."""
    if striking(C) or k['expand'] or k['improve']:
        return None            # (Settlers: the bot's own rules)
    if k['front'] and c['size'] >= 3:
        w = C.imp_ok(T, c, known, 'City Walls')
        if w:
            return w
    return C.trade_build(T, c, known)
