# Using the Garden Solver tool

**Starting point:** Click "Design a new garden" or "Start from an existing Garden Planner code".

## Start from an existing Garden Planner code

When you click this option, a text box will appear. Paste a Garden Planner code into this box, and select one of the 3 options:

- **Just check it for gaps** (just gives you an analysis of your garden.)
- **Rebuild, keeping trees and bushes where they are** (optimizes your garden while keeping multi-tile crops in their current location.)
- **Rebuild, with trees and bushes free to move** (optimizes your garden with the optimal locations of multi-tile crops.)

## Design a new garden

Your next step is the desired garden shape: enter how many 3x3 plots you have and click the grid to match how they join. The grid starts as a 3x3 square, which is usually the best shape: the garden's edge gives no buffs, so the most compact shape has the fewest tiles that miss out. Each 3x3 plot consumes 1 tile on the grid. The grid allows placement of 9 plots in a line but does not allow space between a single-line placement - if you've got your plots separated, you can put the isolated plots anywhere on the 9x9 grid that doesn't touch another plot.

Once your garden shape is selected, proceed to your desired/required garden crops.

- **Trees and bushes:** how many of each you want (bearing in mind if you select more than the garden layout allows, it won't work.)
- **Buffs:** Required buffs (up to two, usually Water Retain and Weed Block) are given to every crop. Ranked buffs are then maximized in the order you number them. Leave out any buff you'll cover with fertilizer on every tile; keep a buff ranked if you'll fertilize only the gaps (see Planner Code settings below), since every tile the crops cover saves one fertilizer.
- **Crops:** tick any you never want, or want at least one of. Then choose what to favor when several crops give the same buff:
  - **Gold:** crops that sell best raw.
  - **Preserves:** crops worth the most as preserves.
  - **Seeds:** crops worth the most turned into seeds in the Seed Collector.
  - **Best use:** each crop valued at the best of selling raw, preserving or making seeds. The results show which to use for each crop, and the planner code tells the Garden Planner to process them that way.
  - **Cooking:** at least one of every crop, with onion, potato, rice, wheat, tomato and carrot kept as even as the buffs allow. If the garden is too small for every crop, the result says which didn't fit.

**Planner code settings:** If you want to know which tiles will need fertilizer to achieve 100% coverage of a particular buff, tick Show fertilizer needed… and choose a fertilizer to have it placed on every crop that doesn't already get its buff from a neighbor, for 100% coverage. For example, Harvest Boost goes only on crops without Harvest Boost buff, and a tree or bush needs one. Speedy Gro matches no crop buff, so it goes on every crop.

> **NOTE:** Palia allows only one fertilizer per crop. If you have 100% buff for Water and Weed, and 94% buff for Harvest Boost, you could put Quality Up fertilizer on all tiles that don't have that, and Harvest Boost fertilizer on all tiles that don't have that. This tool allows ONLY ONE fertilizer to be selected to show 100% buff coverage. If you choose to use multiple fertilizer types, you can place those in the Garden Planner tool.

**Set your Gardening level** and tick **I plant star seeds** if you do. Together they set how many crops come up star quality: 25%, plus 25% with star seeds, plus 2% per level, plus 50% on tiles with Quality Boost. With star seeds, level 25 and above gives 100% star produce. The solver uses this to value each crop, so it puts the most valuable crops on the tiles that get Harvest Boost and Quality Boost, and the Garden Planner uses it for its own figures. Left blank, the level counts as 0, as in the Garden Planner.

**Set the time limit** (how long you want Garden Solver to work.) If you're installing this on your computer using the download, the default of 120 seconds is plenty. Most gardens finish well before 30 seconds, and the rest of the time is spent combing through multiple iterations of increasingly futile layout options.

On a web-hosted version the longest time allowed is shown under the time limit box. The code sets it to 40 seconds, but if you host it on a shared server, or otherwise want to conserve web resources, you can set a lower (or higher) number, 10 or more, by putting a file named `config.local.php` beside `api.php` with this code:

```php
<?php
define('MAX_TIME', [set seconds here]);
```

**Click Design garden.** The progress panel shows which step it's on and the best score so far. You can click **Stop and use best so far** at any time to keep the best layout found.

## Reading the results

- **The garden:** each tile shows its crop code, colored by the buff it gives. Trees and bushes are outlined. A gap between squares marks the join between two plots.
- **Fertilizer:** if you asked for it, a small letter in a tile's corner marks where it goes, and a line such as "Needs 9 Harvest Boost for 100% Harvest Boost" tells you how much to make. It's written into the Garden Planner code output, so will show up when you load the code.
- **Crops:** how many of each crop the layout uses and, with Preserves, Seeds or Best use, how to process each one. Under the list is an estimate of the gold per day from the single-tile crops, counting the buffs each tile actually gets.
- **Buff coverage:** for each buff, how many tiles receive it, for example "68/81 tiles". Under a buff you asked for, a line such as "5 crops without Weed Block (13 tiles)" lists what misses out. The two numbers differ because a tree is one crop but nine tiles.
- **Identical crops touching:** only shown when checking a code. Two of the same crop side by side don't buff each other.
- **No room for:** only with the Cooking choice, when the garden is too small to fit every crop alongside the buffs.
- **Ranking results:** one line per step, in priority order, each marked best possible (the solver proved nothing better exists) or best found (the best it found in the time allowed; more time might do better).

## Loading the result into the Garden Planner

Click **Open in Garden Planner**. The planner opens in a new tab with your garden already laid out, fertilizer included.

To load the code by hand instead:

1. Click **Copy planner code**.
2. Open the Palia Garden Planner.
3. Click **Load**, then **From Clipboard**, then **Paste Code**. If the planner's Paste Code button does nothing, click in its code box and press Ctrl+V.

Then swap crops for others with the same buff to suit your cooking or profit, as long as no crop ends up touching another of its own kind.

## Checking for updates

When you open the page, the version on your own PC asks GitHub whether a newer version has been released. If there is one, a banner at the top gives you a link to download it. Nothing is downloaded or installed for you, and it asks at most about once a day. GitHub sees your IP address, as with any web page you visit.

To turn this off, tick **Don't check for updates** at the bottom of the page. If you run from source, you can also set the environment variable `PALIA_NO_UPDATE_CHECK` to 1 before starting the program.
