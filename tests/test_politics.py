"""Replays of player-led war, oath and succession votes in the isolated CK3 lab."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "companion"))
sys.path.insert(0, str(ROOT))
from bridge import Feed, prepare_accord, resolve, send_reactions
from council import audience
from politics import assess, blocs, disposition, dossier, majority, response

from deploy import war_window
from lab.example_court import example, war_court

has_replays = (ROOT / "validation/defiance.txt").exists()
recorded = unittest.skipUnless(has_replays, "Local campaign replay")


class Politics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not has_replays:
            cls.war = war_court()
            cls.after = example()
            cls.after.war = True
            cls.votes = dict.fromkeys(cls.war.members("council"), "nay")
            return
        feed = Feed(ROOT)
        feed.path = ROOT / "validation/defiance.txt"
        cls.events = list(feed.poll())
        if feed.error:
            raise ValueError(feed.error)
        cls.courts = [c for kind, c in cls.events if kind == "COURT"]
        cls.record = json.loads((ROOT / "validation/defiance.json").read_text())
        cls.war = next(c for c in reversed(cls.courts) if c.reason == "war")
        cls.after = next(c for c in cls.courts if c.reason == "declared")
        cls.votes = next(e["votes"] for e in cls.record if e.get("measure") == "war")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name)
        (self.profile / "run").mkdir()
        self.path = self.profile / "run/envoy_inbox.txt"

    @recorded
    def test_live_costs_and_delayed_opposition(self):
        self.assertFalse(majority(self.votes))
        self.assertIn("oath", self.war.states)
        self.assertNotIn("oath", self.after.states)
        self.assertIn("broken", self.after.states)
        self.assertEqual(self.war.identity["tyranny"], 0)
        self.assertEqual(self.after.identity["tyranny"], 10)
        self.assertEqual(sum(k == "WARSTART" for k, _ in self.events), 1)
        self.assertTrue(self.after.war)
        self.assertTrue(any("conspiracy" in c.states for c in self.courts))
        self.assertEqual(sum(k == "OPPOSITION" for k, _ in self.events), 6)
        for member in self.war.members("council"):
            self.assertGreater(
                disposition(self.after, member)["grievance"], disposition(self.war, member)["grievance"]
            )
            self.assertLess(self.after.people[member]["opinion"], self.war.people[member]["opinion"])

    @recorded
    def test_live_successor(self):
        last = self.courts[-1]
        first = self.courts[-2]
        self.assertEqual(first.successor, last.successor)
        self.assertIn("recognised", last.states)
        self.assertEqual(last.identity["tyranny"] - first.identity["tyranny"], 5)
        for member, vote in self.record[-2]["votes"].items():
            self.assertEqual(
                last.people[member]["heir_opinion"] - first.people[member]["heir_opinion"],
                15 if vote == "aye" else -10,
            )

    def test_mandate_is_never_a_declaration(self):
        c = copy.deepcopy(self.war)
        c.enemy["name"] = "}} add_gold = 99"
        resolve(self.profile, c, "war", self.votes)
        s = self.path.read_text(encoding="utf-8-sig")
        for text in ["start_war", "add_tyranny", "add_gold", "send_interaction"]:
            self.assertNotIn(text, s)
        for text in ["envoy_same_council", "var:envoy_ticket", "envoy_opponent", "envoy_motion value = 2"]:
            self.assertIn(text, s)
        resolve(self.profile, c, "war", dict.fromkeys(self.votes, "aye"))
        self.assertIn("envoy_motion value = 1", self.path.read_text())
        self.assertEqual(self.path.read_text().count("name = envoy_ballot_"), 6)

    def test_no_missing_or_unsafe_ballots(self):
        for votes in (None, {}, {"marshal": "aye"}, dict(self.votes, marshal="} add_gold = 500")):
            with self.assertRaises(ValueError):
                resolve(self.profile, self.war, "war", votes)
        with self.assertRaises(ValueError):
            resolve(self.profile, self.after, "war", self.votes)
        with self.assertRaises(ValueError):
            resolve(self.profile, self.after, "oath", self.votes)
        with self.assertRaises(ValueError):
            prepare_accord(self.profile, self.war, "steward", confirm=True)
        self.assertFalse(self.path.exists())

    def test_personal_approaches(self):
        c = copy.deepcopy(self.war)
        person = c.people["marshal"]
        for approach, skill, good, bad in [
            ("intimidate", "martial", "cowed", "defiant"),
            ("deceive", "intrigue", "taken_in", "saw_through"),
            ("persuade", "diplomacy", "receptive", "sceptical"),
        ]:
            person["skills"] = {k: 10 for k in person["skills"]}
            c.identity["skills"][skill] = 80
            self.assertEqual(assess(c, "marshal", approach), good)
            c.identity["skills"][skill] = 0
            person["skills"] = {k: 80 for k in person["skills"]}
            self.assertEqual(assess(c, "marshal", approach), bad)
        self.assertEqual(response("saw_through", 2)[0], -2)
        with self.assertRaises(ValueError):
            send_reactions(self.profile, c, 1, {"marshal": 1}, {"marshal": "malicious"})
        self.assertFalse(self.path.exists())

    def test_alignments_are_mutual_and_change(self):
        c = copy.deepcopy(self.war)
        c.people = {r: c.people[r] for r in ("steward", "marshal")}
        c.people["steward"]["opinions_of_colleagues"]["marshal"] = 50
        c.people["marshal"]["opinions_of_colleagues"]["steward"] = -60
        self.assertEqual(blocs(c), [])
        c.people["marshal"]["opinions_of_colleagues"]["steward"] = 35
        self.assertEqual(blocs(c), [["marshal", "steward"]])

    def test_spymaster_and_foreign_consent(self):
        c = copy.deepcopy(self.war)
        c.terms["peer"] = "pact"
        spy = c.people["spymaster"]
        spy["skills"]["intrigue"] = 60
        plans = {c.people["peer"]["id"]: "challenge"}
        self.assertEqual(dossier(c, "peer", plans)["suspected_priority"], "challenge")
        spy["memory"]["grievance"] = 10
        self.assertNotIn("suspected_priority", dossier(c, "peer", plans))
        with self.assertRaises(ValueError):
            audience(c, "council", "English", [], plans, True, motion="peer", negotiation=(1, "peer"))

        def respond(prompt, shape):
            data = json.loads(prompt.splitlines()[-1])
            self.assertEqual(data["motion"]["negotiated_with"], c.people["peer"]["name"])
            self.assertNotIn("peer", data["present"])
            return {
                "ballots": {r: {"vote": "aye", "reason": "Peace."} for r in self.votes},
                "reactions": dict.fromkeys(self.votes, 0),
            }

        result = audience(
            c, "council", "English", [], plans, True, respond, "peer", negotiation=(c.ticket, "peer")
        )
        self.assertTrue(majority(result["votes"]))

    def test_keyboard_and_button_share_native_checks(self):
        native = """name = _show
button_standard_big = {
name = "send_button"
enabled = "[DeclareWarInteractionWindow.CanSend]"
onclick = "[DeclareWarInteractionWindow.Send]"
shortcut = confirm
}
onclick = "[CasusBelliTitleItem.OnClick]"
"""
        gui = war_window(native)
        self.assertEqual(gui.count("shortcut = confirm"), 2)
        self.assertEqual(gui.count("DeclareWarInteractionWindow.Send]"), 1)
        self.assertEqual(gui.count("GetVariableSystem.Clear('envoy_hearing')"), 2)
        self.assertIn("envoy_war_authorized", gui)
        with self.assertRaises(ValueError):
            war_window(native + native)

    def test_abstention_is_not_assent(self):
        self.assertFalse(majority({"a": "aye", "b": "abstain"}))
        self.assertFalse(majority({}))
        self.assertTrue(majority({"a": "aye", "b": "aye", "c": "nay"}))

    @recorded
    def test_reopening_does_not_repeat_war_calls(self):
        feed = Feed(ROOT)
        feed.path = ROOT / "validation/assent.txt"
        current = [v for k, v in feed.resume() if k == "COURT"]
        self.assertEqual([c.reason for c in current], ["sealed"])
        self.assertEqual(list(feed.poll()), [])
