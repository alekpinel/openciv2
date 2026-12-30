# Bots

A program can take the human player's place: a bot. OpenCiv2 starts it when a game is
under way, and they talk through the bot's standard input and output, one JSON message a line each
way. At the start of each of your turns the bot gets what your civilization knows; it answers
with actions, one at a time, each one's result sent back, until it ends the turn. When the game
asks the player something (a city's name, the next advance to research, a treaty) the bot
answers that too.

The actions are the human player's own: a move is the one the number pad makes, a city is founded
as Build City founds it, production is changed as the city window changes it. The game's rules,
its questions and its messages are therefore the ones a human gets, and the other civilizations
still treat yours as a human's.

```sh
CIV2_BOT="python3 tools/bots/example.py" build/OpenCiv2 --load=Ca_Auto.SAV
CIV2_BOT="python3 tools/bots/example.py" build/OpenCiv2 --new
```

From the first turn of yours (or the first question the game asks after the game has begun) the
bot plays it. `tools/bots/example.py` is a small example in Python, standard library only:
settlers found cities, the other units explore or fortify, cities build a defender then settlers,
it talks once with each civilization it meets, and every question gets the game's default
answer. It writes what it does on its standard error.

`tools/bots/conqueror.py` plays to win by conquest. Started with `--new`, it chooses the game
itself (a small world, Chieftain, three civilizations, villages only; `CONQ_WORLD=Normal`,
`CONQ_CIVS=7` and `CONQ_LEVEL=1` to `5`, Warlord to Deity, choose others). Then:

* **Cities:** it founds cities while good sites are left (`CONQ_MAX_CITIES` sets a limit), a
  site judged by the food its squares can give (grassland, the ocean, rivers and specials most;
  hills, forest and mountains little); the first four three squares apart, then small cities close together, a square between them
  (more cities: more shields and science, each easier to keep calm). Settlers come from cities that can spare the citizen and
  the food (size 3 and a food a turn over, or size 5), and only with a site within fifteen
  squares on its continent (the settlers go no farther; under eight cities, unseen land within
  twelve), Engineers once Settlers are obsolete. Coastal cities with much ocean build a
  Harbor early.
* **The land:** Settlers (Engineers, counting two) work it, one for each two cities, twenty-four
  at most, built before more cities while fewer than half of them are had; from the third
  city on two for each five cities are kept for it, whatever sites are left; its own and not the
  game's automation: pollution cleaned first, then roads on the grassland, plains and desert the
  cities work (trade, and the army's way), then those squares irrigated (not hills), and ahead of the
  citizens, once out of Despotism, a hill mined for each city from size two, a second from size five,
  and the next square to be worked irrigated (`CONQ_OFF=mines`: only the hills worked are mined, and
  no city works an unmined one), then roads joining each city to its nearest within eight squares. More are disbanded in a city.
* **Research:** it follows a list of goals (Monarchy, Currency, Writing, Feudalism, Monotheism,
  Invention, Gunpowder and on to Mobile Warfare), then Monarchy and Fundamentalism as governments,
  Fundamentalism right after Gunpowder: nobody is unhappy, each city keeps ten units free (three
  under Monarchy), Fanatics (4/4, 20 shields) guard the cities, and Cannon come on the way to it;
  science is halved. (`CONQ_OFF=fundy`: Communism, as before; at Emperor, on the same thirty
  starts, 11 won with Communism, 14 with Fundamentalism.) With eight cities and a port, Navigation right after Feudalism: a ship that
  crosses the open sea explores in place of the Trireme, to find the civilizations overseas.
* **Opening:** its first city builds Warriors to stay at home, Warriors to explore, then
  Settlers; under four cities, every city builds Settlers, begun at size 1 only when it will
  reach size 2 before they are finished (finished at size 1, the game would take the shields
  or the city; asked, it holds them off).
  Warriors defend while no enemy is near and it has fewer than six cities. Then every city with a
  defender goes on building Settlers, before Temples, workers and wonders, until there are
  twenty-four cities, turn 200 or no site left. No city is founded on forest, swamp or jungle, or where its own
  square and its best one give less than 3 food; a site is worth more with squares near that give
  shields as well as food (which grassland has a shield is worked out as the game does, from its
  place). The squares each city works are chosen for food first while it is small, then for shields
  and trade; in a city of five or fewer making Settlers, for the most Settlers a turn (a citizen's food
  and forty shields: whichever is slower counts most); from eight cities, a content one under size 8
  goes for four food to spare. Until there are forty cities, one with no enemy within twelve squares
  is guarded by the cheapest soldier (Warriors), not the best defender.
* **The capital** keeps three defenders (four near the enemy), City Walls when an enemy is within
  twelve squares; lost, a new Palace is built in the best producing city away from the front.
* **Order:** a city in disorder (or about to be) gets entertainers, its least-food squares left
  first, until it is calm, and builds a Temple (bought when there is gold); luxuries go up
  while many cities would riot. Once calm, its entertainers go back to the best squares free,
  one at a time while it stays calm with a citizen to spare. The cities are looked at again
  once the units have moved (a unit gone takes its martial law with it).
* **Defence:** each city keeps the best defender known, two near the enemy. An older one is
  replaced and then disbanded.
* **Military and trade cities:** from ten cities and a city taken, one military city for each eight and one
  trade city for each ten, chosen away from the front (then kept while ours), by what they make
  and by what their squares could give (hills, forest, mountains and specials for shields; the ocean, rivers,
  roadable land and specials for trade). A military city builds Barracks, then veteran
  attackers all the time, which take as their home a city they pass that keeps fewer units than
  its government supports free (its shields go on new ones); a trade city builds Library,
  MarketPlace, Harbor, Courthouse, University, Bank and on, and no Settlers or soldiers.
  At Deity, martial law: an inner city keeps only as many units as it has unhappy citizens or
  entertainers to calm (three at most), the cheapest soldier, not its best defender.
* **Building:** the cities away from the front build Courthouses first when eight squares or
  more from the capital (not under Communism: its trade otherwise lost to corruption), Libraries (from 3 trade), MarketPlaces,
  Harbors and so on (half of them while the army grows, all once it is big enough). A city builds
  another attacker only with two shields to spare after its units' upkeep (one each beyond the
  three its government keeps up free; none free in a Republic or Democracy), or with fewer than
  three units, else an improvement: the game would disband a unit it cannot keep up. For the same
  reason a unit in another of its cities, one with room for it, is made at home there, and the
  citizens' squares are chosen to make at least the shields the city's units cost. Engineers
  found the cities once Settlers are obsolete. With five
  cities and no war (or a war being won: more cities taken in the last fifty turns than lost,
  two at least), the best producing city away from the front begins a wonder (the Hanging
  Gardens and Michelangelo's Chapel first; those another civilization has built are passed
  over), and the cities within ten squares of it send Caravans to help build it. A wonder begun
  is finished in a war. One with all its shields that is still not finished was built by another
  civilization (the game moves only its own cities off it, not a human's): it is given up, and
  the shields go to the next wonder. Once the others' ships are seen, a few warships (Ironclads and on) guard
  the coastal cities nearest them and attack ships beside them.
* **Deity:** citizens are born unhappier and the others out-produce it, so: a Temple in
  every city from size 2; under Monarchy or Communism, units keeping martial law in every city
  (three at the front from size 3; inside, as many as there are citizens to calm); luxuries up (to 20% at most, science keeping its share) while a third of its cities keep
  entertainers; a war of its own only with twelve attackers, fought through without a cease-fire
  unless it is losing cities.
* **Contentment, by the game's own rule** (`unrest`): fewer citizens are born content the harder the
  level, and the game makes one more unhappy in each city of a human's for every six cities under
  Monarchy at Deity, nine at Emperor (fewer under Despotism, none under Communism or Fundamentalism). Where a city of
  four would have two unhappy citizens or more, from four cities the best producing city away from the front builds the
  Hanging Gardens, then Michelangelo's Chapel, before all but a defender (bought when the gold
  covers it, passed over when the game's list of wonders has it), and every second city away from the
  enemy, within fourteen squares by land, sends it Caravans, as many as it lacks. So Horseback Riding,
  Pottery, Currency, Writing, Trade, Philosophy and Monotheism come straight after Monarchy, then
  Mysticism and Feudalism, and Fundamentalism before the other late advances.
* **Many small cities, and an army:** from eight cities, with an enemy city in reach by land, two
  cities of three build attackers until there are two for each city and six more (Alpine Troops on
  guard not counted). A defender is replaced by a better one only within twelve squares of an
  enemy city, or with an enemy unit near.
* **War:** it fights one civilization at a time, the nearest, and makes peace with the others;
  with six cities, or four when an enemy city is near (at Deity ten, or eight, and eight
  attackers) (half its cities then build attackers). A civilization it has a cease-fire or
  peace with is attacked only when it would break the treaty. It
  seeks peace with all when it is losing cities, and trades advances in talks. Losing cities to
  its target, it seeks a cease-fire until it has better attackers, unless its army is two
  attackers for each of its cities and three times the enemy's seen. Diplomats steal
  advances from those at war with it: one for each of their cities not yet stolen from (six at
  most), built in cities within twelve squares of one, one Diplomat to each city. At Deity the
  Great Library is its first wonder (the others ahead: it gives the advances two of them know).
* **Attack:** it builds the attacker strongest against the defenders it expects in the city it
  goes for next: those seen there, or with that civilization, judged as the game does (terrain,
  fortified, City Walls in a big city, Pikemen against two-move horse). Attackers gather in the
  city nearest it by land (not one just across the water from it), which builds Barracks, and set off with a defender in a group big enough for
  the defenders expected (by the game's battle, as many as wear them all down in one turn and a few
  more, forty at most; more after a group failed; a weak city before a strong one as near), with a defender for each four attackers, one at least (the city where they gather keeps
  three more for it; after twenty-five turns they go without). A crowd,
  twice those needed or more, goes as several groups, of twelve or twice those needed, and waits five
  turns for a defender (`CONQ_OFF=split`: all as one). The defender stays on its attackers'
  square (it moves after them, to where they are by then), for a stack beaten in the open is lost whole; two squares from the city the group stops
  until six in ten of those needed are there (six turns at most); one left without a defender
  goes to the nearest escort, else back to a city near. A group waits for all of them (one sent short
  is beaten a few at a time); after fifteen turns' waiting, three-quarters will do. Tired units (part of their move used) rest
  rather than attack at part strength. Beside a city where none
  has fair odds alone, all attack in one turn once together they can wear down every defender
  expected (defenders heal between turns). Where the way by land winds, or a unit has stood two
  turns in the open, they are led along it four squares at a time (the game's Go To gives up on a
  cape or in a bay), round the units of civilizations at peace with us. An enemy square in the open
  that one of them has cleared is not attacked again that turn (the next would walk onto it and stand there alone). Several cities are attacked at once: one with enough on their way is left to them. A
  city that holds against two groups is left until better attackers are known, three staying
  beside it to block it. With no enemy city known, six attackers look for the enemy, at the
  unseen land nearest where its units were seen, and the others wait in the city nearest it. The city where they
  gather builds Settlers of its own to lay a road toward the city attacked, stopping two
  squares short. An old defender no longer wanted charges an enemy unit it can reach in a few
  turns (more for a unit that cost more), else is disbanded.
* **Exploring:** units explore all game (Explorers, else fast attackers): three on its continent from its
  third city until an enemy city is known (built before more Settlers; Horseback Riding right after
  Monarchy), two for the first hundred turns, then one, to the huts it has seen, then the edge of the unseen land;
  one toward the target's unseen land. With four cities and ships to be had, one ship, from a port
  on the open sea, explores the seas its own way, a square at a time (a Trireme beside the coast;
  a ship that can cross the open sea replaces it), and carries an explorer, landing it on other
  land with huts or unseen land. It fetches the explorer at the nearest port it can reach,
  and explores alone if there is none or the explorer has not come aboard in six turns; it
  gives up a sea it has come no nearer in six turns (a Trireme can follow the polar ice to
  other land). In talks it
  offers to swap world maps until one of that civilization's cities is known, then one time in two,
  to trade advances the other.

**Soldiers before buildings:** until there is an attacker for each city, attackers come before Harbors,
Granaries, MarketPlaces and the other improvements; Libraries, Courthouses and Temples keep their
place (`CONQ_OFF=soldiers`: as before). At Emperor, against two civilizations, on fifty starts (seeds
51-100): 26 won, where 22 were (on 81-100, not used to choose it, 9 and 8).

**Several groups, and hills mined:** at Emperor, against two civilizations, on thirty starts not used
to choose what was there before (seeds 101-130), 15 won, where 10 were; with the hills alone 11. Two
hundred attackers used to set off as one group for a city that needed five, while the other cities
were left alone.

When no enemy is left within reach by land, two ships explore the seas,
and the attackers gather in a port, board ships and land beside an enemy city. Once it
has destroyed a civilization, it also fights those it has never met (one that rose again
where another fell, its Settlers wandering with no city): with no enemy city known, their
units are hunted, on its land or over the sea where they were last seen. In a test game it
destroyed the Germans, the Chinese and the French (the Chinese's rebels) by A.D. 780, turn 240,
with a score of 1008, and the game ended.

**Its way of playing** is a module of its own, `tools/bots/strategies/expand.py`: the research goals,
the rates, what cities build before the bot's own rules, when to go to war, the wonders, the
government, how far apart cities are and how many, and the military and trade cities. Moving units,
the odds, the cities' work, the roads and the ships are in `conqueror.py`. To try another, write a
module beside it that imports `expand` and changes what it plays differently, and choose it with
`CONQ_STRATEGY=NAME`. Three were tried and removed: at Emperor, against two civilizations, on the
same ten starts, `expand` won 5; an early rush with Elephants 1 (which `expand` won too); a few big cities
and science first, then war with Artillery, none; the same for a spaceship, none (none was launched).

## Starting a game

Without any of these options the game opens on its main menu, as usual, and you start or load the game
the bot then plays. With one, no menu is shown:

* `--load=FILE`: Load a Game, the saved game `FILE` (a name in the game's folder, as
  `Ca_Auto.SAV`, or a path).
* `--map=FILE`: Play a Premade World, the map `FILE` (as `--load`: `EARTHMD.MP` for the Earth,
  or `EUROPE.MP`, or another), its set-up's questions then as `--new`'s.
* `--scenario=CIV:FILE`: Begin Scenario, the scenario `FILE` (as `--load`:
  `SCENARIO/MARS/MARS.SCN`), played as civilization `CIV` (1 to 7, one of the scenario's), at its own
  difficulty.
* `--new`: Start a New Game. With a bot the set-up's questions (the world's size, difficulty,
  opponents, civilization, the leader's name ...) are the bot's, as `question`s before its
  `hello`; without one each takes its default answer: the choices made last time, as the menus
  preselect them. Building the world takes a moment.

* `--hotseat`: Multiplayer Game, Begin a New Hot Seat Game, with its set-up's questions as `--new`'s
  (A hot-seat game, below).
* `--player=WHO`, once for each player of a hot-seat game, in order: `human`, or a bot's command
  (Several bots, and people, below). The same as `CIV2_PLAYER1=WHO`, `CIV2_PLAYER2=WHO` ... in the environment.
* `--hide-bots` (`CIV2_HIDE_BOTS=1`): the bots' turns are not shown to the people at the table.

Otherwise each question until the game has begun takes its default answer, as Enter would. If the game
does not start (no such file), the main menu is shown. The same as `CIV2_START=load:FILE`,
`CIV2_START=map:FILE`, `CIV2_START=scenario:CIV:FILE`, `CIV2_START=new` or `CIV2_START=hotseat` in the environment; with no bot, the game starts as well, for you to play.

With `CIV2_SEED=N` a game plays the same each time with the same bot (one that decides the same
on the same messages): `rand()`'s seed, `rand_range`'s and a new map's (its specials and huts),
which the game otherwise takes from the clock, are N's.

With `CIV2_FAST=1` the game's waits take no time: it runs on a virtual clock, as a replay does,
so a unit's slide, the pause after an enemy's move, a battle's and a report's, and its idle loops,
end at once; the rest is normal play (its timers, date, settings, fixes). No sound. For a bot's
games (training, tests): with `SDL_VIDEODRIVER=dummy` (no window: nothing is drawn, neither the
screen nor the game's windows, but for the `screenshot` action, which has every window drawn anew
first, the game the same; `CIV2_DRAW=1` draws as with a window) and the game's log in a file
(`CIV2_HOOK_LOG=FILE`: it writes a line for each window it makes, thousands a turn, else to the
standard error), conqueror played a new game with seven civilizations to its end (A.D. 2020, turn
571) in some 5.5 minutes, where on the real clock ten of its late turns took two minutes. With
`CIV2_SEED` the clock starts at 0, so the game is the same each time (twice the same bot's messages,
every one); without, the clock starts elsewhere each time, so do the seeds the game takes from it.

With `CIV2_GAME_FILES=DIR` the game reads a file its folder lacks from `DIR` (a game's original
files: the pictures, the libraries, the texts, the videos), and never writes there: what it writes
(CIV.INI, CIV2.DAT, the saves) goes to its folder, a scenario's in a folder of `DIR` to the same
folder in the game's, made if need be. An INI file's first write starts from `DIR`'s, but for the
folders the file dialogs remember. The file dialogs list both folders' files. `DIR` is a full path,
or one from the game's folder.
Several games played at once share one copy of the original that way, each in a folder of its own.

The command runs under the system's shell (`/bin/sh -c`, or `cmd.exe /c` on Windows). The bot's
standard error is the game's. The bot plays the player's civilization in a single-player game and
every player's in a hot-seat game, unless each is given its own (below); the browser version and network games have none. If the bot's program ends, its turns are left to
you.

## Messages from the game

Each is an object with a `type`, and with `player`, the civilization it is for (1 to 7). In the set-up,
and between two players' turns of a hot-seat game, there is no `player`.

**`hello`**, once (to each player of a hot-seat game), before anything else:

| key | |
|---|---|
| `version` | 2 |
| `civ` | the bot's civilization (1 to 7) |
| `seat` | the player's place in a hot-seat game's set-up, from 0 |
| `map` | `width`, `height`, `flat` |
| `directions` | the eight directions as `[dx, dy]` (a unit's neighbours) |
| `city_squares` | a city's 21 squares as `[dx, dy]`, in the order of the city's `square` numbers |
| `move_fragments` | the fragments of a move point (`moves_left` counts fragments) |
| `options` | the Game Options' and Graphic Options' check boxes on, by name (see the `options` action) |
| `unit_types` | `id`, `name`, `attack`, `defense`, `move` (fragments), `hp`, `firepower`, `cost` (shields), `hold`, `domain` (0 land, 1 air, 2 sea), `role` (5 settlers), `requires` and `obsolete_by` (advances, -1 none), `flags` |
| `improvements` | `id` (1 to 66), `name`, `cost`, `upkeep`, `requires`, `wonder` (39 and up) |
| `advances` | `id` (0 to 99), `name`, `requires` (two, -1 none), `category`, `epoch` |
| `terrain` | `id` (0 to 10; 10 the ocean), `name`, `move_cost`, `defense`, `food`, `shields`, `trade` |
| `governments` | their names, by number |

The map's x is doubled, as the game's: the squares are those where x + y is even, and a step
east is x + 2. On a round world x wraps at `width`.

**`turn`**, at the start of each of the bot's turns (after its units' standing orders, Go To and
terrain work, have been carried out as a human's are):

| key | |
|---|---|
| `turn`, `year` | the year negative before Christ |
| `score` | the civilization's score, as the Civilization Score shows it |
| `civ` | `gold`, `tax`, `science`, `luxury` (tenths), `max_rate`, `government`, `researching`, `research_progress`, `research_cost`, `advances`, `spaceship` (`exists`, `launched`, `arrival_year`, `parts`: structurals, the two components and the three modules) |
| `others` | each civilization yours has met, as the Foreign Minister shows it: `civ`, `name`, `leader`, `leader_title`, `attitude` (towards you: 0 worshipful to 8 enraged) and `attitude_name` (in the game's language), `war`, `ceasefire`, `peace`, `alliance`, `embassy`; with an embassy (or the Marco Polo's Embassy or the United Nations) `intel`, its intelligence report: `government`, `gold`, `researching` (-1 nothing), `capital` (its name), `military_units` (below Prince, as the report), `character` (the leader's `attack`, `civilize`, `expand`: -1, 0 or 1), `contacts` (the civilizations it has met: `civ` and its treaty with each), `advances` |
| `units` | yours: `index` (for actions), `id`, `type`, `x`, `y`, `moves_left`, `hp`, `veteran`, `orders` (-1 none, 1 fortifying, 2 fortified, 3 sentry, 4 to 10 terrain work, 11 Go To), `home_city`, `goto`, `automated` |
| `cities` | yours: `index`, `id`, `name`, `x`, `y`, `size`, `food_box`, `shield_box`, `building` (`{"unit_type": n}` or `{"improvement": n}`), `food`, `shields`, `trade`, `science`, `tax`, `happy`, `unhappy`, `disorder`, `celebrating`, `worked` (the squares worked, a bit for each), `specialists`, `improvements`, `can_build` (the city window's Change list, what `build` accepts: `units`, the unit types, and `improvements`, the wonders among them) |
| `seen_units` | the others' units where you see them, as the map shows them: `owner`, `type`, `x`, `y` |
| `seen_cities` | the others' cities on squares you have seen: `owner`, `name`, `x`, `y`, `size` (as last seen) |
| `wonders` | the wonders built, as the Wonders of the World report shows them: `wonder` (0 to 27), `improvement` (39 and up), `owner`, `city` (its name), `city_index` (only in a city of yours), `lost` (its city destroyed: `owner` -1, `city` `null`). Not whether a wonder has expired, which the report does not say |
| `squares` | every square you have seen: `[x, y, terrain, special (0 none, 1, 2), river (0 or 1), improvements, hut (0 or 1)]`, the improvements as you last saw them: 4 irrigation, 8 mine (both: farmland), 0x10 road, 0x20 railroad, 0x40 fortress, 0x42 airbase, 0x80 pollution; 2 a city, 1 units; the hut as the map draws it |

What you have not seen is not sent (no fog of war beyond the game's own).

**`result`**, after each action: `action`, `ok`, `error` (if not ok), `unit` (the unit after
it, or `null` if it is gone: lost in battle, disbanded, become a city), `city` (for a city's
action), `civ` (as in `turn`), and `messages`: what the game told the player meanwhile (each a
`message`, below). What the action can have shown the player, so that a bot need not ask for
`state` after each: `seen_units` (after every action but `end_turn`, as in `turn`) and, after a
unit's, `squares`: the squares seen within 2 of the unit (5 by 5 on the game's grid; of where it
was, if it is gone), as in `turn` (after `goto`, only around where it stopped). After
`screenshot`, `files`: the files written.

**`question`**: the game asks the player something, and waits for the bot's answer (also in the
middle of an action: before its result). `title`, `text` (its lines), and as it has them:
`options` (`id`, `text`, `disabled`, `checked`) with `kind` (`choose` one, or `check` some) and
`default`, `fields` (text to type: `label`, `text` as it starts), `buttons` (`ok`, `cancel`,
`help`, and any of its own). See also Typed questions.

**`message`**: the game tells the player something (`title`, `text`, and `section` as a
question's) outside an action, during another civilization's turn for one. No answer.

**`state`**: as `turn`, when the bot asks for it again.

**`error`**: a line from the bot that is not a JSON object (the game reads on).

**`game_over`**: the game is over: `reason` (`conquest`: the others destroyed;
`spaceship`: ours arrived; `defeat`: ours destroyed; `lost`: a rival's spaceship arrived; `retired`;
`deadline`: a scenario's last turn), `outcome` (`win`, `loss`, `draw`, or `unknown`: retired, or a scenario without
objectives over, and nobody has won), `won` (the outcome is `win`), `score`, `turn`, `year`. At the end
of a scenario won by objectives also its result as the game's report has it: `tier` (`decisive_victory`,
`marginal_victory`, `draw`, `marginal_defeat`, `decisive_defeat`), `objective_civ` (whose objectives
count; 0: each its own), `objective_points` (that civilization's), `seat_points` (yours) and
`thresholds` (the points for each of the first and last two). A scenario's last turn ends the
bot's game; after another end the game asks whether to
keep playing (a `question`; its default, "No", ends the game). Before it, a won game's message
has `"victory": true` (the victory screen's text, or the spaceship's arrival: section
`CENTAURI`). A city taken, yours or another's (section `CITYCAPTURE` or `CITYCAPTURE2`), has
`civ`, the civilization that took it, and `city`, its name. The score's windows and the Hall of Fame,
which wait for a click, are not shown to a bot.

**`end`**: the game is ending. When the bot's game started with `--new` or `--load` ends, the
program ends too.

## Messages from the bot

An action: `{"action": ...}` and its arguments. Each gets a `result`.

| action | arguments | |
|---|---|---|
| `move` | `unit`, `to: [x, y]` | one step to a square next to it; into an enemy, an attack (as the number pad) |
| `goto` | `unit`, `to: [x, y]` | Go To: it moves now and in the turns after |
| `found_city` | `unit`, `name` (optional) | Build City (or join the city it is in); without a name the game asks |
| `road`, `irrigation`, `mine`, `transform`, `airbase`, `fortress`, `pollution` | `unit` | terrain work |
| `pillage`, `fortify`, `sentry`, `disband`, `unload`, `home_city`, `automate` | `unit` | the Orders menu's (`disband` may ask "Really disband?" first, section `DISBAND`: option 1, Yes; the default is No) |
| `airlift` | `unit`, `to_city` (optional) | from a city with an Airport to another; without `to_city` the game asks |
| `paradrop` | `unit`, `to: [x, y]` | from a city, before the unit moves, within the paradrop range |
| `wake` | `unit` | its orders cleared |
| `build` | `city`, `unit_type` or `improvement` | the production changed (the change's shields lost, as the city window's Change) |
| `buy` | `city` | the production bought |
| `work` | `city`, `square` (0 to 19), `work` (true or false) | a square worked by a specialist, or its worker made one |
| `specialist` | `city`, `index`, `kind` (1 entertainer, 2 taxman, 3 scientist) | |
| `arrange` | `city` | the citizens arranged by the game |
| `rates` | `tax`, `science` (tenths; luxury the rest) | |
| `research` | `advance` | while nothing is researched, or nothing gained yet (later the game asks) |
| `revolution` | | the Kingdom menu's Revolution (the game asks for the government) |
| `talk` | `civ` | talks with a civilization met (the Foreign Minister's emissary): the proposals, the answers and the treaties are the game's questions |
| `spaceship` | | the spaceship's report; while it can be launched, its question has a Launch button (`{"button": 1}`, then the game asks to confirm) |
| `state` | | the `turn` message again, as `state` |
| `save` | `file` | the game saved as `file` (a name in the game's folder, `.SAV` if it has none, or a path), as the Save dialog saves it, without the dialog; `--load=FILE` starts it again |
| `screenshot` | `file` | the game's screen as a 24-bit BMP, as a replay's `shot`: `file` a name in `CIV2_SHOT_DIR` when it is set, else in the game's folder, or a path (`.bmp` if it has no extension); with HD graphics its frame too, in the name with `-hd` (as `shot`). Without a window (`SDL_VIDEODRIVER=dummy`) as well |
| `options` | `set`, `clear` (lists of names) | the Game Options' and Graphic Options' check boxes: those in `set` on, those in `clear` off, the others as they are, as the menus' OK sets them (music started or stopped); not written to CIV2.DAT (the folder's preferences, which the menus also write), which a game loaded or begun takes them from, as the original does: so set them on the first turn after `--load` too. The names: `sound`, `music`, `always_wait`, `autosave`, `show_enemy_moves`, `no_pause_enemy`, `fast_piece_slide`, `instant_advice`, `tutorial`, `move_with_mouse`, `enter_closes_city`, `throne_room`, `diplomacy_screen`, `animated_heralds`, `pedia_advances`, `high_council`, `wonder_movies`. The result's `options`: those on after it. Some change the game: the High Council draws a random number every 50 turns (to pick a city), Animated Heralds plays the leaders' videos in talks; so the same seed plays the same game with the same options. On Chieftain a new game turns Tutorial and Instant Advice on, whatever CIV2.DAT's; a bot that sets them on its first turn plays the same game whatever the folder's |
| `end_turn` | | |

`unit` and `city` are the `index` of `turn`. An answer to a `question` is an object without
`action`:

| key | |
|---|---|
| `answer` | an option's `id`, `"ok"` or `"cancel"`; left out: the default |
| `button` | one of the question's own buttons, by number from 1 |
| `text` / `texts` | the field's text / each field's (left out: as they were) |
| `checked` | the ids of the options to check |

`{}` takes every default.

## Typed questions

Each question (and message) has `section`: the game's text section it comes from (`file`: the
text file, `GAME`), as `PROPOSECEASE` or `KEEPPLAYING`. It is the same in every language and
every version of the texts.

The questions bots decide on also have `ask`, the options a `role`, and what goes with them:

| `ask` | section | options | with |
|---|---|---|---|
| `world_size`, `difficulty`, `rivals`, `barbarians`, `rules`, `gender`, `tribe`, `leader_name` | the set-up's | ids: world 0 small, 1 normal, 2 large; difficulty 0 Chieftain to 5 Deity; rivals 7 − the civilizations; barbarians 0 villages only to 3 raging hordes | `gender`, `tribe`, `leader_name`: `seat` |
| `players` | `HOTSEAT2` | ids: 0 two players, 1 three ... | |
| `shuffle_map`, `shuffle_starts` | `USESEED`, `USESTARTLOC` | `yes`, `no` | |
| `city_name` | `NAMECITY` | (a field) | |
| `research`, `research_goal` | `RESEARCH`, `RESEARCHGOAL` | `advance` (the id) | |
| `government` | `PICKGOVT` | `government` (the id) | |
| `revolution` | `REVOLUTION` | `yes`, `no` | |
| `keep_playing` | `KEEPPLAYING` | `stop`, `continue` | |
| `launch` | `LAUNCH` | `cancel`, `launch` | `chance` (percent) |
| `spaceship_component` | `COMPONENT` | `propulsion`, `fuel` (the kind of the component just built) | |
| `spaceship_module` | `MODULE` | `habitation`, `life_support`, `solar` | |
| `audience` | `EMISSARY` | `grant`, `dismiss` | `civ` |
| `ceasefire`, `peace`, `alliance` | `PROPOSECEASE`, `PROPOSEPEACE`, `PROPOSEALLIANCE` | `accept`, `refuse` | `civ` |
| `ceasefire_for_gold`, `peace_for_gold`, `surrender` (all their gold and advances) | `GIVECASH`, `CASHFORPEACE`, `GROVEL` | `refuse`, `accept` | `civ`, `gold` (offered) |
| `ceasefire_for_advance` | `GIVECIV` | `refuse`, `accept` | `civ`, `advance` (offered) |
| `tribute` | `TRIBUTE*` | `refuse`, `pay` | `civ`, `gold` |
| `demand_advance` | `TAKECIV*` | `refuse`, `give` | `civ`, `advance` |
| `take_advance` (theirs, one to take: a city captured, a Diplomat's theft, a trade) | `TAKECIV` | `advance` (the id) | |
| `sell_advance` | `SELLTECH*` | `refuse`, `pay` | `civ`, `gold`, `advance` |
| `sweetener` | `PERHAPSTHROWIN*` | `refuse`, `pay` | `civ`, `gold` |
| `exchange_advances` | `EXCHANGE0`, `EXCHANGE1` | `refuse`, `accept` (a third: a counter-offer) | `civ`, `advance`, `for_advance` |
| `diplomacy_menu` (a talk started with `talk`) | `DIPLOMACY` | `farewell`, `alliance`, `peace`, `ask_present`, `demand_tribute`, `withdraw_troops`, `end_alliance`, `offer`, `gift` (some only at peace, or at war) | `civ` |
| `proposal` (after `offer`) | `FAVORMENU` | `cancel`, `trade_advances`, `ask_war`, `swap_maps` | `civ` |
| `diplomat_action` (a Diplomat or Spy moved into a city) | `SPYMENU` | `embassy`, `investigate`, `steal`, `sabotage`, `poison`, `nuclear`, `incite` (those it can) | |
| `declare_war` | `ANNOY` | `cancel`, `declare` | `civ` |
| `break_peace`, `break_ceasefire`, `attack_recent_ally` | `ANNOYPEACE`, `ANNOYCEASE`, `ANNOYVASSAL` | `cancel`, `break` | `civ` |

`civ` is the other civilization. The answer is the `id` of the option with the role
wanted. `docs/bot-protocol.schema.json` is the whole protocol as a JSON Schema (draft 2020-12):
every message each way, a type each.

`tools/bots/civ2bot.py` is a client for Python: the messages as `TypedDict`s, `Ask` and `Role`,
the actions as functions (`Move(unit, to)`, `BuildUnit(city, type)` ...), `answer_role(q, role)`,
and `Bot`, a base class that runs the loop (`on_turn`, `on_question`, `on_message`,
`on_game_over`; `act(action)` returns the result). Both sample bots use it. With
`CIV2BOT_RECORD=FILE` it records the session, and `tools/bots/check_protocol.py FILE` checks every
message against the schema. A bot's own lines go into the recording too
(`Bot.note(text)`, `{"from": "note", "text": ...}`; `conqueror.py` notes what it decides), and
`tools/bots/replay.py FILE OUT.html` makes a replay of the game from it: one page with the map
turn by turn (the land as the bot had seen it, the cities, its units and the others' it saw),
each turn's figures, the other civilizations, and what happened: the game's messages, the
questions and the bot's notes.

With `CIV2_BOT_STANDINGS=1` the game writes a line a turn to its log (`CIV2_HOOK_LOG`), `bot: standings TURN
CIV:SCORE:CITIES ...`: each civilization's share of the game's score and its cities, to judge test games by.
The bot is not told.

## A hot-seat game

### Several bots, and people

Each player can be a person or a bot of its own, not the same one:

```sh
build/OpenCiv2 --hotseat --player=human \
    --player="python3 tools/bots/conqueror.py" --player="python3 tools/bots/example.py"
```

or `CIV2_PLAYER1=human CIV2_PLAYER2="python3 ..." CIV2_PLAYER3="python3 ..."` in the environment, up to
seven, in the order of the set-up's players. Then:

* The game has as many players as were given (it asks only if the civilizations chosen are too few).
  With `CIV2_BOT` as well, its one program plays the players not given, and the number is asked;
  without it they are people.
* Each bot is a program of its own, told only of its own player: its `hello`, its turns, its
  questions, its `game_over`. One written for a single-player game plays without changes.
  The same command twice is two programs.
* In the set-up each chooses its own gender, tribe and name. The game's own questions (the world's
  size, the difficulty, the rivals ...) are a person's, on the screen, if there is one, else the
  first player's bot's.
* A person plays as in any hot-seat game. A bot's turn is seen on the screen, its map and its
  moves, so a person sees what that bot knows; with `--hide-bots`, to play against them, only the
  notice of a computer's turn. What everyone at the table sees between two turns comes to the screen and to
  every bot. A turn's time limit is for the people; the bots have none.
* A person whose civilization is destroyed, or who retires, is shown their score, and the bots play on.
  A victory, or the retirement year, ends the game for all, people too.
* If a bot's program ends, its player is a person's from then on.
* When the game is over the main menu is shown if a person was asked for; with bots only the program ends.
* Without `--hotseat` the main menu is shown: Multiplayer Game, Hot Seat starts a game with these
  players (the set-up then all on the screen), or loads one saved. A saved game does not keep the
  places: on loading, the players are taken in the order of their civilizations' numbers (the order
  they play in), which may not be the set-up's. The log (`CIV2_HOOK_LOG`) says which is which
  (`bot: civilization 4 is player 2`).
* Two bots with `CIV2BOT_RECORD` in the environment would write to the same file: set it in each
  one's command (`CIV2BOT_RECORD=a.jsonl python3 ...`; on Windows `set CIV2BOT_RECORD=a.jsonl&& python ...`).

A single-player game's bot can be given as `CIV2_PLAYER1` too.

### One program for every player

With `CIV2_START=hotseat` (`--hotseat`) and `CIV2_BOT` the bot's program plays every human player, each in its turn,
over the same standard input and output; the civilizations left over are the computer's. After
`barbarians` and `rules` the set-up asks for the number of `players`, then for the `gender`, `tribe`
and `leader_name` of each, with the player's `seat` (from 0). Two tribes of the same colour cannot
play together: the second one is `disabled`. The turn's time limit (section `GAMETIMER`) does not
bind the bot. Each player's `hello` has its `civ` and its `seat`; from then on every
message has its `player`, and what one player may know is never in another's messages. The turns go
by the civilization's number, not by seat.

It is the game's own hot seat, so:

* In a player's turn the others are the computer's for the diplomacy: the computer answers a `talk` or
  a proposal for another player, with that player's attitude and treaties, and nothing tells the other
  player but its next `turn` (`others`). The computer's civilizations treat the players as the
  computer's too, and propose nothing to them in their own turns.
* A message between two players' turns (a civilization destroyed, a historian's report) has no `player`:
  it is what everyone at the table sees. A question then takes its default.
* The Game Options are one set for all.
* A saved game is loaded as a single-player one (`--load`).

`game_over` comes to a player whose civilization is destroyed (`defeat`), and the others play on; if
the game begins a new civilization in its place, the computer plays it. At the first victory (a
spaceship's arrival, a conquest) or the retirement the game ends for every player left, each with its
own `reason`; `won` is the winner's, and at the retirement that of the highest score.
There is no `keep_playing`.

## Tests

`harness/extras/x-bot.txt` (`make test-extras NAMES=x-bot`) has `tools/bots/example.py` play a
saved game loaded with `CIV2_START=load:` (some 30 turns, its talks with the Sioux among them), and
a new game started with `CIV2_START=new` (some 60 turns); the run's log
(`run/extras-x-bot/hook.log`) has a `bot:` line for each action and question. The game's side is
`src/game/bot.cpp` and `src/game/start.cpp`, the bot's program started and read in
`src/host/host_bot.c`.

`make test-scenario-bot` has a bot (`tests/scenario_bot.py`) begin one of the game's scenarios as two of
its civilizations, with `CIV2_START=scenario:`, and checks the result each is told at its last turn.

`make test-hotseat` has one bot (`tests/hotseat_bot.py`) play three players of a hot-seat game to its
end and check what each is told, the session against the schema, then the same game with the game's
files read from `CIV2_GAME_FILES`; `make test-players` has a program for each player
(`tests/players_bot.py`, `example.py`), then two and a person whose keys are a script's
(`tests/players_person.txt`), and checks that each is told only of its own player; `tests/bot_hotseat_test.cpp` (`make test`) who is told of a game
over, and with which reason.

A caravan's or a diplomat's choices on entering a city are the game's questions, as for a
human. When the bot plays, a window that waits for the player's click (a report such as the
Foreign Minister's on a new embassy, a movie, ...) returns at once; and these are not opened: the city window after a city's founding, the
Civilopedia on a new advance, a wonder's movie, the throne room, the spaceship's window (its
report is a question instead), the victory screen and the score's windows, and the tax rate
window (rates over the government's most are
lowered, and the bot told).
