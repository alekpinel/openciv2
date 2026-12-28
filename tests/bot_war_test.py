#!/usr/bin/env python3
"""tools/bots/conqueror.py: its account of the war (cities lost and taken, by
civilization) and what it does with it: peace with a second front, a
cease-fire with a target that is winning, peace with all when collapsing.
Its land: sites judged by food, the work its own workers do, the road to the
war, the explorers, the sea scout landing one on other land.
Made-up turns, the bot's own functions; no game needed.

    python3 tests/bot_war_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'bots'))
import conqueror as C  # noqa: E402

ME, TARGET, OTHER = 1, 5, 3
SOLDIER = {'id': 0, 'name': 'Legion', 'domain': 0, 'role': 0, 'attack': 4, 'defense': 2, 'hp': 10,
           'firepower': 1, 'move': 3, 'cost': 40, 'requires': -1, 'obsolete_by': -1, 'flags': 0}
STRONGER = dict(SOLDIER, id=1, name='Catapult', attack=6)


def city(i, owner=None):
    """City i: at (4i, 0)."""
    c = {'x': 4 * i, 'y': 0, 'name': 'C%d' % i, 'size': 3}
    if owner is not None:
        c['owner'] = owner
    return c


class War(unittest.TestCase):
    def setUp(self):
        C.rules.clear()
        C.rules.update({'map': {'flat': True, 'width': 200, 'height': 10}, 'unit_types': [SOLDIER, STRONGER],
                        'directions': [[1, -1], [2, 0], [1, 1], [0, 2], [-1, 1], [-2, 0], [-1, -1], [0, -2]],
                        'move_fragments': 3})
        C.W, C.H = 200, 10
        C.target_civ = TARGET
        C.captures.clear()
        C.city_history.clear()
        C.taken_by.clear()
        C.peace_with.clear()
        C._last_cities = None
        C.truce_until = -1
        C.losing = False
        self.mine = [city(i) for i in range(30)]
        self.theirs = [city(i, TARGET) for i in range(30, 34)]

    def turn(self, n, units=(), best=SOLDIER):
        t = {'turn': n, 'year': 0, 'cities': list(self.mine), 'seen_cities': list(self.theirs),
             'seen_units': list(units), 'units': [], 'squares': [], 'others': [
                 {'civ': TARGET, 'name': 'Chinese', 'war': True, 'ceasefire': False, 'peace': False},
                 {'civ': OTHER, 'name': 'Germans', 'war': True, 'ceasefire': False, 'peace': False}],
             'civ': {'advances': []}}
        C.this_turn = n
        C.city_history.append((n, len(t['cities'])))
        C.note_captures(t)
        T = C.Turn(t)
        C.war_account(T, best)
        return T

    def lose(self, i, to, message=True):
        c = next(c for c in self.mine if c['name'] == 'C%d' % i)
        self.mine.remove(c)
        if message:
            C.taken_by[c['name']] = to          # (the game's CITYCAPTURE message)

    def take(self, i):
        c = next(c for c in self.theirs if c['name'] == 'C%d' % i)
        self.theirs.remove(c)
        self.mine.append(city(i))

    def test_city_taken_and_lost_counted_by_civilization(self):
        self.turn(10)
        self.take(30)
        self.lose(3, TARGET)
        self.turn(11)
        self.assertEqual([(k, c) for _, k, c, _ in C.captures], [('lost', TARGET), ('took', TARGET)])

    def test_captor_from_the_units_beside_it_without_a_message(self):
        self.turn(10, units=[{'owner': OTHER, 'type': 0, 'x': 6, 'y': 0}])       # (beside C1, at (4, 0))
        self.lose(1, OTHER, message=False)
        self.turn(11)
        self.assertEqual([(k, c) for _, k, c, _ in C.captures], [('lost', OTHER)])

    def test_second_front_peace_with_that_civilization_only(self):
        self.turn(10)
        self.lose(2, OTHER)
        self.turn(11)
        self.assertEqual(C.peace_with, {OTHER})
        self.assertFalse(C.losing)
        self.assertFalse(C.truce())
        self.assertEqual(C.conquest_answer({'ask': 'ceasefire', 'civ': OTHER, 'options': [
            {'id': 0, 'role': 'accept'}, {'id': 1, 'role': 'refuse'}]}), {'answer': 0})

    def test_second_front_attackers_beside_our_city(self):
        self.turn(10, units=[{'owner': OTHER, 'type': 0, 'x': 6, 'y': 0}])
        self.assertEqual(C.peace_with, {OTHER})

    def test_target_winning_ceasefire_until_better_attackers(self):
        self.turn(10)
        self.lose(1, TARGET)
        self.lose(2, TARGET)
        self.turn(11)
        self.assertTrue(C.truce())
        self.assertFalse(C.losing)               # (2 of 30: not a collapse)
        self.assertEqual(C.truce_until, 31)
        T = self.turn(12)
        self.assertIsNone(C.siege_target(T))     # (no offensive against it)
        self.turn(13, best=STRONGER)
        self.assertFalse(C.truce())              # (a stronger attacker: the war resumes)

    def test_target_winning_needs_two_more_lost_than_taken(self):
        self.turn(10)
        self.lose(1, TARGET)
        self.lose(2, TARGET)
        self.take(30)
        self.turn(11)
        self.assertFalse(C.truce())

    def test_collapse_one_city_in_ten_from_anyone(self):
        self.turn(10)
        self.lose(1, OTHER)
        self.lose(2, None)
        self.turn(11)
        self.assertFalse(C.losing)
        self.lose(3, OTHER)
        self.turn(12)
        self.assertTrue(C.losing)                # (3 of 30 in 30 turns)
        self.turn(45)
        self.assertFalse(C.losing)               # (30 turns on)


TERRAIN = [{'id': i, 'name': n, 'move_cost': m, 'defense': 2, 'food': 1, 'shields': 1, 'trade': 0}
           for i, (n, m) in enumerate([('Desert', 1), ('Plains', 1), ('Grassland', 1), ('Forest', 2), ('Hills', 2),
                                       ('Mountains', 3), ('Tundra', 1), ('Glacier', 2), ('Swamp', 2), ('Jungle', 2),
                                       ('Ocean', 1)])]
CITY_SQUARES = [[1, -1], [2, 0], [1, 1], [0, 2], [-1, 1], [-2, 0], [-1, -1], [0, -2], [2, -2], [2, 2], [-2, 2],
                [-2, -2], [1, -3], [3, -1], [3, 1], [1, 3], [-1, 3], [-3, 1], [-3, -1], [-1, -3], [0, 0]]
TRIREME = {'id': 2, 'name': 'Trireme', 'domain': 2, 'role': 4, 'attack': 1, 'defense': 1, 'hp': 10, 'firepower': 1,
           'move': 9, 'cost': 40, 'hold': 2, 'requires': -1, 'obsolete_by': -1, 'flags': 0x20}
EXPLORER = dict(SOLDIER, id=3, name='Explorer', attack=0, defense=1, move=3, role=0)
SETTLERS = dict(SOLDIER, id=4, name='Settlers', attack=0, defense=1, move=3, role=5)


class Land(unittest.TestCase):
    """A 60 x 30 map: land (plains) where x < 40, the ocean beyond, other land (grassland) at x >= 46."""
    def setUp(self):
        C.rules.clear()
        C.rules.update({'map': {'flat': True, 'width': 60, 'height': 30}, 'terrain': TERRAIN,
                        'unit_types': [SOLDIER, STRONGER, TRIREME, EXPLORER, SETTLERS],
                        'directions': [[1, -1], [2, 0], [1, 1], [0, 2], [-1, 1], [-2, 0], [-1, -1], [0, -2]],
                        'city_squares': CITY_SQUARES, 'move_fragments': 3, 'advances': [], 'governments': ['Despotism'],
                        'improvements': []})
        C.W, C.H = 60, 30
        C.target_civ = None
        C.explorers.clear()
        C.sea_scout.clear()
        C.missions.clear()
        C.no_work.clear()
        self.acts = []
        C.BOT.act = self.act
        C.BOT.note = lambda text: None
        self.result = {}

    def act(self, a):
        self.acts.append(a)
        return dict({'ok': True, 'unit': None}, **self.result)

    def turn(self, n=10, cities=(), seen_cities=(), units=(), squares=None, seen=None):
        if squares is None:
            squares = []
            for y in range(30):
                for x in range(y % 2, 60, 2):
                    if seen is None or seen(x, y):
                        squares.append([x, y, 1 if x < 40 else 10 if x < 46 else 2, 0, 0, 0, 0])
        t = {'turn': n, 'year': 0, 'cities': list(cities), 'seen_cities': list(seen_cities), 'seen_units': [],
             'units': list(units), 'squares': squares, 'others': [], 'civ': {'advances': []}}
        C.this_turn = n
        return C.Turn(t)

    def unit(self, i, type, x, y, orders=-1):
        return {'index': i, 'id': 100 + i, 'type': type, 'x': x, 'y': y, 'moves_left': 3, 'hp': 10,
                'veteran': False, 'orders': orders, 'home_city': 0, 'goto': [x, y]}

    def city(self, x, y, size=3, food=8, worked=0):
        return {'index': 0, 'id': 1, 'name': 'Rome', 'x': x, 'y': y, 'size': size, 'food': food, 'worked': worked}

    def test_sites_judged_by_food(self):
        sq = [[x, y, 5 if x < 20 else 2, 0, 0, 0, 0] for y in range(30) for x in range(y % 2, 40, 2)]
        T = self.turn(squares=sq)
        self.assertFalse(T.city_site_ok((10, 10)))      # (mountains all round)
        self.assertTrue(T.city_site_ok((30, 10)))       # (grassland)

    def test_opening_a_defender_at_home(self):
        T = self.turn(n=5, cities=[self.city(10, 10)])
        T.calm, T.at_war = True, False
        self.assertEqual(C.wanted_defenders(T, dict(self.city(10, 10), improvements=[])), 1)

    def test_settlers_never_finished_at_size_1(self):
        c = dict(self.city(10, 10, size=1), food_box=16, shield_box=0, shields=2)
        self.assertTrue(C.settlers_after_growth(c, SETTLERS, 2))       # (size 2 in 2 turns, Settlers in 20)
        c = dict(c, food_box=0, shield_box=30, shields=4)
        self.assertFalse(C.settlers_after_growth(c, SETTLERS, 2))      # (Settlers in 3 turns, size 2 in 10)
        self.assertTrue(C.settlers_after_growth(dict(c, size=2), SETTLERS, 2))
        q = {'section': 'GHOSTTOWN', 'options': [{'id': 0, 'text': 'Hold off'}, {'id': 1, 'text': 'Finish them'}]}
        self.assertEqual(C.answer(q), {'answer': 0})                    # (held off: the city kept)
        q = {'section': 'DISBAND', 'options': [{'id': 0, 'text': 'No'}, {'id': 1, 'text': 'Yes'}]}
        self.assertEqual(C.answer(q), {'answer': 1})                    # (a disband the bot chose: confirmed)

    def test_wonders_and_caravans(self):
        # (a caravan reaching the wonder city helps build it; a wonder built elsewhere is not begun)
        q = {'section': 'CARAVANMENU', 'options': [{'id': 0, 'text': 'Keep moving'},
                                                   {'id': 1, 'text': 'Help build WONDER.'}]}
        self.assertEqual(C.answer(q), {'answer': 1})
        C.rules['improvements'] = [{'id': 1, 'name': 'Temple', 'wonder': False},
                                   {'id': 2, 'name': 'Hanging Gardens', 'wonder': True}]
        hg = C.imp_id('Hanging Gardens')
        C.on_message({'text': ['Nanking (Chinese) completes Temple.']})
        self.assertFalse(C.wonders_gone.get(1))                         # (not a wonder)
        C.on_message({'text': ['Nanking (Chinese) completes Hanging Gardens.']})
        self.assertTrue(C.wonders_gone.get(hg))
        C.wonders_gone.pop(hg, None)
        C.rules['improvements'] = []
        # (at war: a wonder begun only while the war is being won)
        T = self.turn()
        C.captures[:] = [(T.t['turn'] - 5, 'took', 5, None), (T.t['turn'] - 9, 'took', 5, None)]
        self.assertTrue(C.winning(T))
        C.captures.append((T.t['turn'] - 2, 'lost', 5, None))
        C.captures.append((T.t['turn'] - 3, 'lost', 5, None))
        self.assertFalse(C.winning(T))                                  # (as many lost as taken)
        C.captures[:] = []

    def test_disorder_calmed_with_entertainers(self):
        T = self.turn()
        c = dict(self.city(10, 10, size=4, worked=0b1111), happy=0, unhappy=2, specialists=0)
        def act(a):
            self.acts.append(a)
            k = a['square']
            c2 = dict(c, worked=c['worked'] & ~(1 << k), specialists=c['specialists'] + 1, happy=c['happy'] + 1)
            return {'ok': True, 'city': c2}
        C.BOT.act = act
        C.calm(T, c, set())
        self.assertEqual(len(self.acts), 2)                             # (two entertainers: 2 happy, 2 unhappy)
        self.assertTrue(all(a['action'] == 'work' and a['work'] is False for a in self.acts))
        self.assertEqual(c['specialists'], 2)

    def test_entertainers_back_to_work(self):
        # (two entertainers, the city content: one back works and keeps it calm, the second would
        # make it unhappy, so is an entertainer again)
        T = self.turn()
        c = dict(self.city(10, 10, size=4, worked=0b11), happy=1, unhappy=0, specialists=2, disorder=False)
        def act(a):
            self.acts.append(a)
            k, on = a['square'], a['work']
            st = dict(c)
            st['worked'] = c['worked'] | (1 << k) if on else c['worked'] & ~(1 << k)
            st['specialists'] = c['specialists'] - 1 if on else c['specialists'] + 1
            st['happy'] = c['happy'] - 1 if on else c['happy'] + 1
            c.update(st)
            return {'ok': True, 'city': dict(st)}
        C.BOT.act = act
        C.to_work(T, c, set())
        self.assertEqual([a['work'] for a in self.acts], [True, True, False])
        self.assertEqual(self.acts[1]['square'], self.acts[2]['square'])   # (the same square left again)
        self.assertEqual(c['specialists'], 1)
        self.assertEqual((c['happy'], c['unhappy']), (0, 0))

    def test_shields_after_upkeep(self):
        c = dict(self.city(10, 10, size=4), shields=6)
        C.this_gov = 'Monarchy'
        self.assertEqual(C.spare_shields(c, 3), 6)                      # (three kept up free)
        self.assertEqual(C.spare_shields(c, 7), 2)
        C.this_gov = 'Republic'
        self.assertEqual(C.spare_shields(c, 3), 3)
        C.this_gov = 'Despotism'

    def test_settlers_price(self):
        # (the game's: left^2/20 + 2 left, twice with nothing built yet)
        st = {'cost': 40}
        self.assertEqual(C.buy_price(st, {'shield_box': 30}), 25)
        self.assertEqual(C.buy_price(st, {'shield_box': 0}), 320)

    def test_tired_units_rest(self):
        q = {'section': 'FATIGUE', 'options': [{'id': 0, 'text': '"Charge!"'}, {'id': 1, 'text': '"Then let them rest."'}]}
        self.assertEqual(C.answer(q), {'answer': 1})

    def test_food_to_spare(self):
        c = self.city(10, 10, size=4, food=12)
        self.assertEqual(C.food_surplus(c, {}), 4)
        self.assertEqual(C.food_surplus(c, {0: 2}), 2)  # (two settlers fed)

    def test_land_jobs_worked_squares_irrigated_then_roads(self):
        T = self.turn()
        river = next(s for s in T.t['squares'] if s[:2] == [11, 9])
        river[4] = 1                                    # (square 0 of a city at (10, 10): a river)
        road = next(s for s in T.t['squares'] if s[:2] == [12, 10])
        road[5] = 4                                     # (square 1: irrigated, no road)
        dirty = next(s for s in T.t['squares'] if s[:2] == [12, 12])
        dirty[5] = 0x80                                 # (square 9 ... not worked: pollution)
        T = self.turn(cities=[self.city(10, 10, worked=0b11)], squares=T.t['squares'])
        jobs = C.land_jobs(T, set())
        self.assertEqual(jobs[(11, 9)], ('irrigation', 1))
        self.assertEqual(jobs[(12, 10)], ('road', 1))         # (trade: as wanted as the food)
        self.assertEqual(jobs[(12, 12)], ('pollution', 0))
        self.assertEqual(len(jobs), 3)                  # (squares not worked: nothing)

    def test_land_jobs_mines_on_dry_hills(self):
        T = self.turn()
        for s in T.t['squares']:
            if s[:2] == [11, 7]:
                s[2] = 4                                # (hills, worked (square 12), no water near)
        T = self.turn(cities=[self.city(10, 10, worked=1 << 12)], squares=T.t['squares'])
        self.assertEqual(C.land_jobs(T, set())[(11, 7)], ('mine', 2))

    def test_worker_works_where_it_stands_else_goes(self):
        T = self.turn()
        u = self.unit(0, 4, 11, 9)
        self.result = {'unit': dict(u, orders=6)}
        C.work(T, u, set(), {(11, 9): ('irrigation', 1)}, set())
        self.assertEqual(self.acts[-1], {'action': 'irrigation', 'unit': 0})
        self.result = {'unit': dict(u, orders=-1)}      # (refused: no water)
        C.work(T, u, set(), {(11, 9): ('irrigation', 1), (20, 10): ('road', 2)}, set())
        self.assertIn(((11, 9), 'irrigation'), C.no_work)
        self.assertEqual(self.acts[-1], {'action': 'goto', 'unit': 0, 'to': [20, 10]})

    def test_road_to_the_war_stops_short_of_the_enemy(self):
        T = self.turn(cities=[self.city(4, 10)], seen_cities=[{'x': 24, 'y': 10, 'owner': 5, 'name': 'Bonn', 'size': 3}])
        T.stage, T.target_city = (4, 10), (24, 10)
        road = C.road_plan(T, set())
        self.assertTrue(road)
        self.assertNotIn((4, 10), road)
        self.assertTrue(all(C.dist(q, (24, 10)) > 2 for q in road))
        self.assertEqual(road, sorted(road))            # (from the gathering city outward)

    def test_explorers_two_early_one_later_and_the_target(self):
        T = self.turn(n=10, cities=[self.city(10, 10)], seen=lambda x, y: x < 20)
        C.choose_explorers(T, set())
        self.assertEqual(C.explorers_missing, 1)        # (one city: one, Settlers first)
        T = self.turn(n=10, cities=[self.city(10, 10), self.city(4, 4), self.city(4, 16)], seen=lambda x, y: x < 20)
        C.choose_explorers(T, set())
        self.assertEqual(C.explorers_missing, 3)        # (three: three, no enemy city known)
        T = self.turn(n=10, cities=[self.city(10, 10), self.city(4, 4), self.city(4, 16)], seen=lambda x, y: x < 20,
                      seen_cities=[{'x': 16, 'y': 10, 'owner': 5, 'name': 'Bonn', 'size': 3}])
        C.choose_explorers(T, set())
        self.assertEqual(C.explorers_missing, 2)        # (one known: two, for the huts)
        T = self.turn(n=150, cities=[self.city(10, 10)], seen=lambda x, y: x < 20)
        C.choose_explorers(T, set())
        self.assertEqual(C.explorers_missing, 1)
        C.target_civ = 5
        T = self.turn(n=150, cities=[self.city(10, 10)], seen=lambda x, y: x < 20,
                      seen_cities=[{'x': 16, 'y': 10, 'owner': 5, 'name': 'Bonn', 'size': 3}])
        C.choose_explorers(T, set())
        self.assertEqual(C.explorers_missing, 2)        # (and one toward the target's land)

    def test_sea_scout_sails_its_own_way(self):
        ship = self.unit(0, 2, 41, 11)
        T = self.turn(cities=[self.city(38, 10)], units=[ship], seen=lambda x, y: x < 42)
        C.sea_scout.update(ship=ship['id'], tried=set())
        self.result = {'unit': dict(ship, x=40, y=10, moves_left=0)}
        C.sea_scout_turn(T, set())
        self.assertEqual(self.acts[0]['action'], 'move')              # (a square at a time, not Go To)
        self.assertEqual(C.dist(tuple(self.acts[0]['to']), (41, 11)), 1)

    def test_sea_scout_lands_its_explorer_on_other_land(self):
        ship = self.unit(0, 2, 44, 10)
        rider = self.unit(1, 3, 44, 10, orders=3)
        T = self.turn(cities=[self.city(38, 10)], units=[ship, rider], seen=lambda x, y: x < 50)
        C.sea_scout.update(ship=ship['id'], tried=set())
        C.explorers[rider['id']] = 'rider'
        self.result = {'unit': dict(rider, x=46, y=10)}
        used = C.sea_scout_turn(T, set())
        self.assertEqual(self.acts[0], {'action': 'move', 'unit': 1, 'to': [46, 10]})
        self.assertEqual(C.explorers[rider['id']], 'abroad')
        self.assertEqual(used, {ship['id'], rider['id']})

    def test_sea_scout_explores_alone_when_its_explorer_never_boards(self):
        # (six turns beside the explorer's port, the explorer not aboard: the ship explores without
        # it, and no other explorer is sent to ride)
        T0 = self.turn(cities=[self.city(38, 10)], units=[], seen=lambda x, y: x < 42)
        berth = next(n for n in C.neighbours((38, 10)) if T0.ocean(n))
        ship = self.unit(0, 2, *berth)
        rider = self.unit(1, 3, 38, 10)
        T = self.turn(cities=[self.city(38, 10)], units=[ship, rider], seen=lambda x, y: x < 42)
        C.sea_scout.update(ship=ship['id'], tried=set(), waiting=T.t['turn'] - 6)
        C.explorers[rider['id']] = 'rider'
        self.result = {'unit': dict(ship, moves_left=0)}
        C.sea_scout_turn(T, set())
        self.assertNotIn(rider['id'], C.explorers)
        self.assertTrue(C.sea_scout.get('alone'))
        self.assertEqual(self.acts[0]['action'], 'move')              # (off to unseen sea)
        C.sea_scout.clear()

    def test_a_ship_stuck_with_no_target_left_over_the_sea(self):
        # (soldiers aboard, three turns without moving, and the last city overseas gone: the bot
        # chose another target from none, and stopped with an error)
        ship = self.unit(0, 2, 44, 10)
        rider = self.unit(1, 3, 44, 10, orders=3)
        T = self.turn(cities=[self.city(38, 10)], units=[ship, rider], seen=lambda x, y: x < 50)
        T.port = None
        C.foe_seen.clear()
        self.assertEqual(C.overseas_targets(T), [])
        C.missions[ship['id']] = {'phase': 'sail', 'waited': 0, 'target': (60, 10), 'landing': (52, 10),
                                  'shore': (54, 10), 'stuck': 3, 'last_at': (44, 10)}
        try:
            self.assertIn(ship['id'], C.navy(T, set()))
        finally:
            C.missions.clear()

    def test_navigation_after_feudalism_with_eight_cities_and_a_port(self):
        tree = {'Bronze Working': (), 'Monarchy': (), 'Currency': (), 'Writing': (), 'Feudalism': (),
                'Mysticism': (), 'Philosophy': ('Mysticism',), 'Seafaring': (), 'Astronomy': (),
                'Navigation': ('Seafaring', 'Astronomy')}
        ids = {n: i for i, n in enumerate(tree)}
        C.rules['advances'] = [{'id': ids[n], 'name': n, 'epoch': 0, 'requires': [ids[r] for r in req]}
                               for n, req in tree.items()]
        names = ids
        known = {names[n] for n in ('Bronze Working', 'Monarchy', 'Currency', 'Writing', 'Feudalism')}
        q = {'options': [{'id': i, 'advance': names[n]} for i, n in enumerate(('Seafaring', 'Mysticism'))]}
        saved = (C.n_cities, C.n_ports)
        try:
            C.n_cities, C.n_ports = 8, 1
            self.assertEqual(C.research_choice(q, known), 0)        # (Seafaring: on the way to Navigation)
            C.n_ports = 0
            self.assertEqual(C.research_choice(q, known), 1)        # (no port: Philosophy's way)
            C.n_cities, C.n_ports = 7, 1
            self.assertEqual(C.research_choice(q, known), 1)
        finally:
            C.n_cities, C.n_ports = saved

    def test_a_wonder_full_but_not_finished_is_given_up(self):
        # (another civilization completed it: the game leaves a human's city on it, the shields
        # piling up; the bot gives it up)
        C.rules['improvements'] = [{'id': 1, 'name': 'Temple', 'wonder': False, 'cost': 40},
                                   {'id': 2, 'name': "King Richard's Crusade", 'wonder': True, 'cost': 300}]
        try:
            c = dict(self.city(10, 10), building={'improvement': 2}, shield_box=290)
            C.note_wonders_gone(self.turn(cities=[c]))
            self.assertFalse(C.wonders_gone.get(2))                     # (not all there yet)
            c['shield_box'] = 300
            C.note_wonders_gone(self.turn(cities=[c]))
            self.assertTrue(C.wonders_gone.get(2))
        finally:
            C.wonders_gone.pop(2, None)
            C.rules['improvements'] = []

    def test_a_civilization_never_met_is_hunted_once_one_is_destroyed(self):
        T = self.turn(units=[self.unit(0, 0, 10, 10)])
        T.t['seen_units'] = [{'owner': 5, 'type': 4, 'x': 20, 'y': 10}]
        T.enemy_units = {(20, 10): T.t['seen_units']}
        self.assertNotIn(5, T.foes())                                   # (early: left alone)
        C.destroyed.add('Chinese')
        try:
            self.assertIn(5, T.foes())
            T.hunting, T.scouting = [], []
            C.attack(T, T.units[0], SOLDIER, set())
            self.assertEqual(self.acts[-1], {'action': 'goto', 'unit': 0, 'to': [20, 10]})
        finally:
            C.destroyed.clear()

    def test_a_cease_fire_it_would_not_break_is_kept(self):
        # (losing: the cease-fire would not be broken, so its side is not attacked; each attack
        # would ask, be called off, and lose the move)
        T = self.turn()
        T.t['others'] = [{'civ': 5, 'name': 'Chinese', 'war': False, 'ceasefire': True, 'peace': False}]
        saved = (C.target_civ, C.ready, C.losing)
        try:
            C.target_civ, C.ready, C.losing = 5, True, True
            self.assertNotIn(5, T.foes())
            C.losing = False
            self.assertIn(5, T.foes())                          # (would break it: attacked)
        finally:
            C.target_civ, C.ready, C.losing = saved

    def test_deity_our_war_is_fought_through(self):
        # (Deity: a war of ours gets no cease-fire unless cities are being lost; at King it does
        # when not ready)
        saved = (C.LEVEL, C.target_civ, C.ready, C.losing)
        try:
            C.target_civ, C.ready, C.losing = 5, True, False
            C.LEVEL = 5
            q = {'ask': C.Ask.DECLARE_WAR, 'civ': 5, 'options': [{'id': 0, 'role': 'declare'}, {'id': 1, 'role': 'cancel'}]}
            self.assertEqual(C.conquest_answer(q), {'answer': 0})
            self.assertIn(5, C.struck)
            C.ready = False
            q = {'ask': C.Ask.CEASEFIRE, 'civ': 5, 'options': [{'id': 0, 'role': 'accept'}, {'id': 1, 'role': 'refuse'}]}
            self.assertEqual(C.conquest_answer(q), {'answer': 1})
            C.losing = True
            self.assertEqual(C.conquest_answer(q), {'answer': 0})       # (losing cities: accepted)
            C.LEVEL, C.losing = 4, False
            self.assertEqual(C.conquest_answer(q), {'answer': 0})       # (King/Emperor: as before)
        finally:
            C.LEVEL, C.target_civ, C.ready, C.losing = saved
            C.struck.clear()

    def test_military_and_trade_cities(self):
        # (one military city for each eight, one trade city for each ten, away from the front;
        # the military city by its shields, the trade city by its trade; none before ten cities
        # and a city taken: the first war's soldiers first)
        cities = [dict(self.city(4 + 4 * i, 10), index=i, id=i + 1, name='C%d' % i, shields=2, trade=2,
                       building={}, improvements=[]) for i in range(10)]
        cities[3]['shields'] = 9
        cities[5]['trade'] = 9
        C.forge_ids.clear()
        C.trade_ids.clear()
        saved = list(C.captures)
        try:
            C.captures[:] = []
            C.special_cities(self.turn(cities=cities[:8]))
            self.assertEqual((C.forge_ids, C.trade_ids), (set(), set()))     # (no city taken yet)
            C.captures[:] = [(5, 'took', 3, (40, 40))]
            C.special_cities(self.turn(cities=cities[:9]))
            self.assertEqual((C.forge_ids, C.trade_ids), (set(), set()))     # (nine cities)
            C.special_cities(self.turn(cities=cities))
            self.assertEqual(C.forge_ids, {4})
            self.assertEqual(C.trade_ids, {6})
        finally:
            C.captures[:] = saved
            C.forge_ids.clear()
            C.trade_ids.clear()

    def test_workers_kept_for_the_land(self):
        # (one Settlers for each two and a half cities, whatever sites are left)
        self.assertEqual([C.workers_kept(n) for n in (3, 5, 10, 60)], [1, 2, 4, 20])

    def test_the_wonders_that_calm_every_city(self):
        # (Deity, four cities: the Hanging Gardens, then Michelangelo's Chapel, in the city making
        # most shields, which keeps at it; one built elsewhere is passed over)
        cities = [dict(self.city(4 + 8 * i, 10), index=i, id=i + 1, name='C%d' % i, shields=2 + (i == 2),
                       building={}, improvements=[], disorder=False) for i in range(4)]
        saved = (C.LEVEL, C.imp_ok, C.near_enemy, C.imp_id, C.is_wonder)
        ids = {'Hanging Gardens': 40, "Michelangelo's Chapel": 49}
        try:
            C.LEVEL, C.calm_city[0] = 5, None
            C.imp_id, C.is_wonder = ids.get, lambda k: k in (40, 49)
            C.imp_ok, C.near_enemy = lambda T, c, known, name: ('improvement', ids[name]), lambda *a: False
            self.assertIsNone(C.calm_wonder(self.turn(cities=cities[:3]), ()))      # (three cities)
            self.assertEqual(C.calm_wonder(self.turn(cities=cities), ()), (3, 40))
            cities[2]['building'], cities[0]['shields'] = {'improvement': 40}, 9
            self.assertEqual(C.calm_wonder(self.turn(cities=cities), ()), (3, 40))  # (kept at it)
            C.wonders_gone[40], cities[2]['building'] = True, {}
            self.assertEqual(C.calm_wonder(self.turn(cities=cities), ()), (3, 49))  # (its shields kept)
            cities[0]['shields'] = 10
            self.assertEqual(C.calm_wonder(self.turn(cities=cities), ()), (1, 49))  # (far better)
            C.LEVEL = 1                                         # (Warlord: content enough)
            self.assertIsNone(C.calm_wonder(self.turn(cities=cities), ()))
        finally:
            C.LEVEL, C.imp_ok, C.near_enemy, C.imp_id, C.is_wonder = saved
            C.wonders_gone.clear()
            C.calm_city[0] = None

    def test_unrest_by_level_cities_and_government(self):
        # (the game's rule: at Deity one more unhappy citizen in each city for every six cities under
        # Monarchy, at Emperor every nine; four under Despotism; none under Communism)
        saved = (C.LEVEL, C.this_gov)
        try:
            C.LEVEL, C.this_gov = 5, 'Monarchy'
            self.assertEqual(C.unrest(3, 4), 3)                 # (few cities: the size alone)
            self.assertEqual(C.unrest(21, 4) - C.unrest(15, 4), 1)
            C.this_gov = 'Despotism'
            self.assertEqual(C.unrest(14, 4) - C.unrest(10, 4), 1)
            C.this_gov = 'Communism'
            self.assertEqual(C.unrest(60, 4), 3)
            C.LEVEL, C.this_gov = 4, 'Monarchy'
            self.assertEqual(C.unrest(4, 4), 2)
            self.assertAlmostEqual(C.unrest(27, 4) - C.unrest(18, 4), 1)
            C.LEVEL = 0
            self.assertEqual(C.unrest(4, 4), 0)                 # (Chieftain: nothing to calm)
        finally:
            C.LEVEL, C.this_gov = saved

    def test_the_game_s_list_of_wonders(self):
        # (one built, ours or another's, is not begun again)
        T, saved = self.turn(), dict(C.rules)
        T.t['cities'], T.t['wonders'] = [], [{'wonder': 1, 'improvement': 40, 'owner': 3, 'city': 'Paris', 'lost': False}]
        try:
            C.rules['improvements'] = [{'name': 'I%d' % i, 'cost': 10, 'wonder': i >= 38} for i in range(66)]
            C.note_wonders_gone(T)
            self.assertEqual(set(C.wonders_gone), {40})
        finally:
            C.rules.clear()
            C.rules.update(saved)
            C.wonders_gone.clear()

    def test_the_capital_keeps_three(self):
        T, saved = self.turn(), C.imp_id
        try:
            C.imp_id = lambda name: 1 if name == 'Palace' else None
            T.t['turn'], T.at_war = 100, False
            self.assertEqual(C.wanted_defenders(T, dict(self.city(10, 10), improvements=[1]), martial=False), 3)
            self.assertEqual(C.wanted_defenders(T, dict(self.city(10, 10), improvements=[]), martial=False), 1)
        finally:
            C.imp_id = saved

    def test_a_group_and_its_escort_keep_together(self):
        PIKE = dict(SOLDIER, id=2, name='Pikemen', role=1, attack=1, defense=2)
        gun = lambda i, x: {'id': i, 'index': i, 'type': 1, 'x': x, 'y': 0, 'orders': -1, 'goto': [0, 0], 'home_city': 0}
        pike = lambda i, x: dict(gun(i, x), type=2)
        g = (120, 0)                                    # (C30, theirs)
        done, saved = [], (C.act, C.group_needed)
        types, C.rules['unit_types'] = C.rules['unit_types'], [SOLDIER, STRONGER, PIKE]
        C.act = lambda known, **kw: done.append(kw) or {'ok': True}
        C.group_needed = lambda T, c, ut: 5

        def at(turn, units):
            T = self.turn(turn)
            T.units, T.advances = units, {}
            T.cont = {(x, 0): 1 for x in range(0, 200, 2)}
            done.clear()
            return T
        try:
            # two squares from the city: it waits for three of the five wanted, six turns at most
            T = at(50, [gun(1, 116), gun(2, 116)])
            self.assertFalse(C.advance(T, (116, 0), g))
            self.assertTrue(C.advance(at(51, [gun(1, 116), gun(2, 116), gun(3, 116)]), (116, 0), g))
            self.assertFalse(C.advance(at(60, [gun(1, 116)]), (116, 0), g))
            self.assertTrue(C.advance(at(66, [gun(1, 116)]), (116, 0), g))
            self.assertTrue(C.advance(at(67, [gun(1, 110)]), (110, 0), g))      # (farther off: always)
            # the escort goes to its guns' square, not ahead to the city
            C.marching.update({1, 2})
            C.escorts[9] = g
            T = at(70, [gun(1, 110), gun(2, 110), pike(9, 114)])
            C.escort(T, T.units[2], set(), g)
            self.assertEqual([(d['action'], d['to']) for d in done], [('goto', [110, 0])])
            # a gun alone in the open: to the escort near it; with it on its square, on
            T = at(71, [gun(1, 110), pike(9, 114)])
            self.assertTrue(C.with_escort(T, T.units[0], (110, 0), set()))
            self.assertEqual(done[-1]['to'], [114, 0])
            T = at(72, [gun(1, 110), pike(9, 110)])
            self.assertFalse(C.with_escort(T, T.units[0], (110, 0), set()))
        finally:
            C.act, C.group_needed = saved
            C.rules['unit_types'] = types
            C.marching.clear()
            C.escorts.clear()
            C.halted.clear()

    def test_a_crowd_goes_as_several_groups(self):
        gun = lambda i: self.unit(i, 1, 20, 10)
        sent, saved = [], (C.act, C.group_needed, C.log, set(C.OFF))
        C.act = lambda known, **kw: sent.append(kw) or {'ok': True}
        C.group_needed = lambda T, c, ut: 5
        sizes = []
        C.log = lambda *a: sizes.append(a[1]) if a[0] == 'a group of' else None

        def begin(n, turn):
            """n Catapults in our city, no defender to go with them; three cities to take."""
            T = self.turn(turn, cities=[dict(self.city(20, 10), improvements=[])],
                          units=[gun(i) for i in range(1, n + 1)],
                          seen_cities=[dict(self.city(x, y), owner=5, name='C%d' % x)
                                       for x, y in ((26, 10), (30, 10), (34, 10))])
            T.t['others'] = [{'civ': 5, 'name': 'Chinese', 'war': True, 'ceasefire': False, 'peace': False}]
            T.committed, T.port, T.at_war, T.walks = {}, None, True, {}
            sent.clear()
            return T

        def play(n, turn=50):
            T = begin(n, turn)
            for u in T.units:
                C.attack(T, u, STRONGER, set())
            return sorted((d['to'][0], d['unit']) for d in sent if d['action'] == 'goto')

        def clear():
            for d in (C.marching, C.escorts, C.gathering, C.held, C.hard, C.still, C.laned, C.halted):
                d.clear()
        try:
            clear()
            play(40)                                    # (they wait five turns for a defender)
            self.assertEqual(C.marching, set())
            play(40, 55)
            self.assertEqual(sizes[0], 12)              # (not all forty)
            self.assertLessEqual(C.held.get((26, 10), 0), 1)
            # a group sent while others are on their way there, by no group of ours: no error
            clear()
            C.gathering[(20, 10)] = 0
            T = begin(10, 60)
            T.committed = {(26, 10): 1}
            C.attack(T, T.units[0], STRONGER, set())
            self.assertEqual(len(C.marching), 10)
            # as before, without: all of them to the one city, after twenty-five turns
            clear()
            C.OFF.add('split')
            sizes.clear()
            play(40)
            self.assertEqual(play(40, 60), [])
            play(40, 80)
            self.assertEqual(sizes, [40])
        finally:
            C.act, C.group_needed, C.log = saved[:3]
            C.OFF.clear()
            C.OFF.update(saved[3])
            clear()

    def test_a_square_cleared_is_not_attacked_again(self):
        T = self.turn()
        saved = C.OFF
        try:
            T.enemy_cities, T.enemy_units = {(20, 0): {'owner': 5}}, {(10, 0): [{'owner': 5}], (20, 0): [{'owner': 5}]}
            C.beaten(T, (10, 0), {'ok': True, 'unit': None})            # (lost: the enemy is still there)
            self.assertIn((10, 0), T.enemy_units)
            C.beaten(T, (20, 0), {'ok': True, 'unit': {'x': 18}})       # (a city: more may be in it)
            self.assertIn((20, 0), T.enemy_units)
            C.beaten(T, (10, 0), {'ok': True, 'unit': {'x': 8}})        # (won in the open: nobody left there)
            self.assertNotIn((10, 0), T.enemy_units)
        finally:
            C.OFF = saved

    def test_the_way_by_land_not_across_the_water(self):
        T = self.turn()
        # (land along y = 0 to x = 20 and back along y = 4; the city at (8, 4) faces (8, 0))
        T.walks, T.enemy_cities = {}, {(8, 4): {'owner': 5}}
        land = [(x, 0) for x in range(0, 21, 2)] + [(21, 1), (22, 2), (21, 3)] + [(x, 4) for x in range(8, 21, 2)]
        T.cont = {p: 1 for p in land}
        C.H, saved = 10, C.H
        try:
            self.assertEqual(C.dist((8, 0), (8, 4)), 2)
            self.assertEqual(C.march(T, (8, 0), (8, 4)), 15)
            self.assertLess(C.march(T, (20, 0), (8, 4)), C.march(T, (8, 0), (8, 4)))
            T.cont[(0, 8)] = 2
            self.assertGreaterEqual(C.march(T, (0, 8), (8, 4)), 60)     # (other land)
        finally:
            C.H = saved

    def test_an_army_is_led_along_a_winding_way(self):
        T = self.turn()
        # (the city at (8, 4) two squares off across the water, fifteen by land)
        T.walks, T.enemy_cities, T.enemy_units = {}, {(8, 4): {'owner': 5}}, {}
        land = [(x, 0) for x in range(0, 21, 2)] + [(21, 1), (22, 2), (21, 3)] + [(x, 4) for x in range(8, 21, 2)]
        T.cont = {p: 1 for p in land}
        u = {'id': 70, 'index': 7, 'x': 4, 'y': 0, 'orders': -1, 'goto': None}
        done, saved, h = [], C.act, C.H
        C.act = lambda known, **kw: done.append(kw) or {'ok': True}
        C.H = 10
        C.laned.clear()
        C.still.clear()
        try:
            C.go(T, u, set(), (8, 4))
            self.assertEqual(done.pop()['to'], [12, 0])         # (four squares on, away from the city)
            u.update(x=16, y=4)
            C.go(T, u, set(), (8, 4))
            self.assertEqual(done.pop()['to'], [8, 4])          # (the way straight again: led to its end)
            C.laned.clear()
            C.go(T, u, set(), (8, 4))
            self.assertEqual(done.pop()['to'], [8, 4])          # (a straight way: the game's Go To)
            C.still[70] = ((16, 4), T.t['turn'] - 2)
            C.go(T, u, set(), (8, 4))
            self.assertIn(70, C.laned)                          # (stood two turns: led)
        finally:
            C.act, C.H = saved, h
            C.laned.clear()
            C.still.clear()

    def test_the_way_round_a_neutral_unit(self):
        T = self.turn()
        # (open land; Pikemen of a civilization we are at peace with on the straight way)
        T.walks, T.enemy_cities = {}, {(20, 4): {'owner': 5}}
        T.cont = {(x, y): 1 for x in range(0, 30) for y in range(0, 10) if (x + y) % 2 == 0}
        T.foes = lambda: {5}
        h, C.H = C.H, 10
        try:
            T.enemy_units = {}
            straight = C.march(T, (4, 4), (20, 4))
            T.walks, T.enemy_units = {}, {(12, 4): [{'owner': 3, 'type': 0}]}
            shut, zone = C.neutral_ground(T)
            self.assertEqual(shut, {(12, 4)})
            self.assertIn((10, 4), zone)
            around = C.march(T, (4, 4), (20, 4))
            self.assertGreater(around, straight)
            self.assertLess(around, 60)
            self.assertNotIn((12, 4), T.walks[(20, 4)])
            T.walks, T.enemy_units = {}, {(12, 4): [{'owner': 5, 'type': 0}]}
            self.assertEqual(C.march(T, (4, 4), (20, 4)), straight)     # (an enemy's: fought)
        finally:
            C.H = h

    def test_all_beside_a_city_attack_together(self):
        T = self.turn()
        GUN = {'id': 0, 'name': 'Catapult', 'domain': 0, 'role': 0, 'attack': 6, 'defense': 1, 'move': 3, 'hp': 10,
               'firepower': 1, 'flags': 0}
        MUSKET = {'id': 1, 'name': 'Musketeers', 'domain': 0, 'role': 1, 'attack': 3, 'defense': 3, 'move': 3, 'hp': 20,
                  'firepower': 1, 'flags': 0}
        T.enemy_cities, T.enemy_units = {(10, 4): {'owner': 5, 'name': 'Leipzig', 'size': 6}}, {}
        T.squares = {(10, 4): (10, 4, 2, 0, 0, 0)}
        gun = lambda i, moves=3: {'id': i, 'index': i, 'type': 0, 'x': 8, 'y': 4, 'hp': 10, 'veteran': False,
                                  'moves_left': moves}
        types, terrain = C.rules['unit_types'], C.rules.get('terrain')
        C.assault.clear()
        try:
            C.rules['unit_types'], C.rules['terrain'] = [GUN, MUSKET], [{'defense': 2}] * 11
            T.enemy_units = {(10, 4): [{'owner': 5, 'type': 1}]}
            one = C.worn_down(T, gun(0), (10, 4))
            self.assertTrue(0.2 < one < 1)              # (6 against 4.5: two or three a defender)
            few = int(4.4 / one)                        # (four defenders expected)
            for units, storm in (([gun(i) for i in range(few - 1)], False), ([gun(i, 0) for i in range(40)], False),
                                 ([gun(i) for i in range(few + 1)], True)):
                T.units, T.no_assault = units, set()
                self.assertEqual(C.all_out(T, (10, 4)), storm)
            T.units = []
            self.assertTrue(C.all_out(T, (10, 4)))      # (carried through this turn)
        finally:
            C.rules['unit_types'] = types
            C.rules.pop('terrain') if terrain is None else C.rules.update(terrain=terrain)
            C.assault.clear()

    def test_shield_grassland_by_its_place(self):
        # (the game's tile_grassland_has_shield)
        self.assertEqual([C.shield_grass(x, 0) for x in range(0, 16, 2)],
                         [((-(x >> 1) - x) & 2) == 0 for x in range(0, 16, 2)])
        self.assertTrue(C.shield_grass(0, 0))
        self.assertFalse(C.shield_grass(4, 0))

    def test_caravans_and_monotheism_straight_after_monarchy(self):
        from strategies import expand
        saved = (C.LEVEL, C.n_cities, C.n_ports, C.this_gov, set(C.OFF))
        try:
            C.LEVEL, C.n_cities, C.n_ports, C.this_gov = 4, 12, 0, 'Monarchy'
            goals = expand.research_goals(C)
            order = [goals.index(g) for g in ('Monarchy', 'Pottery', 'Trade', 'Monotheism', 'Feudalism')]
            self.assertEqual(order, sorted(order))
            C.OFF.add('chapel')
            goals = expand.research_goals(C)
            self.assertLess(goals.index('Feudalism'), goals.index('Monotheism'))
        finally:
            C.LEVEL, C.n_cities, C.n_ports, C.this_gov = saved[:4]
            C.OFF.clear()
            C.OFF.update(saved[4])

    def test_fundamentalism_after_gunpowder(self):
        from strategies import expand
        saved = (C.LEVEL, C.n_cities, C.n_ports, C.this_gov, set(C.OFF))
        try:
            C.OFF.discard('fundy')
            for n in (6, 30):
                C.LEVEL, C.n_cities, C.n_ports, C.this_gov = 4, n, 1, 'Monarchy'
                goals = expand.research_goals(C)
                self.assertEqual(goals.index('Fundamentalism'), goals.index('Gunpowder') + 1)
                self.assertNotIn('Communism', goals)
            C.OFF.add('fundy')
            goals = expand.research_goals(C)
            self.assertNotIn('Fundamentalism', goals)
            self.assertIn('Communism', goals)
        finally:
            C.LEVEL, C.n_cities, C.n_ports, C.this_gov = saved[:4]
            C.OFF.clear()
            C.OFF.update(saved[4])

    def test_fanatics_guard_only_under_fundamentalism(self):
        pike = dict(SOLDIER, id=2, name='Musketeers', role=1, attack=3, defense=3, cost=30)
        fanatics = dict(SOLDIER, id=3, name='Fanatics', role=1, attack=4, defense=4, cost=20)
        types, gov = C.rules['unit_types'], C.this_gov
        try:
            C.rules['unit_types'] = [SOLDIER, pike, fanatics]
            C.this_gov = 'Monarchy'
            self.assertEqual(C.best_defender(())['name'], 'Musketeers')
            C.this_gov = 'Fundamentalism'
            self.assertEqual(C.best_defender(())['name'], 'Fanatics')
        finally:
            C.rules['unit_types'], C.this_gov = types, gov

    def test_whole_groups_by_the_game_s_battle(self):
        T = self.turn()
        GUN = {'id': 0, 'name': 'Catapult', 'domain': 0, 'role': 0, 'attack': 6, 'defense': 1, 'move': 3, 'hp': 10,
               'firepower': 1, 'flags': 0}
        MUSKET = {'id': 1, 'name': 'Musketeers', 'domain': 0, 'role': 1, 'attack': 3, 'defense': 3, 'move': 3, 'hp': 20,
                  'firepower': 1, 'flags': 0}
        types, terrain, g = C.rules['unit_types'], C.rules.get('terrain'), (10, 4)
        T.squares = {g: (10, 4, 2, 0, 0, 0)}
        try:
            C.rules['unit_types'], C.rules['terrain'] = [GUN, MUSKET], [{'defense': 2}] * 11
            T.enemy_units = {g: [{'owner': 5, 'type': 1}]}
            T.enemy_cities = {g: {'owner': 5, 'name': 'Leipzig', 'size': 6}}
            small = C.group_needed(T, g, GUN)
            one = C.worn_down(T, {'type': 0, 'hp': 10, 'veteran': False}, g)
            self.assertGreaterEqual(small * one, 4)                     # (enough for the four expected)
            T.enemy_cities = {g: {'owner': 5, 'name': 'Leipzig', 'size': 9}}
            self.assertGreater(C.group_needed(T, g, GUN), small)        # (City Walls likely)
            self.assertLessEqual(C.group_needed(T, g, GUN), 40)
        finally:
            C.rules['unit_types'] = types
            C.rules.pop('terrain') if terrain is None else C.rules.update(terrain=terrain)

    def test_units_kept_up_where_there_is_room(self):
        T = self.turn()
        SPEAR = {'id': 0, 'name': 'Phalanx', 'domain': 0, 'role': 1, 'attack': 1, 'defense': 2, 'move': 3}
        full, empty = dict(self.city(0, 0), id=10, index=0, shields=1), dict(self.city(10, 0), id=11, index=1, shields=3)
        unit = lambda i, x: {'id': i, 'index': i, 'type': 0, 'x': x, 'y': 0, 'orders': 2, 'goto': [0, 0], 'home_city': 0}
        T.t['cities'], T.my_cities = [full, empty], {(0, 0): full, (10, 0): empty}
        T.units = [unit(i, 0) for i in range(4)] + [unit(4, 10)]
        done, saved, types, gov = [], C.act, C.rules['unit_types'], C.this_gov
        C.act = lambda known, **kw: done.append(kw) or {'ok': True}
        try:
            C.rules['unit_types'], C.this_gov = [SPEAR], 'Monarchy'
            C.relieve(T, set())
            self.assertEqual([(d['action'], d['unit']) for d in done], [('home_city', 4)])
            self.assertEqual(T.units[4]['home_city'], 1)
        finally:
            C.act, C.rules['unit_types'], C.this_gov = saved, types, gov

    def test_the_escort_keeps_in_step(self):
        PIKE = dict(SOLDIER, id=2, name='Pikemen', role=1, attack=1, defense=2)
        gun = lambda i, x: {'id': i, 'index': i, 'type': 1, 'x': x, 'y': 0, 'orders': -1, 'goto': [0, 0], 'home_city': 0}
        T, g, done = self.turn(), (120, 0), []
        saved, types = C.act, C.rules['unit_types']
        T.units = [gun(1, 100), gun(2, 100), dict(gun(9, 100), type=2)]
        T.my_cities, T.enemy_cities, T.advances = {}, {g: {'owner': 5, 'size': 4}}, {}
        T.cont = {(x, 0): 1 for x in range(0, 200, 2)}
        C.rules['unit_types'] = [SOLDIER, STRONGER, PIKE]
        C.act = lambda known, **kw: done.append(kw) or {'ok': True}
        C.marching.update({1, 2})
        C.escorts[9] = g
        try:
            C.moved.update({1: (102, 0), 2: (102, 0)})      # (the guns went on this turn)
            C.escort(T, T.units[2], set(), g)
            self.assertEqual((done[-1]['action'], done[-1]['to']), ('goto', [102, 0]))
            C.moved.clear()
            C.escort(T, T.units[2], set(), g)               # (they stand: it stays)
            self.assertEqual(done[-1]['action'], 'fortify')
            for u in T.units[:2]:
                u.update(orders=11, goto=list(g))
            C.escort(T, T.units[2], set(), g)                # (they are on their way: it too)
            self.assertEqual((done[-1]['action'], done[-1]['to']), ('goto', list(g)))
        finally:
            C.act, C.rules['unit_types'] = saved, types
            for x in (C.marching, C.escorts, C.moved, C.halted):
                x.clear()

    def test_the_strategy_has_its_hooks(self):
        import importlib
        m = importlib.import_module('strategies.expand')
        for hook in ('research_goals', 'wonders', 'ready', 'rates', 'build'):
            self.assertTrue(callable(getattr(m, hook)), hook)


if __name__ == '__main__':
    unittest.main()
