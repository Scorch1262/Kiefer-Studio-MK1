# PyInstaller-Bauplan: eine einzelne exe ohne Konsole
import os
import sys

sys.path.insert(0, SPECPATH)
from kieferstudio import APP_NAME, __version__

version = None
if sys.platform == "win32":
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)
    z = tuple(int(x) for x in __version__.split(".")) + (0,)
    version = VSVersionInfo(
        ffi=FixedFileInfo(filevers=z, prodvers=z, mask=0x3F, flags=0, OS=0x40004, fileType=1, subtype=0),
        kids=[StringFileInfo([StringTable("040704B0", [
            StringStruct("FileDescription", "Kiefer-Studio-MK1 – Schädel, Schiene, Kaumuskeln"),
            StringStruct("FileVersion", __version__), StringStruct("ProductName", APP_NAME),
            StringStruct("ProductVersion", __version__), StringStruct("OriginalFilename", APP_NAME + ".exe")])]),
            VarFileInfo([VarStruct("Translation", [0x407, 1200])])])

a = Analysis(
    ["Kiefer-Studio-MK1.py"],
    pathex=[SPECPATH],
    datas=[("assets", "assets"), ("beispiele", "beispiele"), ("LIZENZEN.md", ".")],
    hiddenimports=["kieferstudio.selbsttest"],
    excludes=["tkinter", "matplotlib", "PIL", "trimesh", "skimage", "pytest", "IPython", "networkx", "sklearn"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=APP_NAME, console=False, upx=False,
          icon=os.path.join("assets", "icon.ico") if sys.platform == "win32" else None, version=version)
