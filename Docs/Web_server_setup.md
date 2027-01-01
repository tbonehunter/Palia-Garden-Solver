# Running the Palia Garden Solver on a web server

The same page as the PC version, served from a website with PHP instead of
Flask. `web_php/api.php` answers the page and runs the solver
(`palia_garden_solver/web_api.py`) with the server's Python. Solves run in
the background, one at a time, capped at 40 seconds; other visitors wait
in a line, and a daily CPU budget keeps the site under the host's limit.

These steps were written for an ICDSoft account, with the solver in
`private/` and the page in a subdomain folder. In the commands, replace
`/home/youraccount` with your account's home folder and
`/home/pathtoyourfolder/` with the web folder the page is served from. The
paths built into `api.php` are the author's, so set your own (see Settings).

## Layout on the server

    /home/youraccount/private/
      gsvenv/                    Python virtual environment with OR-Tools
      Palia-Garden-Solver/       this repository (git clone)
      gs_jobs/                   solve jobs and daily usage; created automatically
    /home/pathtoyourfolder/      the page: index.html, app.js, style.css, api.php,
                                 meta.json, .htaccess, config.local.php (yours)

Only the web folder is reachable from the web. Everything in `private` is not.

## One-time setup (over SSH)

1. Make the virtual environment and install OR-Tools. `--copies` is needed
   on this host:

       python3 -m venv --copies ~/private/gsvenv
       ~/private/gsvenv/bin/python -m pip install ortools

2. Clone the repository:

       cd ~/private
       git clone https://github.com/tbonehunter/Palia-Garden-Solver.git

3. Optional, while testing: password-protect the subdomain folder
   in the control panel. Protect the whole folder, not only
   the page: `api.php` starts solves.

4. Create `config.local.php` with your paths (see Settings), then put the
   page in place:

       ~/private/gsvenv/bin/python ~/private/Palia-Garden-Solver/web_php/deploy.py /home/pathtoyourfolder/

5. Open the subdomain in a browser and run a solve.

## Updating after a new version

    cd ~/private/Palia-Garden-Solver
    git pull
    ~/private/gsvenv/bin/python web_php/deploy.py /home/pathtoyourfolder/

`deploy.py` builds `index.html` from the same template as the PC version,
copies the page's files, saves the form data as `meta.json` (so loading the
page doesn't start Python), and writes its security headers into
`.htaccess`. Run it with the venv's Python: it needs OR-Tools to build
`meta.json`.

In `.htaccess` it only replaces the lines between
`# BEGIN Palia Garden Solver` and `# END Palia Garden Solver`. Password
protection or anything else in the file stays as it is. To change the
headers, edit `HTACCESS_BLOCK` in `deploy.py` rather than the file.

## Settings

At the top of `api.php`:

| Setting | Default | Meaning |
|---|---|---|
| `PYTHON` | `/home/youraccount/private/gsvenv/bin/python` | the venv's Python |
| `SOLVER_DIR` | `.../Palia-Garden-Solver/palia_garden_solver` | where `web_api.py` is |
| `JOBS_DIR` | `/home/youraccount/private/gs_jobs` | job folders and usage files, outside the website |
| `MAX_TIME` | `40` | longest solve allowed, in seconds |
| `MAX_RUNNING` | `1` | solves allowed at once |
| `QUEUE_LIMIT` | `50` | places in the waiting line |
| `ONE_PER_VISITOR` | `true` | each visitor (by address) may hold one place, waiting or running |
| `DAILY_CPU_MINUTES` | `95` | no new solves start once today's CPU use reaches this |
| `JOB_KEEP_SECONDS` | `3600` | finished jobs are deleted after this |

To change them without editing `api.php` (so `deploy.py` doesn't overwrite
your changes), create `config.local.php` in the web folder with the values
you want, for example:

    <?php
    define('PYTHON', '/home/youraccount/private/gsvenv/bin/python');
    define('SOLVER_DIR', '/home/youraccount/private/Palia-Garden-Solver/palia_garden_solver');
    define('JOBS_DIR', '/home/youraccount/private/gs_jobs');
    define('MAX_TIME', 15);
    define('DAILY_CPU_MINUTES', 90);

Define each setting only once: PHP keeps the first value and ignores a
second `define` of the same name.

## How the load is limited

- **The waiting line.** When a solve is running, new ones wait their turn.
  The page shows the visitor's place and a rough wait, and starts the solve
  automatically. Each waiting page checks in about once a second; a place
  is released if its page stops checking in for 20 seconds (closed tab), or
  when the visitor presses "Leave the line". When the line is full, new
  visitors are asked to try again later or use the Windows version.
- **The daily CPU budget.** Every run of `web_api.py`, quick checks
  included, adds a line to `gs_jobs/usage-YYYYMMDD.txt`: time, command, and
  the CPU seconds it really used. Once the day's total reaches
  `DAILY_CPU_MINUTES`, new solves are refused and anyone still waiting is
  told to come back tomorrow or download the PC version. The page shows
  "Today's capacity used" beside the time limit. The day follows the
  server's clock. Usage files older than 30 days are removed.

  To see today's total over SSH:

      awk '{s+=$3} END {print s/60 " CPU-minutes"}' ~/private/gs_jobs/usage-$(date +%Y%m%d).txt

- **Visitors** are told apart by a one-way hash of their address; the
  address itself isn't stored. People sharing one address (a household,
  some phone networks) share one place in line.

## Security headers

The `.htaccess` section from `deploy.py` tells browsers not to guess file
types, not to show the page inside other sites, to send no referrer to
other sites, and to run only this site's own scripts (Content Security
Policy). `api.php` also sends `nosniff` and `no-store` on its replies.
Check the result with https://securityheaders.com or
https://developer.mozilla.org/en-US/observatory.

## If something goes wrong

- **"Could not create the jobs folder"**: create it by hand with
  `mkdir ~/private/gs_jobs`. If it still fails, PHP may be limited to the
  website folder (`open_basedir`); check with a test page containing
  `<?php echo ini_get('open_basedir');`. If that lists only `www`, point
  `JOBS_DIR` at a folder inside the web folder in `config.local.php`, and add
  an `.htaccess` containing `Require all denied` in that folder so visitors
  can't read the job files.
- **"The solver gave no answer"**: the message includes the end of Python's
  error output. Most often the `PYTHON` or `SOLVER_DIR` path is wrong.
- **"The solver stopped unexpectedly"**: the host ended the process, most
  likely a CPU-time limit. Lower `MAX_TIME`.
- **The page looks broken after an update**: press Ctrl+F5. If the browser's
  console mentions a Content Security Policy, a change added an inline
  script or a file from another site; move it into `app.js` or this site.
- **Each job's log**: `~/private/gs_jobs/<job>/log.txt` (kept for an hour).
