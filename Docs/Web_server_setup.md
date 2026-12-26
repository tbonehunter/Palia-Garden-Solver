# Running the Palia Garden Solver on a web server

The same page as the PC version, served from a website with PHP instead of
Flask. `web_php/api.php` answers the page and runs the solver
(`palia_garden_solver/web_api.py`) with the server's Python. Solves run in
the background, one at a time, capped at 40 seconds.

These steps match an ICDSoft account (`/home/nortek`), with the solver in
`private/` and the page in a password-protected subdomain folder
(`www/mods`). Adjust the paths for another host in the settings at the top
of `api.php`.

## Layout on the server

    /home/nortek/private/
      gsvenv/                    Python virtual environment with OR-Tools
      Palia-Garden-Solver/       this repository (git clone)
      gs_jobs/                   solve jobs; created automatically
    /home/nortek/www/mods/       the page: index.html, app.js, style.css, api.php

Only `www/mods` is reachable from the web. Everything in `private` is not.

## One-time setup (over SSH)

1. Make the virtual environment and install OR-Tools. `--copies` is needed
   on this host:

       python3 -m venv --copies ~/private/gsvenv
       ~/private/gsvenv/bin/python -m pip install ortools

2. Clone the repository:

       cd ~/private
       git clone https://github.com/tbonehunter/Palia-Garden-Solver.git

3. Password-protect the subdomain folder (`www/mods`) in the control panel.
   Protect the whole folder, not only the page: `api.php` starts solves.

4. Put the page in place:

       ~/private/gsvenv/bin/python ~/private/Palia-Garden-Solver/web_php/deploy.py /home/nortek/www/mods

5. Open the subdomain in a browser, log in, and run a solve.

## Updating after a new version

    cd ~/private/Palia-Garden-Solver
    git pull
    ~/private/gsvenv/bin/python web_php/deploy.py /home/nortek/www/mods

`deploy.py` builds the page's `index.html` from the same template as the PC
version and never touches `.htaccess` (the password protection).

## Settings

At the top of `api.php`:

| Setting | Default | Meaning |
|---|---|---|
| `PYTHON` | `/home/nortek/private/gsvenv/bin/python` | the venv's Python |
| `SOLVER_DIR` | `.../Palia-Garden-Solver/palia_garden_solver` | where `web_api.py` is |
| `JOBS_DIR` | `/home/nortek/private/gs_jobs` | job folders, outside the website |
| `MAX_TIME` | `40` | longest solve allowed, in seconds |
| `MAX_RUNNING` | `1` | solves allowed at once |
| `JOB_KEEP_SECONDS` | `3600` | finished jobs are deleted after this |

To change them without editing `api.php` (so `deploy.py` doesn't overwrite
your changes), create `config.local.php` in `www/mods` with the values you
want, for example:

    <?php
    define('MAX_TIME', 60);

## If something goes wrong

- **"Could not create the jobs folder"**: create it by hand with
  `mkdir ~/private/gs_jobs`. If it still fails, PHP may be limited to the
  website folder (`open_basedir`); check with a test page containing
  `<?php echo ini_get('open_basedir');`. If that lists only `www`, point
  `JOBS_DIR` at a folder inside `www/mods` in `config.local.php`. That
  folder is still covered by the password.
- **"The solver gave no answer"**: the message includes the end of Python's
  error output. Most often the `PYTHON` or `SOLVER_DIR` path is wrong.
- **"The solver stopped unexpectedly"**: the host ended the process, most
  likely a CPU-time limit. Lower `MAX_TIME`.
- **Each job's log**: `~/private/gs_jobs/<job>/log.txt` (kept for an hour).
