# web_api.py - JSON doorway for running the solver behind a PHP web page
"""
Lets a PHP page (web_php/api.php) use the solver without Flask. PHP passes
requests as JSON and reads JSON back; long solves run as background jobs
that report through files in a job folder.

  python web_api.py meta              print crops/buffs/fertilisers as JSON
  python web_api.py decode   < req    read a planner code     {"code": ...}
  python web_api.py check    < req    check a planner code    (page's form JSON)
  python web_api.py run JOB_DIR       solve JOB_DIR/request.json in the foreground

A job folder holds, as the solve goes on:
  request.json   written by PHP before starting the job
  progress.json  latest progress (replaced atomically on each better layout)
  stop           created by PHP to stop early; the best layout so far is kept
  result.json    the finished result, or
  error.json     {"error": message} if no layout could be produced

Every reply is JSON on stdout. Bad input gives {"error": message}; the exit
code is 0 for answers (including input errors) and 1 for crashes.

If the environment variable GS_USAGE_FILE names a file, each run appends one
line to it: the time, the command, and the CPU seconds the run used. api.php
adds these up to keep the web version inside its daily CPU budget.
"""
from __future__ import annotations

import fcntl
import json
import os
import resource
import sys
import threading
import time
from pathlib import Path

from errors import InputError
from options import options_from_dict
from service import check, decode_summary, meta_dict, result_to_dict, solve

STOP_POLL_SECONDS = 0.5


def cpu_seconds_used() -> float:
    """CPU time this process has used so far, all threads, user + system."""
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_utime + usage.ru_stime


def record_usage(command: str) -> None:
    """Append this run's CPU time to the usage file, if PHP asked for one."""
    path = os.environ.get("GS_USAGE_FILE")
    if not path:
        return
    line = f"{int(time.time())} {command} {cpu_seconds_used():.2f}\n"
    with open(path, "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)  # several runs may finish at once
        f.write(line)
        fcntl.flock(f, fcntl.LOCK_UN)


def write_json_atomic(path: Path, data) -> None:
    """Write JSON so a reader never sees a half-written file."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def read_request_stdin() -> dict:
    text = sys.stdin.read()
    try:
        data = json.loads(text) if text.strip() else {}
    except json.JSONDecodeError:
        raise InputError("The request wasn't valid JSON.") from None
    if not isinstance(data, dict):
        raise InputError("The request must be a JSON object.")
    return data


def watch_for_stop(job_dir: Path, stop: threading.Event, done: threading.Event) -> None:
    """Set `stop` once PHP creates the job's stop file."""
    marker = job_dir / "stop"
    while not done.wait(STOP_POLL_SECONDS):
        if marker.exists():
            stop.set()
            return


def close_inherited_handles() -> None:
    """Close file handles the web server may have passed down (its client
    connection, for example). Holding one open can keep the request that
    started this job from finishing until the solve does."""
    try:
        limit = min(os.sysconf("SC_OPEN_MAX"), 4096)
    except (ValueError, OSError):
        limit = 1024
    os.closerange(3, limit)


def run_job(job_dir: Path) -> None:
    """Solve the job folder's request, reporting progress and the result."""
    stop, done = threading.Event(), threading.Event()
    watcher = threading.Thread(target=watch_for_stop, args=(job_dir, stop, done), daemon=True)
    watcher.start()
    try:
        request = json.loads((job_dir / "request.json").read_text(encoding="utf-8"))
        options = options_from_dict(request)
        if options.check:
            raise InputError("Use Check for checking a code.")
        result = solve(options,
                       lambda info: write_json_atomic(job_dir / "progress.json", info),
                       stop)
        write_json_atomic(job_dir / "result.json", result_to_dict(result))
    except InputError as e:
        write_json_atomic(job_dir / "error.json", {"error": str(e)})
    except Exception as e:  # report rather than leave the page waiting forever
        write_json_atomic(job_dir / "error.json", {"error": f"Unexpected error: {e}"})
        raise
    finally:
        done.set()


def answer(command: str, args: list) -> dict:
    """Handle a quick request and return the reply."""
    if command == "meta":
        return meta_dict()
    if command == "decode":
        return decode_summary(read_request_stdin().get("code", ""))
    if command == "check":
        data = dict(read_request_stdin(), mode="check")
        return result_to_dict(check(options_from_dict(data)))
    raise InputError(f"Unknown command '{command}'.")


def main(argv) -> int:
    if not argv:
        print(__doc__)
        return 1
    command, args = argv[0], argv[1:]
    if command == "run":
        if len(args) != 1 or not Path(args[0]).is_dir():
            print(json.dumps({"error": "run needs an existing job folder."}))
            return 1
        close_inherited_handles()
        try:
            run_job(Path(args[0]))
        finally:
            record_usage("solve")
        return 0
    try:
        reply = answer(command, args)
    except InputError as e:
        reply = {"error": str(e)}
    print(json.dumps(reply))
    record_usage(command)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
