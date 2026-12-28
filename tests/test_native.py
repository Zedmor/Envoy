"""Native interface regression tests without game processes or a model."""

import copy
import re
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))
from app import russian_settings
from bridge import Feed
from native import NativeCouncil, Panel, lines, literal, measure

from lab.example_court import example
from lab.visuals import samples
from simulate import reports

has_replays = (ROOT / "validation/defiance.txt").exists()
recorded = unittest.skipUnless(has_replays, "Local campaign replay")


class NativeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name)

    def test_fragmented_and_multiline(self):
        f = Feed(self.profile)
        f.path.parent.mkdir()
        f.path.write_bytes("ENVOY|WORDS|11|e01_speak|Начало\nENVOY|RESET|middle".encode())
        self.assertEqual(list(f.poll()), [])
        with f.path.open("ab") as out:
            out.write(b" $|ENDWORDS\r\nENVOY|NATIVE|11|e01_cancel|\n")
        self.assertEqual(
            list(f.poll()),
            [
                ("NATIVE", ["11", "e01_speak", "Начало\nENVOY|RESET|middle $"]),
                ("NATIVE", ["11", "e01_cancel", ""]),
            ],
        )
        self.assertEqual(list(Feed(self.profile).resume()), [])

    def test_guards(self):
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "pdx_settings.txt").write_text("l_russian")
        a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(a.close)
        c = example()
        a.receive("COURT", c)
        a.poll()
        key = next(k for k, v in a.actions.items() if v == "speak")
        with patch.object(a, "send") as spy:
            a.receive("NATIVE", ["0", key, "wrong court"])
            a.receive("NATIVE", [str(c.ticket), "confirm", "wrong action"])
            spy.assert_not_called()
            a.receive("NATIVE", [str(c.ticket), key, "Мир или война?"])
            a.receive("NATIVE", [str(c.ticket), key, "duplicate"])
            spy.assert_called_once()
            self.assertEqual(a.input.text, "Мир или война?")
        a.receive("COURT", c)
        self.assertFalse(a.actions)
        a.task = (None, c, "council", "", True)
        panel = Panel(a)
        panel.build()
        self.assertFalse(panel.actions)

    def controller(self):
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "run").mkdir()
        (self.profile / "pdx_settings.txt").write_text('"language"={version=0 value="l_russian"}')
        a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(a.close)
        a.receive("COURT", example())
        return a

    def test_hud_and_language(self):
        gui = (ROOT / "living/gui/envoy.gui").read_text()
        self.assertEqual(gui.count("button_standard ="), 1)
        self.assertIn("GetScriptedGui('envoy_call')", gui)
        self.assertNotIn("envoy_hear_petition", gui)
        a = self.controller()
        self.assertTrue(russian_settings(self.profile))
        self.assertFalse(a.ru)  # Active CK3 language wins over older settings on disk.
        a.poll()
        self.assertFalse(set(a.actions.values()) & {"hear", "lang", "refresh", "petition"})
        a.receive("LOCALE", ["ru"])
        self.assertTrue(a.ru)
        self.assertIn("Общий совет", Panel(a).build())
        a.receive("LOCALE", ["en"])
        self.assertFalse(a.ru)
        (self.profile / "pdx_settings.txt").write_text(
            '"other"={value="l_russian"} "language"={value="l_english"}'
        )
        self.assertFalse(russian_settings(self.profile))

    def test_reopen_and_sync_protect_active_debate(self):
        a = self.controller()
        self.assertIn("envoy_auto_sync", Panel(a).build())
        a.reports = "domain"
        changed = copy.deepcopy(a.court)
        changed.reason = "sync"
        changed.ticket += 1
        changed.gold += 1
        a.receive("COURT", changed)
        self.assertEqual(a.reports, "domain")
        self.assertEqual(a.court.gold, 19)
        a.propose("chancellor")
        self.assertNotIn("envoy_auto_sync", Panel(a).build())
        a.dirty = False
        a.receive("OPEN", ["0"])
        self.assertFalse(a.dirty)
        a.receive("OPEN", [str(a.court.ticket)])
        self.assertTrue(a.dirty)
        self.assertEqual(a.motion, "chancellor")
        a.pending = (44, {"marshal"}, -100)
        a.poll()
        self.assertIsNone(a.pending)
        read = (a.profile / "run/envoy_inbox.txt").read_text()
        self.assertIn("REASON = sync", read)
        self.assertNotIn("envoy_sign", read)

    @recorded
    def test_hearing_once_and_no_replay(self):
        a = self.controller()
        event = next(c for c in reports(ROOT / "validation/native-events-en.txt") if c.reason == "petition")
        self.assertEqual(event.locale, "en")
        self.assertEqual(event.request, (event.petitioner_id, 5))
        self.assertTrue(event.accepts_request())
        with patch.object(a, "send") as spy:
            a.replaying = True
            a.receive("COURT", copy.deepcopy(event))
            a.poll()
            spy.assert_not_called()
            a.replaying = False
            stale = copy.deepcopy(event)
            stale.request = (event.petitioner_id + 1, 5)
            a.receive("COURT", stale)
            self.assertEqual(a.court.reason, "lapsed")
            a.poll()
            spy.assert_not_called()
            a.receive("COURT", event)
            a.poll()
            a.poll()
            spy.assert_called_once_with(True, opening=True)
            self.assertEqual(a.motion, "steward")

    @recorded
    def test_petition_receipts_do_not_replay(self):
        a = self.controller()
        a.feed.path = ROOT / "validation/native-events-en.txt"
        for kind, value in a.feed.poll():
            if kind in ("DEFER", "DISMISSED"):
                a.receive(kind, value)
                self.assertIn("No payment" if kind == "DEFER" else "5 opinion", a.status.text)
                self.assertIsNone(a.task)
        replay = Feed(self.profile)
        replay.path = a.feed.path
        self.assertTrue(all(kind not in ("DEFER", "DISMISSED", "OPEN") for kind, _ in replay.resume()))

    @recorded
    def test_real_game_results(self):
        en = reports(ROOT / "validation/native-events-en.txt")
        self.assertEqual([c.people["chancellor"]["opinion"] for c in en[1:4]], [-2, -2, -7])
        self.assertEqual([c.gold for c in en[1:4]], [18, 18, 18])
        ru = reports(ROOT / "validation/native-events-ru.txt")
        heard, stale = (c for c in ru if c.reason == "petition")
        self.assertTrue(heard.accepts_request())
        self.assertFalse(stale.accepts_request())
        signed = next(c for c in ru if c.reason == "sealed")
        self.assertEqual(heard.gold - signed.gold, 5)
        self.assertEqual(heard.people["marshal"]["opinion"] - signed.people["marshal"]["opinion"], 3)
        self.assertEqual(signed.people["chancellor"]["opinion"] - heard.people["chancellor"]["opinion"], 2)
        self.assertEqual(ru[-1].people["neighbor"]["opinion"], stale.people["neighbor"]["opinion"] - 5)

    def test_stale_terms_never_substitute_paid_peace(self):
        c = self.controller().court
        for offer, code in (("pact", 3), ("tribute", 6)):
            c.business = c.terms["peer"] = offer
            c.petitioner_id = c.people["peer"]["id"]
            c.request = c.petitioner_id, code
            self.assertTrue(c.accepts_request())
            c.request = c.petitioner_id, 9 - code
            self.assertFalse(c.accepts_request())

    def test_options_in_both_languages(self):
        event = (ROOT / "living/events/envoy_audience.txt").read_text().split("envoy_audience.2 = {")[1]
        self.assertEqual(event.count("option = {"), 3)
        self.assertEqual(event.count("trigger = { envoy_current_case = yes }"), 2)
        self.assertNotIn("envoy_sign =", event)
        self.assertEqual(event.count("REASON = petition"), 1)
        self.assertIn("modifier = envoy_dismissed years = 1", event)
        self.assertIn("name = envoy_petition_rest days = 60", event)
        for lang in ["english", "russian"]:
            loc = (ROOT / f"living/localization/{lang}/envoy_l_{lang}.yml").read_text()
            for key in set(re.findall(r"envoy_event_\w+", event)):
                self.assertEqual(loc.count(" " + key + ":"), 1, key)
            for num in ("−5", "−15", "+10", "−10%", "+15%", "+12%", "−50", "60"):
                self.assertIn(num, loc)
            for line in loc.splitlines():
                if "envoy_event_" in line:
                    self.assertEqual(len(re.findall(r"#(?:P|N|bold) ", line)), line.count("#!"))

    def test_safe_wrap(self):
        msg = "Владыка! " + "Щ" * 700 + " a [GetPlayer] #! $MALICIOUS$ @token! {} " + chr(34) + "\\"
        clean = literal(msg)
        self.assertFalse(set('[]#@$"{}\\') & set(clean))
        rows = lines(msg)
        self.assertEqual("".join(rows).replace(" ", ""), clean.replace(" ", ""))
        self.assertTrue(all(measure(row, 16) <= 674 for row in rows))

    def test_layout_matrix(self):
        panels = dict(samples(self.profile))
        self.assertEqual(len(panels), 42)
        for name, gui in panels.items():
            with self.subTest(case=name):
                self.assertEqual(gui.count("{"), gui.count("}"))
                self.assertNotIn("onclick", gui)
                self.assertNotIn("on_start", gui)
                self.assertIn("layer = top", gui)
                for x, y, w, h in re.findall(r"position = \{ (\d+) (\d+) \} size = \{ (\d+) (\d+) \}", gui):
                    self.assertLessEqual(int(x) + int(w), 1220)
                    self.assertLessEqual(int(y) + int(h), 710)
                for width, size, shown in re.findall(
                    r"size = \{ (\d+) \d+ \}\s*autoresize = no align = \w+ fontsize = (\d+)[^\n]*\s*[^\n]*raw_text = \"#\w+ (.*?)#!\"",
                    gui,
                ):
                    self.assertLessEqual(measure(shown, int(size)), int(width))
        self.assertIn("raw_tooltip", panels["en-long"])
