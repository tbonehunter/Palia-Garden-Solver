# PaliaGardenSolver.spec - PyInstaller build specification (Windows)
#
# Run from the repo root:
#   py -m PyInstaller PaliaGardenSolver.spec
#
# Or use the build script, which also adds the docs and makes the zip:
#   py build_exe.py

import os
import sys

from PyInstaller.utils.hooks import collect_all

block_cipher = None

# The palia_garden_solver folder must be on the path so PyInstaller can
# resolve its flat sibling imports (web_server, service, model, ...).
pkg_dir = os.path.join(os.getcwd(), 'palia_garden_solver')

# templates/ and static/ are the browser page and its assets, bundled as
# data files so web_server.py finds them at runtime via sys._MEIPASS.
datas = [
    (os.path.join(pkg_dir, 'templates'), 'templates'),
    (os.path.join(pkg_dir, 'static'), 'static'),
]

# OR-Tools ships compiled solver libraries that PyInstaller can't find by
# following imports; without collect_all the .exe starts but the first
# solve fails.
ortools_datas, ortools_binaries, ortools_hidden = collect_all('ortools')
datas += ortools_datas

# Optional icon: drop a multi-size .ico at assets/icon.ico to use it.
icon_path = os.path.join(os.getcwd(), 'assets', 'icon.ico')
icon = icon_path if os.path.isfile(icon_path) else None

a = Analysis(
    ['palia_garden_solver/main.py'],
    pathex=[pkg_dir],
    binaries=ortools_binaries,
    datas=datas,
    hiddenimports=[
        'web_server', 'cli', 'service', 'model', 'analysis', 'options',
        'planner_code', 'geometry', 'crops', 'errors', 'version',
        'flask',
    ] + ortools_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Libraries that may be installed alongside but the solver never uses.
    # pandas (needed by OR-Tools) has optional extras that PyInstaller would
    # bundle if they happen to be installed; none are used here.
    excludes=['tkinter', 'matplotlib', 'scipy', 'IPython', 'PIL', 'pytest',
              'numba', 'llvmlite', 'pyarrow', 'cryptography', 'lxml', 'yaml',
              'python_calamine', 'openpyxl', 'xlsxwriter', 'sqlalchemy', 'bs4',
              'html5lib', 'tables', 'numexpr', 'bottleneck', 'fsspec', 'chardet',
              'numpy.tests', 'pandas.tests'],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PaliaGardenSolver',
    icon=icon,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX is off: compressing OR-Tools' large DLLs can break them and
    # tends to trigger antivirus false positives.
    upx=False,
    # A visible console window doubles as the "stop the app" control for
    # anyone who closes the browser tab without clicking Quit.
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='PaliaGardenSolver',
)
