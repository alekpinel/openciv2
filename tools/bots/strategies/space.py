"""space: turtle's few big cities, for a space victory.  Twelve cities at most, three squares
apart on the best sites; the bot's space game (peace with all, the Republic, science first,
the Libraries, Universities and on, then the Apollo Program, the spaceship's parts and its
launch: docs/BOTS.md); no war of its own."""
from strategies.expand import *          # noqa: F401,F403 (the rest as expand plays it)

GOAL = 'space'
WANT_GOV = ('Republic', 'Monarchy')
CITY_SPACING = 3
SITE_MIN = 12
MAX_CITIES = 12
FORGES_PER = 0
TRADES_PER = 0


def ready(C, n, army, near_home):
    return False
