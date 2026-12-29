"""Local play updates. Only the launcher holding the play mutex applies them."""

import ctypes
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

PENDING = "next-launch"
BOOTSTRAP = ("staging.py", "background.py")
SHEET = "play/mod/living/gui/window_character.gui"
RUNTIME = {
    "play/mod/living/gui/envoy_chamber.gui",
    "play/mod/living/gui/envoy_deliberation.gui",
    "play/mod/living/common/scripted_triggers/envoy_features.txt",
}


def running(profile, kernel):
    """Also catch a surviving CK3 process or a launch from another desktop."""
    marker = profile / "game.pid"
    if not marker.exists():
        return False
    pid = marker.read_text().strip()
    if not pid.isdecimal() or not 0 < int(pid) < 2**32:
        return False
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ctypes.get_last_error() == 5  # Access denied
    try:
        size = ctypes.c_ulong(32768)
        path = ctypes.create_unicode_buffer(size.value)
        if not kernel.QueryFullProcessImageNameW(ctypes.c_void_p(handle), 0, path, ctypes.byref(size)):
            return True
        return Path(path.value).name.lower() == "ck3.exe"
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def read(path):
    return path.read_bytes() if path.is_file() else None


def replace(path, data):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def target(home, name):
    # A stage may never write saves, preferences, queues, or runtime panels.
    if (
        name in RUNTIME
        or name in BOOTSTRAP
        or not re.fullmatch(
            r"[a-z_]+\.py|play/mod/(?:living|smarter)(?:\.mod|/(?:[\w-]+/)*[\w-]+\.(?:gui|txt|mod|yml))",
            name,
        )
    ):
        raise ValueError(f"Unexpected update file {name}")
    path = home / name
    if not path.resolve().is_relative_to(home.resolve()):
        raise ValueError(f"Unexpected update path {name}")
    return path


def activate(home):
    pending = home / PENDING
    if not pending.exists():
        return
    changes = []
    for name, (before, after) in json.loads((pending / "changes.json").read_text()).items():
        path = target(home, name)
        current = read(path)
        data = (pending / name).read_bytes() if after else None
        if (after is None and name != SHEET) or digest(data) != after:
            raise ValueError(f"Damaged update file {name}")
        if current == data:
            continue  # Resume safely after interruption.
        if digest(current) != before:
            raise ValueError(f"File changed after staging: {name}")
        changes.append((path, current, data))
    applied = []
    try:
        for path, current, data in changes:
            replace(path, data)
            applied.append((path, current))
        with tempfile.TemporaryDirectory(dir=home) as done:
            pending.rename(Path(done) / "installed")
    except OSError:
        if pending.exists():
            for path, current in reversed(applied):
                replace(path, current)
        raise
