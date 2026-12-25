# main.py - Palia Garden Solver entry point
"""
Palia Garden Solver
Designs starting layouts for the Palia Garden Planner: every crop watered
and weed-free by its neighbours, ranked buffs maximised, and a planner code
to paste in and fine-tune.

  py main.py             open the page in your browser (default)
  py main.py --ask       answer questions in this window instead
  py main.py --help      one-line command-line flags for scripted runs

Like the SMAPI Mod Updater, the page is served by a small local server on
this computer only. Close this window, or click Quit on the page, to stop.
"""
from __future__ import annotations

import socket
import sys
import threading
import time
import webbrowser


def _find_open_port(preferred: int) -> int:
    """Return the first free port starting at `preferred`, scanning a small range."""
    for port in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return preferred  # Let Flask raise its own error if even this is taken.


def run_web():
    """Start the local server, open the page, and block until it stops."""
    from web_server import DEFAULT_PORT, create_app

    app = create_app()
    port = _find_open_port(DEFAULT_PORT)
    url = f"http://127.0.0.1:{port}"
    server = threading.Thread(
        target=lambda: app.run(host="127.0.0.1", port=port, threaded=True,
                               use_reloader=False, debug=False),
        daemon=True)
    server.start()
    time.sleep(0.5)  # let the server start listening before opening the browser

    print(f"Palia Garden Solver running at {url}")
    print("Close this window (or click Quit on the page) to stop it.")
    if not webbrowser.open(url, new=2):
        print(f"Couldn't open a browser automatically. Open {url} yourself.")
    try:
        while server.is_alive():
            server.join(timeout=1)
    except KeyboardInterrupt:
        pass


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        run_web()
        return 0
    from cli import main_cli
    ask = argv == ["--ask"]
    return main_cli([] if ask else argv, ask)


if __name__ == "__main__":
    sys.exit(main())
