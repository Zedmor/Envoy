"""Design invariants for the offline study. No game or model required."""

import json
import unittest
from itertools import product

from lab.diplomacy import AID, LETTERS, compare, hearing, outcome, render


class DiplomacyStudyTests(unittest.TestCase):
    def test_voting_guest_comparison(self):
        for guests, lost, gained in ((1, 80, 0), (2, 160, 80), (3, 880, 80)):
            table = compare(guests)
            self.assertEqual(table.total(), 3 ** (5 + guests))
            self.assertEqual((table[True, False], table[False, True]), (lost, gained))
        binary = compare(1, ("aye", "nay"))
        self.assertEqual((binary[True, False], binary[False, True]), (10, 0))

    def test_only_current_disclosed_assurance_can_sway_marshal(self):
        baseline = hearing("none", "none")
        self.assertFalse(baseline["approved"])
        for letter in ("private", "lapsed"):
            self.assertEqual(hearing(letter, "none"), baseline)
        self.assertTrue(hearing("shown", "none")["approved"])
        self.assertTrue(hearing("none", "pledged")["approved"])
        self.assertFalse(hearing("none", "withdrawn")["approved"])

    def test_pending_help_does_not_pay_or_create_debt(self):
        for letter, aid in product(LETTERS, AID):
            pending = outcome(letter, aid, "war")
            self.assertEqual(pending["gold"], 0)
            self.assertFalse(pending["ally_return"] or pending["vassal_return"])
            self.assertEqual(pending["tyranny"], 0 if letter == "shown" or aid == "pledged" else 10)
            for decision in ("wait", "truce"):
                result = outcome(letter, aid, decision)
                self.assertFalse(result["ally_return"] or result["vassal_return"] or result["tyranny"])
                self.assertEqual(
                    (result["gold"], result["months"]), (-15, 12) if decision == "truce" else (0, 0)
                )

    def test_parties_can_follow_through_independently(self):
        joined = outcome("private", "pledged", "war", joined=True)
        self.assertTrue(joined["ally_return"])
        self.assertEqual(joined["gold"], 0)
        self.assertFalse(joined["vassal_return"])
        paid = outcome("shown", "pledged", "war", paid=True)
        self.assertTrue(paid["vassal_return"])
        self.assertEqual(paid["gold"], 10)
        self.assertFalse(paid["ally_return"])
        self.assertEqual(outcome("private", "none", "war", joined=True)["tyranny"], 10)

    def test_cannot_resolve_a_lapsed_or_untriggered_promise(self):
        for letter, aid, decision, evidence in (
            ("lapsed", "pledged", "war", {"joined": True}),
            ("shown", "withdrawn", "war", {"paid": True}),
            ("shown", "pledged", "truce", {"paid": True}),
            ("private", "none", "wait", {"joined": True}),
            ("unknown", "none", "war", {}),
            ("shown", "none", "unknown", {}),
        ):
            with self.assertRaises(ValueError):
                outcome(letter, aid, decision, **evidence)

    def test_preview_contains_each_combination(self):
        page = render()
        cases = json.loads(page.split("const cases = ")[1].splitlines()[0])
        self.assertEqual(set(cases), {f"{letter}-{aid}" for letter, aid in product(LETTERS, AID)})
        self.assertTrue(cases["shown-pledged"]["fulfilled"]["ally_return"])
        self.assertFalse(cases["shown-pledged"]["war"]["ally_return"])
        self.assertEqual(cases["shown-pledged"]["fulfilled"]["gold"], 10)
