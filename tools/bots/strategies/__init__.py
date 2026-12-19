"""The conqueror bot's strategies (tools/bots/conqueror.py, CONQ_STRATEGY=NAME): what differs
between ways to play (the research, the rates, the cities and what they build, when to go to
war, the wonders, the government); the rest (moving units, the odds, the cities' work, the
roads, the ships) is the bot's own, shared by them all.

A strategy is a module here.  It imports expand (the default) and changes what it plays
differently; each hook gets C, the bot (tools/bots/conqueror.py), for what it knows."""
