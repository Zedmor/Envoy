"""Only a live sender can open a private exchange, with the player's consent."""

import json
import sys
import tempfile
import tkinter as tk
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import incoming
import sittings
from council import audience, exchange
from courier import Post
from native import NativeCouncil, Panel

from lab.example_court import example


class IncomingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name)
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "run").mkdir()
        (self.profile / "pdx_settings.txt").write_text("l_english")
        self.a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(self.a.close)
        self.c = c = example()
        c.people["visitor"] = dict(c.people["chancellor"])
        c.here = {"visitor"}
        c.counties = [{"county": "Stone", "control": 85}, {"county": "Brook", "control": 30}]
        c.add("CONTACTING", ["1", "1002", "4", "meeting", "Henry"])

    def accept(self):
        c = self.c
        c.reason = "meeting"
        c.add("INITIATED", ["yes"])
        self.a.receive("COURT", c)

    @staticmethod
    def answer(role):
        return {
            "lines": [{"role": role, "speech": "Who will keep order?"}],
            "offer": "none",
            "reactions": {role: 0},
        }

    def draft(self):
        c = self.c
        c.incoming = {}
        self.a.receive("COURT", c)
        self.a.poll()
        draft = deepcopy(c)
        draft.reason = "composing"
        draft.ticket = 555
        draft.people["guest"] = draft.people["spouse"]
        draft.add("CONTACTING", ["2", "1005", "8", "letter", "Matilda"])
        draft.add("INK", ["555"])
        return draft

    def test_unsolicited_mail_ready_before_notification(self):
        a = self.a
        draft = self.draft()
        with patch("stream.Preview.__call__", return_value=self.answer("spouse")) as model:
            a.receive("COMPOSE", draft)
            a.receive("COMPOSE", draft)
            self.assertFalse(a.court.incoming)
            self.assertNotIn("envoy_announce_letter = yes", a.post.path.read_text())
            a.post.writing[0].result(timeout=3)
            a.post.poll()
            self.assertIn("envoy_announce_letter = yes", a.post.path.read_text())
            self.assertFalse(a.court.incoming)
            a.receive("NOTIFIED", ["1234", "101", "2", "123", "1005"])
            self.assertFalse(a.court.incoming)
            a.receive("NOTIFIED", ["1234", "101", "2", "555", "1005"])
            self.assertIn("Inbox · 1", Panel(a).build())
            self.assertNotIn("Who will keep order?", Panel(a).build())
            a.post.close()
            a.post = Post(a)
            a.post.poll()
            report = deepcopy(self.c)
            report.ticket += 1
            report.reason = "private"
            report.people["guest"] = report.people["spouse"]
            report.add("INITIATED", ["yes"])
            a.receive("COURT", report)
            a.receive("COURT", report)
            self.assertFalse(a.hearing or a.task)
            self.assertIn("Who will keep order?", Panel(a).build())
            self.assertEqual(len(a.db.history(report, "spouse")), 1)
            a.dispatch("business", "")
            inbox = Panel(a).build()
            self.assertIn("Already read", inbox)
            self.assertIn("Who will keep order?", inbox)
            self.assertEqual(len(list(a.post.letters(report))), 1)
            model.assert_called_once()

    def test_failed_writer_stays_silent(self):
        draft = self.draft()
        a = self.a
        with patch("stream.Preview.__call__", side_effect=RuntimeError("offline")):
            a.receive("COMPOSE", draft)
            a.post.worker.submit(lambda: None).result(timeout=3)
            a.post.poll()
            self.assertFalse(a.post.ready or a.court.incoming)
            self.assertNotIn("envoy_announce_letter = yes", a.post.path.read_text())

    def test_click_opens_only_the_matching_prepared_letter_once(self):
        draft = self.draft()
        a = self.a
        click = ["1234", "101", "1005", "Read letter №5"]
        with patch("stream.Preview.__call__", return_value=self.answer("spouse")) as model:
            a.receive("COMPOSE", draft)
            a.post.writing[0].result(timeout=3)
            a.post.poll()
            self.assertIsNone(a.post.notice(a.court, click))
            a.receive("NOTIFIED", ["1234", "101", "2", "555", "1005"])
            a.receive("MAILBOX", click[:-1] + ["Read letter №3"])
            self.assertIsNone(a.mail_link)
            a.motion = "steward"
            a.receive("MAILBOX", click)
            self.assertIsNone(a.mail_link)
            self.assertEqual(a.motion, "steward")
            a.motion = None
            a.receive("MAILBOX", click)
            text = Panel(a).build()
            self.assertIn("envoy_follow_letter", text)
            self.assertIn("envoy_contact_number", text)
            self.assertIn("envoy_ink", text)
            self.assertIn("(CFixedPoint)555", text)
            self.assertNotIn("Who will keep order?", text)
            report = deepcopy(self.c)
            report.ticket += 1
            report.reason = "private"
            report.people["guest"] = report.people["spouse"]
            report.add("INITIATED", ["yes"])
            a.receive("COURT", report)
            self.assertIsNone(a.mail_link)
            self.assertEqual(a.room, "spouse")
            self.assertIn("Who will keep order?", Panel(a).build())
            a.dispatch("room_council", "")
            a.receive("MAILBOX", click)
            self.assertEqual(a.room, "spouse")
            self.assertEqual(len(a.db.history(report, "spouse")), 1)
            model.assert_called_once()

    def test_inbox_is_passive_until_accepted(self):
        c, a = self.c, self.a
        c.reason = "sync"
        a.receive("COURT", c)
        self.assertIsNone(a.hearing)
        self.assertIsNone(a.task)
        a.reports = "business"
        panel = Panel(a).build()
        self.assertIn("Unrest in the counties", panel)
        self.assertIn("Unread · 1", panel)
        self.assertIn("Meeting request", panel)
        self.assertIn("Inbox · 1", panel)
        self.assertIn("envoy_receive_contact", panel)
        self.assertIn("envoy_pass_contact", panel)
        self.assertIn("envoy_contact_number", panel)
        self.assertIn("(uint32)1002", panel)
        self.assertFalse(a.db.history(c, "chancellor"))
        self.accept()
        self.assertEqual((a.room, a.hearing), ("meeting", c.ticket))
        self.assertNotIn("Inbox ·", Panel(a).build())
        self.assertFalse(a.reports)

    def test_local_opener_preserves_private_channel_and_consent(self):
        c, a = self.c, self.a
        self.accept()

        def invoke(prompt, shape):
            data = json.loads(prompt.splitlines()[-1])
            self.assertEqual(data["unsolicited"]["county"], "Brook")
            self.assertEqual(data["unsolicited"]["initiator"], "chancellor")
            self.assertEqual(set(data["present"]), {"chancellor"})
            self.assertNotIn("ruler_says", data)
            self.assertNotIn("scheduled_petition", data)
            self.assertFalse(data["petition"])
            self.assertEqual(shape["properties"]["lines"]["maxItems"], 1)
            self.assertIn("chancellor", data["available_offers_by_maker"])
            return dict(self.answer("chancellor"), offer="chancellor")

        answer = audience(c, a.room, "English", [], {}, True, invoke=invoke)
        a.db.record(c, a.room, exchange(c, "", answer))
        a.remember_deal(c, a.room, answer)
        self.assertEqual(a.active_deal().code, "reeves")
        self.assertFalse((self.profile / "run/envoy_inbox.txt").exists())
        self.assertEqual(a.db.history(c, "chancellor")[0]["initiated"], 1)
        self.assertFalse(a.db.history(c, "council", True))
        self.assertFalse(a.db.recall(c, "spouse"))
        a.receive("COURT", deepcopy(c))
        self.assertIsNone(a.hearing)
        self.assertIn("Unrest in the counties", Panel(a).build())

    def test_no_duplicate_or_substitute_speaker(self):
        c, a = self.c, self.a
        self.accept()
        for answer in (
            self.answer("marshal"),
            dict(self.answer("chancellor"), reactions={"chancellor": 1}),
            dict(self.answer("chancellor"), lines=self.answer("chancellor")["lines"] * 2),
        ):
            with self.assertRaises(ValueError):
                audience(c, "meeting", "English", [], {}, True, invoke=lambda *_, reply=answer: reply)
        c.incoming["person"] = 1001
        self.assertFalse(incoming.sender(c, "meeting"))
        a.receive("COURT", deepcopy(c))
        self.assertIsNone(a.hearing)
        c.incoming["person"] = 1002
        c.here.add("marshal")
        c.invited.add(1001)
        self.assertFalse(incoming.sender(c, "meeting"))
        c.add("CONTACTING", ["2", "1002", "unknown", "letter", "Henry"])
        self.assertEqual(c.incoming["serial"], 1)

    def test_letter_is_a_new_message_and_player_reply_uses_courier(self):
        c, a = self.c, self.a
        c.reason = "private"
        c.people["guest"] = dict(c.people["spouse"])
        c.routes["spouse"] = 7
        c.heir = "Prince James"
        c.add("CONTACTING", ["2", "1005", "8", "letter", "Matilda"])
        c.add("INITIATED", ["yes"])
        a.receive("COURT", c)
        self.assertEqual((a.room, a.hearing), ("spouse", c.ticket))

        def invoke(prompt, shape):
            data = json.loads(prompt.splitlines()[-1])
            self.assertEqual(data["unsolicited"]["heir"], c.heir)
            self.assertEqual(data["unsolicited"]["delivery"], "letter")
            self.assertNotIn("correspondence", data)
            return self.answer("spouse")

        result = audience(c, "spouse", "English", [], {}, True, invoke=invoke)
        a.db.record(c, "spouse", exchange(c, "", result))
        a.hearing = None
        a.input.insert("1.0", "Tell me what troubles you.")
        a.send()
        seq, _, _, _, phase, days, _ = a.post.active(c)[0]
        self.assertEqual((phase, days), ("posting", 7))
        self.assertFalse(a.post.load(seq)[0].incoming)
        self.assertFalse(a.task)
        self.assertFalse(incoming.sender(c, "meeting"))
        self.assertFalse(incoming.sender(c, "marshal"))

    def test_dissent_can_prompt_a_private_follow_up(self):
        c = self.c
        c.sitting = {"office": "marshal", "serial": 1}
        c.people["bench_spymaster"] = c.people["spymaster"]
        votes = {"liege": "relief", "bench_spymaster": "customs"}
        script = sittings.instruction(c, votes, "relief")
        self.assertIn("WHO = var:envoy_bench_spymaster TOPIC = 9", script)
        self.assertNotIn("WHO = var:envoy_liege", script)
        self.assertNotIn("envoy_offer_contact", sittings.instruction(c, votes, "abstain"))
        c.incoming.update(topic="9", decision="Ease dues")
        self.assertEqual(incoming.brief(c, "chancellor")["witnessed_result"], "Ease dues")
