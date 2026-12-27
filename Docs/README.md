# Palia Garden Solver

Designs a starting layout for your Palia garden: every crop watered and
weed-free by its neighbours, the buffs you choose maximised in order, and a
code you paste into the [Palia Garden Planner](https://palia-garden-planner.vercel.app/)
to see the garden and fine-tune it.

## Starting it

1. Unzip the download anywhere, for example your Documents folder.
2. Open the `PaliaGardenSolver` folder and double-click **PaliaGardenSolver.exe**.
3. A small black window opens, then the solver opens in your web browser.

No Python or other installs are needed. The page runs on your own computer
only (address `127.0.0.1`); nothing is sent over the internet.

To stop it, click **Quit** on the page, or close the black window.

**Windows warning?** Windows SmartScreen may say it "protected your PC"
because the program is new and not code-signed. Click **More info**, then
**Run anyway**.

## Using it

1. **Starting point**: design a new garden, or paste a Garden Planner code
   to check it or rebuild it.
2. **Garden shape**: enter how many 3x3 plots you have and click the grid to
   match how they join, or let the solver choose.
3. **Trees and bushes**: how many of each you want.
4. **Buffs**: *Required* buffs (up to two, usually Water Retain and Weed
   Block) are given to every crop. *Ranked* buffs are then maximised in the
   order you number them. Leave out any buff you cover with fertilizer.
5. **Crops**: tick any you never want, or want at least one of. Then choose
   what to favor when several crops give the same buff:
   - **Gold**: crops that sell best raw.
   - **Preserves**: crops worth the most as preserves.
   - **Cooking**: at least one of every crop, with onion, potato, rice,
     wheat, tomato and carrot kept as even as the buffs allow. If the garden
     is too small for every crop, the result says which didn't fit.
6. **Planner code settings**: fertilizer, your Gardening level, and the time
   limit. 60 seconds suits most PCs; on an older or slower one, try 120.

Click **Design garden**. You can click **Stop and use best so far** at any
time to keep the best layout found.

## Loading the result into the Garden Planner

1. Click **Copy planner code**.
2. Open the [Palia Garden Planner](https://palia-garden-planner.vercel.app/).
3. Click **Load**, then **From Clipboard**, then **Paste Code**. If the
   planner's Paste Code button does nothing, click in its code box and press
   **Ctrl+V**.

Then swap crops for others with the same buff to suit your cooking or
profit, as long as no crop ends up touching another of its own kind.

## Problems or ideas

Open an issue at https://github.com/tbonehunter/Palia-Garden-Solver/issues
