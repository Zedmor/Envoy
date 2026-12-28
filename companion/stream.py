"""Select one dialogue provider for this session. Preview only in-character text."""

import json
import os
import re
import subprocess
import threading
from pathlib import Path

MODEL = "gpt-6.3-astra"
ENGINE_LABELS = {
    "codex": "Codex · Astra 6.3",
    "claude": "Claude Sonnet 5.6",
    "claude-code": "Claude Code · Sonnet",
}
ENGINES = tuple(ENGINE_LABELS)


# Only render dialogue in the known schemas. Never preview a vote, a
# reaction, a tool call or auxiliary model output. Decode escapes incrementally.
_SPOKEN = re.compile(r'\s*\{\s*"role"\s*:\s*"(\w+)"\s*,\s*"speech"\s*:\s*"')
_BALLOT = re.compile(
    r'\s*"(\w+)"\s*:\s*\{\s*"vote"\s*:\s*"(?:aye|nay|abstain|[1-8])"\s*,\s*"reason"\s*:\s*"'
)
_GUEST = re.compile(r'\s*"(magnate[123])"\s*:\s*\{\s*"speech"\s*:\s*"')
_VOTING = re.compile(r'"\s*\}\s*\}\s*,\s*"ballots"\s*:\s*\{')
_HEADER = re.compile(r'\s*\{\s*"(lines|ballots|counsel)"\s*:\s*([\[{])')
_FRAGMENT = re.compile(r'(?:[^"\\]|\\(?:["\\/bfnrt]|u[\da-fA-F]{4}))*')
_SEPARATOR = re.compile(r'"\s*\}\s*,')


def dialogue(raw, members):
    head = _HEADER.match(raw)
    if not head:
        return []
    pos = head.end()
    pattern = {"lines": _SPOKEN, "counsel": _GUEST, "ballots": _BALLOT}[head[1]]
    result = []
    limit = min(8, len(members) * 2) if pattern == _SPOKEN else len(members)
    for _ in range(limit):
        speaker = pattern.match(raw, pos)
        if not speaker or speaker[1] not in members:
            break
        part = _FRAGMENT.match(raw, speaker.end())
        try:
            text = json.loads('"' + part[0] + '"')
        except ValueError:
            break
        result.append((speaker[1], text[:1500]))
        if pattern == _GUEST and (voting := _VOTING.match(raw, part.end())):
            pattern = _BALLOT
            pos = voting.end()
            continue
        comma = _SEPARATOR.match(raw, part.end())
        if not comma:
            break
        pos = comma.end()
    return result


class Preview:
    def __init__(self, court, room, engine="codex"):
        if engine not in ENGINES:
            raise ValueError("Unknown dialogue engine.")
        self.engine = engine
        self.identity = (court.campaign, court.ticket, court.player_id, room)
        self.members = court.members(room)
        self.latest = ""
        self.abort = None
        self.cancelled = False
        self.activity = ""
        self.tools = None

    def __call__(self, prompt, shape):
        if self.cancelled:
            raise RuntimeError("The audience ended.")
        if self.engine == "claude":
            import claude_api

            result = claude_api.request(prompt, shape, self)
        elif self.engine == "claude-code":
            import claude_code

            result = claude_code.request(prompt, shape, self)
        else:
            result = request(prompt, shape, self.update, self)
        if self.cancelled:
            raise RuntimeError("The audience ended.")
        return result

    def cancel(self):
        self.cancelled = True
        abort = self.abort
        if abort:
            abort()

    def update(self, raw):
        # Only the worker writes this reference. The UI reads one immutable
        # snapshot per refresh, so a slow game never has a backlog of tokens.
        self.latest = raw

    def read(self, court, room):
        if self.cancelled or (court.campaign, court.ticket, court.player_id, room) != self.identity:
            return []
        return dialogue(self.latest, self.members)


def run_server():
    """WSL entry point. Detect local MCP names without forwarding config to Windows."""
    import tomllib

    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    config = home / "config.toml"
    servers = tomllib.loads(config.read_text()).get("mcp_servers", {}) if config.exists() else {}
    cmd = ["/usr/bin/codex", "app-server", "--stdio", "--forced-login-method", "chatgpt"]
    for name in (
        "shell_tool",
        "shell_snapshot",
        "apps",
        "plugins",
        "multi_agent",
        "multi_agent_v2",
        "memories",
        "code_mode",
    ):
        cmd.extend(["--disable", name])
    for key in servers:
        if not re.fullmatch("[A-Za-z0-9_-]+", key):
            raise ValueError("Unsupported local server name")
        cmd.extend(["-c", f"mcp_servers.{key}.enabled=false"])
    cmd += [
        "-c",
        'web_search="disabled"',
        "-c",
        'approval_policy="never"',
        "-c",
        'sandbox_mode="read-only"',
    ]
    for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "ANTHROPIC_API_KEY"):
        os.environ.pop(name, None)
    os.chdir("/tmp")
    os.execv(cmd[0], cmd)


def request(prompt, shape, progress, preview=None):
    windows = os.name == "nt"
    path = Path(__file__).resolve()
    file = ("/mnt/" + path.drive[0].lower() + path.as_posix()[2:]) if windows else str(path)
    prefix = ["wsl.exe", "-d", "Ubuntu", "--cd", "/tmp", "--exec"] if windows else []
    args = prefix + ["/usr/bin/python3", "-I", file]
    with subprocess.Popen(
        args,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"},
        creationflags=subprocess.CREATE_NO_WINDOW if windows else 0,
    ) as proc:
        if preview:
            preview.abort = proc.kill
            if preview.cancelled:
                proc.kill()
                raise RuntimeError("The audience ended.")
        watchdog = threading.Timer(125, proc.kill)
        watchdog.start()
        try:
            return exchange(proc, prompt, shape, progress, getattr(preview, "tools", None))
        finally:
            watchdog.cancel()
            if preview:
                preview.abort = None
            proc.stdin.close()
            try:
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()


def exchange(proc, prompt, shape, progress, tools=None):
    def send(**msg):
        proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        proc.stdin.flush()

    send(
        id=1,
        method="initialize",
        params={
            "clientInfo": {"name": "envoy_ck3", "version": "0.14.1"},
            **({"capabilities": {"experimentalApi": True}} if tools else {}),
        },
    )
    thread = turn = None
    body = ""
    item = None
    final = None
    for raw in proc.stdout:
        event = json.loads(raw)
        seq = event.get("id")
        method = event.get("method")
        result = event.get("result", {})
        data = event.get("params", {})
        if (
            seq is not None
            and method == "item/tool/call"
            and tools
            and thread
            and turn
            and data.get("threadId") == thread
            and data.get("turnId") == turn
            and not data.get("namespace")
        ):
            output = tools.call(data.get("tool"), data.get("arguments"))
            content = json.dumps(output if output is not None else {"denied": True}, ensure_ascii=False)
            send(
                id=seq,
                result={
                    "success": output is not None,
                    "contentItems": [{"type": "inputText", "text": content}],
                },
            )
        elif seq is not None and method:
            send(id=seq, error={"code": -32601, "message": "No tools or approvals available"})
        elif "error" in event:
            raise RuntimeError(
                "Codex could not start this hearing. Check your ChatGPT sign-in and model availability."
            )
        elif seq == 1:
            send(method="initialized")
            send(id=2, method="account/read", params={"refreshToken": False})
        elif seq == 2:
            if (result.get("account") or {}).get("type") != "chatgpt":
                raise RuntimeError("Sign in to Codex with ChatGPT in WSL Ubuntu.")
            send(
                id=3,
                method="thread/start",
                params={
                    "model": MODEL,
                    "modelProvider": "openai",
                    "cwd": "/tmp",
                    "ephemeral": True,
                    "sandbox": "read-only",
                    "approvalPolicy": "never",
                    "baseInstructions": "You write historical game dialogue. Return only the requested structured reply. "
                    + (
                        "Only use the supplied court enquiries. Never use unrelated tools."
                        if tools
                        else "Never use tools."
                    ),
                    **({"dynamicTools": tools.definitions} if tools else {}),
                },
            )
        elif seq == 3:
            if result.get("model") != MODEL or result.get("modelProvider") != "openai":
                raise RuntimeError("Requested Astra model is unavailable.")
            thread = result["thread"]["id"]
            send(
                id=4,
                method="turn/start",
                params={
                    "threadId": thread,
                    "input": [{"type": "text", "text": prompt}],
                    "model": MODEL,
                    "effort": "low",
                    "outputSchema": shape,
                },
            )
        elif seq == 4:
            turn = result["turn"]["id"]
        elif thread and data.get("threadId") == thread:
            if method == "turn/completed" and turn and data["turn"]["id"] == turn:
                if data["turn"]["status"] != "completed" or not final:
                    raise RuntimeError(
                        "No complete Astra reply. Check subscription availability and retry."
                    )
                return json.loads(final)
            if turn and data.get("turnId") == turn:
                if method == "item/started" and data["item"]["type"] == "agentMessage":
                    item = data["item"]["id"]
                    body = ""
                elif method == "item/agentMessage/delta" and item and data.get("itemId") == item:
                    body += data["delta"]
                    if len(body) > 65536:
                        raise ValueError("Reply too long.")
                    progress(body)
                elif method == "item/completed" and data["item"]["type"] == "agentMessage":
                    final = data["item"]["text"]
    raise RuntimeError("The Codex stream stopped. No changes applied.")


if __name__ == "__main__":
    run_server()
