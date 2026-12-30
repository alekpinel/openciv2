#!/usr/bin/env python3
"""One player of a hot-seat game whose players each have a program of their own
(CIV2_PLAYER1 ..., docs/BOTS.md), and the checks of what it is told:
players_bot.py PLACE (from 1) RESULT-FILE [turns to play, then its program ends].

It founds a city and plays on.  When the game ends it writes PLAYER OK, or
PLAYER FAIL with what was wrong, in RESULT-FILE."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'bots'))
from civ2bot import Ask, Bot, FoundCity  # noqa: E402

PERSON = bool(os.environ.get('CIV2_TEST_PERSON'))      # (a person at the table: the game's own questions theirs)
SEAT, RESULT = int(sys.argv[1]) - 1, sys.argv[2]
LEAVE = int(sys.argv[3]) if len(sys.argv) > 3 else 0


class Player(Bot):
    def __init__(self):
        super().__init__()
        self.wrong, self.turns, self.over, self.me, self.general = [], [], None, None, set()

    def check(self, ok, what):
        if not ok and what not in self.wrong:
            self.wrong.append(what)
            self.log('WRONG:', what)

    def receive(self):
        m = super().receive()
        if 'player' in m:
            self.check(self.me in (None, m['player']), "another player's %s" % m['type'])
        if m['type'] == 'end':
            self.report()
        return m

    def on_question(self, q):
        ask = q.get('ask')
        if ask in (Ask.GENDER, Ask.TRIBE, Ask.LEADER_NAME):
            self.check(q['seat'] == SEAT, "seat %s's question" % q['seat'])
        elif self.me is None:
            self.general.add(q.get('section'))
        self.check(ask != Ask.PLAYERS, 'asked for the number of players')
        if ask == Ask.DIFFICULTY:
            return {'answer': 0}
        if ask == Ask.TRIBE:
            free = [o['id'] for o in q['options'] if not o.get('disabled')]
            return {'answer': free[SEAT * 2]}
        return {}

    def on_hello(self, h):
        self.check(self.me is None, 'a second hello')
        self.me = h['civ']
        self.check(h['seat'] == SEAT and h['player'] == h['civ'], 'a hello for seat %d' % h['seat'])

    def on_turn(self, t):
        self.check(self.over is None, 'a turn after its game over')
        self.check(not self.turns or t['turn'] == self.turns[-1] + 1, 'turn %d after %s' % (t['turn'], self.turns[-1:]))
        self.turns.append(t['turn'])
        if LEAVE and len(self.turns) > LEAVE:
            self.report()
            raise SystemExit(0)
        settle = [x['id'] for x in self.hello['unit_types'] if x['role'] == 5]
        for u in t['units']:
            if u['type'] in settle and not t['cities'] and u['moves_left'] > 0:
                if self.act(FoundCity(u['index']))['ok']:
                    break

    def on_game_over(self, g):
        self.check(self.over is None, 'two game overs')
        self.over = g

    def report(self):
        self.check(self.me is not None and self.turns, 'never played')
        self.check(LEAVE or PERSON or self.over, 'no game over')
        # (with a person: far more than theirs, the bots playing on once they retire)
        self.check(len(self.turns) >= (15 if PERSON else 5), 'only %d turns' % len(self.turns))
        if PERSON or SEAT:
            self.check(not self.general, "the game's own questions %s" % sorted(map(str, self.general)))
        else:
            self.check('SIZEOFMAP' in self.general, "not the game's own questions")
        g = self.over or {'reason': 'left', 'turn': self.turns[-1] if self.turns else 0}
        with open(RESULT, 'w') as f:
            f.write('PLAYER FAIL: %s\n' % '; '.join(self.wrong) if self.wrong else
                    'PLAYER OK: civilization %s, %d turns, %s turn %d\n' % (self.me, len(self.turns), g['reason'], g['turn']))


if __name__ == '__main__':
    Player().run()
