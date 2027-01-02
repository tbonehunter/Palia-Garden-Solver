# Palia Garden Solver

Designs a starting layout for your Palia garden: every crop watered and
weed-free by its neighbors, the buffs you rank maximized in order, and a
result that opens in the [Palia Garden Planner](https://palia-garden-planner.vercel.app/)
where you can fine-tune crops for profit, preserves or cooking.

## Getting it

**Players:** download the latest `Palia Garden Solver ... (Windows).zip` from
[Releases](https://github.com/tbonehunter/Palia-Garden-Solver/releases),
unzip it and double-click `PaliaGardenSolver.exe`. No Python needed. See
[Docs/README.md](Docs/README.md) for how to use it.

**From source:** you need Python 3.10 or newer. Install the libraries once:

    py -m pip install -r palia_garden_solver/requirements.txt

Then, from the `palia_garden_solver` folder:

| Command | What it does |
|---|---|
| `py main.py` | Opens the solver in your web browser (recommended) |
| `py main.py --ask` | Asks the questions in the command window instead |
| `py main.py --help` | Lists the one-line flags for scripted runs |

The browser page is served by a small server on your own computer only
(127.0.0.1). The page also asks GitHub whether a newer release is out; tick
**Don't check for updates**, or set `PALIA_NO_UPDATE_CHECK=1`, to turn that
off. Click **Quit** on the page, or close the command window, to stop it.

**Building the Windows release:** see [Docs/Windows_build.md](Docs/Windows_build.md).

**On a web server:** the same page can run on a host with PHP and Python,
with no Flask. Solves run one at a time with a time cap (40 seconds by
default, changeable with `MAX_TIME` in `config.local.php`) to protect the
hosting account; see
[Docs/Web_server_setup.md](Docs/Web_server_setup.md).

## What it can do

- **Design a new garden** from the shape of your plots (draw how they join;
  the command line's `--plots` uses the most compact shape), the trees and
  bushes you want, and your crop choices.
- **Check a planner code** for crops missing water or weed protection and
  for identical crops touching.
- **Rebuild a planner code**, keeping its trees and bushes in place or
  letting them move.
- **Stop early**: the page's *Stop and use best so far* button (or Ctrl+C on
  the command line) ends a long search and keeps the best layout found.

## How it decides

- A crop buffs the four tiles beside it (not diagonally), never a crop of
  its own species, and the garden edge buffs nothing.
- Trees (3x3) need three givers of a buff around them; bushes (2x2) need two.
  Trees and bushes may sit across the joins between plots.
- No two identical single-tile crops touch, since they would waste a buff.
- *Required* buffs (up to two) are given to every crop, or no layout is made.
- *Ranked* buffs are maximized in strict order, each scored by the tiles that
  actually receive it (a tree or bush counts all its tiles).
- Among crops that give the same buffs, the *crop choice* decides: **Gold**
  (best raw value), **Preserves** (best jarred value), **Seeds** (best value
  through the Seed Collector), **Best use** (each crop at its best of the
  three), or **Cooking** (every crop at least once, then onion, potato, rice,
  wheat, tomato and carrot balanced).
- Crop values follow the Garden Planner's harvest math: Harvest Boost adds
  half the base yield, and star chance comes from the gardening level, star
  seeds and Quality Boost. Each tile is valued by the buffs its crop actually
  receives, so the most valuable crops go where the boosts are. It's a starting point: swap crops of the same buff in the
  planner to fine-tune.
- Time goes mostly to your top priorities: earlier steps get a larger share,
  tie-breaks a few seconds, and time a step doesn't need rolls forward.
- Each result line says whether it's the **best possible** (proven) or the
  **best found** in the time allowed. See
  [Docs/README.md](Docs/README.md#reading-the-results) for the rest of the
  result.

## Project layout

    build_exe.py            builds the Windows program and release zip
    PaliaGardenSolver.spec  PyInstaller settings
    Docs/                   player guide, build guide, web server setup
    web_php/                api.php and deploy.py for the web server version
      web_notice.html       editable text shown near the bottom of the web version only
    assets/                 icon.ico goes here
    palia_garden_solver/
      main.py           entry point: browser page, --ask, or flags
      web_server.py     local Flask server for the page
      web_api.py        JSON doorway used by web_php/api.php (no Flask)
      cli.py            command-line flags and question mode
      service.py        runs a check or solve; shared by every front end
      model.py          the OR-Tools CP-SAT model
      analysis.py       checks a finished layout against the buff rules
      planner_code.py   reads and writes Garden Planner v0.5 codes
      options.py        the settings for one job and their checks
      geometry.py       plots, tiles and neighbors
      crops.py          crop and fertilizer data (update after game patches)
      errors.py         the shared input-error type
      version.py        the version number
      templates/, static/   the page
      templates/topnotice.html  editable text shown at the top of both versions
      templates/notice.html editable text shown at the bottom of both versions

License: MIT. Nortek LLC.
