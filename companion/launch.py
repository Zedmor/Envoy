"""Keep provider credentials out of the game, launch scripts and command line."""

import os

from claude_api import KEY
from stream import ENGINES


def ask_key(ru):
    from tkinter import simpledialog

    prompt = (
        "API Anthropic оплачивается отдельно. Реплики, сведения об игре и связанная история\n"
        "бесед, включая прежние сеансы, будут переданы Claude.\n\n"
        "Ключ API Anthropic только для этого сеанса"
        if ru
        else "Anthropic bills API usage separately. Claude receives dialogue, game facts and\n"
        "relevant history, including earlier sessions.\n\nAnthropic API key for this session"
    )
    return simpledialog.askstring("Envoy · Claude Sonnet 5.6", prompt, show="*", parent=None)


def companion_environment(engine, ru=False):
    """Return the child's environment. Never forward the key to CK3 or Codex."""
    if engine not in ENGINES:
        raise ValueError("Unknown dialogue engine.")
    key = os.environ.pop(KEY, "").strip()
    env = os.environ.copy()
    if engine == "claude":
        if not key:
            key = (ask_key(ru) or "").strip()
        if not key:
            raise SystemExit(0)
        env[KEY] = key
    elif engine == "claude-code":
        import claude_code

        error = claude_code.preflight()
        if error:
            from tkinter import messagebox

            messagebox.showerror("Envoy", error[int(ru)])
            raise SystemExit(1)
    return env
