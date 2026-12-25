# web_server.py - Local Flask server for the Palia Garden Solver page
"""
Serves the browser page and runs jobs for it. Like the SMAPI Mod Updater,
it listens only on this computer (127.0.0.1), so nothing is exposed to the
network and each player's own computer does the solving.

Routes:
  GET  /                  the page
  GET  /api/meta          crops, buffs and fertilisers for building the form
  POST /api/decode        read a planner code: shape, trees/bushes, settings
  POST /api/check         report on a planner code's layout
  POST /api/solve         start a solve in the background -> {"job": id}
  GET  /api/job/<id>      progress, then the result or an error
  POST /api/job/<id>/stop stop early and keep the best layout so far
  POST /api/quit          stop the server (the page's Quit button)

Solves run in worker threads; the page polls /api/job/<id> about once a
second. Results come from service.result_to_dict.
"""
from __future__ import annotations

import os
import sys
import threading
import time
import uuid
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from crops import BIG_KEYS, BUFF_NAMES, BUFFS, CROPS, FERTILISERS, SINGLE_KEYS
from errors import InputError
from options import options_from_dict
from planner_code import decode, level_in
from service import check, result_to_dict, solve
from version import VERSION

DEFAULT_PORT = 5318  # the updater uses 5317

# Finished jobs are forgotten after this long, so memory stays small.
JOB_KEEP_SECONDS = 3600


def _bundle_dir() -> Path:
    """Folder holding templates/ and static/, also inside a PyInstaller build."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


class Job:
    """One solve running (or finished) in a worker thread."""

    def __init__(self, options):
        self.id = uuid.uuid4().hex[:12]
        self.options = options
        self.stop = threading.Event()
        self.progress = None
        self.result = None
        self.error = None
        self.started = time.time()
        self.finished = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        try:
            self.result = result_to_dict(solve(self.options, self._on_progress, self.stop))
        except InputError as e:
            self.error = str(e)
        except Exception as e:  # keep the page informed rather than hanging
            self.error = f"Unexpected error: {e}"
        finally:
            self.finished = time.time()

    def _on_progress(self, info):
        self.progress = info

    def to_dict(self):
        state = "running" if self.finished is None else ("error" if self.error else "done")
        end = self.finished or time.time()
        return {"state": state, "progress": self.progress, "error": self.error,
                "result": self.result, "elapsed": round(end - self.started, 1),
                "time_limit": self.options.time}


class JobStore:
    """Thread-safe list of jobs by id, pruning old finished ones."""

    def __init__(self):
        self._jobs, self._lock = {}, threading.Lock()

    def add(self, job):
        with self._lock:
            now = time.time()
            for jid in [j for j, v in self._jobs.items()
                        if v.finished and now - v.finished > JOB_KEEP_SECONDS]:
                del self._jobs[jid]
            self._jobs[job.id] = job
        job.thread.start()
        return job

    def get(self, job_id):
        with self._lock:
            return self._jobs.get(job_id)


def _meta():
    def crop(k):
        c = CROPS[k]
        return {"key": k, "name": c.name, "buff": c.buff, "size": c.size,
                "has_code": bool(c.code)}
    return {"version": VERSION,
            "singles": [crop(k) for k in SINGLE_KEYS],
            "bigs": [crop(k) for k in BIG_KEYS],
            "buffs": [{"key": b, "name": BUFF_NAMES[b]} for b in BUFFS],
            "fertilisers": [{"key": k, "name": v} for k, v in FERTILISERS.items()]}


def _decode_summary(code):
    """What the page needs to pre-fill its form from a planner code."""
    garden, layout = decode(code)
    cand = set(garden.candidates)
    shape = "/".join("".join("#" if (r, c) in cand else "." for c in range(garden.cols))
                     for r in range(garden.rows))
    counts = {}
    for k, _ in layout.big:
        counts[k] = counts.get(k, 0) + 1
    return {"shape": shape, "plots": len(cand), "big": counts,
            "fert": layout.fert, "level": level_in(layout.suffix)}


def create_app() -> Flask:
    base = _bundle_dir()
    app = Flask(__name__, template_folder=str(base / "templates"),
                static_folder=str(base / "static"))
    jobs = JobStore()

    @app.errorhandler(InputError)
    def _input_error(e):
        return jsonify({"error": str(e)}), 400

    @app.route("/")
    def index():
        return render_template("index.html", version=VERSION)

    @app.route("/api/meta")
    def api_meta():
        return jsonify(_meta())

    @app.route("/api/decode", methods=["POST"])
    def api_decode():
        return jsonify(_decode_summary((request.get_json() or {}).get("code", "")))

    @app.route("/api/check", methods=["POST"])
    def api_check():
        data = dict(request.get_json() or {}, mode="check")
        return jsonify(result_to_dict(check(options_from_dict(data))))

    @app.route("/api/solve", methods=["POST"])
    def api_solve():
        options = options_from_dict(request.get_json() or {})
        if options.check:
            raise InputError("Use Check for checking a code.")
        return jsonify({"job": jobs.add(Job(options)).id})

    @app.route("/api/job/<job_id>")
    def api_job(job_id):
        job = jobs.get(job_id)
        if job is None:
            return jsonify({"error": "That job is no longer known."}), 404
        return jsonify(job.to_dict())

    @app.route("/api/job/<job_id>/stop", methods=["POST"])
    def api_job_stop(job_id):
        job = jobs.get(job_id)
        if job is not None:
            job.stop.set()
        return jsonify({"ok": True})

    @app.route("/api/quit", methods=["POST"])
    def api_quit():
        # Reply first, then exit, so the page can show a goodbye message.
        threading.Timer(0.3, lambda: os._exit(0)).start()
        return jsonify({"ok": True})

    return app
