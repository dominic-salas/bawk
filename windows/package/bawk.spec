# Makes the folder dist/Bawk with everything in it. Run by build.ps1.
import re
from pathlib import Path

root = Path(SPECPATH).parent
version = re.search(r'VERSION = "([\d.]+)"', (root / "bawk/__init__.py").read_text())[1]
numbers = tuple(int(n) for n in f"{version}.0".split("."))
about = Path(workpath) / "version.txt"
about.write_text(
    f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3F, flags=0, OS=0x40004),
  kids=[
    StringFileInfo([StringTable("040904B0", [
      StringStruct("CompanyName", "Dominic Salas"),
      StringStruct("FileDescription", "Bawk"),
      StringStruct("FileVersion", "{version}"),
      StringStruct("LegalCopyright", "Copyright (c) 2026 Dominic Salas. MIT licence."),
      StringStruct("ProductName", "Bawk"),
      StringStruct("ProductVersion", "{version}")])]),
    VarFileInfo([VarStruct("Translation", [1033, 1200])])])"""
)

parts = Analysis(
    [str(root / "start.py")],
    pathex=[str(root)],
    datas=[(str(root / "bawk" / name), f"bawk/{name}") for name in ("data", "fonts", "ui")]
    + [(str(root / "bawk/bawk.ico"), "bawk")],
    hiddenimports=["comtypes.stream"],
    excludes=["tkinter", "matplotlib", "scipy", "PIL.ImageQt", "PyQt5", "PyQt6", "gi", "pytest"],
)
code = PYZ(parts.pure)


def program(name):
    return EXE(
        code,
        parts.scripts,
        exclude_binaries=True,
        name=name,
        console=False,
        upx=False,
        icon=str(root / "bawk/bawk.ico"),
        version=str(about),
    )


# The second one is for the Store's package, where the start with Windows takes no arguments.
COLLECT(program("Bawk"), program("BawkBackground"), parts.binaries, parts.datas, name="Bawk", upx=False)
