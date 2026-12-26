"""expand: many small cities close together, military and trade cities, research along the
war's line of advances, one war at a time with a full army (the bot's own way, docs/BOTS.md)."""

GOAL = 'conquest'                    # (CONQ_GOAL overrides: conquest or space)
WANT_GOV = ('Fundamentalism', 'Communism', 'Monarchy')  # (the best of them known; space: Republic, Monarchy)
CITY_SPACING = 2                     # (squares from another city: 2, a square between)
SITE_MIN = 10                        # (a site's worth: about 0.8 a square is 16)
MAX_CITIES = None                    # (no limit but the sites: CONQ_MAX_CITIES)
FORGES_PER = 8                       # (a military city for each eight cities; 0: none)
TRADES_PER = 10                      # (a trade city for each ten; 0: none)
SPECIAL_FROM = 10                    # (military and trade cities from ten cities and a city taken)
FIRST_SPREAD = 4                     # (the first four cities three squares apart on the best sites)

# the advances wanted, in order (each reached by its path)
GOALS = ('Bronze Working', 'Monarchy', 'Currency', 'Writing', 'Feudalism', 'Philosophy',
         'Monotheism', 'Invention', 'Gunpowder', 'University', 'Conscription', 'Railroad',
         'Industrialization', 'Communism', 'The Corporation', 'Tactics', 'Machine Tools',
         'Mobile Warfare', 'Robotics', 'Computers')

WONDERS = ('Hanging Gardens', "Michelangelo's Chapel", "King Richard's Crusade", "Sun Tzu's War Academy",
           "Leonardo's Workshop", 'Pyramids', 'Great Library')


def research_goals(C):
    """The advances to research, in order."""
    main = GOALS
    if C.GOAL == 'conquest' and 'content' not in C.OFF and C.unrest(max(12, C.n_cities)) >= 2:
        # (Deity: each six cities make one more citizen unhappy in every city under Monarchy, none
        # under Communism: the Hanging Gardens, Temples doubled, Michelangelo's Chapel, Communism)
        first = ('Bronze Working', 'Monarchy') + (('Horseback Riding',) if 'scouts' not in C.OFF else ()) + ('Pottery', 'Mysticism', 'Feudalism', 'Currency', 'Writing',
                 'Philosophy', 'Monotheism', 'Invention', 'Gunpowder', 'Industrialization', 'Communism')
        main = first + tuple(g for g in GOALS if g not in first)
        if 'chapel' not in C.OFF:
            # (Caravans for the Hanging Gardens, then Michelangelo's Chapel, before the war's
            # advances: contented cities grow, and need no soldiers to keep order)
            early = ('Bronze Working', 'Monarchy', 'Horseback Riding', 'Pottery', 'Currency', 'Writing',
                     'Trade', 'Philosophy', 'Monotheism')
            main = early + tuple(g for g in main if g not in early)
    if C.n_cities >= 20 and 'Gunpowder' in main:
        # (a big empire: unhappy under Monarchy; Michelangelo's Chapel (Monotheism), then
        # Communism, Gunpowder first for Musketeers)
        i = main.index('Gunpowder') + 1
        main = main[:i] + ('Communism',) + tuple(g for g in main[i:] if g != 'Communism')
    if C.n_cities >= 8 and C.n_ports and 'Feudalism' in main and 'navigation' not in C.OFF:
        # (a ship that crosses the open sea, to find the civilizations overseas: the Trireme
        # keeps beside the coast; after Feudalism, before no enemy is left by land)
        i = main.index('Feudalism') + 1
        main = main[:i] + ('Navigation',) + main[i:]
    if C.GOAL == 'conquest' and 'fundy' not in C.OFF and 'Gunpowder' in main:
        # (Fundamentalism instead of Communism: nobody unhappy, many more units kept free, Fanatics
        # for 20 shields, Cannon on the way; science halved)
        main = tuple(g for g in main if g != 'Communism')
        i = main.index('Gunpowder') + 1
        main = main[:i] + ('Fundamentalism',) + main[i:]
    return main


def wonders(C):
    """The wonders to build, in order (Deity: the Great Library first, the others ahead)."""
    return (('Great Library',) if C.LEVEL >= 5 else ()) + WONDERS


def ready(C, n, army, near_home):
    """Ready for a war of our own: cities and attackers enough."""
    if C.LEVEL >= 5:
        # (Deity: their cities out-produce ours; a war of ours waits for more cities, and more
        # soldiers)
        return C.GOAL == 'conquest' and (n >= 10 or (n >= 8 and near_home)) and army >= 12
    return C.GOAL == 'conquest' and (n >= 6 or (n >= 4 and near_home)) and army >= 4


def rates(C, civ, tax, sci, lux):
    """The rates (tenths), the bot's own given: tax, science, luxury."""
    return tax, sci, lux


def build(C, T, c, known, k):
    """What city c builds before the bot's own rules (after a defender it lacks), or None.
    k: what the bot worked out for it (attacker, defender, front, size ...)."""
    return None
