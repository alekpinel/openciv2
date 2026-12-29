# Interface additions

OpenCiv2 adds to the original game's interface the features of
[CIV2UIA](https://github.com/FoxAhead/Civ2-UI-Additions), the "Civilization II User Interface
Additions" launcher by FoxAhead, which patches the original executable. They are written anew
for OpenCiv2's code from CIV2UIA's description of them; no code of CIV2UIA's is used.
Thanks to FoxAhead and the CIV2UIA contributors for the ideas and for documenting them.

This file covers the additions to the interface, which change only what the player sees and
does and are on by default, and, under [Rule changes](#rule-changes), the changes to the
game's rules (with the limits CIV2UIA takes from
[civ2patch](https://github.com/vinceho/civ2patch)), which are off by default. CIV2UIA's bug
fixes are in [BUGS.md](BUGS.md).

## On and off

The additions are on by default, but for `HotkeyUnderlines` and `DimUnseen`. They are off:

- with `CIV2_CLASSIC=1` (the original game: its look, its bugs, and none of these; for tests and
  comparisons with the original);
- in replays and unit tests, which are compared with the original game.

They change only what this player sees and how the interface is used, never what the game
computes, so they stay on in network games (a production changed from the City Status
advisor, or specialists changed with the wheel, are the same orders as through the city
window).

Each one can be switched off in [Settings](#settings) (Interface additions), in
the game's main menu, or in the `[OpenCiv2]` section of `CIV.INI` (the file the game keeps its
own settings in, in its Windows directory, where Settings writes them too): its key `=0`.
A change made in Settings takes effect at once; one made in `CIV.INI` the next time the
game starts.

| Key | What |
| --- | --- |
| `MouseWheel` | Use the mouse wheel and middle button. The wheel scrolls whatever list or scroll bar is under the pointer (advisors, dialogs, the city window, the Civilopedia), changes the specialist under the pointer in the city window, and moves the tax rate bars. Ctrl+wheel zooms the map and Ctrl+middle click returns to normal zoom. Middle click centres the map on that spot; dragging with the middle button pans it. |
| `UnitListScroll` | When you click a stack of more than 9 units, the list of units to activate shows all of them and scrolls, instead of stopping at 9. As in the game's own list, clicking a unit wakes it, even if you then press Cancel. |
| `UnitListKeys` | In that scrolling unit list, the arrow keys, Page Up/Down and the mouse wheel move through the list. Needs `UnitListScroll`. |
| `WorkCounter` | Your settlers and engineers show on the map how much terrain work they have done so far. |
| `GameTurn` | The status panel shows the turn number after the year. |
| `ResearchNumbers` | The Science Advisor shows the research points collected so far, the cost of the current advance, and the points gained per turn. |
| `ZeroUpkeep` | The Trade Advisor also lists buildings that cost nothing to maintain. |
| `SupportScroll` | The city window shows how many units the city supports, with a scroll bar when they don't all fit. |
| `SupportSort` | The city window's supported units are sorted: settlers and engineers first, then attack units (land, air, then sea; strongest first), then the rest. |
| `AttitudeColors` | The Attitude Advisor shows celebrating cities in yellow, and an icon after a city's name when it has a food surplus or shortage. |
| `CityAttitude` | In the city window, the text under the citizens is coloured as in the Attitude Advisor: yellow when the city celebrates, red when it is in disorder. |
| `RadioHotkeys` | Options in dialogs get a keyboard shortcut: a letter of the option's name (underlined only with `HotkeyUnderlines`). |
| `Quickinfo` | Hold Ctrl with the pointer over a map square to see details of the city and units there. |
| `ProductionCancel` | The city's Change Production dialog gets a Cancel button; Escape cancels too. |
| `ProductionCost` | The Change Production list shows what each item costs in shields, and each building's upkeep. |
| `CityStatus` | The City Status advisor shows how many cities you have and each city's production as a picture. Click a column heading (size, name, food, shields, trade, production) to sort by it; click it again for the game's usual order. Click a city's production to change it. |
| `MassSpecialists` | In the city window, Shift+wheel over a specialist changes all specialists at once, and Shift+click on one makes all the others the same type. |
| `SuppressPopups` | Simple messages that only have an OK button can be shown for a few seconds across the top of the map instead of waiting for a click. List which ones by their GAME.TXT section names in `SuppressList=`, separated by commas, for example `SuppressList=HIDDENTERRAIN,CITYSIZE`. The message that another civilization has discovered an advance isn't in GAME.TXT; list it as `ADVANCENEWS`. The list is empty by default. |
| `ColorCorrection` | Adjusts the colours of the whole screen: `Gamma=` (a percentage, 100 means no change), `Brightness=` and `Contrast=` (-100 to 100, 0 means no change). These and `SuppressList=` are also in Settings (Colours and messages). |
| `ForeignGold` | The Foreign Minister shows each civilization's gold with a coin icon. |
| `ArrangeWindowsSL` | The View menu gets Arrange Windows S and Arrange Windows L, which arrange the windows with a narrower or wider side panel than Arrange Windows. |
| `PathLines` | Hold Shift with the pointer over the map to see the path the active unit would take there, based on the map as you know it (units and cities you can't see aren't counted). With a city selected (View Pieces, the cursor on it), hold Shift over the same city to see lines to the cities it has trade routes with, or over another city to see the way a road or railroad must take to give their trade routes the road bonus (the game looks for it along this way only, up to the other city or one of your cities on the way): yellow if the road is already there and gives the bonus, white if not. |
| `SentryHalftone` | Units on sentry, and aircraft at a base, are drawn in grey shades so you can still tell what they are, instead of as a flat grey shape. |
| `DefaultZoom1` | A new game (or a save without a saved window layout) starts with the map at normal 1:1 zoom, whatever the screen size. |
| `HotkeyUnderlines` | Off by default: the hotkey letters `RadioHotkeys` gives options are underlined, as in the original's Windows dialogs. Off, the letters still work, only the line under them is not drawn. |
| `CityBanners` | HD graphics only: a city's name stands on a banner in its owner's two colours, with its size in front, instead of plain text and a separate size box. A city in disorder keeps its marker. |
| `DimUnseen` | HD graphics only: explored land that none of your units or cities sees now is drawn darker. Off by default (`=1` or Settings turns it on). What stands there, as last seen, is not. Only the drawing changes. |

## File dialogs

The Open and Save dialogs can list files newest first (the Sort button), and they open in the folder of the last file loaded or saved. Both are remembered in CIV.INI under `[OpenCiv2]` as `FileSort=` and `FileFolder=`.

Start on Premade World's dialog opens in OpenCiv2's premade worlds instead (`data/native/maps`, below), or in the folder of the last map loaded (`MapFolder=`); its folder list leads to the game's own maps.

### Premade worlds

Ten of Freeciv's hand-made maps come as premade worlds: the Earth at three sizes (`EARTHSM.MP`, `EARTHMD.MP`, `EARTHLG.MP`), Europe, the British Isles, France, the Iberian Peninsula, Italy, Japan and North America. `make own-assets` fetches them from Freeciv's repository at the commit pinned in `data/freeciv-maps.json` (each file's SHA-256 and size checked) and converts them (`tools/freeciv_maps.py`) into `data/native/maps`, which every package and the browser version carry. The conversion keeps each world's shape: Freeciv's squares are resampled into the game's diamonds (at most 10,000, the original's limit), each taking the terrain most of it covers. Rivers stay where they ran, and lakes, which the game lacks, become rivers on land. A world that wraps is turned so that its edge falls in open sea. Freeciv's start positions go to the tribes whose peoples they name (the English's to the English, the Celtic one to the Celts), the rest to the tribes left over, and as for any premade map the game asks whether to use them. The resources come from the map's seed, which the game also offers to keep. The maps are Freeciv's authors' (listed in `data/native/maps/README.txt`) and, like Freeciv, under the GNU GPL, version 2 or later (`COPYING` beside them).

As in the original game, where Windows' own dialog does it, the proposed file name is selected when the dialog opens, so that typing replaces it. `FilePreselect=0` in the same section leaves the name unselected, with the cursor at its start, for those who prefer that. It is read in every mode, Classic included, as `FileSort=` and `FileFolder=` are; when it isn't set, the name is selected.

## Network games

OpenCiv2 plays network games over TCP/IP only: its networking (src/platform/xdaemon.c, in
place of the original's XDaemon.dll) has no IPX/SPX, modem or serial connection, which today's
systems no longer offer. So Multiplayer Game does not offer them:

- *Network Game* goes straight to the network menu over TCP/IP ("Local Area Network
  (TCP/IP)"), without the original's *Choose the Network Protocol* (TCP/IP or IPX/SPX), where
  IPX/SPX could only fail to connect.
- *Dial-Up Networking (2 player only)* is not in the list: it was Windows 95's modem
  connection, over which the game played TCP/IP; an Internet game is the same, for up to
  seven players.
- In the browser *Network Game* is not in the list either: it finds the local network's games
  by UDP broadcast, which a web page cannot receive, so its list of games would stay empty.
  The browser joins and hosts Internet games, by address ([BROWSER.md](BROWSER.md#network-games)).
- The prompt for this computer's address, where the system does not give it, asks for an IP
  address (`openciv2.net.ip_address`), not "IP or IPX".

Players of the original choose TCP/IP on their side; the games are the same over the wire.

Unlike the additions above, this is so in every mode a player uses, Classic included
(`CIV2_CLASSIC=1`, the bug fixes or the additions switched off): what it removes could never
work. It has no key. Only replays and unit tests, which are compared with the original game,
show the original's list and dialogs (`CIV2_TEST_EXTRAS` as for the additions:
`harness/extras/x-network.txt`); the protocol chosen there is kept in `CIV2.DAT` as the
original keeps it. It is not one of the original's bugs, so it is not in [BUGS.md](BUGS.md).

## Screen scale

The game opens in a window, maximized to fill the screen. Alt+Enter switches between full screen
and the window (on a Mac also Ctrl+Cmd+F or the window's green button), and the game starts the
next time as it was left (`FullScreen=` in `CIV.INI`, written when it changes). Full screen has
the most room: on a 4K screen the window leaves too little for step 4 (below), full screen does not.

On a high-resolution screen the game is drawn larger, in whole steps, so it stays sharp: each
of the game's pixels becomes 2×2, 3×3 or 4×4 of the screen's. On Windows the step follows the
display's Scale in Settings > Display, as the original is enlarged there, to the nearest whole
step: 100% 1 (the original's look), 150% and 200% 2, 300% 3. Elsewhere it is the step that
brings the game nearest the original's 1024×768 (in area), leaving it at least 800×560: a
MacBook Air's window 3 (the game at 980×594), a 4K screen 3 (1280×720), 2560×1440 2
(1280×720), 1920×1080 1. Settings' *Screen scale* chooses the step instead (Automatic, 1, 2, 3 or
4; `Scale=` in `CIV.INI`, 0 automatic), the step chosen to begin with (with Automatic the one it gives); it
takes effect the next time the game starts. The game is never made smaller than 640×480: Automatic
takes a smaller step where a larger one would leave less; a step chosen in Settings is kept, and
where it leaves less the game is drawn at 640×480 (or wider) and shrunk a little to fit the window,
a little soft (on a 4K screen, step 4 in a window; full screen has room for it).

Text is drawn with fonts that have the widths of Windows' Times New Roman, Arial and Courier
New (the Liberation fonts, `data/native/fonts_win.bin`), so it is laid out as the original's on
Windows.

## Touch screens

On a touch screen (a Windows or Linux laptop's or tablet's; the phones' and tablets' apps) the
fingers are gestures, not SDL's mouse made from the first one (`src/host/touch.c`, in the
desktop builds' host `host_sdl.c`), with the browser version's rules for one finger
([BROWSER.md](BROWSER.md#phones-and-tablets)) and more:

- a tap: the left button's click, given when the finger lifts;
- a finger moved 10 of the game's pixels or more: a drag with the left button held (a unit's Go
  To path); other fingers are ignored meanwhile;
- a finger held half a second without moving: the right button's click;
- two fingers spread apart: *Zoom In* (the game's key Z) each time their distance grows by a
  quarter; pinched together: *Zoom Out* (X);
- two fingers tapped (within half a second, neither spread nor pinched): the right button's
  click between them;
- three fingers tapped: the on-screen keyboard shown or hidden, where the system has one (for a
  city's or a leader's name).

`tests/touch_test.c` (`make test`) checks each gesture's mouse and keys.

## Settings

The game's main menu has one more choice after View Credits, *Settings*, where the
player chooses how to play; the choices are kept in `CIV.INI`'s `[OpenCiv2]` section (only
those changed are written).  It is the game's own dialogs, as the Game menu's options: a list of
what can be chosen, each opening a dialog of its own (OK writes the choices, Cancel leaves them):

- **Bug fixes**: *Fix the original game's bugs* (`FixBugs=`, ticked by default): the fixes of
  [BUGS.md](BUGS.md) that can be switched (the others are in every mode); unticked, the game
  plays with the original's bugs.  Each fix can be switched by itself in `CIV.INI`,
  `Fix.B<n>=1` or `=0` (its number in BUGS.md), which wins over the tick
  ([BUGS.md](BUGS.md#switching-the-fixes)).  The fixes that change the game's state are off in
  network games whatever is chosen.
- **Graphics**: *Classic graphics* (the original's pictures, `Graphics=Classic`;
  unticked, the default: [HD graphics](#hd-graphics), `Graphics=HD`, at the screen's own
  density, the art that comes with OpenCiv2: see [HD-GRAPHICS.md](HD-GRAPHICS.md); where
  `Graphics=` is unset HD graphics, `HD_BY_DEFAULT`'s); [sharp text and interface](#sharp-text-and-interface)
  (`SharpText=`, on by default).  The graphics choose the music
  too: with HD graphics OpenCiv2's own first, with Classic graphics the game folder's
  `Music\TrackNN` first ([NO-INSTALL.md](NO-INSTALL.md#music)).  Where the game folder lacks the
  original's pictures, Classic graphics are unticked with the note "Classic graphics need the
  original Civilization II files"; ticking them then opens a dialog that offers to find those
  files ([below](#classic-graphics-without-the-original-files)).
- **Screen scale**: Automatic (`Scale=0`, the default) or 1 to 4 of the screen's pixels each
  way per pixel of the game ([above](#screen-scale)), the step chosen (with Automatic the one it gives) selected to begin with.
- **Rule changes** and **Limits**: the [rule changes](#rule-changes) and the limits.
- **Interface additions**: the additions above.
- **Colours and messages**: the colour correction (`Gamma=`, `Brightness=`, `Contrast=`) and
  the messages shown on the map (`SuppressList=`).
- **Language**: the language of OpenCiv2's own texts (this dialog, the file dialog, the
  message boxes, the set-up): *Automatic* (the system's language; in the browser version the
  page's), *English*, or one of the translations in the data directory's `lang/` (German,
  Latin, Greek, Esperanto and Traditional Chinese come with it); `Language=<code>` (`Language=Auto` or none: automatic).  It takes effect when
  the game starts again (*Restart now*); `CIV2_LANG=<code>` wins over it.  A translation may
  carry the game's own texts too (all of those that come with it do: the whole game); otherwise they are those
  of the installed game.  How to translate: [TRANSLATING.md](TRANSLATING.md).

The bug fixes, the interface additions, the rule changes and the limits take effect at once
(from the game started or loaded next).  The graphics, full screen and the language take effect
when the game starts again: the dialog offers *Restart now*, which starts the program again with the same
arguments but `--hd` and `--sharp` (in the browser version: the page is loaded again), or
*Later*.  `CIV2_CLASSIC=1`, `--hd` / `CIV2_HD` and `--sharp` / `CIV2_SHARP` win over the
choices made there, for the run they are set in (the dialog says so).

It is in the main menu whatever is chosen (with `CIV2_CLASSIC=1` too: the only thing that shows
which the original does not), and in the browser version (where full screen is the browser's,
[BROWSER.md](BROWSER.md#how-to-play-settings)).
It is not in replays and unit tests, which compare the main menu with the original's
(`CIV2_TEST_OPTIONS=1` shows it in a replay, where nothing is written to `CIV.INI`, downloaded
or restarted: `harness/extras/x-options.txt`).  Its texts are keyed (`src/host/texts.h`) and
translated with the rest ([TRANSLATING.md](TRANSLATING.md); `harness/extras/x-lang-eo.txt`
shows it in Esperanto, `x-lang-de.txt` in German, `x-lang-la.txt` in Latin, `x-lang-el.txt` in Greek, `x-lang-zh.txt` in Chinese).

These choices were made before in an opening window shown before the game started (and, before
that, in Game > Settings); Settings in the main menu replaces both.

### Classic graphics without the original files

Where the game folder lacks the original's pictures ([NO-INSTALL.md](NO-INSTALL.md)), ticking
Classic graphics and OK opens a dialog, *Classic Graphics*: the original's files are needed, and
OpenCiv2 can copy them from the player's copy of the game.  *Find the original files...* runs
the set-up's import ([README](../README.md), `src/host/setup.c`: `setup_add_original`): the
game is looked for where it usually is (installed, its CD in a drive, a disc image in the usual
folders), else the player is asked for the folder it is installed in, its CD, a `.zip` of the
installed folder or a disc image of the CD (`.cue` and `.bin`); it is then copied, unpacked from
the CD's cabinet, the `.zip` or the disc image into the game folder as the set-up does, the files
already there kept (the player's saves and `CIV.INI` among them).  When the folder then has the
original's pictures, `Graphics=Classic` is written and the restart is offered (*Restart now*,
*Later*); the game starts again with Classic graphics.  *Keep HD graphics* (or Escape), a
cancelled or failed copy, or a copy without the pictures leave HD graphics on, with the note
"Without the original files Classic graphics stay off: the game goes on with HD graphics."
In the browser version *Find the original files...* shows the page's *Choose your
game...* panel over the game, with *Back to the game* ([BROWSER.md](BROWSER.md#how-to-play-settings)).
In a test run (`CIV2_TEST_OPTIONS=1`) nothing is copied (the note says it cannot be done there:
`harness/extras/x-no-install-options.txt`), and the native test build (`civ2-linux32`) has no
set-up to run.

### What Classic mode was

Earlier versions had a *Mode* page instead of the bug fixes' page and the HD graphics' tick:
*Standard* (the bugs fixed, the additions on) or *Classic* (`Mode=Classic`: the original game,
its look, its bugs, none of the additions, and sharp text off).  The choices are separate now:
graphics, bug fixes, interface additions, rule changes, limits and sharp text each keep their
own setting.  A `CIV.INI` with `Mode=Classic` is turned into them at the next start
(`extras_migrate_classic`, `src/game/extras.cpp`): `Graphics=Classic`, `FixBugs=0`, each
interface addition, rule change and limit `=0`, `SharpText=0` unless it was set; `Mode=` is then
removed (`Mode=Standard` too, which is the default).  `CIV2_CLASSIC=1` still means everything
original, exactly as before (the replays and tests rely on it): the original's look, caption and
frame, its bugs, none of the additions.

## Sharp text and interface

On a high-resolution screen (a [screen scale](#screen-scale) of 2 or more) the game is shown at
the screen's full resolution: text is drawn from glyphs of the same fonts as many times as tall,
and what the platform draws itself (the menu bar and its menus, window captions and frames,
buttons, check boxes and radio buttons, scroll bars, edit boxes, list boxes, combo boxes, the
file dialog) is drawn at that resolution: its curves and diagonals (radio
buttons, check marks, the scroll bars' arrows, the combo box's arrow, the close box) drawn smooth,
its straight lines and edges as many screen pixels wide as the game's pixel is.  The game's own
pictures (terrain, units, cities, portraits, backgrounds, the icons of its dialogs) stay the
original bitmaps, enlarged as before.  It is on by default (off with `CIV2_CLASSIC=1`), and
can be switched in Settings (Graphics) or with `SharpText=1` / `=0` in
`[OpenCiv2]`; `--sharp` (or `--sharp=0`) on the command line, or `CIV2_SHARP=1` / `=0`, wins for
that run (`--sharp=N`, N from 2 to 4, sets the density, for tests).  Where the screen scale is 1
(a 1920x1080 screen, or Windows' display scale at 100%) it has nothing to do and changes nothing.  It is drawn by the HD graphics'
renderer without their art ([HD-GRAPHICS.md](HD-GRAPHICS.md#the-planes-sharp-text-and-interface));
with HD graphics on as well, the two combine.  It changes only what is shown: the game's own pixels,
which its code reads back, and its random numbers are the same with it or without.  Off in replays
and unit tests (`CIV2_TEST_SHARP=N` turns it on at density N in a replay:
`harness/extras/x-sharp.txt`, and Settings' `x-options-sharp`).  In the browser version:
in Settings as natively, or `?sharp=0` in the address ([BROWSER.md](BROWSER.md#hd-graphics)).

## HD graphics

HD graphics are OpenCiv2's default.  `Graphics=HD` in the same `[OpenCiv2]` section, or none
(*Classic graphics* unticked in Settings, as it is at first; or `--hd` on the command line, or
`CIV2_HD=1`) draws the
map (and wherever the same pictures appear) with the replacement art (openciv2-assets, which
comes with OpenCiv2's builds: `data/native/hd`, made by `make hd-art`), at the screen's full resolution (`GraphicsDensity=`).
`Graphics=Classic` (or `Standard`, as earlier versions wrote it; *Classic graphics* ticked in
Settings, or `--hd=0`): the original's pictures, an option.  Off with `CIV2_CLASSIC=1`, in
replays (unless `CIV2_TEST_HD`) and unit tests, and where a build lacks the art (`HD_ART=`:
the original's pictures, as with Classic graphics); it changes only what is shown.  Always on
where the game folder lacks the original's pictures, whatever is chosen (the bug fixes stay as
chosen: the original's rules need no pictures).  The default (where `Graphics=` is unset) is
decided in one place, `HD_BY_DEFAULT` in `src/platform/options.c` (mirrored in
`src/web/options.js`).  See [HD-GRAPHICS.md](HD-GRAPHICS.md).

## Big games: up to 21 civilizations

A new single-player game can have 14 or all 21 of the game's civilizations instead of at
most 7: "21 Civilizations" and "14 Civilizations" stand above the original's
choices under Select Level Of Competition. Select Size Of World has one size more, "Huge"
(120x160 squares), which is the one to take: on a normal world 21 civilizations have room for
two or three cities each.

* Each civilization has a colour of its own (the original gives the Romans, the Russians and
  the Celts the same white) on its flags, shields, banners and in the power graph, whose list
  has a square of the colour before each name.
* The world has room for at least 1000 cities and 8000 units; `CitiesLimit=` and `UnitsLimit=`
  (below) raise it further.
* Reports with a line for each civilization scroll (the Foreign Minister) or show the first
  ones: the historians list the best seven, an intelligence report the first eight treaties,
  wars and alliances first.
* A big game's saved games open only in OpenCiv2 (their version number is one the original
  doesn't know). There are no big network or hot-seat games yet, and scenarios
  keep at most seven civilizations.

With at most seven civilizations nothing changes, in the game or in its saved games.

## Rule changes

CIV2UIA's items that change the game's rules, and the limits it took from civ2patch, are off
by default: each is switched on in Settings (Rule changes, Limits) or in the
same `[OpenCiv2]` section of `CIV.INI`, the item by its key `=1`, a limit by its value (`=0` or
no key: the original's). They are off with
`CIV2_CLASSIC=1`, in replays and unit tests, and in network games (as the state fixes of
[BUGS.md](BUGS.md): every player, the original game included, must compute the same game);
they stay on in hot-seat games. The changes for units apply to the human
players' units only: the computer players play by the original rules.

| Key | What |
| --- | --- |
| `WorkerHandover` | When a settler or engineer joins another already doing the same terrain work on its square, the newcomer takes over the work done so far and the first one is freed to go elsewhere. Only one worker keeps the order on each square. |
| `GotoNoZocStop` | A unit on Go To keeps going when it comes next to a foreign unit, instead of stopping (in the original, only caravans and freight do). Zones of control still apply: it stops when one blocks its way or it runs out of moves. A unit sent at an enemy will attack whatever is in its way. |
| `UnitRotation` | When you activate a unit, the other units on its square come next before any elsewhere. After that, the next unit is the one nearest to where you last activated a unit, rather than to where that unit has since moved. |
| `MassMove` | Shift+right click on a square sends the active unit there along with every unit of the same type on its square that can move and has no orders (not fortified, on sentry or working). Each goes as far as it can this turn, as with Go To. |
| `StackSentry` | `U` normally wakes the land units on sentry in a stack. If none is on sentry, `U` instead puts all the stack's land units that have no orders on sentry (on a ship: loads them). |
| `RetirementYear=` | Sets the year the game ends with retirement (1 to 9999; the original is 2020). `RetirementWarningYear=` sets the year of the warning (0 for none; by default 20 years earlier). Each happens on the first turn on or after that year. The game's own messages still say "in 20 years". |
| `PopulationLimit=` | Raises the highest population a civilization can reach, in units of 10,000 people (32000 to 3275800; the original is 32000, which is 320 million). The Hall of Fame still records at most 320 million. |
| `GoldLimit=` | Raises the most gold a treasury can hold (30000 to 1000000; the original is 30000). |
| `MapTilesLimit=` | Raises the largest custom world, as width × height in squares (10000 to 32767; the original is 10000). Each side is still 20 to 250 squares. The dialog's text still says 10,000. |
| `CitiesLimit=` | Raises the number of cities in the whole world (255 to 2000; the original is 255), from the next game begun or loaded on. A saved game with more than 255 cities opens only in OpenCiv2, whatever the setting. |
| `UnitsLimit=` | The same for units (2048 to 16000; the original is 2048). |
