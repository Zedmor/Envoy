"""A private courier, an actual veto and two views of the same war."""

import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import diplomacy
from bridge import resolution_script
from council import audience
from courier import Post
from native import NativeCouncil, Panel
from research import Enquiries, permitted
from stream import Preview

from lab.example_court import example, war_court


def frontier():
    c = example()
    c.people["peer"]["land"] = "Eastwatch"
    c.routes["peer"] = 7
    c.terms["peer"] = "tribute"
    c.add("DIP", ["ready"])
    return c


def hearing():
    c = war_court()
    c.add("DIP", ["ready"])
    c.add("WAR_ROLL", ["attacker"])
    c.add("WAR_ROLL", ["defender"])
    c.add("WAR_ALLY", ["attacker", "2020", "Lord Robin", "310", "60"])
    c.add("DIP", ["candidate", "2020", "Lord Robin"])
    c.add("POST", ["m_choice", "7"])
    c.add("DIP", ["pledge", "2020", "Lord Robin", "889", "Baron Rowan"])
    c.add("DIP", ["valid"])
    return c


class Missions(unittest.TestCase):
    def test_bounded_authority_route_and_recall(self):
        c = frontier()
        self.assertEqual([i.kind for i in diplomacy.options(c) if i.role == "peer"], [1, 2, 3, 4])
        for item in diplomacy.options(c):
            script = diplomacy.instruction(c, item)
            self.assertIn("var:envoy_ticket = 9876", script)
            self.assertNotIn("Josias", script)
            if item.kind:
                self.assertIn("LEG = 7 ROUND = 14", script)
                self.assertIn("var:envoy_peer", script)
            if item.kind in (1, 2, 3):
                self.assertIn("cp:councillor_chancellor = var:envoy_chancellor", script)
        for role, leg, kind in (("peer", 4, 2), ("guest", 7, 2), ("peer", 7, 5), ("peer }", 7, 2)):
            with self.assertRaises(ValueError):
                diplomacy.instruction(c, diplomacy.Writ("send", role, kind, leg))
        c.add("DIP", ["stage", "2", "2", "7"])
        self.assertEqual(diplomacy.options(c), [diplomacy.Writ("recall")])
        self.assertIn("envoy_m_close", diplomacy.instruction(c, diplomacy.Writ("recall")))

    def test_counteroffer_and_changed_funds(self):
        c = frontier()
        c.add("DIP", ["counter", "3"])
        item = diplomacy.Writ("accept")
        self.assertIn("var:envoy_m_counter = 3", diplomacy.instruction(c, item))
        self.assertFalse(any(x.kind for x in diplomacy.options(c)))
        c.gold = 9
        with self.assertRaises(ValueError):
            diplomacy.instruction(c, item)
        self.assertIn(
            "remove_variable = envoy_m_counter", diplomacy.instruction(c, diplomacy.Writ("decline"))
        )
        del c.diplomacy["counter"]
        c.terms.pop("peer")
        c.bids.append(["peer", "halfyear"])
        self.assertEqual([i.kind for i in diplomacy.options(c) if i.role == "peer"], [1, 2, 4])
        del c.people["chancellor"]
        self.assertEqual([i.kind for i in diplomacy.options(c) if i.role == "peer"], [4])

    def test_scope_and_intelligence(self):
        c = frontier()
        c.add("DIP", ["intel", "Lady Viola", "600", "1", "1099", "7"])
        self.assertEqual(diplomacy.evidence(c), {})
        self.assertEqual(Post.isolate(c, "peer").diplomacy, {})
        self.assertFalse(permitted(c, "council", "marshal", "diplomacy"))
        c.add("DIP", ["published"])
        tools = Enquiries(".", c, "council", Preview(c, "council"))
        self.assertEqual(
            tools.call("court_diplomacy", {"speaker": "marshal"})["dated_report_not_current_strength"][
                "days_to_arrive"
            ],
            7,
        )
        self.assertIsNone(tools.call("court_diplomacy", {"speaker": "peer"}))
        self.assertFalse(permitted(c, "peer", "peer", "diplomacy"))
        self.assertFalse(permitted(c, "marshal", "marshal", "diplomacy"))
        self.assertIn("Viola", " ".join(diplomacy.summary(c)))

    def test_conditional_vote_checks(self):
        c = hearing()
        self.assertFalse(diplomacy.marshal_support(c))
        c.add("DIP", ["shown"])
        self.assertTrue(diplomacy.marshal_support(c))
        self.assertIn("marshal backs", " ".join(diplomacy.summary(c)))
        for state in ("enemy_truce", "enemy_ally", "oath"):
            c.states = {state}
            self.assertFalse(diplomacy.marshal_support(c))
        c.states.clear()
        c.enemy["id"] = 399
        self.assertFalse(diplomacy.evidence(c))
        c.enemy["id"] = 889
        c.add("WAR_ALLY", ["defender", "3050", "Lord Barr", "500", "5"])
        self.assertFalse(diplomacy.marshal_support(c))
        c.add("CALL_CHECK", ["defender", "3050", "blocked"])
        self.assertTrue(diplomacy.marshal_support(c))
        c.add("CALL_CHECK", ["attacker", "2020", "busy"])
        self.assertFalse(diplomacy.evidence(c))

    def test_commitments_and_opposition_stand(self):
        for condition, expected in (("informed", "aye"), ("opposition", "nay"), ("commitment", "nay")):
            c = hearing()
            c.add("DIP", ["shown"])
            if condition == "opposition":
                c.add("BOND", ["marshal", "opposition"])
            promises = {"marshal": "nay"} if condition == "commitment" else {}
            votes = {r: expected if r == "marshal" else "aye" for r in c.members("council")}
            reply = Mock(
                return_value={
                    "ballots": {r: {"vote": v, "reason": "The seal is sound."} for r, v in votes.items()},
                    "reactions": dict.fromkeys(votes, 0),
                }
            )
            reply.tools = None
            result = audience(
                c, "council", "Speak", [], {}, False, reply, motion="war", commitments=promises
            )
            motion = json.loads(reply.call_args.args[0].splitlines()[-1])["motion"]
            self.assertEqual(motion["committed_votes"]["marshal"], expected)
            self.assertIn("assurance", motion["evidence"])
            self.assertEqual(result["votes"], votes)
            if expected == "aye":
                self.assertIn("envoy_support_shown", resolution_script(c, "war", votes))

    def test_request_does_not_declare_or_duplicate(self):
        c = hearing()
        del c.diplomacy["pledge"]
        item = diplomacy.options(c)[0]
        script = diplomacy.instruction(c, item)
        self.assertIn("envoy_foe", script)
        self.assertIn("KIND = 5", script)
        self.assertNotIn("start_war", script)
        c.add("DIP", ["debt", "Lady Anne"])
        self.assertEqual(diplomacy.options(c), [])

    def test_expiry_and_malformed_receipts_do_not_authorise_terms(self):
        c = frontier()
        c.add("DIP", ["counter", "2"])
        accept = diplomacy.Writ("accept")
        self.assertIn("9 gold", diplomacy.explain(c, accept))
        self.assertIn("has_variable = envoy_m_counter", diplomacy.instruction(c, accept))
        c.diplomacy = {"ready": True}
        for fields in (
            ["stage", "2", "3", "nan"],
            ["stage", "2", "6", "3"],
            ["counter", "4"],
            ["candidate", "oops", "A"],
            ["pledge", "3", "A", "B", "4"],
            ["intel", "A", "600", "2", "1066", "7"],
            ["intel", "A", "-4", "0", "1", "18"],
            ["result", "9"],
        ):
            c.add("DIP", fields)
        self.assertEqual(c.diplomacy, {"ready": True})
        with self.assertRaises(ValueError):
            diplomacy.instruction(c, accept)
        c.diplomacy = {}
        self.assertEqual(diplomacy.options(c), [])

    def test_troop_estimates_and_contradictory_assurances(self):
        c = hearing()
        c.add("DIP", ["shown"])
        c.war = True
        self.assertFalse(diplomacy.marshal_support(c))
        c.war = False
        c.gold = -1
        self.assertFalse(diplomacy.marshal_support(c))
        c.gold = 100
        del c.war_allies["defender"]
        self.assertFalse(diplomacy.marshal_support(c))
        c.add("WAR_ROLL", ["defender"])
        c.add("WAR_ALLY", ["defender", "2020", "Lord Robin", "310", "60"])
        self.assertNotIn("assurance", diplomacy.evidence(c))
        c.war_allies["defender"].clear()
        c.people["marshal"]["away"] = "travel"
        self.assertFalse(diplomacy.marshal_support(c))
        del c.diplomacy["valid"]
        self.assertFalse(diplomacy.evidence(c))
        self.assertIn(diplomacy.Writ("release"), diplomacy.options(c))

    def test_identity_bound_bargains_and_rival_diplomacy(self):
        from bargains import bargaining_position

        c = frontier()
        for fields, phrase in [
            ({"war": True}, "campaign"),
            ({"ties_to_ruler": ["rival"]}, "dependence"),
            ({"opinion": -5, "troops": 1}, "outmatches"),
            ({"gold": 2}, "funding"),
            ({"gold": 30}, "freedom"),
        ]:
            c = frontier()
            c.people["peer"].update(fields)
            motives = bargaining_position(c, "peer", "peer")["consider"]
            self.assertIn(phrase, diplomacy.interest(c, "peer"))
            self.assertIn(diplomacy.interest(c, "peer"), motives)
        c.people["guest"] = dict(c.people["peer"])
        c.routes["guest"] = 18
        c.terms["guest"] = "tribute"
        self.assertFalse(any(o.role == "peer" for o in diplomacy.options(c)))
        self.assertIn(
            "set_variable = { name = envoy_balance_enabled",
            diplomacy.instruction(c, diplomacy.Writ("enable")),
        )
        c.add("DIP", ["balance"])
        c.add("DIP", ["border", "A", "B"])
        c.add("DIP", ["debt", "C"])
        self.assertIn(
            "remove_variable = envoy_balance_enabled", diplomacy.instruction(c, diplomacy.Writ("disable"))
        )
        self.assertEqual(
            diplomacy.evidence(c), {"one_year_mutual_truce": ["A", "B"], "defensive_help_owed_to": "C"}
        )

    def test_all_lab_instructions_and_native_receipts(self):
        from lab.missions import orders

        for script in orders():
            self.assertIn("var:envoy_ticket", script)
            self.assertEqual(script.count("{"), script.count("}"))
        c = hearing()
        for data in (
            {"stage": [1, 5, 7], "who": "Anne"},
            {"stage": [2, 3, 7], "who": "Anne"},
            {"called": "Anne"},
            {"counter": 3, "result": 8},
            {"debt": "Anne"},
            {"border": ["Anne", "Guy"]},
            {"result": 6},
            {"result": 7},
        ):
            c.diplomacy.update(data)
            for ru in (True, False):
                self.assertTrue(all(diplomacy.summary(c, ru)))
                for option in diplomacy.options(c):
                    self.assertTrue(diplomacy.explain(c, option, ru))
            for key in data:
                del c.diplomacy[key]

    def test_native_bilingual_and_stale_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            (profile / "mod/living/gui").mkdir(parents=True)
            (profile / "run").mkdir()
            (profile / "pdx_settings.txt").write_text("l_english")
            a = NativeCouncil(tk.Tcl(), profile)
            try:
                c = frontier()
                a.receive("COURT", c)
                a.dispatch("diplomacy", "")
                for ru in (False, True):
                    a.ru = ru
                    p = Panel(a)
                    page = p.build()
                    self.assertIn("envoy_diplomatic_orders", page)
                    self.assertIn("mission_pick_2", p.actions.values())
                    a.dispatch("mission_pick_2", "")
                    review = Panel(a).build()
                    self.assertIn("mission_confirm", review)
                    self.assertNotIn("envoy_auto_sync", review)
                    a.dispatch("mission_back", "")
                a.dispatch("mission_pick_2", "")
                c.ticket += 1
                a.dispatch("mission_confirm", "")
                self.assertFalse(a.order)
                a.dispatch("mission_pick_2", "")
                a.dispatch("mission_confirm", "")
                self.assertTrue(a.order)
                path = profile / "run/envoy_inbox.txt"
                self.assertIn("KIND = 3", path.read_text(encoding="utf-8-sig"))
                c.reason = "diplomacy"
                c.add("DIP", ["stage", "1", "3", "7"])
                a.receive("COURT", c)
                self.assertFalse(a.order)
                self.assertNotIn("envoy_m_launch", path.read_text(encoding="utf-8-sig"))
            finally:
                a.close()
