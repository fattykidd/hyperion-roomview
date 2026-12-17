# PyInstaller recipe for the stand-alone program: one file, with the web page inside it.
# Build from the repository's root:  uv run --with pyinstaller pyinstaller packaging/hyperion-roomview.spec

from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata

root = Path(SPECPATH).parent  # noqa: F821 - SPECPATH is set by PyInstaller

analysis = Analysis(  # noqa: F821
    [str(root / "packaging" / "launcher.py")],
    pathex=[str(root / "src")],
    datas=[(str(root / "src" / "hyperion_roomview" / "web"), "hyperion_roomview/web")]
    + copy_metadata("hyperion-roomview"),  # so the program knows its version
)
pyz = PYZ(analysis.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="hyperion-roomview",
    console=True,  # the window shows what it's doing; closing it stops the room view
    upx=False,  # compressed programs are flagged by virus scanners more often
)
