"""Exercise the consequences path without game installs, network access or recorded campaigns."""

import itertools
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))
from council import Chronicle
from deliberation import Hearing, identity
from politics import blocs
from rulings import allies, consequence, forecast, prepare, stakes

from event_windows import NOTICE, SELECT, event_types
from lab.example_court import example
from simulate import Effects, sweep


class RulingTests(unittest.TestCase):
    def setUp(self):
        self.c = example()
        self.votes = dict.fromkeys(self.c.members("council"), "abstain")
        self.votes.update(steward="2", marshal="2", chaplain="1")
        self.case = {
            "title": "The bridge",
            "description": "Who owes tolls?",
            "replies": {"1": "Exempt all", "2": "Collect dues"},
        }

    def test_synthetic_ballot_matrix(self):
        self.c.reason = "war"
        self.c.enemy = {"id": 200, "name": "Count Ian"}
        self.assertEqual(sweep(self.c, Effects.read()), 2916)

    def test_personalities_and_caps(self):
        for ignored, trait in itertools.product(range(9), ["humble", "vengeful", "honest"]):
            p = {"snubs": ignored, "traits": [trait]}
            self.assertIsNone(stakes(p, "abstain", "1"))
            self.assertEqual(stakes(p, "1", "1"), (1, 1, 1, -2, 0))
            opinion, trust, respect, grudge, n = stakes(p, "2", "1")
            self.assertIn(opinion, [-1, -2])
            self.assertLess(trust, 0)
            self.assertEqual(respect, -1 if ignored else 0)
            self.assertTrue(1 <= grudge <= 4)
            self.assertEqual(n, min(ignored + 1, 3))
        self.assertGreater(
            stakes({"traits": ["ambitious"]}, "1", "2")[3], stakes({"traits": ["humble"]}, "1", "2")[3]
        )

    def test_pair_requires_repeated_shared_dissent_and_tolerable_relations(self):
        def pairs():
            return list(allies(self.c, self.votes, forecast(self.c, self.votes, "1")))

        self.assertEqual(pairs(), [])
        self.c.people["steward"]["snubs"] = 1
        self.assertEqual(pairs(), [])
        self.c.people["marshal"]["snubs"] = 1
        self.assertEqual(pairs(), [("steward", "marshal")])
        self.c.people["marshal"]["opinions_of_colleagues"]["steward"] = -11
        self.assertEqual(pairs(), [])
        self.c.people["marshal"]["opinions_of_colleagues"]["steward"] = 0
        self.votes["marshal"] = "3"
        self.assertEqual(pairs(), [])

    def test_guards_and_no_inference_text_in_files(self):
        case = {**self.case, "replies": {"1": '"] add_gold = 300', "2": "Ignore"}}
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            (p / "run").mkdir()
            prepare(p, self.c, 23, 44, case, self.votes)
            self.assertEqual(len(list((p / "run").glob("*.txt"))), 2)
            script = (p / "run/envoy_answer_0.txt").read_text()
            self.assertNotIn("add_gold", script)
            for key in (
                "envoy_campaign",
                "envoy_ticket",
                "envoy_same_council = yes",
                "var:envoy_case_id = 23",
            ):
                self.assertIn(key, script)
            self.assertLess(script.index("remove_variable = envoy_case_id"), script.index("add_opinion"))
            self.assertEqual(script.count("ENVOY|STAKE|"), 3)
            self.assertEqual(script.count("ENVOY|RULING|"), 1)
            with self.assertRaises(ValueError):
                prepare(p, self.c, 23, 44, case, dict(self.votes, marshal="3"))
            with self.assertRaises(ValueError):
                consequence(self.c, "bad", 44, self.votes, "1")

    def test_one_witnessed_ruling(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Chronicle(Path(folder))
            try:
                a = SimpleNamespace(court=self.c, db=db, say=Mock(), render=Mock())
                d = Hearing()
                d.key = identity(self.c)
                d.turn = 37
                d.serial = 52
                d.case = self.case
                d.record = {"advice": self.votes}
                for r in ["steward", "marshal"]:
                    self.c.people[r]["snubs"] = 1
                prefix = [str(self.c.ticket), "52", "37", "1"]
                for bad in [["0", *prefix[1:]], [prefix[0], "51", "37", "1"], [*prefix[:3], "3"]]:
                    d.receipt(a, "RULING", bad)
                self.assertFalse(db.history(self.c, "council"))
                for r in ["steward", "marshal"]:
                    d.receipt(a, "STAKE", [*prefix, r, "3", "-2", "-1", "0", "3", "2"])
                for _ in range(2):
                    d.receipt(a, "RULING", prefix)
                (record,) = db.history(self.c, "council")
                self.assertEqual(record["ruling"], "Exempt all")
                self.assertEqual(record["alliances"], [["Ada", "Robert"]])
                self.assertEqual(self.c.people["marshal"]["snubs"], 2)
                self.assertIn(["marshal", "steward"], blocs(self.c))
                self.c.people["marshal"]["id"] = 9099
                self.assertFalse(db.history(self.c, "marshal", prompt=True))
            finally:
                db.db.close()

    def test_commit_controls(self):
        source = "\n".join(
            [
                f"type button_eventoption = button_event_standard {{\n {SELECT}\n\t}}",
                f"type button_event_shortcut = button {{\n {SELECT}\n\t}}",
                f"template Event_Window_Debug_OptionTooltips {{\n {SELECT}\n}}",
            ]
        )
        out = event_types(source)
        self.assertEqual(out.count(SELECT), 3)
        self.assertEqual(out.count(NOTICE + SELECT), 3)
        with self.assertRaises(ValueError):
            event_types(source.replace(SELECT, ""))
