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
from native import AdvicePanel, NativeCouncil, Panel, hearing_target, measure
from stream import dialogue

from event_windows import NOTICE, SELECT, WINDOWS, patch_event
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

    def kept_fields(self, person=None):
        sender = self.c.people["steward"]
        return [
            str(self.c.campaign),
            str(self.c.player_id),
            str(person or sender["id"]),
            self.c.date,
            sender["name"],
            "My lord,",
            "#P Your charter#! has arrived.",
            "In good faith.",
        ]

    def test_keep_letter_is_local_idempotent_and_witnessed(self):
        a = self.controller()
        fields = self.kept_fields()
        with patch("stream.Preview.__call__") as model:
            for _ in range(2):
                a.receive("KEPT", fields)
            a.poll()
            model.assert_not_called()
        c = self.c
        (letter,) = list(a.post.letters(c))
        self.assertTrue(letter.kept)
        self.assertEqual(letter.text, "My lord, Your charter has arrived. In good faith.")
        self.assertFalse(letter.unread or letter.courier or a.post.unread(c) or a.post.active(c))
        self.assertFalse(a.advice.case or a.task or a.pending or a.order)
        self.assertEqual(a.room, "council")
        self.assertFalse((self.p / "run/envoy_inbox.txt").exists())
        self.assertFalse(a.db.history(c, "council", True))
        self.assertFalse(a.db.recall(c, "marshal"))
        self.assertEqual(a.db.recall(c, "steward")[0]["voices"][0][1], letter.text)
        c.people["steward"]["id"] += 900
        self.assertFalse(a.db.history(c, "steward", True))
        self.assertFalse(a.db.recall(c, "steward"))
        c.player_id += 1
        self.assertFalse(list(a.post.letters(c)))

    def test_follow_up_recognizes_the_writer_after_a_change_of_office(self):
        a, c = self.controller(), self.c
        a.receive("KEPT", self.kept_fields())
        c.people["steward"], c.people["marshal"] = c.people["marshal"], c.people["steward"]
        self.assertFalse(a.db.history(c, "steward", True))
        history = a.db.history(c, "marshal", True)

        def answer(prompt, schema):
            request = json.loads(prompt.splitlines()[-1])
            letter = request["recent_history"][0]
            self.assertTrue(letter["ck3_letter"])
            self.assertNotIn("_roster", letter)
            self.assertEqual(letter["voices"][0]["role"], "marshal")
            self.assertIn("charter", letter["voices"][0]["speech"])
            self.assertIn("past speech", request["prior_correspondence"])
            return {
                "lines": [{"role": "marshal", "speech": "I still have it."}],
                "reactions": {"marshal": 0},
                "offer": "none",
            }

        audience(c, "marshal", "Where did you keep the charter?", history, {}, letter=True, invoke=answer)

    def test_keeper_inbox_and_reopen_by_identity(self):
        a = self.controller()
        c = self.c
        a.receive("KEPT", self.kept_fields())
        second = NativeCouncil(tk.Tcl(), self.p)
        self.addCleanup(second.close)
        second.receive("COURT", c)
        for ru, heading, action in [
            (False, "Letter from CK3", "Read & write"),
            (True, "Письмо из CK3", "К переписке"),
        ]:
            second.ru = ru
            second.dispatch("business", "")
            panel = Panel(second)
            gui = panel.build()
            self.assertIn(action, gui)
            (cmd,) = [v for v in panel.actions.values() if v.startswith("letter_")]
            second.dispatch(cmd, "")
            self.assertEqual(second.room, "steward")
            self.assertFalse(second.reports)
            text = Panel(second).build()
            self.assertIn(heading, text)
            self.assertIn("charter", text)
            self.assertFalse(second.post.active(c))
        self.assertEqual(len(second.db.history(c, "steward", True)), 1)

    def test_sender_outside_court_cannot_be_replaced_or_disrupt_a_vote(self):
        a = self.controller()
        fields = self.kept_fields(345678)
        a.receive("KEPT", fields)
        a.dispatch("business", "")
        p = Panel(a)
        gui = p.build()
        self.assertIn("charter", gui)
        self.assertIn("ONCLICK:CHARACTER,345678", gui)
        self.assertNotIn("letter_1", p.actions.values())
        self.assertIn("Var('envoy_kept_writer').Char.GetID,'(uint32)345678'", gui)
        self.assertIn("GetScriptedGui('envoy_correspond').IsValid", gui)
        self.assertNotIn("envoy_speak", gui)
        a.tabled = "oath"
        self.assertNotIn('name = "envoy_kept_writer"', Panel(a).build())
        a.tabled = None
        self.c.people["guest"] = dict(self.c.people["steward"], id=345678)
        self.assertIn("charter", a.db.history(self.c, "guest", True)[0]["voices"][0]["speech"])
        self.assertFalse(a.db.history(self.c, "steward", True))

    def test_kept_identity_and_replay_checks(self):
        a = self.controller()
        orig = self.kept_fields()
        a.replaying = True
        a.receive("KEPT", orig)
        a.replaying = False
        for i, value in [
            (0, "123123"),
            (1, "6789"),
            (2, "NaN"),
            (2, "0"),
            (2, str(2**32)),
            (2, str(self.c.player_id)),
            (3, ""),
            (4, ""),
            (6, "#P #!"),
            (6, "a" * 16001),
        ]:
            fields = orig.copy()
            fields[i] = value
            a.receive("KEPT", fields)
        a.receive("KEPT", orig[:-1])
        self.assertFalse(list(a.post.letters(self.c)))
        a.receive("KEPT", orig)
        a.receive("KEPT", [*orig[:3], "2 Feb 1100", *orig[4:]])
        self.assertEqual(len(list(a.post.letters(self.c))), 2)

    def test_multiline_kept_letter_is_one_record(self):
        f = Feed(self.p)
        f.path.parent.mkdir(exist_ok=True)
        fields = self.kept_fields()
        fields[6] = "Words | here.\nENVOY|NATIVE|123|approve|\nMore."
        frame = ("ENVOY|KEPT|" + "|~|".join(fields) + "|ENDCASE\r\n").encode()
        f.path.write_bytes(frame[:-9])
        self.assertEqual(list(f.poll()), [])
        with f.path.open("ab") as out:
            out.write(frame[-9:])
            out.write(b"ENVOY|KEPT|incomplete|ENDCASE\n")
            out.write(b"ENVOY|KEPT|" + b"x" * 66000 + b"\nENVOY|NATIVE|123|approve|\nend|ENDCASE\n")
            out.write(frame)
        self.assertEqual(list(f.poll()), [("KEPT", fields), ("KEPT", fields)])
        self.assertFalse(list(Feed(self.p).resume()))

    def test_letter_button_uses_real_sender_and_leaves_choices_untouched(self):
        stock = (
            'window = {\n datacontext = "[EventWindow.AccessEventWindowData]"\n state = { name = _hide }\n button = { name = "event_option_button" '
            + SELECT
            + " }\n}\n"
        )
        result = patch_event(stock, "letter_event")
        self.assertEqual(result.count(SELECT), 1)
        self.assertIn(NOTICE + SELECT, result)
        keep = result.split('name = "envoy_keep_letter"')[1]
        for check in [
            "EventWindow.IsOnTop",
            "Not(GameHasMultiplePlayers)",
            "ShouldShowPortraitInfo('sender')",
            "GetPortraitCharacter('sender').MakeScope",
            "GetScriptedGui('envoy_keep_letter').IsValid",
            "EventWindowData.GetDescription",
            "EqualTo_uint32(GetPlayer.MakeScope.Var('envoy_kept_writer').Char.GetID,EventWindowData.GetPortraitCharacter('sender').GetID)",
        ]:
            self.assertIn(check, keep)
        for check in [
            "EventOption.Select",
            "ExecuteConsoleCommand",
            "GetOptions",
            "envoy_consulted",
            "on_start",
        ]:
            self.assertNotIn(check, keep)
        for field in ["opening", "signature", "text"]:
            self.assertIn("Clear('envoy_kept_" + field + "')", result)
        self.assertNotIn(
            "envoy_keep_letter",
            patch_event(
                stock.replace(
                    'button = { name = "event_option_button" ' + SELECT + " }", "button_eventoption = {}"
                ),
                "character_event",
            ),
        )
        script = (
            (ROOT / "living/common/scripted_guis/envoy.txt")
            .read_text()
            .split("envoy_keep_letter = {")[1]
            .split("\n}")[0]
        )
        self.assertIn("is_alive = yes is_ai = yes", script)
        self.assertIn("ENVOY|KEPT|", script)
        self.assertNotIn("envoy_open_letter", script)
        self.assertNotIn("envoy_consult", script)
        for lang in ["english", "russian"]:
            loc = (ROOT / f"living/localization/{lang}/envoy_l_{lang}.yml").read_text()
            for key in ("envoy_keep_letter", "envoy_letter_kept", "envoy_keep_letter_tip"):
                self.assertEqual(loc.count(" " + key + ":"), 1)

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
