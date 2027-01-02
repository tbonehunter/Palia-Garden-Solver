# Palia Garden Solver

Designs a starting layout for your Palia garden: every crop watered and
weed-free by its neighbors, the buffs you choose maximized in order, and a
code you paste into the [Palia Garden Planner](https://palia-garden-planner.vercel.app/)
to see the garden and fine-tune it.

## Starting it

1. Unzip the download anywhere, for example your Documents folder.
2. Open the `PaliaGardenSolver` folder and double-click **PaliaGardenSolver.exe**.
3. A small black window opens, then the solver opens in your web browser.

No Python or other installs are needed. The page runs on your own computer
only (address `127.0.0.1`). The only thing it does online by itself is ask
GitHub, about once a day, whether a newer version is out; GitHub sees your IP
address. To turn that off, tick **Don't check for updates** at the bottom of
the page.

To stop it, click **Quit** on the page, or close the black window.

**Windows warning?** Windows SmartScreen may say it "protected your PC"
because the program is new and not code-signed. Click **More info**, then
**Run anyway**.

## Using it

1. **Starting point**: design a new garden, or paste a Garden Planner code
   to check it or rebuild it.
2. **Garden shape**: enter how many 3x3 plots you have and click the grid to
   match how they join. The grid starts as a 3x3 square, usually the best
   shape: the garden's edge gives no buffs, so the most compact shape has the
   fewest tiles that miss out.
3. **Trees and bushes**: how many of each you want.
4. **Buffs**: *Required* buffs (up to two, usually Water Retain and Weed
   Block) are given to every crop. *Ranked* buffs are then maximized in the
   order you number them. Leave out any buff you'll cover with fertilizer on
   every tile; keep a buff ranked if you'll fertilize only the gaps (see
   step 6), since every tile the crops cover saves one fertilizer.
5. **Crops**: tick any you never want, or want at least one of. Then choose
   what to favor when several crops give the same buff:
   - **Gold**: crops that sell best raw.
   - **Preserves**: crops worth the most as preserves.
   - **Seeds**: crops worth the most turned into seeds in the Seed Collector.
   - **Best use**: each crop valued at the best of selling raw, preserving or
     making seeds; the results say which to use for each crop.
   - **Cooking**: at least one of every crop, with onion, potato, rice,
     wheat, tomato and carrot kept as even as the buffs allow. If the garden
     is too small for every crop, the result says which didn't fit.
6. **Planner code settings**: tick **Show fertilizer needed…** and choose a
   fertilizer to have it placed on every crop that doesn't already get its
   buff from a neighbor, for 100% coverage. For example, Harvest Boost goes
   only on crops without Harvest Boost, and a tree or bush needs one. Speedy
   Gro matches no crop buff, so it goes on every crop. Then set your
   Gardening level, tick **I plant star seeds** if you do (together they set
   how many crops come up star quality, which the solver uses to value each
   tile), and the time limit. The default of 120 seconds is plenty;
   most gardens finish well before it.

Click **Design garden**. The progress panel shows which step it's on and the
best score so far. You can click **Stop and use best so far** at any time to
keep the best layout found.

To check an existing garden instead, choose **Start from a Garden Planner
code**, paste the code, and pick **Just check it for gaps**.

## Reading the results

- **The garden**: each tile shows its crop code, colored by the buff it
  gives. Trees and bushes are outlined. A gap between squares marks the
  join between two plots.
- **Fertilizer**: if you asked for it, a small letter in a tile's corner
  marks where it goes, and a line such as "Needs 9 Harvest Boost for 100%
  Harvest Boost" tells you how much to make. It's in the planner code too.
- **Crops**: how many of each crop the layout uses and, with Preserves,
  Seeds or Best use, how to process each one, plus an estimate of the gold
  per day from the single-tile crops.
- **Buff coverage**: for each buff, how many tiles receive it, for example
  "68/81 tiles". Under a buff you asked for, a line such as "5 crops without
  Weed Block (13 tiles)" lists what misses out. The two numbers differ
  because a tree is one crop but nine tiles.
- **Identical crops touching**: only shown when checking a code. Two of the
  same crop side by side don't buff each other.
- **No room for**: only with the Cooking choice, when the garden is too small
  to fit every crop alongside the buffs.
- **Ranking results**: one line per step, in priority order, each marked
  **best possible** (the solver proved nothing better exists) or **best
  found** (the best it found in the time allowed; more time might do
  better).

## Loading the result into the Garden Planner

Click **Open in Garden Planner**. The planner opens in a new tab with your
garden already laid out, fertilizer included.

To load the code by hand instead:

1. Click **Copy planner code**.
2. Open the [Palia Garden Planner](https://palia-garden-planner.vercel.app/).
3. Click **Load**, then **From Clipboard**, then **Paste Code**. If the
   planner's Paste Code button does nothing, click in its code box and press
   **Ctrl+V**.

Then swap crops for others with the same buff to suit your cooking or
profit, as long as no crop ends up touching another of its own kind.

## Problems or ideas

Open an issue at https://github.com/tbonehunter/Palia-Garden-Solver/issues
