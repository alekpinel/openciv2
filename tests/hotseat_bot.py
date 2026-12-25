#!/usr/bin/env python3
"""The bot of tests/hotseat_test.sh: three players of a hot-seat game (docs/BOTS.md,
A hot-seat game), and the checks of what each is told.

Each founds a city and plays on, to the retirement or its end; seat 2's
player founds none (the game gives it new Settlers).
It writes HOTSEAT OK, or HOTSEAT FAIL with what was wrong, in CIV2_TEST_RESULT."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'bots'))
from civ2bot import Ask, Bot, FoundCity  # noqa: E402

PLAYERS = 3


class HotSeat(Bot):
    def __init__(self):
        super().__init__()
        self.seats, self.over, self.turns, self.wrong, self.asked = {}, {}, {}, [], set()
        self.tribes = {}

    def check(self, ok, what):
        if not ok:
            self.wrong.append(what)
            self.log('WRONG:', what)

    def on_question(self, q):
        ask = q.get('ask')
        if ask in (Ask.GENDER, Ask.TRIBE, Ask.LEADER_NAME):
            self.asked.add((ask, q.get('seat')))
        if ask == Ask.PLAYERS:
            return {'answer': PLAYERS - 2}      # (0 two players, 1 three ...)
        if ask == Ask.DIFFICULTY:
            return {'answer': 0}
        if ask == Ask.TRIBE:
            free = [o['id'] for o in q['options'] if not o.get('disabled')]
            self.tribes[q['seat']] = len(free)
            return {'answer': free[q['seat'] * 2]}
        if 'player' in q:
            self.check(q['player'] in self.seats, 'a question to a player before its hello')
        return {}

    def on_hello(self, h):
        self.check(h['player'] == h['civ'], 'a hello for another civilization')
        self.check(h['civ'] not in self.seats, 'a second hello to %d' % h['civ'])
        self.seats[h['civ']] = h['seat']

    def on_turn(self, t):
        me = t['player']
        self.check(t['civ']['civ'] == me if 'civ' in t['civ'] else True, "another's turn")
        self.check(me in self.seats, 'a turn before the hello')
        self.check(me not in self.over, 'a turn after the game over of %d' % me)
        self.check(isinstance(t.get('score'), int), 'no score')
        self.check(not any(u.get('owner') == me for u in t['seen_units']), 'its own units among the others')
        last = self.turns.get(me)
        self.check(last is None or t['turn'] == last + 1, 'turns %s then %s' % (last, t['turn']))
        self.turns[me] = t['turn']
        settle = [x['id'] for x in self.hello['unit_types'] if x['role'] == 5]
        if self.seats.get(me) == 2:
            return
        for u in t['units']:
            if u['type'] in settle and not t['cities'] and u['moves_left'] > 0:
                if self.act(FoundCity(u['index']))['ok']:
                    break

    def on_game_over(self, g):
        me = g['player']
        self.check(me not in self.over, 'two game overs for %d' % me)
        self.over[me] = g
        self.log('game over for', me, 'seat', self.seats.get(me), g['reason'], 'won', g['won'], 'turn', g['turn'])
        if len(self.over) == PLAYERS:
            self.report()

    def report(self):
        by_seat = {self.seats[c]: g for c, g in self.over.items()}
        self.check(sorted(by_seat) == list(range(PLAYERS)), 'seats %s' % sorted(self.seats.values()))
        self.check({s for a, s in self.asked if a == Ask.TRIBE} == set(range(PLAYERS)), 'seats asked %s' % self.asked)
        for g in self.over.values():
            self.check(self.turns[g['player']] <= g['turn'], 'a game over before its last turn')
        self.check(max(self.turns.values()) > 50, 'the others stopped at %s' % self.turns)
        self.check(sum(1 for g in self.over.values() if g['won']) <= 1 or
                   all(g['reason'] in ('conquest', 'retired') for g in self.over.values() if g['won']), 'winners')
        with open(os.environ['CIV2_TEST_RESULT'], 'w') as f:
            f.write('HOTSEAT FAIL: %s\n' % '; '.join(self.wrong) if self.wrong else
                    'HOTSEAT OK: %s\n' % ', '.join('seat %d %s turn %d' % (s, g['reason'], g['turn'])
                                                   for s, g in sorted(by_seat.items())))


if __name__ == '__main__':
    HotSeat().run()
