"""An opponent can assent to one withdrawal. A discussion alone cannot execute it."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import separate_peace
from bargains import choices, instruction, read_effect
from council import audience

from lab.example_court import example


def war():
    c = example()
    c.war = c.people["peer"]["war"] = True
    c.gold = 25
    for code in separate_peace.PRICES:
        c.add("BID", ["peer", code, "56", "Duke of Hill"])
    return c


class Peace(unittest.TestCase):
    def test_maker_terms_and_native_preconditions(self):
        c = war()
        items = choices(c, "peer")
        self.assertEqual(len(items), 2)
        checks = read_effect()
        self.assertIn("var:envoy_exit_war ?= scope:envoy_exit_candidate", checks)
        self.assertIn("set_variable = { name = envoy_exit_stamp", checks)
        self.assertNotIn("remove_participant", checks)
        self.assertIn(
            "primary_defender = scope:envoy_signer primary_attacker = scope:envoy_partner", checks
        )
        for key, item in items.items():
            for ru in (False, True):
                self.assertIn("40", item.detail(ru))
                self.assertIn("Hill", item.detail(ru))
                self.assertIn("?", item.question(ru))
                self.assertEqual("25" in item.question(ru), item.code == "paid_withdrawal")

            def consent(prompt, schema, key=key):
                self.assertIn("separate_peace", prompt)
                self.assertIn(key, schema["properties"]["offer"]["enum"])
                return {
                    "lines": [{"role": "peer", "speech": "I agree."}],
                    "offer": key,
                    "reactions": {"peer": 0},
                }

            result = audience(c, "peer", "What terms?", [], {}, invoke=consent)
            self.assertEqual(result["choice"], key)
            self.assertEqual(result["offer"], "peer")
            script = instruction(c, "peer", item)
            self.assertEqual(script.count("{"), script.count("}"))
            for guard in (
                "var:envoy_ticket = 9876",
                "is_war_leader = scope:envoy_signer",
                "NOT = { is_war_leader = scope:envoy_partner }",
                "scope:envoy_partner.var:envoy_exit_war",
                "var:envoy_exit_stamp ?= 56",
                "count = 1 is_participant",
                "has_claim_on",
                "any_target_title",
                "has_truce",
                "is_imprisoned = no",
            ):
                self.assertIn(guard, script)
            self.assertNotIn("end_war", script)
            self.assertNotIn("Duke of Hill", script)
            removed = script.index("remove_participant = scope:envoy_partner")
            verified = script.index("NOT = { is_participant = scope:envoy_partner }")
            self.assertLess(removed, verified)
            for post in ("left_war_early", "add_truce_both_ways", "ENVOY|SIGNED", "envoy_record_accord"):
                self.assertGreater(script.index(post), verified)
            if item.code == "paid_withdrawal":
                self.assertLess(script.index("gold >= 25"), removed)
                self.assertGreater(script.index("pay_short_term_gold"), verified)
            else:
                self.assertNotIn("pay_short_term_gold", script)
        self.assertNotIn("liberty_faction_war", separate_peace.WAR)

    def test_war_ended_before_receipt(self):
        c = war()
        conflict = {"started": "12 April", "name": "Claim", "attacker": "Alex", "defender": "Jean"}
        c.public = {
            "peer": {"wars": [dict(conflict, role="defend_support")]},
            "player": {"wars": [dict(conflict, role="attack_leader")]},
        }
        self.assertTrue(separate_peace.still_opposed(c, "peer", c.public))
        self.assertFalse(separate_peace.still_opposed(c, "peer", dict(c.public, player={"wars": []})))
        self.assertFalse(separate_peace.still_opposed(c, "peer", {}))

    def test_expiry_funds_and_audience(self):
        c = war()
        paid = choices(c, "peer")["peer:paid_withdrawal:56"]
        c.gold = 24
        self.assertEqual(set(choices(c, "peer")), {"peer:separate_peace:56"})
        with self.assertRaises(ValueError):
            instruction(c, "peer", paid)
        c.gold = 25
        c.people["peer"]["id"] += 1
        with self.assertRaises(ValueError):
            instruction(c, "peer", paid)
        c.people["visitor"] = c.people["peer"].copy()
        c.here = {"visitor", "steward"}
        self.assertIn(
            "remove_participant", instruction(c, "meeting", choices(c, "meeting")["peer:separate_peace:56"])
        )
        c.invited.add(c.people["steward"]["id"])
        self.assertNotIn("peer:paid_withdrawal:56", choices(c, "meeting"))
        c.bids[0][2] = "1 }"
        self.assertNotIn("peer:separate_peace:1 }", choices(c, "peer"))
        c.bids[1][2] = "57"
        with self.assertRaises(ValueError):
            instruction(c, "peer", paid)
        c.war = False
        self.assertFalse(choices(c, "peer"))
