"""Synthetic Anthropic SSE frames. No credentials, model or game required."""

import io
import json
import os
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))
import claude_api
from council import audience, ballot_schema, schema
from launch import companion_environment
from native import NativeCouncil, Panel
from stream import Preview

import deploy
from lab.example_court import example


def frames(answer):
    body = json.dumps(answer, ensure_ascii=False)
    return [
        {"type": "message_start", "message": {"role": "assistant", "model": claude_api.MODEL}},
        {"type": "ping"},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking"}},
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "thinking_delta", "thinking": "SECRET"},
        },
        {"type": "content_block_stop", "index": 0},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
        *[
            {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": text}}
            for text in (body[:52], body[52:])
        ],
        {"type": "content_block_stop", "index": 1},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn"}},
        {"type": "message_stop"},
    ]


def response(data, status=200):
    wire = "".join(
        "event: " + row["type"] + "\r\ndata: " + json.dumps(row, ensure_ascii=False) + "\r\n\r\n"
        for row in data
    )
    stream = io.BytesIO(wire.encode("utf-8"))
    stream.status = status
    return stream


class Claude(unittest.TestCase):
    def setUp(self):
        self.c = example()
        self.view = Preview(self.c, "marshal", "claude")
        self.shape = schema(["marshal"], {}, False)
        self.reply = {
            "lines": [{"role": "marshal", "speech": "Пусть воины отдохнут."}],
            "reactions": {"marshal": 1},
            "offer": "none",
        }
        self.enterContext(patch.dict(os.environ, ANTHROPIC_API_KEY="example-only"))
        self.https = self.enterContext(patch("claude_api.http.client.HTTPSConnection"))
        self.conn = self.https.return_value
        self.conn.getresponse.return_value = response(frames(self.reply))
        self.codex = self.enterContext(
            patch("stream.request", side_effect=AssertionError("wrong provider"))
        )

    def test_private_stream_and_wire_format(self):
        snapshots = []

        def observe(body):
            self.view.latest = body
            snapshots.append(self.view.read(self.c, "marshal"))

        self.view.update = observe
        answer = self.view("К походу готовы?", self.shape)
        self.assertEqual(answer, self.reply)
        self.assertEqual(snapshots[0][0][0], "marshal")
        self.assertNotIn("SECRET", str(snapshots))
        self.assertEqual(snapshots[-1], [("marshal", "Пусть воины отдохнут.")])
        self.https.assert_called_once_with("api.anthropic.com", timeout=60)
        method, path, data, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/messages"))
        self.assertEqual(headers["x-api-key"], "example-only")
        self.assertNotIn(b"example-only", data)
        request = json.loads(data)
        self.assertTrue(request["stream"])
        self.assertEqual(request["messages"], [{"role": "user", "content": "К походу готовы?"}])
        self.assertNotIn("tools", request)
        self.assertEqual(request["model"], "claude-sonnet-5-6")
        format = request["output_config"]["format"]
        self.assertEqual(format["type"], "json_schema")
        self.assertNotIn("maxItems", format["schema"]["properties"]["lines"])
        self.assertEqual(self.shape["properties"]["lines"]["maxItems"], 2)
        self.assertIn("At most 2", format["schema"]["properties"]["lines"]["description"])
        self.conn.close.assert_called_once()
        self.codex.assert_not_called()

    def test_access_errors_and_cancellation_never_change_provider(self):
        for status in (301, 401, 403, 429, 503):
            self.conn.getresponse.return_value = response([{"type": "error", "detail": "SECRET"}], status)
            with self.assertRaises(RuntimeError) as err:
                self.view("letter", self.shape)
            self.assertNotIn("SECRET", str(err.exception))
        self.conn.request.side_effect = TimeoutError("private context")
        with self.assertRaisesRegex(RuntimeError, "did not complete"):
            self.view("letter", self.shape)
        self.conn.request.reset_mock(side_effect=True)
        os.environ.pop(claude_api.KEY)
        with self.assertRaisesRegex(RuntimeError, "key"):
            self.view("letter", self.shape)
        self.view.cancel()
        with self.assertRaisesRegex(RuntimeError, "ended"):
            self.view("letter", self.shape)
        self.conn.request.assert_not_called()
        self.codex.assert_not_called()

    def test_cancel_during_stream_aborts_and_discards_text(self):
        self.view.update = lambda body: self.view.cancel()
        with self.assertRaisesRegex(RuntimeError, "ended"):
            self.view("letter", self.shape)
        self.conn.sock.shutdown.assert_called()
        self.assertFalse(self.view.read(self.c, "marshal"))

    def test_partial_unexpected_and_refused_messages_fail_closed(self):
        data = frames(self.reply)
        for broken in (
            data[:-1],
            data[:-2] + data[-1:],
            [{"type": "error"}],
            [dict(data[0], message={"role": "assistant", "model": "wrong"})],
            data[:5] + [dict(data[5], content_block={"type": "tool_use"})],
            data[:6] + [dict(data[6], index=3)],
            data[:-2] + [dict(data[-2], delta={"stop_reason": "max_tokens"}), data[-1]],
            data[:-2] + [dict(data[-2], delta={"stop_reason": "refusal"}), data[-1]],
            frames(["wrong"]),
            frames(dict(self.reply, votes={"marshal": "aye"})),
            frames(dict(self.reply, reactions={"marshal": True})),
        ):
            self.conn.getresponse.return_value = response(broken)
            with self.assertRaises(RuntimeError):
                self.view("letter", self.shape)
        self.codex.assert_not_called()

    def test_council_rules_still_apply_to_claude(self):
        self.reply["lines"] *= 3
        self.conn.getresponse.return_value = response(frames(self.reply))
        with self.assertRaisesRegex(ValueError, "No valid answer"):
            audience(self.c, "marshal", "March?", [], {}, invoke=self.view)
        members = self.c.members("council")
        shape = ballot_schema(members, True)
        self.assertEqual(claude_api.payload("vote", shape)["output_config"]["format"]["schema"], shape)
        votes = {
            "ballots": {r: {"vote": "aye", "reason": "We have time."} for r in members},
            "reactions": dict.fromkeys(members, 0),
        }
        self.conn.getresponse.return_value = response(frames(votes))
        with self.assertRaisesRegex(ValueError, "commitments"):
            audience(
                self.c,
                "council",
                "",
                [],
                {},
                petition=True,
                invoke=Preview(self.c, "council", "claude"),
                motion="chancellor",
                commitments={"marshal": "nay"},
            )

    def test_engine_is_explicit_for_every_session(self):
        with self.assertRaises(ValueError):
            Preview(self.c, "marshal", "typo")
        self.codex.side_effect = None
        self.codex.return_value = self.reply
        self.assertEqual(Preview(self.c, "marshal")("test", self.shape), self.reply)
        self.https.assert_not_called()
        self.codex.assert_called_once()
        with patch("launch.ask_key", return_value="temporary") as prompt:
            self.assertNotIn(claude_api.KEY, companion_environment("codex"))
            self.assertNotIn(claude_api.KEY, os.environ)
            prompt.assert_not_called()
            self.assertEqual(companion_environment("claude")[claude_api.KEY], "temporary")
            self.assertNotIn(claude_api.KEY, os.environ)
            prompt.return_value = None
            with self.assertRaises(SystemExit):
                companion_environment("claude")

    def test_launchers_are_separate_and_have_no_key(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(deploy, "windows_path", side_effect=str):
            p = Path(tmp)
            deploy.write_launchers(p, "pythonw.exe", "ck3.exe", ["-filewatcher"])
            default = (p / "Play Envoy.cmd").read_text()
            optional = (p / "Play Envoy - Claude.cmd").read_text()
            self.assertNotIn("claude", default)
            self.assertIn("--engine claude", optional)
            self.assertNotIn("example-only", optional)
            self.assertIn("-filewatcher", optional)

    def test_native_letters_and_event_hearings_share_the_selected_provider(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "mod/living/gui").mkdir(parents=True)
        (root / "run").mkdir()
        (root / "pdx_settings.txt").write_text("l_english")
        a = NativeCouncil(tk.Tcl(), root, engine="claude")
        self.addCleanup(a.close)
        a.receive("COURT", self.c)
        self.assertIn("Claude Sonnet 5.6", Panel(a).build())
        self.c.leverage["peer"] = {"weak_hook"}
        a.dispatch("room_marshal", "")
        a.dispatch("speak", "Private message to the marshal")
        a.task[0].result(timeout=3)
        a.poll()
        self.assertEqual(a.pending[1], {"marshal"})
        self.assertNotIn("weak_hook", self.conn.request.call_args.args[2].decode())
        a.receive("REACTION", [str(a.pending[0]), "marshal", "1", "6"])
        a.dispatch("room_council", "")
        members = self.c.members("council")
        advice = {
            "ballots": {r: {"vote": "2", "reason": "Only if we must."} for r in members},
            "reactions": dict.fromkeys(members, 0),
        }
        self.conn.getresponse.return_value = response(frames(advice))
        a.receive(
            "CASE",
            [str(self.c.ticket), "2", "A messenger", "A letter arrives", "Read", "Wait", *([""] * 6)],
        )
        a.advice.job.result(timeout=3)
        a.poll()
        self.assertEqual(a.advice.record["advice"], dict.fromkeys(members, "2"))
        self.assertNotIn("Private message to the marshal", self.conn.request.call_args.args[2].decode())
        self.assertNotIn("weak_hook", self.conn.request.call_args.args[2].decode())
        self.assertNotIn(
            "example-only", (root / "mod/living/gui/envoy_deliberation.gui").read_text(encoding="utf-8-sig")
        )
        self.assertEqual(self.conn.request.call_count, 2)
        self.codex.assert_not_called()
