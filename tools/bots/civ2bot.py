"""A typed client for OpenCiv2's bot protocol (docs/BOTS.md,
docs/bot-protocol.schema.json): the messages as TypedDicts, the questions'
kinds and the options' roles as constants, and Bot, a base class that runs
the message loop.

    class MyBot(Bot):
        def on_turn(self, turn):
            for u in turn['units']:
                self.act(Fortify(unit=u['index']))   # or self.act({'action': 'fortify', 'unit': ...})
        def on_question(self, q):
            if q.get('ask') == Ask.CEASEFIRE:
                return answer_role(q, Role.REFUSE)
            return {}                                # every default

    MyBot().run()

Standard library only.  CIV2BOT_RECORD=FILE records every message, both
ways, one JSON object a line (tools/bots/check_protocol.py checks them
against the schema).
"""
from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List, Literal, Optional, TypedDict, Union

PROTOCOL_VERSION = 2


# ---- the questions' kinds and the options' roles ----

class Ask:
    """A question's "ask" (absent: a question bots rarely decide; use its "section")."""
    WORLD_SIZE = 'world_size'
    WORLD_CUSTOM_SIZE = 'world_custom_size'
    DIFFICULTY = 'difficulty'
    RIVALS = 'rivals'
    BARBARIANS = 'barbarians'
    RULES = 'rules'
    GENDER = 'gender'
    TRIBE = 'tribe'
    LEADER_NAME = 'leader_name'
    PLAYERS = 'players'                   # hot seat: options 0 two players, 1 three ...
    SHUFFLE_MAP = 'shuffle_map'
    SHUFFLE_STARTS = 'shuffle_starts'
    CITY_NAME = 'city_name'
    RESEARCH = 'research'                 # options: "advance"
    RESEARCH_GOAL = 'research_goal'       # options: "advance"
    GOVERNMENT = 'government'             # options: "government"
    REVOLUTION = 'revolution'
    KEEP_PLAYING = 'keep_playing'
    LAUNCH = 'launch'                     # "chance"
    SPACESHIP_COMPONENT = 'spaceship_component'   # a component built: which kind
    SPACESHIP_MODULE = 'spaceship_module'         # a module built: which kind
    AUDIENCE = 'audience'                 # "civ"
    CEASEFIRE = 'ceasefire'               # "civ"
    PEACE = 'peace'                       # "civ"
    ALLIANCE = 'alliance'                 # "civ"
    CEASEFIRE_FOR_GOLD = 'ceasefire_for_gold'       # "civ", "gold" (offered)
    CEASEFIRE_FOR_ADVANCE = 'ceasefire_for_advance' # "civ", "advance" (offered)
    SURRENDER = 'surrender'               # "civ", "gold": all their gold and advances for a cease-fire
    PEACE_FOR_GOLD = 'peace_for_gold'     # "civ", "gold" (offered)
    TRIBUTE = 'tribute'                   # "civ", "gold"
    DEMAND_ADVANCE = 'demand_advance'     # "civ", "advance"
    TAKE_ADVANCE = 'take_advance'         # options: "advance": the one to take (a city taken, stolen, a trade)
    SELL_ADVANCE = 'sell_advance'         # "civ", "gold", "advance"
    SWEETENER = 'sweetener'               # "civ", "gold"
    EXCHANGE_ADVANCES = 'exchange_advances'   # "civ", "advance", "for_advance"
    DIPLOMACY_MENU = 'diplomacy_menu'     # "civ": what to say (options' roles: Role.FAREWELL ... Role.GIFT)
    PROPOSAL = 'proposal'                 # "civ": the offer (Role.TRADE_ADVANCES, ASK_WAR, SWAP_MAPS)
    DIPLOMAT_ACTION = 'diplomat_action'   # a Diplomat or Spy at a city (Role.EMBASSY, STEAL ...)
    DECLARE_WAR = 'declare_war'           # "civ": an attack on a civilization not at war
    BREAK_PEACE = 'break_peace'           # "civ"
    BREAK_CEASEFIRE = 'break_ceasefire'   # "civ"
    ATTACK_RECENT_ALLY = 'attack_recent_ally'   # "civ"


class Role:
    """An option's "role"."""
    YES = 'yes'
    NO = 'no'
    ACCEPT = 'accept'
    REFUSE = 'refuse'
    PAY = 'pay'
    GIVE = 'give'
    GRANT = 'grant'
    DISMISS = 'dismiss'
    BREAK = 'break'
    DECLARE = 'declare'
    CANCEL = 'cancel'
    LAUNCH = 'launch'
    STOP = 'stop'
    CONTINUE = 'continue'
    PROPULSION = 'propulsion'
    FUEL = 'fuel'
    HABITATION = 'habitation'
    LIFE_SUPPORT = 'life_support'
    SOLAR = 'solar'
    # the talks' menu (some only now and then: peace, at war or cease-fire)
    FAREWELL = 'farewell'
    PROPOSE_ALLIANCE = 'alliance'
    PROPOSE_PEACE = 'peace'
    ASK_PRESENT = 'ask_present'
    DEMAND_TRIBUTE = 'demand_tribute'
    WITHDRAW_TROOPS = 'withdraw_troops'
    END_ALLIANCE = 'end_alliance'
    OFFER = 'offer'
    GIFT = 'gift'
    # the offer
    TRADE_ADVANCES = 'trade_advances'
    ASK_WAR = 'ask_war'
    SWAP_MAPS = 'swap_maps'
    # a Diplomat's (or Spy's) action
    EMBASSY = 'embassy'
    INVESTIGATE = 'investigate'
    STEAL = 'steal'
    SABOTAGE = 'sabotage'
    POISON = 'poison'
    NUCLEAR = 'nuclear'
    INCITE = 'incite'


# ---- the game's messages ----

Point = List[int]                         # [x, y]; x doubled (x + y even)


class UnitType(TypedDict):
    id: int
    name: str
    attack: int
    defense: int
    move: int
    hp: int
    firepower: int
    cost: int
    hold: int
    domain: int                           # 0 land, 1 air, 2 sea
    role: int                             # 5 settlers
    requires: int
    obsolete_by: int
    flags: int


class Improvement(TypedDict):
    id: int
    name: str
    cost: int
    upkeep: int
    requires: int
    wonder: bool


class Advance(TypedDict):
    id: int
    name: str
    requires: List[int]
    category: int
    epoch: int


class Terrain(TypedDict):
    id: int                               # 10: ocean
    name: str
    move_cost: int
    defense: int
    food: int
    shields: int
    trade: int


class MapSize(TypedDict):
    width: int
    height: int
    flat: bool


class Hello(TypedDict):
    type: Literal['hello']
    version: int
    civ: int
    seat: int                             # the place in a hot-seat game's set-up, from 0
    map: MapSize
    directions: List[Point]
    city_squares: List[Point]
    move_fragments: int
    options: List[str]                    # the Game Options' and Graphic Options' check boxes on
    unit_types: List[UnitType]
    improvements: List[Improvement]
    advances: List[Advance]
    terrain: List[Terrain]
    governments: List[str]


class Spaceship(TypedDict):
    exists: bool
    launched: bool
    arrival_year: int
    parts: List[int]                      # structurals, 2 components, 3 modules


class Civ(TypedDict):
    gold: int
    tax: int
    science: int
    luxury: int
    max_rate: int
    government: int
    researching: int
    research_progress: int
    research_cost: int
    advances: List[int]
    spaceship: Spaceship


class Character(TypedDict):
    attack: int                           # -1, 0, 1 (RULES.TXT @LEADERS)
    civilize: int
    expand: int


class Contact(TypedDict):
    civ: int
    war: bool
    ceasefire: bool
    peace: bool
    alliance: bool


class _IntelOptional(TypedDict, total=False):
    military_units: int                   # below Prince only


class Intel(_IntelOptional):
    government: int
    gold: int
    researching: int                      # -1 nothing
    capital: Optional[str]
    character: Character
    contacts: List[Contact]               # the civilizations it has met, its treaty with each
    advances: List[int]


class _OtherOptional(TypedDict, total=False):
    intel: Intel                          # with an embassy (or Marco Polo's, the United Nations)


class Other(_OtherOptional):
    civ: int
    name: str
    leader: str
    leader_title: str
    attitude: int                         # 0 worshipful ... 8 enraged, as the Foreign Minister shows it
    attitude_name: str                    # in the game's language
    war: bool
    ceasefire: bool
    peace: bool
    alliance: bool
    embassy: bool


class _UnitOptional(TypedDict, total=False):
    goto: Point
    automated: bool


class Unit(_UnitOptional):
    index: int                            # for actions
    id: int                               # stable while the unit lives
    type: int
    x: int
    y: int
    moves_left: int                       # move fragments
    hp: int
    veteran: bool
    orders: int                           # -1 none, 1 fortifying, 2 fortified, 3 sentry, 4-10 terrain work, 11 Go To
    home_city: int


class CanBuild(TypedDict):
    units: List[int]                      # unit types
    improvements: List[int]               # improvements, the wonders too (39 and up)


class City(TypedDict):
    index: int
    id: int
    name: str
    x: int
    y: int
    size: int
    food_box: int
    shield_box: int
    building: Dict[str, int]              # {"unit_type": n} or {"improvement": n}
    food: int
    shields: int
    trade: int
    science: int
    tax: int
    happy: int
    unhappy: int
    disorder: bool
    celebrating: bool
    worked: int
    specialists: int
    improvements: List[int]
    can_build: CanBuild                   # the city window's Change list: what build accepts


class SeenUnit(TypedDict):
    owner: int
    type: int
    x: int
    y: int


class SeenCity(TypedDict):
    owner: int
    name: str
    x: int
    y: int
    size: int


class _WonderOptional(TypedDict, total=False):
    city_index: int                       # the city's index, when the city is yours


class Wonder(_WonderOptional):
    wonder: int                           # 0 to 27
    improvement: int                      # wonder + 39
    owner: int                            # -1 when lost
    city: Optional[str]                   # None when lost
    lost: bool


class Turn(TypedDict):
    type: Literal['turn', 'state']
    turn: int
    year: int
    score: int
    civ: Civ
    others: List[Other]
    units: List[Unit]
    cities: List[City]
    seen_units: List[SeenUnit]
    seen_cities: List[SeenCity]
    wonders: List[Wonder]
    squares: List[List[int]]              # [x, y, terrain, special, river, improvements, hut]


class _MessageOptional(TypedDict, total=False):
    file: str
    section: str
    victory: bool
    civ: int                              # a city taken (section CITYCAPTURE*): by whom
    city: str                             # ... and which


class Message(_MessageOptional):
    type: Literal['message']
    title: str
    text: List[str]


class _OptionOptional(TypedDict, total=False):
    role: str
    advance: int
    government: int


class Option(_OptionOptional):
    id: int
    text: str
    disabled: bool
    checked: bool


class Field(TypedDict):
    label: str
    text: str


class _QuestionOptional(TypedDict, total=False):
    file: str
    section: str
    ask: str
    civ: int
    gold: int
    chance: int
    advance: int
    for_advance: int
    kind: str                             # choose, check
    options: List[Option]
    default: int
    fields: List[Field]


class Question(_QuestionOptional):
    type: Literal['question']
    title: str
    text: List[str]
    buttons: List[str]


class _ResultOptional(TypedDict, total=False):
    error: str
    unit: Optional[Unit]                  # None: gone
    city: City
    civ: Civ
    messages: List[Message]
    squares: List[List[int]]              # a unit's action: the squares seen within 2 of it (of where it was)
    seen_units: List[SeenUnit]            # every action but end_turn
    files: List[str]                      # screenshot: the files written
    options: List[str]                    # options: the options on, after it


class Result(_ResultOptional):
    type: Literal['result']
    action: str
    ok: bool


class _GameOverOptional(TypedDict, total=False):
    # (at the end of a scenario won by objectives)
    tier: str                             # decisive_victory, marginal_victory, draw, marginal_defeat, decisive_defeat
    objective_civ: int                    # whose objectives count (0: each its own)
    objective_points: int
    seat_points: int
    thresholds: List[int]


class GameOver(_GameOverOptional):
    type: Literal['game_over']
    reason: str                           # spaceship (ours arrived), lost (a rival's), conquest, defeat, retired,
                                          # deadline (a scenario's last turn)
    won: bool                             # (outcome is 'win')
    outcome: str                          # win, loss, draw, unknown (retired: nobody has won)
    score: int
    turn: int
    year: int


GameMessage = Union[Hello, Turn, Result, Question, Message, GameOver, Dict[str, Any]]


# ---- the bot's messages ----

def _action(_name: str, **args: Any) -> Dict[str, Any]:
    return {'action': _name, **{k: v for k, v in args.items() if v is not None}}


def Move(unit: int, to: Point): return _action('move', unit=unit, to=list(to))
def Goto(unit: int, to: Point): return _action('goto', unit=unit, to=list(to))
def Paradrop(unit: int, to: Point): return _action('paradrop', unit=unit, to=list(to))
def FoundCity(unit: int, name: Optional[str] = None): return _action('found_city', unit=unit, name=name)
def Airlift(unit: int, to_city: Optional[int] = None): return _action('airlift', unit=unit, to_city=to_city)
def UnitOrder(order: str, unit: int):
    """road, irrigation, mine, transform, airbase, fortress, pollution, pillage,
    fortify, sentry, disband, unload, home_city, automate, wake."""
    return _action(order, unit=unit)
def Fortify(unit: int): return UnitOrder('fortify', unit)
def Sentry(unit: int): return UnitOrder('sentry', unit)
def Disband(unit: int): return UnitOrder('disband', unit)
def Automate(unit: int): return UnitOrder('automate', unit)
def BuildUnit(city: int, unit_type: int): return _action('build', city=city, unit_type=unit_type)
def BuildImprovement(city: int, improvement: int): return _action('build', city=city, improvement=improvement)
def Buy(city: int): return _action('buy', city=city)
def Arrange(city: int): return _action('arrange', city=city)
def Work(city: int, square: int, work: bool): return _action('work', city=city, square=square, work=work)
def Specialist(city: int, index: int, kind: int): return _action('specialist', city=city, index=index, kind=kind)
def Rates(tax: int, science: int): return _action('rates', tax=tax, science=science)
def Research(advance: int): return _action('research', advance=advance)
def Revolution(): return _action('revolution')
def Talk(civ: int): return _action('talk', civ=civ)
def SpaceshipReport(): return _action('spaceship')
def RequestState(): return _action('state')
def Save(file: str): return _action('save', file=file)
def Screenshot(file: str): return _action('screenshot', file=file)
def Options(set: Optional[List[str]] = None, clear: Optional[List[str]] = None):
    """The Game Options' and Graphic Options' check boxes, by name: sound,
    music, always_wait, autosave, show_enemy_moves, no_pause_enemy,
    fast_piece_slide, instant_advice, tutorial, move_with_mouse,
    enter_closes_city, throne_room, diplomacy_screen, animated_heralds,
    pedia_advances, high_council, wonder_movies."""
    return _action('options', set=set, clear=clear)
def EndTurn(): return _action('end_turn')


def answer_id(option_id: int) -> Dict[str, Any]:
    return {'answer': option_id}


def option_with(q: Question, **match: Any) -> Optional[Option]:
    """The first enabled option whose keys match (role='accept', advance=12 ...)."""
    for o in q.get('options', []):
        if not o.get('disabled') and all(o.get(k) == v for k, v in match.items()):
            return o
    return None


def answer_role(q: Question, role: str) -> Dict[str, Any]:
    """The answer choosing the option of that role (the default if none)."""
    o = option_with(q, role=role)
    return answer_id(o['id']) if o else {}


def has_role(q: Question, role: str) -> bool:
    return option_with(q, role=role) is not None


# ---- the loop ----

class Bot:
    """Override on_hello, on_turn, on_question, on_message, on_game_over as
    needed; act() sends an action and returns its result (answering the
    questions on the way)."""

    def __init__(self) -> None:
        self.hello: Optional[Hello] = None
        self._record = open(os.environ['CIV2BOT_RECORD'], 'a') if os.environ.get('CIV2BOT_RECORD') else None

    # -- for the bot to override --
    def on_hello(self, hello: Hello) -> None:
        pass

    def on_turn(self, turn: Turn) -> None:
        """Play the turn with act(); end_turn is sent after it returns."""

    def on_question(self, q: Question) -> Dict[str, Any]:
        return {}

    def on_message(self, m: Message) -> None:
        pass

    def on_game_over(self, g: GameOver) -> None:
        pass

    # -- the protocol --
    def log(self, *a: Any) -> None:
        print(type(self).__name__ + ':', *a, file=sys.stderr, flush=True)

    def note(self, text: str) -> None:
        """A line of the bot's own in the recording (CIV2BOT_RECORD): {"from": "note", "text": ...},
        what it decided and why, for a replay of the game."""
        if self._record:
            self._record.write(json.dumps({'from': 'note', 'text': text}) + '\n')
            self._record.flush()

    def send(self, msg: Dict[str, Any]) -> None:
        line = json.dumps(msg)
        if self._record:
            self._record.write('{"from":"bot","message":' + line + '}\n')
            self._record.flush()
        sys.stdout.write(line + '\n')
        sys.stdout.flush()

    def receive(self) -> GameMessage:
        line = sys.stdin.readline()
        if not line:
            raise SystemExit(0)           # (the game has gone)
        if self._record:
            self._record.write('{"from":"game","message":' + line.rstrip('\n') + '}\n')
            self._record.flush()
        return json.loads(line)

    def act(self, action: Dict[str, Any]) -> Result:
        """The action's result (for RequestState, the state message)."""
        self.send(action)
        while True:
            msg = self.receive()
            if msg.get('type') == 'state' and action.get('action') == 'state':
                return msg                 # type: ignore[return-value]
            if msg.get('type') == 'result':
                for m in msg.get('messages', []):
                    self.on_message(m)
                return msg                 # type: ignore[return-value]
            self._dispatch(msg)

    def _dispatch(self, msg: GameMessage) -> None:
        kind = msg.get('type')
        if kind == 'question':
            self.send(self.on_question(msg) or {})     # type: ignore[arg-type]
        elif kind == 'message':
            self.on_message(msg)                       # type: ignore[arg-type]
        elif kind == 'hello':
            self.hello = msg                           # type: ignore[assignment]
            if msg.get('version') != PROTOCOL_VERSION:
                self.log('protocol version', msg.get('version'), 'expected', PROTOCOL_VERSION)
            self.on_hello(msg)                         # type: ignore[arg-type]
        elif kind == 'game_over':
            self.on_game_over(msg)                     # type: ignore[arg-type]
        elif kind == 'end':
            raise SystemExit(0)
        elif kind == 'error':
            self.log('the game did not understand:', msg)

    def run(self) -> None:
        while True:
            msg = self.receive()
            if msg.get('type') == 'turn':
                self.on_turn(msg)                      # type: ignore[arg-type]
                self.act(EndTurn())
            else:
                self._dispatch(msg)
