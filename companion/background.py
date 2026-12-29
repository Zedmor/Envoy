"""Launch Envoy with normal game settings. Keep lab tests muted and in the background."""

import argparse
import ctypes as ct
import os
import subprocess
import sys
import time
from ctypes import wintypes as wt
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "support"))
lab = "-nosound" in sys.argv[1:]
native_play = not lab or os.getenv("ENVOY_LAB_COUNCIL") == "1"
profile = HERE / ("lab" if lab else "play")
if native_play:
    # Only one game can safely write this profile's log and command queue.
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = wt.HANDLE
    mutex = kernel.CreateMutexW(None, False, "Local\\CK3EnvoyPlay" if not lab else "Local\\CK3EnvoyLab")
    if ct.get_last_error() == 183:
        raise SystemExit(0)
    if not mutex:
        raise ct.WinError(ct.get_last_error())
    if not lab:
        from staging import activate, running

        try:
            if running(profile, kernel):
                raise SystemExit(0)
            activate(HERE)
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            user_message = f"Envoy could not apply the update. CK3 has not started.\n{exc}\nRun the installer with CK3 closed."
            ct.windll.user32.MessageBoxW(None, user_message, "Envoy", 0x10)
            raise SystemExit(1)

# Resolve providers only after applying any queued companion changes.
from launch import ENGINES, companion_environment

parser = argparse.ArgumentParser(allow_abbrev=False, add_help=False)
parser.add_argument("--engine", choices=ENGINES, default="codex")
parser.add_argument("--launcher", action="store_true")
parser.add_argument("--stories", action="store_true")
parser.add_argument("exe")
args, options = parser.parse_known_args()
exe = args.exe
wide = lab and os.getenv("ENVOY_TEST_WIDE") == "1"
mute_marker = HERE / "lab-muted-ck3"
adjust_audio = "-nographics" not in options and (lab or mute_marker.exists())
if adjust_audio:
    from pycaw.pycaw import AudioUtilities
if native_play:
    from app import russian_settings
    from bridge import write_run
    from native import EMPTY, NO_HEARING, hearing_target, target

    ru = (profile / "pdx_settings.txt").is_file() and russian_settings(profile)
    from features import configure_stories, select_options

    if args.launcher:
        selection = select_options(ru)
        if not selection:
            raise SystemExit(0)
        args.engine, args.stories = selection
    child_env = companion_environment(args.engine, ru)
    configure_stories(profile, args.stories)
    write_run(profile / "run/envoy_research.txt", "save_scope_as = envoy_idle\n")
    write_run(profile / "run/envoy_post.txt", "save_scope_as = envoy_idle\n")
    write_run(profile / "run/envoy_inbox.txt", "save_scope_as = envoy_idle\n")
    write_run(profile / "run/envoy_reply.txt", 'debug_log = "ENVOY|IDLE"\n')
    write_run(target(profile), EMPTY)
    write_run(hearing_target(profile), NO_HEARING)
    log = profile / "logs/debug.log"
    modified = log.stat().st_mtime_ns if log.exists() else 0
else:
    os.environ.pop("ANTHROPIC_API_KEY", None)

user = ct.windll.user32
user.SetProcessDPIAware()
monitors = []
monitor_callback = ct.WINFUNCTYPE(wt.BOOL, wt.HANDLE, wt.HDC, ct.POINTER(wt.RECT), wt.LPARAM)


@monitor_callback
def monitor(handle, dc, rect, data):
    r = rect.contents
    if r.left != 0 or r.top != 0:
        monitors.append((r.left, r.top, r.right, r.bottom))
    return True


user.EnumDisplayMonitors(None, None, monitor, 0)
startup = subprocess.STARTUPINFO()
startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
startup.wShowWindow = 7 if lab else 1  # SW_SHOWMINNOACTIVE or SW_SHOWNORMAL
game = subprocess.Popen(
    [exe, *options],
    cwd=Path(exe).parent,
    startupinfo=startup,
    creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS if lab else 0,
)
if lab:
    print("Lab PID", game.pid, flush=True)
if native_play:
    (profile / "game.pid").write_text(str(game.pid))
companion = None
restarts = 0
window_callback = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
placed = set()


@window_callback
def arrange(hwnd, _):
    pid = wt.DWORD()
    user.GetWindowThreadProcessId(hwnd, ct.byref(pid))
    if pid.value != game.pid or not user.IsWindowVisible(hwnd):
        return True
    title = ct.create_unicode_buffer(256)
    user.GetWindowTextW(hwnd, title, 256)
    if not title.value.startswith("Crusader Kings III"):
        return True
    if not monitors:
        user.ShowWindowAsync(hwnd, 7)
        placed.add(hwnd)
        return True
    x, y, right, bottom = max(monitors, key=lambda m: m[2] - m[0])
    rect = wt.RECT()
    user.GetWindowRect(hwnd, ct.byref(rect))
    if wide and hwnd in placed:
        return True
    if (
        hwnd not in placed
        or rect.left < x
        or rect.right > right
        or rect.top < y
        or rect.bottom > bottom
        or rect.right - rect.left > 1650
    ):
        if hwnd not in placed:
            user.ShowWindowAsync(hwnd, 4)
        user.SetWindowPos(hwnd, 1, x + 32, y + 42, 5136 if wide else 1456, 1486 if wide else 856, 0x4010)
        if hwnd not in placed:
            print("Background monitor", x, y, flush=True)
        placed.add(hwnd)
    return True


while game.poll() is None:
    if native_play and companion is None and log.exists() and log.stat().st_mtime_ns != modified:
        companion = subprocess.Popen(
            [
                str(Path(sys.executable).with_name("pythonw.exe")),
                str(HERE / "native.py"),
                "--engine",
                args.engine,
                "--pid",
                str(game.pid),
                *(["--lab"] if lab else []),
            ],
            cwd=HERE,
            env=child_env,
        )
    if lab:
        user.EnumWindows(arrange, 0)
    if adjust_audio:
        for audio in AudioUtilities.GetAllSessions():
            if audio.ProcessId == game.pid:
                # Windows remembers the mute bit across CK3 sessions. Undo only
                # mutes initiated by our lab, leaving user-selected mutes alone.
                volume = audio.SimpleAudioVolume
                if lab and not volume.GetMute():
                    mute_marker.touch()
                volume.SetMute(int(lab), None)
                adjust_audio = bool(volume.GetMute()) != lab
                if lab:
                    print("Lab audio muted", not adjust_audio, flush=True)
                elif not adjust_audio:
                    mute_marker.unlink(missing_ok=True)
                break
    if native_play and companion and companion.poll() is not None and restarts < 2:
        restarts += 1
        companion = None
    time.sleep(0.5 if placed or not lab else 0.1)
if native_play:
    (profile / "game.pid").unlink(missing_ok=True)
