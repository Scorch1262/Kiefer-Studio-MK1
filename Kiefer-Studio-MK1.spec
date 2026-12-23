# PyInstaller-Bauplan: unter Windows eine einzelne exe ohne Konsole, auf dem Mac eine .app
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
            StringStruct("FileVersion", __version__), StringStruct("LegalCopyright", "© 2026 Scorch1262 · GPL 3"), StringStruct("ProductName", APP_NAME),
            StringStruct("ProductVersion", __version__), StringStruct("OriginalFilename", APP_NAME + ".exe")])]),
            VarFileInfo([VarStruct("Translation", [0x407, 1200])])])

a = Analysis(
    ["Kiefer-Studio-MK1.py"],
    pathex=[SPECPATH],
    datas=[("assets", "assets"), ("beispiele", "beispiele"), ("LIZENZEN.md", "."), ("LICENSE", "."),
           ("lizenzen", "lizenzen")],
    hiddenimports=["kieferstudio.selbsttest"],
    excludes=["tkinter", "matplotlib", "PIL", "trimesh", "skimage", "pytest", "IPython", "networkx", "sklearn"],
)
pyz = PYZ(a.pure)
if sys.platform == "darwin":
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=APP_NAME, console=False, upx=False)
    ordner = COLLECT(exe, a.binaries, a.datas, name=APP_NAME, upx=False)
    app = BUNDLE(ordner, name=APP_NAME + ".app", icon=os.path.join("assets", "icon.icns"), version=__version__,
                 bundle_identifier="de.kieferstudio.mk1",
                 info_plist={"CFBundleDisplayName": APP_NAME, "CFBundleShortVersionString": __version__,
                             "CFBundleVersion": __version__, "NSHighResolutionCapable": True,
                             "LSMinimumSystemVersion": "14.0", "NSHumanReadableCopyright": "© 2026 Scorch1262 · GPL 3", "LSApplicationCategoryType": "public.app-category.medical"})
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=APP_NAME, console=False, upx=False,
              icon=os.path.join("assets", "icon.ico") if sys.platform == "win32" else None, version=version)
