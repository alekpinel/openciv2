#!/usr/bin/env python3
"""A bot that only ends its turns, in a scenario (tests/scenario_bot_test.sh, docs/BOTS.md): checks
that it plays the civilization asked for, and what it is told at the scenario's last turn.
CIV2_TEST_CIV: the civilization; CIV2_TEST_TURNS: the last turn; CIV2_TEST_RESULT: the file for the result."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'bots'))
from civ2bot import Bot

CIV, TURNS = int(os.environ['CIV2_TEST_CIV']), int(os.environ['CIV2_TEST_TURNS'])


class Scenario(Bot):
    def __init__(self):
        super().__init__()
        self.wrong, self.turns = [], 0

    def check(self, ok, what):
        if not ok:
            self.wrong.append(what)

    def on_hello(self, h):
        self.check(h['civ'] == CIV, 'civilization %d, not %d' % (h['civ'], CIV))

    def on_question(self, q):
        self.check(self.hello is not None, 'a question before the game: %s' % q.get('section'))
        return {}

    def on_turn(self, t):
        self.turns += 1

    def on_game_over(self, g):
        self.check(self.turns > 1, '%d turns played' % self.turns)
        self.check((g['reason'], g['turn']) == ('deadline', TURNS), '%s at turn %d' % (g['reason'], g['turn']))
        tiers = ['decisive_victory', 'marginal_victory', 'draw', 'marginal_defeat', 'decisive_defeat']
        self.check(g.get('tier') in tiers, 'no tier')
        if not self.wrong:
            # (the points against the scenario's thresholds; the others' result is the opposite)
            p, (a, b, c, d) = g['objective_points'], g['thresholds']
            tier = 0 if p >= a else 1 if p >= b else 4 if p <= d else 3 if p <= c else 2
            tier = tier if g['objective_civ'] in (0, CIV) else 4 - tier
            self.check(tiers.index(g['tier']) == tier, '%s with %d points' % (g['tier'], p))
            self.check(g['outcome'] == ['win', 'win', 'draw', 'loss', 'loss'][tier], g['outcome'])
            self.check(g['won'] == (g['outcome'] == 'win'), 'won %s' % g['won'])
        with open(os.environ['CIV2_TEST_RESULT'], 'w') as f:
            f.write('SCENARIO FAIL: %s\n' % '; '.join(self.wrong) if self.wrong else
                    'SCENARIO OK: %s %s, %d points\n' % (g['outcome'], g['tier'], g['objective_points']))


if __name__ == '__main__':
    Scenario().run()
