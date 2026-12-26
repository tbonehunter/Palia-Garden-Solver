# Building the Palia Garden Solver on Windows

For developers. Players only need the release zip (see README.md).

## One-time setup

1. Install Python 3.10 or newer from python.org (tick "Add python.exe to PATH").
2. From the repo root, make a clean virtual environment just for building and
   install only what the solver needs:

       py -m venv .venv
       .venv\Scripts\activate
       python -m pip install pyinstaller -r palia_garden_solver/requirements.txt

   Building in a clean environment matters: PyInstaller bundles any optional
   pandas extras it finds installed (numba, lxml and so on), which nearly
   doubled the zip in testing. `.venv/` is already in `.gitignore`.

## Build

From the repo root, with the virtual environment active
(`.venv\Scripts\activate`):

    python build_exe.py

This makes:

- `dist/PaliaGardenSolver/`: the program; test it by double-clicking
  `PaliaGardenSolver.exe`
- `dist/Palia Garden Solver <version> (Windows).zip`: attach this to a
  GitHub release

The version number comes from `palia_garden_solver/version.py`.

## Icon

Put a multi-size icon at `assets/icon.ico` (16 to 256 pixels) and rebuild;
the spec uses it automatically.

## Notes

- OR-Tools' compiled libraries are collected by `collect_all('ortools')`
  in the spec. If a build starts but fails on the first solve, check that
  line first.
- UPX compression is off on purpose: it can break OR-Tools' DLLs and
  triggers antivirus false positives.
- The release zip doesn't belong in git. `dist/` is ignored; upload the zip
  to GitHub Releases instead.
