"""Windows entry point shipped as Install Envoy.py in the Steam download."""

import argparse
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GAME_DIR = Path("common/Crusader Kings III/game")
GUIDE = "https://github.com/Zedmor/Envoy/blob/main/docs/INSTALL.md"


def game_at(item, configured=None):
    """Steam stores an item's files under steamapps/workshop/content/appid/itemid."""
    if configured:
        return Path(configured)
    for path in item.parents:
        if path.name.lower() == "steamapps":
            return path / GAME_DIR
    return None


def valid_game(game):
    return bool(game and game.is_dir() and (game.parent / "binaries/ck3.exe").is_file())


@contextmanager
def between_sessions(home):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel.CreateMutexW(None, False, "Local\\CK3EnvoyPlay")
    exists = ctypes.get_last_error() == 183
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        from companion import staging

        if exists or staging.running(home / "play", kernel):
            raise RuntimeError("Close Envoy and CK3, then run setup again.")
        yield
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def install(deploy, home, settings, pythonw):
    """Build away from the subscription. Update game files only in Envoy's profile."""
    if not pythonw.is_file():
        raise RuntimeError("Install Windows Python with pythonw.exe and Tcl/Tk.")
    if not valid_game(deploy.GAME):
        raise RuntimeError("Select the game folder inside the Crusader Kings III installation.")
    if home.exists() and not (home / "background.py").is_file():
        raise RuntimeError(f"Incomplete installation. Back up and rename {home}, then try again.")
    exe = deploy.windows_path(deploy.GAME.parent / "binaries/ck3.exe")
    with tempfile.TemporaryDirectory(dir=home.parent) as tmp:
        build = Path(tmp) / "Envoy"
        build.mkdir()
        deploy.write_launchers(
            build, str(pythonw), exe, deploy.game_options(home / "play", False), installed_home=home
        )
        if home.exists():
            # Stage excludes saves, history, game settings and the live reply files.
            deploy.stage(home)
            deploy.staging.activate(home)
            for cmd in build.glob("*.cmd"):
                deploy.staging.replace(home / cmd.name, cmd.read_bytes())
        else:
            deploy.configure(build / "play", settings, False, installed_path=home / "play")
            deploy.measure_font(build)
            for src in (deploy.ROOT / "companion").glob("*.py"):
                shutil.copyfile(src, build / src.name)
            build.rename(home)
    return home / "Envoy Launcher.cmd"


def shortcut(launcher):
    """Leave any shortcut the player already made alone."""
    command = """
    $w = New-Object -ComObject WScript.Shell
    $path = Join-Path ($w.SpecialFolders.Item('Desktop')) 'Envoy Launcher.lnk'
    if (!(Test-Path -LiteralPath $path)) {
        $s = $w.CreateShortcut($path)
        $s.TargetPath = $env:ENVOY_LAUNCHER
        $s.WorkingDirectory = Split-Path -LiteralPath $env:ENVOY_LAUNCHER
        $s.Save()
    }
    """
    subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "$ErrorActionPreference='Stop';" + command,
        ],
        env={**os.environ, "ENVOY_LAUNCHER": str(launcher)},
        check=True,
        timeout=20,
    )


def main(check=False):
    if os.name != "nt" or sys.version_info < (3, 11):
        raise RuntimeError("Open this file with Windows Python 3.11 or later.")
    import sqlite3
    import tkinter as tk
    from tkinter import filedialog, messagebox

    tk.Tcl()
    sqlite3.connect(":memory:").close()
    source = ROOT / "source"
    if not (source / "deploy.py").is_file():
        raise RuntimeError("Open Install Envoy.py in the complete Steam download. Keep source beside it.")
    sys.path.insert(0, str(source))
    import deploy

    game = game_at(ROOT, os.getenv("CK3_GAME"))
    if not valid_game(game) and not check:
        chosen = filedialog.askdirectory(title="Choose Crusader Kings III • game folder")
        if not chosen:
            return
        game = Path(chosen)
    if not valid_game(game):
        raise RuntimeError("CK3 not found. Set CK3_GAME to the game's game folder.")
    deploy.GAME = game
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    if check:
        with tempfile.TemporaryDirectory() as tmp:
            test = Path(tmp)
            launcher = install(deploy, test / "profile", test / "empty", pythonw)
            if not launcher.is_file():
                raise RuntimeError("The test launcher was not created.")
        print(f"Envoy {deploy.VERSION} passed the Windows profile build. AI login was not tested.")
        return
    home = Path(os.environ["LOCALAPPDATA"]) / "CK3Envoy"
    action = "Update" if home.exists() else "Install"
    if not messagebox.askokcancel(
        "Envoy for Crusader Kings III",
        f"{action} Envoy {deploy.VERSION} in a separate profile?\n\n{home}\n\n"
        "Close CK3 first. Back up your Envoy saves before updating.\n\n"
        "Chat needs Codex or Claude Code in Ubuntu (WSL), or a separately billed Claude API key. "
        "Your provider receives game details and conversations when you play. "
        "Setup sends no messages.\n\nAn Envoy Launcher shortcut will be added to your desktop.",
    ):
        return
    with between_sessions(home):
        launcher = install(
            deploy, home, Path.home() / "Documents/Paradox Interactive/Crusader Kings III", pythonw
        )
    try:
        shortcut(launcher)
    except (OSError, subprocess.SubprocessError):
        messagebox.showwarning("Envoy", f"Shortcut unavailable. Open the launcher directly at\n{launcher}")
    if messagebox.askyesno(
        "Envoy is ready",
        "Open the launcher now? Keep Steam running. Choose your AI provider, then start a fresh "
        "single-player campaign. Pause and press F4 to find Envoy.\n\n" + str(launcher),
    ):
        os.startfile(launcher)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Build only a temporary test profile.")
    args = parser.parse_args()
    try:
        main(args.check)
    except Exception as exc:
        if args.check or os.name != "nt":
            raise
        ctypes.windll.user32.MessageBoxW(None, f"{exc}\n\nSetup guide\n{GUIDE}", "Envoy setup", 0x10)
        raise SystemExit(1)
