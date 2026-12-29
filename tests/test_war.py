"""Dated personal and coalition reports from an invented war hearing."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "companion"))
sys.path.insert(0, str(ROOT))

from council import audience
from politics import alliances, muster
from research import Enquiries, permitted
from stream import Preview

from lab.example_court import example, war_assembly, war_court


def briefing(c):
    c.add("OWN_ARMY", ["460", "300", "360", "400", "150", "10"])
    c.add("MUSTER", ["attacker", "1260", "900", "1100", "2", "1"])
    c.add("MUSTER", ["defender", "910", "610", "880", "3", "1"])
    for side in ("attacker", "defender"):
        c.add("WAR_ROLL", [side])
    c.add("WAR_ALLY", ["attacker", "1101", "Lady Agnes", "800", "75"])
    c.add("WAR_ALLY", ["defender", "1102", "Earl Benedict", "560", "0"])
    return c


class WarTests(unittest.TestCase):
    def test_personal_levies_are_separate_from_declaration_estimates(self):
        c = briefing(war_court())
        c.states.update({"enemy_busy", "enemy_truce", "oath"})
        c.add("PRESTIGE", ["315,72"])
        c.add("WAR_PRICE", ["0", "180", "20", "0", "0"])
        facts = muster(c)
        self.assertEqual(facts["own_strength"], 460)
        self.assertEqual(facts["prestige_before_declaration"], 315.72)
        self.assertEqual(facts["declaration_cost_whole_units"], {"prestige": 180, "piety": 20})
        self.assertEqual(facts["own_army"]["levies"], 300)
        self.assertEqual(facts["own_army"]["levy_capacity"], 360)
        self.assertEqual(facts["own_army"]["men_at_arms"], 150)
        self.assertEqual(facts["own_army"]["unraised_soldiers"], 400)
        self.assertTrue(facts["opponent_already_fighting"])
        self.assertTrue(facts["truce_reported"])
        self.assertTrue(facts["peace_oath_active"])
        self.assertEqual(facts["declaration_estimates"]["attacker"]["total"], 1260)
        self.assertEqual(facts["declaration_estimates"]["defender"]["quality_level"], 3)
        self.assertEqual(facts["opponent_strength"], 350)
        self.assertEqual(facts["cause"], "Claim")
        self.assertEqual(alliances(c)["attacker"]["if_every_inclined_ally_sent_all_soldiers"], 1260)

    def test_duplicates_blocked_and_busy(self):
        c = briefing(war_court())
        c.add("WAR_ALLY", ["attacker", "1101", "Lady Agnes", "800", "75"])
        c.add("CALL_CHECK", ["attacker", "1101", "busy"])
        for cid, check in enumerate(
            ("blocked", "hostile", "heir_is_opponent", "spouse_of_opponent", "conqueror"), 1200
        ):
            c.add("WAR_ALLY", ["attacker", str(cid), "Count", "500", "100"])
            c.add("CALL_CHECK", ["attacker", str(cid), check])
        for cid in (c.player_id, c.enemy["id"]):
            c.add("WAR_ALLY", ["attacker", str(cid), "Leader", "300", "100"])
        roll = alliances(c)["attacker"]
        self.assertEqual(len(roll["named_allies"]), 6)
        self.assertEqual(roll["passed_initial_check"], 4)
        self.assertEqual(roll["inclined_among_possible"], 1)
        self.assertEqual(roll["inclined_but_already_fighting"], 1)
        self.assertEqual(roll["if_every_inclined_ally_sent_all_soldiers"], 1260)
        self.assertEqual(
            [r["estimate"] for r in roll["named_allies"]],
            ["inclined"] + ["unavailable"] * 2 + ["unlikely"] * 3,
        )

    def test_defensive_calls_and_divided_loyalty(self):
        c = briefing(war_court())
        self.assertEqual(alliances(c)["defender"]["inclined_among_possible"], 1)
        c.add("WAR_ALLY", ["attacker", "1102", "Earl Benedict", "560", "98"])
        c.add("CALL_CHECK", ["attacker", "1101", "friend_of_opponent"])
        c.war_allies["attacker"]["1101"]["opinion"] = 15
        for side in ("attacker", "defender"):
            roll = alliances(c)[side]
            self.assertEqual(roll["inclined_among_possible"], 0)
            self.assertIn("shared_ally", roll["named_allies"][-1]["factors"])
            self.assertNotIn("if_every_inclined_ally_sent_all_soldiers", roll)

    def test_unreported_allies_and_missing_counts_remain_unknown(self):
        c = war_court()
        c.people["peer"].update(troops=300, ties_to_ruler=["ally"])
        c.add("MUSTER", ["attacker", "100", "101", "0", "2", "0"])
        c.add("MUSTER", ["defender", "", "", "", "", ""])
        c.add("OWN_ARMY", ["460", "400", "300", "1", "0", "0"])
        self.assertIsNone(muster(c)["own_army"])
        self.assertIsNone(muster(c)["declaration_estimates"])
        c.add("WAR_PRICE", ["", "", "", "", ""])
        self.assertIsNone(muster(c)["declaration_cost_whole_units"])
        c.add("WAR_PRICE", ["0"] * 5)
        self.assertEqual(muster(c)["declaration_cost_whole_units"], {})
        self.assertIsNone(alliances(c)["defender"]["passed_initial_check"])
        self.assertEqual(alliances(c)["attacker"]["named_allies"][0]["preliminary_call"], "unchecked")
        c.add("WAR_ROLL", ["defender"])
        c.add("WAR_ALLY", ["defender", "11", "Earl", "NaN", "60"])
        c.add("CALL_CHECK", ["defender", "11", "blocked"])
        self.assertEqual(alliances(c)["defender"]["passed_initial_check"], 0)
        c.add("WAR_ALLY", ["defender", "12", "Baron", "3\u00a0000", "?"])
        self.assertEqual(alliances(c)["defender"]["named_allies"][0]["estimate"], "uncertain")
        self.assertEqual(alliances(c)["defender"]["named_allies"][0]["own_strength"], 3000)

    def test_all_seated_councillors_have_only_the_two_read_only_tools(self):
        c = briefing(war_assembly())
        preview = Preview(c, "council")
        tools = Enquiries(".", c, "council", preview, war_only=True)
        self.assertEqual({d["name"] for d in tools.definitions}, {"court_muster", "court_allies"})
        for d in tools.definitions:
            self.assertEqual(d["inputSchema"]["properties"]["speaker"]["enum"], c.members("council"))
        self.assertIsNone(tools.call("court_allies", {"speaker": "magnate1"}))
        self.assertIsNone(tools.call("court_estates", {"speaker": "steward"}))
        self.assertEqual(tools.call("court_muster", {"speaker": "chaplain"}), muster(c))
        self.assertEqual(tools.call("court_allies", {"speaker": "spouse"}), alliances(c))
        self.assertEqual(tools.calls, 2)
        preview.cancel()
        self.assertIsNone(tools.call("court_allies", {"speaker": "marshal"}))

    def test_personal_and_shared_access(self):
        c = briefing(example())
        self.assertNotIn("defender", alliances(c))
        self.assertNotIn("declaration_estimates", muster(c))
        c.people["marshal"]["away"] = "travel"
        self.assertFalse(permitted(c, "council", "marshal", "muster"))
        self.assertTrue(permitted(c, "marshal", "marshal", "muster"))
        self.assertFalse(permitted(c, "peer", "peer", "allies"))
        c.people["visitor"] = dict(c.people["spouse"])
        c.here.update({"visitor", "steward"})
        self.assertTrue(permitted(c, "meeting", "spouse", "allies"))
        c.invited.add(c.people["steward"]["id"])
        self.assertFalse(permitted(c, "meeting", "spouse", "allies"))

    def test_shared_brief_and_tool_instructions_agree(self):
        for factory in (war_court, war_assembly):
            c = briefing(factory())
            voters = c.members("council")
            guests = c.war_guests()
            invoke = Mock(
                return_value={
                    **(
                        {"counsel": {r: {"speech": "I shall watch the border."} for r in guests}}
                        if guests
                        else {}
                    ),
                    "ballots": {r: {"vote": "aye", "reason": "Defend the claim."} for r in voters},
                    "reactions": dict.fromkeys(voters + guests, 0),
                }
            )
            invoke.tools = Enquiries(".", c, "council", Preview(c, "council"), war_only=True)
            result = audience(c, "council", "Can they muster so many?", [], {}, False, invoke, motion="war")
            prompt = invoke.call_args.args[0]
            self.assertNotIn("Never use tools", prompt)
            self.assertIn("court_allies", prompt)
            self.assertEqual(list(result["votes"]), voters)
            brief = json.loads(prompt.splitlines()[-1])["war_brief"]
            self.assertEqual(brief["forces"]["own_strength"], 460)
            self.assertEqual(brief["alliances"]["defender"]["passed_initial_check"], 1)
            self.assertNotIn("named_allies", brief["alliances"]["attacker"])
            self.assertEqual("accounts" in brief, not guests)
            invoke.tools = None
            audience(c, "council", "Speak.", [], {}, False, invoke, motion="war")
            self.assertIn("Lady Agnes", invoke.call_args.args[0])
