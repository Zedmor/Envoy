"""Opt-in local Claude Code. Sign-in stays inside the player's unmodified CLI."""

import base64
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

# Only standard library imports above. WSL runs this file with Python -I.
LOGIN = (
    "Open Ubuntu and run claude auth login. Choose your Claude account, then reopen Envoy.",
    "Откройте Ubuntu и выполните claude auth login. Выберите учётную запись Claude и снова запустите Envoy.",
)
UNAVAILABLE = (
    "Check Claude Code in Ubuntu. Install or update the CLI and run claude auth login.",
    "Проверьте Claude Code в Ubuntu. Установите или обновите программу и выполните claude auth login.",
)
AUTH_FLAGS = ["--safe-mode", "--restricted", "--strict-mcp-config"]
ROUTING = (
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_CUSTOM_HEADERS",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
)
CONFLICT = (
    "Claude Code has a custom provider or key in Ubuntu. Check your settings or use the separate API launcher.",
    "В Ubuntu для Claude Code задан другой провайдер или ключ. Проверьте настройки или запустите версию с API.",
)
ERRORS = {1: LOGIN, 3: CONFLICT}


def executable():
    # WSL --exec does not source the user's interactive shell profile.
    local = Path.home() / ".local/bin/claude"
    if local.is_file() and os.access(local, os.X_OK):
        return str(local)
    return shutil.which("claude", path="/usr/local/bin:/usr/bin:/bin")


def check_login(cli):
    if not cli:
        return 2
    if any(os.getenv(name) for name in ROUTING):
        return 3
    try:
        result = subprocess.run(
            [cli, *AUTH_FLAGS, "auth", "status", "--json"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=12,
            check=False,
        )
        info = json.loads(result.stdout)
        if not isinstance(info, dict):
            return 2
        if result.returncode != 0 or info.get("loggedIn") is not True:
            return 1
        return 0 if info.get("authMethod") == "claude.ai" and info.get("apiProvider") == "firstParty" else 3
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return 2


def command(cli, schema):
    return [
        cli,
        *AUTH_FLAGS,
        "--print",
        "--verbose",
        "--model",
        "sonnet",
        "--effort",
        "low",
        "--tools",
        "",
        "--no-chrome",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--permission-mode",
        "dontAsk",
        "--permission-prompts",
        "none",
        "--output-format",
        "stream-json",
        "--include-partial-messages",
        "--max-turns",
        "2",
        "--system-prompt",
        "Write historical game dialogue. Answer using StructuredOutput in schema field order. Use no external tools.",
        "--json-schema",
        schema,
    ]


def main(args):
    os.chdir("/tmp")
    cli = executable()
    status = check_login(cli)
    if status or args == ["--check"]:
        return status
    if len(args) != 2 or args[0] != "--run":
        return 2
    # Avoid Windows argument quoting changes to the JSON schema. Dialogue only travels via stdin.
    schema = base64.urlsafe_b64decode(args[1]).decode("utf-8")
    print("READY", flush=True)
    os.execv(cli, command(cli, schema))


def bridge_args(*args):
    path = Path(__file__).resolve()
    file = str(path)
    prefix = []
    if os.name == "nt":
        file = "/mnt/" + path.drive[0].lower() + path.as_posix()[2:]
        prefix = ["wsl.exe", "-d", "Ubuntu", "--cd", "/tmp", "--exec"]
    return [*prefix, "/usr/bin/python3", "-I", file, *args]


def preflight():
    try:
        result = subprocess.run(
            bridge_args("--check"),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    except (OSError, subprocess.TimeoutExpired):
        return UNAVAILABLE
    return ERRORS.get(result.returncode, UNAVAILABLE) if result.returncode else None


def exchange(output, shape, progress):
    """Only StructuredOutput arguments can preview speech. Commit the final validated object."""
    from claude_api import ClaudeError, matches_structure

    session = None
    index = None
    body = ""
    remaining = 4 * 1024 * 1024
    while True:
        raw = output.readline(remaining + 1)
        remaining -= len(raw)
        if remaining < 0 or not raw:
            raise ClaudeError()
        item = json.loads(raw)
        kind = item["type"]
        if kind == "system" and item.get("subtype") == "init":
            if (
                session
                or not item.get("session_id")
                or not item.get("model", "").startswith("claude-sonnet-")
                or item.get("tools") != ["StructuredOutput"]
                or item.get("mcp_servers")
            ):
                raise ClaudeError()
            session = item["session_id"]
        elif kind in ("stream_event", "result"):
            if not session or item.get("session_id") != session or item.get("parent_tool_use_id"):
                raise ClaudeError()
            if kind == "result":
                answer = item.get("structured_output")
                if (
                    item.get("subtype") != "success"
                    or item.get("is_error") is not False
                    or not matches_structure(answer, shape)
                    or len(json.dumps(answer, ensure_ascii=False)) > 65536
                ):
                    raise ClaudeError()
                return answer
            event = item["event"]
            if event["type"] == "content_block_start":
                block = event["content_block"]
                if block["type"] == "tool_use":
                    if block["name"] != "StructuredOutput":
                        raise ClaudeError()
                    index, body = event["index"], ""
                    progress("")
            elif event["type"] in ("content_block_stop", "message_stop", "message_start"):
                index = None
            elif event["type"] == "content_block_delta" and index is not None:
                delta = event["delta"]
                if event["index"] == index and delta["type"] == "input_json_delta":
                    body += delta["partial_json"]
                    if len(body) > 65536:
                        raise ClaudeError()
                    progress(body)


def request(prompt, shape, preview):
    from claude_api import ClaudeError

    schema = base64.urlsafe_b64encode(json.dumps(shape, separators=(",", ":")).encode()).decode("ascii")
    try:
        with subprocess.Popen(
            bridge_args("--run", schema),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        ) as proc:
            preview.abort = proc.kill
            watchdog = threading.Timer(125, preview.cancel)
            watchdog.start()
            try:
                if preview.cancelled:
                    raise ClaudeError()
                if proc.stdout.readline(32).strip() != b"READY":
                    raise ClaudeError(*ERRORS.get(proc.wait(timeout=2), UNAVAILABLE))
                if preview.cancelled:
                    raise ClaudeError()
                proc.stdin.write(prompt.encode("utf-8"))
                proc.stdin.close()
                answer = exchange(proc.stdout, shape, preview.update)
                if proc.wait(timeout=10):
                    raise ClaudeError()
                return answer
            finally:
                watchdog.cancel()
                preview.abort = None
                if proc.poll() is None:
                    proc.kill()
    except (
        OSError,
        subprocess.TimeoutExpired,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
    ):
        raise ClaudeError() from None


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
