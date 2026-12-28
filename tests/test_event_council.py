"""Regressions for reading events, advisory votes, and CK3 opinion effects."""

import json
import re
import sys
import tempfile
import tkinter as tk
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

from bridge import Feed
from council import audience
from deliberation import clean, read_case
from native import AdvicePanel, NativeCouncil, hearing_target, measure
from stream import dialogue

from event_windows import WINDOWS, patch_event
from lab.event_inventory import inventory
from lab.example_court import example


class EventTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Path(temp.name)
        self.c = example()
        self.fields = [
            str(self.c.ticket),
            "4",
            "A dispute",
            "Order\nENVOY|REACTION|1|spouse|1|5\nends.",
            "Bargain",
            "#N Refuse#!",
            "-",
            "Hear them",
            "STALE",
            "",
            "",
            "",
        ]
        self.roles = self.c.members("council")

    def controller(self):
        (self.p / "mod/living/gui").mkdir(parents=True)
        (self.p / "run").mkdir()
        (self.p / "pdx_settings.txt").write_text("l_english")
        a = NativeCouncil(tk.Tcl(), self.p)
        self.addCleanup(a.close)
        a.receive("COURT", self.c)
        a.poll()
        return a

    def test_log(self):
        # The byte reader preserves the original log. The hearing then cleans
        # the rendered text, including line endings, before it reaches Codex.
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                f = Feed(self.p)
                f.path.parent.mkdir(exist_ok=True)
                raw = [value.replace("\n", newline) for value in self.fields]
                frame = ("ENVOY|CASE|" + "|~|".join(raw) + "|ENDCASE" + newline).encode()
                f.path.write_bytes(frame[:-4])
                self.assertEqual(list(f.poll()), [])
                with f.path.open("ab") as out:
                    out.write(frame[-4:])
                records = list(f.poll())
                self.assertEqual(records, [("CASE", raw)])
                self.assertEqual(list(f.poll()), [])
                self.assertEqual(list(Feed(self.p).resume()), [])
                _, case = read_case(records[0][1])
                self.assertEqual(case["description"], "Order ENVOY|REACTION|1|spouse|1|5 ends.")
                self.assertEqual(case["replies"], {"1": "Bargain", "2": "Refuse", "4": "Hear them"})

    def test_option_validation(self):
        self.assertEqual(
            clean("\x15ONCLICK:CHARACTER,52 \x15TOOLTIP:CHARACTER,52 \x15L Князь\x15!\x15!\x15!"), "Князь"
        )
        with self.assertRaises(ValueError):
            read_case([self.fields[0], "9", *self.fields[2:]])
        self.fields[5] = ""
        with self.assertRaises(ValueError):
            read_case(self.fields)

    def test_inventory(self):
        (self.p / "events").mkdir()
        (self.p / "events/stock.txt").write_text("""
        a.1 = { type = letter_event option = { } option = { } }
        a.2 = { hidden = yes option = {} option = {} }
        a.3 = { desc = "fake } option = {" option = { random = { option = {} } } }
        # a.4 = { option = {} option = {} }
        a.5 = { window = custom option = {} option = {} }
        a.6 = { option = {} option = {} }
        """)
        _, total, _, _, cases = inventory(self.p)
        self.assertEqual(total, 5)
        self.assertEqual([e[0] for e in cases], ["a.1", "a.6"])

    def test_template(self):
        for name in WINDOWS:
            anchor = (
                'button = { name = "event_option_button" }'
                if name == "letter_event"
                else "button_eventoption = {}"
            )
            source = (
                'window = {\n datacontext = "[EventWindow.AccessEventWindowData]"\n state = { name = _hide }\n list = { '
                + anchor
                + " }\n}\ntypes Other {}"
            )
            gui = patch_event(source, name)
            start = gui.index('name = "envoy_consult"')
            self.assertEqual(gui[:start].count("{") - gui[:start].count("}"), 2)
            self.assertEqual(gui.count("{"), gui.count("}"))
            self.assertIn("EventOption.IsValid", gui)
            self.assertNotIn("EventOption.Select", gui)
            self.assertIn("Not(GameHasMultiplePlayers)", gui)
            self.assertIn("envoy_petition_open", gui)
            self.assertIn("envoy_panel", gui)
            self.assertNotIn("envoy_composing", gui)
            with self.assertRaises(ValueError):
                patch_event(gui, name)
            with self.assertRaises(ValueError):
                patch_event("changed", name)

    def reply(self, vote="1", delta=0):
        return {
            "ballots": {r: {"vote": vote, "reason": "My counsel."} for r in self.roles},
            "reactions": dict.fromkeys(self.roles, delta),
        }

    def test_ballot_guard(self):
        _, case = read_case(self.fields)
        for result in [self.reply("3"), self.reply("aye"), self.reply("1", -1), self.reply("5")]:
            with self.assertRaises(ValueError):
                audience(
                    self.c,
                    "council",
                    "",
                    [],
                    {},
                    petition=True,
                    case=case,
                    invoke=lambda *_, result=result: result,
                )
        self.assertEqual(
            dialogue('{"ballots":{"marshal":{"vote":"4","reason":"Послушайте', self.roles),
            [("marshal", "Послушайте")],
        )

    def test_hearing(self):
        a = self.controller()
        ticket = self.fields[0]

        def act(which):
            key = next(k for k, v in a.advice.actions.items() if v == which)
            a.receive("NATIVE", [ticket, key, ""])
            a.receive("NATIVE", [ticket, key, ""])

        requests = []

        def generate(prompt, shape):
            requests.append(json.loads(prompt.splitlines()[-1]))
            vote = shape["properties"]["ballots"]["properties"][self.roles[0]]["properties"]["vote"]
            self.assertEqual(vote["enum"], ["1", "2", "4", "abstain"])
            return self.reply("4", int(len(requests) > 1))

        with patch("stream.Preview.__call__", side_effect=generate):
            a.motion = "oath"
            a.receive("CASE", self.fields)
            a.receive("CASE", self.fields)
            a.advice.job.result(timeout=3)
            a.poll()
            self.assertEqual(a.motion, "oath")
            self.assertIsNone(a.ballot)
            self.assertIsNone(a.pending)
            self.assertFalse((self.p / "run/envoy_inbox.txt").exists())
            self.assertEqual(requests[0]["available_offers_by_maker"], {})
            self.assertNotIn("pick_3", a.advice.actions.values())
            act("pick_4")
            a.poll()
            act("intimidate")
            a.advice.job.result(timeout=3)
            a.poll()
            self.assertEqual(len(requests), 2)
            self.assertIn("Hear them", requests[1]["ruler_says"])
            self.assertIn("advice", requests[1]["recent_history"][-1])
            self.assertEqual(a.motion, "oath")
            order = (self.p / "run/envoy_inbox.txt").read_text()
            self.assertIn("envoy_same_council = yes", order)
            self.assertNotIn("Hear them", order)
            self.assertNotIn("envoy_motion", order)
            self.assertNotIn("envoy_mandate", order)
            seq = a.pending[0]
            for role in self.roles:
                a.receive("REACTION", [str(seq), role, "-1", "10"])
            a.poll()
            self.assertIsNone(a.pending)
            a.receive("CASE", self.fields)
            a.poll()
            self.assertIsNone(a.advice.job)
            self.assertNotIn("persuade", a.advice.actions.values())
            self.assertIn("opinion -1", hearing_target(self.p).read_text())
            self.assertEqual(len(a.db.history(self.c, "council")), 2)

    def test_stale(self):
        a = self.controller()
        with patch.object(a.executor, "submit", return_value=Future()) as submit:
            a.receive("CASE", ["0", *self.fields[1:]])
            submit.assert_not_called()
            a.receive("CASE", self.fields)
            preview = a.advice.preview
            self.c.ticket += 1
            a.poll()
            self.assertTrue(preview.cancelled)
            self.assertFalse(a.advice.actions)
            self.assertFalse(a.db.history(self.c, "council"))

    def test_layouts_and_untrusted_text(self):
        a = self.controller()
        d = a.advice
        for a.ru in [False, True]:
            sample = ("Переговоры с князем " if a.ru else "Bestow a title ") * 20
            for count in range(2, 9):
                d.case = {
                    "title": sample,
                    "description": sample * 5,
                    "replies": {
                        str(i + 1): sample + " \" } [ExecuteConsoleCommand('oops')] {" for i in range(count)
                    },
                }
                d.record = {
                    "voices": [{"role": r, "speech": sample * 2} for r in self.roles],
                    "advice": dict.fromkeys(self.roles, "1"),
                }
                d.choice = "1"
                panel = AdvicePanel(a)
                gui = panel.build()
                self.assertEqual(gui.count("{"), gui.count("}"))
                self.assertNotIn("[ExecuteConsoleCommand", gui)
                self.assertNotIn("EventOption.Select", gui)
                self.assertIn("next", panel.actions.values())
                self.assertEqual(sum(v.startswith("pick_") for v in panel.actions.values()), count)
                for x, y, w, h in re.findall(r"position = \{ (\d+) (\d+) \} size = \{ (\d+) (\d+) \}", gui):
                    self.assertLessEqual(int(x) + int(w), 1160)
                    self.assertLessEqual(int(y) + int(h), 666)
                for width, size, shown in re.findall(
                    r'size = \{ (\d+) \d+ \}\s*autoresize = no align = \w+ fontsize = (\d+)[^\n]*\s*[^\n]*raw_text = "#\w+ (.*?)#!"',
                    gui,
                ):
                    self.assertLessEqual(measure(shown, int(size)), int(width))

    def test_malformed_case_and_retry(self):
        a = self.controller()
        a.receive("CASE", [])
        a.poll()
        self.assertIn("Back to event", hearing_target(self.p).read_text())
        with patch("stream.Preview.__call__", side_effect=RuntimeError("interrupted")):
            a.receive("CASE", self.fields)
            with self.assertRaises(RuntimeError):
                a.advice.job.result(timeout=3)
            a.poll()
        self.assertIn("retry", a.advice.actions.values())
        self.assertFalse(a.db.history(self.c, "council"))
        self.assertIsNone(a.pending)
