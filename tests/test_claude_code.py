"""Claude Code run protocol, isolated from the installed executable and accounts."""

import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import claude_code as cli
from claude_api import ClaudeError
from council import ballot_schema, schema
from launch import companion_environment
from native import NativeCouncil, Panel
from stream import ENGINES, Preview

import deploy
from lab.example_court import example


def frames(answer):
    def event(kind, **fields):
        return {"type": "stream_event", "session_id": "test", "event": {"type": kind, **fields}}

    raw = json.dumps(answer, ensure_ascii=False)
    return [
        {
            "type": "system",
            "subtype": "init",
            "session_id": "test",
            "model": "claude-sonnet-5",
            "mcp_servers": [],
            "tools": ["StructuredOutput"],
        },
        event("message_start"),
        event("content_block_start", index=0, content_block={"type": "text"}),
        event("content_block_delta", index=0, delta={"type": "text_delta", "text": "SECRET"}),
        event("content_block_stop", index=0),
        event(
            "content_block_start", index=1, content_block={"type": "tool_use", "name": "StructuredOutput"}
        ),
        *[
            event("content_block_delta", index=1, delta={"type": "input_json_delta", "partial_json": part})
            for part in (raw[:50], raw[50:])
        ],
        {"type": "assistant", "session_id": "test", "message": "SECRET"},
        event("content_block_stop", index=1),
        event("message_stop"),
        {
            "type": "result",
            "subtype": "success",
            "session_id": "test",
            "is_error": False,
            "result": "SECRET",
            "structured_output": answer,
        },
    ]


def wire(rows):
    return io.BytesIO(
        b"READY\n" + b"".join(json.dumps(row, ensure_ascii=False).encode() + b"\n" for row in rows)
    )


class Installation(unittest.TestCase):
    def test_auth_check_returns_only_status(self):
        info = {
            "loggedIn": True,
            "authMethod": "claude.ai",
            "apiProvider": "firstParty",
            "email": "PRIVATE",
        }
        with (
            patch.dict(os.environ, clear=True),
            patch.object(subprocess, "run") as run,
            patch.object(os, "chdir"),
            patch.object(cli, "executable", return_value="claude"),
            patch.object(os, "execv") as start,
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(cli.check_login(None), 2)
            for data, expected in (
                (info, 0),
                (dict(info, loggedIn=False), 1),
                (dict(info, authMethod="oauth_token"), 3),
                (dict(info, authMethod="api_key"), 3),
                (dict(info, apiProvider="external"), 3),
                ([], 2),
            ):
                run.return_value = subprocess.CompletedProcess([], 0, json.dumps(data).encode())
                self.assertEqual(cli.main(["--check"]), expected)
                self.assertEqual(run.call_args.args[0][-3:], ["auth", "status", "--json"])
                if expected:
                    self.assertEqual(cli.main(["--run", "e30="]), expected)
            run.side_effect = subprocess.TimeoutExpired("PRIVATE", 1)
            self.assertEqual(cli.check_login("claude"), 2)
            for var in cli.ROUTING:
                with patch.dict(os.environ, {var: "private"}):
                    self.assertEqual(cli.check_login("claude"), 3)
            start.assert_not_called()
            self.assertEqual(output.getvalue(), "")

    def test_separate_launchers_check_before_play(self):
        self.assertEqual(set(ENGINES), set(deploy.LAUNCHERS))
        with tempfile.TemporaryDirectory() as tmp, patch.object(deploy, "windows_path", side_effect=str):
            deploy.write_launchers(Path(tmp), "pythonw.exe", "ck3.exe", ["-filewatcher"])
            cmd = (Path(tmp) / "Play Envoy - Claude Code.cmd").read_text()
            self.assertIn("--engine claude-code ck3.exe -filewatcher", cmd)
            self.assertNotIn("ANTHROPIC", cmd)
        with (
            patch.dict(os.environ, ANTHROPIC_API_KEY="private"),
            patch("launch.ask_key") as key,
            patch.object(subprocess, "run") as run,
            patch("tkinter.messagebox.showerror") as alert,
        ):
            for code, message in ((1, cli.LOGIN), (2, cli.UNAVAILABLE), (3, cli.CONFLICT)):
                run.return_value.returncode = code
                with self.assertRaises(SystemExit):
                    companion_environment("claude-code", True)
                alert.assert_called_with("Envoy", message[1])
            run.return_value.returncode = 0
            self.assertNotIn("ANTHROPIC_API_KEY", companion_environment("claude-code"))
            self.assertEqual(run.call_args.args[0][-1], "--check")
            run.side_effect = FileNotFoundError()
            self.assertEqual(cli.preflight(), cli.UNAVAILABLE)
            key.assert_not_called()


class Session(unittest.TestCase):
    def setUp(self):
        self.c = example()
        self.shape = schema(["marshal"], {}, False)
        self.view = Preview(self.c, "marshal", "claude-code")
        self.answer = {
            "lines": [{"role": "marshal", "speech": "Пусть воины отдохнут."}],
            "reactions": {"marshal": 1},
            "offer": "none",
        }
        self.start = self.enterContext(patch("claude_code.subprocess.Popen"))
        self.proc = self.start.return_value.__enter__.return_value
        self.proc.stdout = wire(frames(self.answer))
        self.proc.wait.return_value = 0
        self.enterContext(patch("stream.request", side_effect=AssertionError("wrong engine")))
        self.enterContext(patch("claude_api.request", side_effect=AssertionError("wrong engine")))

    def test_private_reply_and_command(self):
        snapshots = []

        def update(text):
            self.view.latest = text
            snapshots.append(self.view.read(self.c, "marshal"))

        self.view.update = update
        letter = "К походу готовы?"
        self.assertEqual(self.view(letter, self.shape), self.answer)
        self.assertTrue(snapshots[1][0][1])
        self.assertEqual(snapshots[-1], [("marshal", "Пусть воины отдохнут.")])
        self.assertFalse(self.view.read(self.c, "council"))
        self.assertNotIn("SECRET", str(snapshots))
        argv = self.start.call_args.args[0]
        self.assertNotIn(letter, str(argv))
        self.assertEqual(json.loads(base64.urlsafe_b64decode(argv[-1])), self.shape)
        self.proc.stdin.write.assert_called_once_with(letter.encode())
        self.proc.stdin.close.assert_called_once()
        with (
            patch.object(os, "chdir"),
            patch.object(cli, "check_login", return_value=0),
            patch.object(cli, "executable", return_value="claude"),
            patch.object(os, "execv") as launch,
            redirect_stdout(io.StringIO()) as output,
        ):
            cli.main(argv[-2:])
            self.assertEqual(output.getvalue(), "READY\n")
            cmd = launch.call_args.args[1]
            for flag in (
                "--restricted",
                "--safe-mode",
                "--strict-mcp-config",
                "--no-session-persistence",
                "--no-chrome",
                "--include-partial-messages",
                "--disable-slash-commands",
            ):
                self.assertIn(flag, cmd)
            for flag, value in [
                ("--tools", ""),
                ("--permission-mode", "dontAsk"),
                ("--model", "sonnet"),
                ("--output-format", "stream-json"),
                ("--permission-prompts", "none"),
            ]:
                self.assertEqual(cmd[cmd.index(flag) + 1], value)
            self.assertEqual(json.loads(cmd[cmd.index("--json-schema") + 1]), self.shape)
            self.assertNotIn(letter, str(cmd))

    def test_no_input_before_ready(self):
        for status in (1, 2, 3):
            self.proc.wait.return_value = status
            self.proc.stdout = io.BytesIO(b"PRIVATE\n")
            with self.assertRaises(ClaudeError) as caught:
                self.view("private letter", self.shape)
            self.assertNotIn("PRIVATE", str(caught.exception))
        self.proc.stdin.write.assert_not_called()

    def test_reject_incomplete_or_unsafe_results(self):
        rows = frames(self.answer)
        for bad in (
            rows[1:],
            rows[:-1],
            [dict(rows[0], model="wrong"), *rows[1:]],
            [dict(rows[0], tools=["Read"]), *rows[1:]],
            [dict(rows[0], mcp_servers=["extra"]), *rows[1:]],
            [
                *rows[:5],
                dict(
                    rows[5],
                    event={
                        "type": "content_block_start",
                        "content_block": {"type": "tool_use", "name": "Write"},
                    },
                ),
            ],
            [*rows[:-1], dict(rows[-1], session_id="different")],
            [*rows[:-1], dict(rows[-1], parent_tool_use_id="child")],
            [*rows[:-1], dict(rows[-1], is_error=True)],
            [*rows[:-1], dict(rows[-1], structured_output=None)],
            [*rows[:-1], dict(rows[-1], structured_output=dict(self.answer, extra=1))],
            [*rows[:-1], dict(rows[-1], structured_output=dict(self.answer, reactions={"marshal": True}))],
            [{"type": "stream_event", "event": {}}],
            [None],
        ):
            self.proc.stdout = wire(bad)
            with self.assertRaises(ClaudeError):
                self.view("letter", self.shape)
        self.proc.stdout = wire(rows)
        self.proc.wait.return_value = 1
        with self.assertRaises(ClaudeError):
            self.view("letter", self.shape)

    def test_cancel_terminates_child_and_clears_view(self):
        self.view.update = lambda text: self.view.cancel()
        with self.assertRaises(RuntimeError):
            self.view("letter", self.shape)
        self.proc.kill.assert_called()
        self.assertIsNone(self.view.abort)
        self.assertFalse(self.view.read(self.c, "marshal"))

    def test_ballot_and_preview(self):
        members = self.c.members("council")
        view = Preview(self.c, "council", "claude-code")
        reply = {
            "ballots": {r: {"vote": "nay", "reason": "Spare the levies."} for r in members},
            "reactions": dict.fromkeys(members, 0),
        }
        self.proc.stdout = wire(frames(reply))
        self.assertEqual(view("vote", ballot_schema(members, True)), reply)
        self.assertEqual(view.read(self.c, "council"), [(r, "Spare the levies.") for r in members])

    def test_native_private_letter_and_public_hearing(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "mod/living/gui").mkdir(parents=True)
        (root / "run").mkdir()
        (root / "pdx_settings.txt").write_text("l_english")
        a = NativeCouncil(tk.Tcl(), root, engine="claude-code")
        self.addCleanup(a.close)
        a.receive("COURT", self.c)
        panel = Panel(a).build()
        self.assertIn("Claude Code · Sonnet", panel)
        self.assertIn("Your Claude plan", panel)
        a.dispatch("room_marshal", "")
        a.dispatch("speak", "Private message to the marshal")
        a.task[0].result(timeout=3)
        a.poll()
        self.assertEqual(a.pending[1], {"marshal"})
        a.receive("REACTION", [str(a.pending[0]), "marshal", "1", "6"])
        a.dispatch("room_council", "")
        members = self.c.members("council")
        reply = {
            "ballots": {r: {"vote": "2", "reason": "Wait for our men."} for r in members},
            "reactions": dict.fromkeys(members, 0),
        }
        self.proc.stdout = wire(frames(reply))
        a.receive(
            "CASE",
            [str(self.c.ticket), "2", "A messenger", "A letter arrives", "Read", "Wait", *([""] * 6)],
        )
        a.advice.job.result(timeout=3)
        a.poll()
        self.assertEqual(a.advice.record["advice"], dict.fromkeys(members, "2"))
        self.assertNotIn("Private message to the marshal", self.proc.stdin.write.call_args.args[0].decode())
        self.assertEqual(self.start.call_count, 2)
