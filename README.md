# Palia Garden Solver

Designs a starting layout for your Palia garden: every crop watered and
weed-free by its neighbours, the buffs you rank maximised in order, and a
code to paste into the [Palia Garden Planner](https://palia-garden-planner.vercel.app/)
where you can fine-tune crops for profit.

## Running it

You need Python 3.9 or newer. Install the two libraries it uses once:

    py -m pip install -r palia_garden_solver/requirements.txt

Then, from the `palia_garden_solver` folder:

| Command | What it does |
|---|---|
| `py main.py` | Opens the solver in your web browser (recommended) |
| `py main.py --ask` | Asks the questions in the command window instead |
| `py main.py --help` | Lists the one-line flags for scripted runs |

The browser page is served by a small server on your own computer only
(127.0.0.1); nothing is sent over the internet. Click **Quit** on the page,
or close the command window, to stop it.

## What it can do

- **Design a new garden** from the number of plots and how they join
  (draw it, or let the solver choose the arrangement), the trees and bushes
  you want, and your crop choices.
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
- *Ranked* buffs are maximised in strict order, each scored by the tiles that
  actually receive it (a tree or bush counts all its tiles).
- Within those rules it picks the higher-value crop for each spot, but it
  doesn't optimise profit: swap crops of the same buff in the planner for that.

## Project layout

    palia_garden_solver/
      main.py           entry point: browser page, --ask, or flags
      web_server.py     local Flask server for the page
      cli.py            command-line flags and question mode
      service.py        runs a check or solve; shared by every front end
      model.py          the OR-Tools CP-SAT model
      analysis.py       checks a finished layout against the buff rules
      planner_code.py   reads and writes Garden Planner v0.5 codes
      options.py        the settings for one job and their checks
      geometry.py       plots, tiles and neighbours
      crops.py          crop and fertiliser data (update after game patches)
      errors.py         the shared input-error type
      version.py        the version number
      templates/, static/   the page

Licence: MIT. Nortek LLC.
