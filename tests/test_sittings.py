"""The human attends as one officeholder in a separate court."""

import json
import sys
import tempfile
import tkinter as tk
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import sittings
from bargains import choices
from bridge import send_reactions
from council import audience, exchange
from native import NativeCouncil, Panel

from lab.example_court import example


class LiegeCouncilTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name)
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "run").mkdir()
        (self.profile / "pdx_settings.txt").write_text("l_english")
        self.inbox = self.profile / "run/envoy_inbox.txt"
        self.a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(self.a.close)
        c = self.c = example()
        c.reason = "summoned"
        c.add("SITTING", ["23"])
        c.add("SEAT", ["steward"])
        c.add("PERSON", ["bench_marshal", "2202", "Baron Richard", "11", "2", "100", "1", "2", "3"])
        self.votes = {"liege": "customs", "bench_marshal": "relief"}
        self.a.receive("COURT", c)

    def response(self, role="liege"):
        return {
            "lines": [{"role": role, "speech": "What shall we ask of the villages?"}],
            "positions": self.votes,
            "reactions": dict.fromkeys(self.votes, 0),
            "offer": "none",
        }

    def test_invitation_attendance_and_scope(self):
        a, c = self.a, self.c
        self.assertEqual((a.room, a.hearing), ("sitting", c.ticket))
        self.assertEqual(c.members("sitting"), list(self.votes))
        self.assertFalse(choices(c, "sitting"))
        self.assertNotIn("bench_marshal", c.members("council"))
        for bad in [c.people["liege"]["id"], c.player_id]:
            invalid = deepcopy(c)
            invalid.people["bench_marshal"]["id"] = bad
            self.assertFalse(invalid.members("sitting"))
        c.sitting["office"] = "marshal"
        self.assertFalse(c.members("sitting"))
        with self.assertRaises(ValueError):
            sittings.check(c)

    def test_chair_opens_public_business_only(self):
        c = self.c
        c.petitioner_id = c.people["marshal"]["id"]
        c.terms["marshal"] = "sealed request"
        c.business = "sealed request"
        c.add("BID", ["marshal", "murder_assassin", "123", "Baron Gerard"])
        c.add("FRONT", ["King Tomas"])
        c.add("POLICY", ["relief"])
        self.votes = {"liege": "levies", "bench_marshal": "reserve"}

        def invoke(prompt, schema):
            data = json.loads(prompt.splitlines()[-1])
            self.assertEqual(set(data["present"]), set(self.votes))
            self.assertEqual(data["existing_policy"], "relief")
            self.assertEqual(data["enemy"], "King Tomas")
            self.assertEqual(data["player_office"], "steward")
            self.assertTrue(data["opening"])
            self.assertNotIn("sealed request", prompt)
            self.assertNotIn("Baron Gerard", prompt)
            self.assertNotIn("Robert", prompt)
            self.assertNotIn("treasury", data["situation"])
            self.assertFalse(data["available_offers_by_maker"])
            self.assertIn("positions", schema["required"])
            return self.response()

        result = audience(c, "sitting", "English", [], {}, True, invoke=invoke)
        self.assertEqual(result["positions"], self.votes)
        for bad in [
            self.response("bench_marshal"),
            dict(self.response(), positions={"liege": "levies"}),
            dict(self.response(), positions=dict(self.votes, liege="customs")),
        ]:
            with self.assertRaises(ValueError):
                audience(c, "sitting", "English", [], {}, True, invoke=lambda *args, answer=bad: answer)

    def test_abstentions_and_both_tie_breaks(self):
        c = self.c
        self.assertEqual(sittings.resolve(c, self.votes, "relief"), ("relief", 1, 2))
        for left, right in (sittings.FINANCE, sittings.FINANCE[::-1]):
            votes = {"liege": left, "bench_marshal": right}
            self.assertEqual(sittings.resolve(c, votes, "abstain"), (left, 1, 1))
            script = sittings.instruction(c, votes, "abstain")
            self.assertNotIn("add_opinion", script)
            self.assertIn("VOTE = 3", script)
        for bad in (None, {}, dict(self.votes, steward="relief"), dict(self.votes, liege="reserve")):
            with self.assertRaises(ValueError):
                sittings.resolve(c, bad, "abstain")
        with self.assertRaises(ValueError):
            sittings.instruction(c, self.votes, "raise_armies")
        c.add("SITRESULT", ["2", "1", "1", "3"])
        self.assertIn("chair broke tie", sittings.receipt(c))
        self.assertIn("Воздержание", sittings.receipt(c, True))
        with self.assertRaises(ValueError):
            sittings.instruction(c, self.votes, "relief")

    def test_reaction_and_war_decree_recheck_seats(self):
        c = self.c
        c.add("FRONT", ["King Tomas"])
        c.sitting["office"] = "chaplain"
        script = sittings.instruction(c, {"liege": "reserve", "bench_marshal": "levies"}, "levies")
        self.assertIn("DECREE = envoy_levies", script)
        self.assertIn("envoy_war_session", script)
        self.assertIn("envoy_dissented", script)
        self.assertIn("envoy_seconded", script)
        self.assertNotIn("King Tomas", script)
        changes = dict.fromkeys(self.votes, 1)
        send_reactions(self.profile, c, 15, changes, sitting=True)
        for body in (script, self.inbox.read_text()):
            for term in (
                "envoy_same_sitting = yes",
                "envoy_session_number = 23",
                "liege.cp:councillor_court_chaplain = this",
                "envoy_bench_marshal",
                "envoy_ticket = 9876",
            ):
                self.assertIn(term, body)
        for other in ({"liege": 1}, dict(changes, spouse=-1)):
            with self.assertRaises(ValueError):
                send_reactions(self.profile, c, 16, other, sitting=True)

    def test_conversation_and_binding_receipt(self):
        a, c = self.a, self.c
        self.assertFalse(sittings.positions(a))
        answer = audience(c, "sitting", "English", [], {}, True, invoke=lambda *_: self.response())
        a.db.record(c, "sitting", exchange(c, "", answer))
        self.assertEqual(sittings.positions(a), self.votes)
        panel = Panel(a)
        self.assertIn("Liege’s council", panel.build())
        self.assertIn("cast_relief", panel.actions.values())
        a.dispatch("cast_relief", "")
        refresh = deepcopy(c)
        refresh.reason = "sync"
        a.receive("COURT", refresh)
        self.assertTrue(a.order)
        a.dispatch("cast_customs", "")
        self.assertIn("DECREE = envoy_relief", self.inbox.read_text())
        final = deepcopy(c)
        final.ticket += 1
        final.reason = "ruled"
        final.add("SITRESULT", ["2", "1", "2", "2"])
        a.receive("COURT", final)
        self.assertIsNone(a.order)
        self.assertIn("envoy_idle", self.inbox.read_text())
        panel = Panel(a)
        self.assertIn("2 – 1", panel.build())
        self.assertNotIn("cast_customs", panel.actions.values())
        self.assertEqual(a.db.recall(final, "liege")[0]["sealed"], "sitting")
        self.assertFalse(a.db.recall(final, "steward"))
        self.assertFalse(a.db.history(final, "council", True))
        self.assertFalse(a.db.history(final, "liege", True))
        self.assertFalse(a.hearing)

    def test_reopening_and_replacement(self):
        a, c = self.a, self.c
        a.db.record(c, "sitting", {"positions": self.votes})
        a.receive("COURT", deepcopy(c))
        self.assertIsNone(a.hearing)
        new = deepcopy(c)
        new.people["bench_marshal"]["id"] += 1
        a.receive("COURT", new)
        self.assertEqual(a.hearing, c.ticket)
        self.assertFalse(sittings.positions(a))
        self.assertFalse(a.db.history(new, "sitting", True))
        new = deepcopy(c)
        new.sitting["serial"] += 1
        self.assertFalse(a.db.history(new, "sitting", True))
        a.receive("COURT", c)
        a.dispatch("cast_abstain", "")
        lost = example()
        lost.reason = "seat_lapsed"
        a.receive("COURT", lost)
        self.assertEqual(a.room, "council")
        self.assertIn("No new action", a.status.text)
        self.assertNotIn("envoy_apply_sitting", self.inbox.read_text())
        self.assertFalse(any(m.get("sealed") for m in a.db.recall(c, "liege")))
