"""Check prerequisites and render CK3 overrides in a temporary folder."""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from deploy import GAME, LAUNCHERS, ROOT, configure


def works(command):
    try:
        result = subprocess.run(
            command, cwd="/mnt/c", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=18, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def main(engine="codex"):
    failures = []

    def check(ok, item, hint):
        print(("OK   " if ok else "FAIL ") + item + ("" if ok else " — " + hint))
        if not ok:
            failures.append(item)

    check(sys.version_info >= (3, 11), "Python 3.11+ in WSL", "Use Ubuntu with Python 3.11 or newer.")
    for exe in ["cmd.exe", "wslpath", "powershell.exe", "python.exe", "pythonw.exe"]:
        check(bool(shutil.which(exe)), exe, "Check WSL interop and the Windows PATH.")
    check(
        works(
            [
                "python.exe",
                "-c",
                "import tkinter,sqlite3,sys; assert sys.version_info >= (3,11); tkinter.Tcl()",
            ]
        ),
        "Windows Python 3.11+, Tk and SQLite",
        "Install Python with Tcl/Tk for Windows.",
    )
    check(
        works(
            [
                "wsl.exe",
                "-d",
                "Ubuntu",
                "--cd",
                "/tmp",
                "--exec",
                "/usr/bin/python3",
                "-I",
                "-c",
                "import sys,tomllib;assert sys.version_info >= (3,11)",
            ]
        ),
        "WSL Ubuntu bridge",
        "Envoy launches Ubuntu by name.",
    )
    if engine == "claude":
        check(
            works(["python.exe", "-I", "-c", "import http.client, ssl; ssl.create_default_context()"]),
            "Windows HTTPS support for Claude",
            "Check your Windows Python SSL installation.",
        )
        print("INFO Claude needs your own Anthropic API key at launch. API usage is billed separately.")
    elif engine == "claude-code":
        check(
            works(
                [
                    "wsl.exe",
                    "-d",
                    "Ubuntu",
                    "--cd",
                    "/tmp",
                    "--exec",
                    "/usr/bin/python3",
                    "-I",
                    str(ROOT / "companion/claude_code.py"),
                    "--check",
                ]
            ),
            "Claude Code plan login in WSL Ubuntu",
            "Install or update Claude Code in Ubuntu. Run claude auth login and select your Claude account.",
        )
    else:
        check(
            works(
                ["wsl.exe", "-d", "Ubuntu", "--cd", "/tmp", "--exec", "/usr/bin/codex", "login", "status"]
            ),
            "Codex login in WSL Ubuntu",
            "Install /usr/bin/codex and sign in with ChatGPT.",
        )
    check(
        (GAME.parent / "binaries/ck3.exe").is_file(),
        "CK3 executable",
        "Set CK3_GAME to the installed game subfolder.",
    )
    if GAME.is_dir() and shutil.which("wslpath"):
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)
                configure(path / "check", path / "no-settings", False)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            check(False, "CK3 templates", str(error))
        else:
            check(True, "CK3 templates and temporary profile", "")
    else:
        check(False, "CK3 templates", "Check CK3_GAME and wslpath.")
    if not failures:
        print("Setup checks passed. No model request was made. Check model access in a hearing.")
    return int(bool(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=LAUNCHERS, default="codex")
    raise SystemExit(main(parser.parse_args().engine))
