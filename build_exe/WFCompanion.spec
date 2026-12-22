# -*- mode: python ; coding: utf-8 -*-
# Сборка: pyinstaller build_exe/WFCompanion.spec   (запускать из корня проекта)
import os

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))  # корень проекта, как бы ни запускали сборку

hidden = (
    collect_submodules("pystray")
    + ["PIL._tkinter_finder", "keyboard", "mss", "mss.windows"]
)

a = Analysis(
    [os.path.join(ROOT, "build_exe", "wfc_exe.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(os.path.join(ROOT, "wfc", "data"), "wfc/data"), (os.path.join(ROOT, "icons", "README.txt"), "icons")],
    hiddenimports=hidden,
    excludes=["pytest", "matplotlib", "scipy", "pandas", "IPython", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WFCompanion",
    console=False,
    icon=os.path.join(ROOT, "wfc", "data", "cephalon.ico"),
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="WFCompanion", upx=False)
