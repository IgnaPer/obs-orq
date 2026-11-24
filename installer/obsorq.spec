# PyInstaller (onedir): Obs.Orq.exe (ventana) + orqobs.exe (consola) comparten una carpeta.
#   python -m PyInstaller installer/obsorq.spec --noconfirm --distpath build/dist --workpath build/work
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).parent
datas, binaries, hiddenimports = [], [], []
for pkg in ("webview", "clr_loader", "pythonnet", "textual", "rich"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
datas += [(str(root / "src" / "orqobs" / "web"), "orqobs/web")]
datas += [(str(root / "assets" / "orqobs.ico"), "assets")]
hiddenimports += ["orqobs.gui", "orqobs.tui", "orqobs.bridge", "orqobs.singleton"]
icon = str(root / "assets" / "orqobs.ico")
kw = dict(pathex=[str(root / "src")], datas=datas, binaries=binaries, hiddenimports=hiddenimports,
          excludes=["tkinter", "pytest"])

a_gui = Analysis([str(root / "installer" / "entry_gui.py")], **kw)
a_cli = Analysis([str(root / "installer" / "entry_cli.py")], **kw)
pyz_gui = PYZ(a_gui.pure)
pyz_cli = PYZ(a_cli.pure)
exe_gui = EXE(pyz_gui, a_gui.scripts, [], exclude_binaries=True, name="Obs.Orq", console=False, icon=icon)
exe_cli = EXE(pyz_cli, a_cli.scripts, [], exclude_binaries=True, name="orqobs", console=True, icon=icon)
coll = COLLECT(exe_gui, a_gui.binaries, a_gui.datas, exe_cli, a_cli.binaries, a_cli.datas,
               name="Obs.Orq")
