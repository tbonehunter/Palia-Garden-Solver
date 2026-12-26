# build_exe.py - Build the Windows executable and a GitHub release zip
"""
Builds the Palia Garden Solver into a standalone Windows program that
players can unzip and run without installing Python.

Run from the repo root, inside a clean virtual environment (see
Docs/Windows_build.md for why):
    py -m venv .venv
    .venv\Scripts\activate
    python -m pip install pyinstaller -r palia_garden_solver/requirements.txt
    python build_exe.py

Output:
    dist/PaliaGardenSolver/                         the program and its files
    dist/Palia Garden Solver x.x.x (Windows).zip    upload this to a GitHub release

Palia only runs on Windows, so only Windows builds are made for players.
Building elsewhere works for testing but is labelled as such.
"""

import platform
import shutil
import subprocess
import sys
from pathlib import Path

# palia_garden_solver uses flat sibling imports (main.py and the spec put
# that folder directly on sys.path), so import version the same way.
sys.path.insert(0, str(Path(__file__).parent / "palia_garden_solver"))

from version import VERSION  # noqa: E402

APP_NAME = "Palia Garden Solver"
EXE_NAME = "PaliaGardenSolver"

# Files from Docs/ copied next to the .exe in the zip.
BUNDLED_DOCS = ["README.md", "Windows_build.md"]


def platform_tag() -> str:
    """'Windows' for real builds; anything else is a test build."""
    return "Windows" if platform.system() == "Windows" else f"{platform.system()} test"


def run_pyinstaller(repo_root: Path, dist_dir: Path, build_dir: Path) -> Path:
    result = subprocess.run(
        [sys.executable, "-m", "PyInstaller", str(repo_root / f"{EXE_NAME}.spec"),
         "--distpath", str(dist_dir), "--workpath", str(build_dir), "--noconfirm"],
        cwd=str(repo_root),
    )
    if result.returncode != 0:
        sys.exit("ERROR: PyInstaller failed. Check the output above.")
    exe_dir = dist_dir / EXE_NAME
    if not exe_dir.is_dir():
        sys.exit(f"ERROR: Expected output folder not found: {exe_dir}")
    return exe_dir


def copy_docs(repo_root: Path, exe_dir: Path) -> None:
    for name in BUNDLED_DOCS:
        src = repo_root / "Docs" / name
        if src.is_file():
            shutil.copy2(src, exe_dir / name)
            print(f"  Copied: {name}")
        else:
            print(f"  WARNING: Docs/{name} not found, skipping.")


def make_zip(dist_dir: Path, tag: str) -> Path:
    base = dist_dir / f"{APP_NAME} {VERSION} ({tag})"
    shutil.make_archive(str(base), "zip", root_dir=str(dist_dir), base_dir=EXE_NAME)
    return Path(f"{base}.zip")  # not with_suffix: the version has dots in it


def main():
    repo_root = Path(__file__).parent
    dist_dir, build_dir = repo_root / "dist", repo_root / "build"
    tag = platform_tag()

    print(f"Building {APP_NAME} v{VERSION} ({tag})...\n")
    if tag != "Windows":
        print("NOTE: not on Windows, so this build is for testing only.\n")

    print("Step 1: Running PyInstaller...")
    exe_dir = run_pyinstaller(repo_root, dist_dir, build_dir)
    print(f"  Built to: {exe_dir}\n")

    print("Step 2: Adding docs...")
    copy_docs(repo_root, exe_dir)
    print()

    print("Step 3: Creating release zip...")
    archive = make_zip(dist_dir, tag)
    print(f"  Created: {archive}")
    print(f"  Size: {archive.stat().st_size / (1024 * 1024):.1f} MB\n")

    print("=" * 50)
    print("Build complete!\n")
    exe = exe_dir / (EXE_NAME + (".exe" if tag == "Windows" else ""))
    print(f"Program:  {exe}")
    print(f"Zip:      {archive}\n")
    print(f"To test:  double-click {exe.name} in {exe_dir}")
    print("To publish: attach the zip to a new release on GitHub.")


if __name__ == "__main__":
    main()
