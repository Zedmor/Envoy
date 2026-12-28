"""The agenda, private promises, public redress and native receipts."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

from bridge import Feed, prepare_accord, preview_vote, resolution_script
from council import Chronicle, audience, exchange

from engine import check_report
from lab.example_court import war_court
from simulate import reports

has_replays = (ROOT / "validation/defiance.txt").exists()
recorded = unittest.skipUnless(has_replays, "Local campaign replay")


class Petitions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name)
        (self.profile / "run").mkdir()
        self.c = war_court()
        self.votes = dict.fromkeys(self.c.members("council"), "aye")
        self.c.business = "redress"
        self.c.petitioner_id = self.c.people["marshal"]["id"]
        self.c.states.add("can_apologise")
        self.lobby = {
            "ticket": self.c.ticket,
            "sponsor": "redress",
            "measure": "redress",
            "votes": self.votes,
        }

    def test_agenda_validation(self):
        check_report(self.c)
        self.c.petitioner_id = self.c.people["peer"]["id"]
        self.assertIsNone(self.c.petitioner)
        with self.assertRaises(ValueError):
            check_report(self.c)
        self.c.business = "tribute"
        self.c.terms["peer"] = "tribute"
        self.c.gold = 19
        self.assertEqual(self.c.petitioner, "peer")
        with self.assertRaises(ValueError):
            check_report(self.c)
        self.c.gold = 30
        check_report(self.c)
        prepare_accord(self.profile, self.c, "peer", votes=self.votes)
        s = (self.profile / "run/envoy_reply.txt").read_text()
        self.assertIn("envoy_sign = { ROLE = peer TERM = tribute }", s)
        self.assertIn("REASON = refused", s)

    def test_amends_are_voluntary(self):
        text = resolution_script(self.c, "redress", self.votes)
        self.assertIn("prestige >= 50", text)
        self.assertIn("envoy_petitioner = var:envoy_marshal", text)
        self.assertNotIn("add_tyranny", text)
        for votes in (
            dict(self.votes, marshal="nay"),
            dict(self.votes, steward="abstain", chaplain="nay", chancellor="nay"),
        ):
            with self.assertRaises(ValueError):
                resolution_script(self.c, "redress", votes)
        self.c.states.clear()
        with self.assertRaises(ValueError):
            resolution_script(self.c, "redress", self.votes)

    def test_ballot_preview_never_executes(self):
        preview_vote(self.profile, self.c, 54, self.votes)
        text = (self.profile / "run/envoy_inbox.txt").read_text()
        self.assertIn("envoy_last_preview < 54", text)
        self.assertEqual(text.count("name = envoy_ballot"), len(self.votes))
        self.assertNotIn("envoy_motion", text)
        self.assertNotIn("envoy_sign", text)
        with self.assertRaises(ValueError):
            preview_vote(self.profile, self.c, 55, dict(self.votes, marshal="aye } add_gold = 99"))

    def test_canvass_and_revote(self):
        self.c.people["marshal"]["ties_to_ruler"] = ["opposition"]

        def private(prompt, shape):
            self.assertIn("private_appeal", prompt)
            self.assertEqual(shape["properties"]["offer"]["enum"], ["none"])
            return {
                "offer": "none",
                "reactions": {"marshal": 1},
                "lines": [{"role": "marshal", "speech": "I give you my word."}],
                "commitment": "aye",
            }

        result = audience(self.c, "marshal", "In private", [], {}, lobby=self.lobby, invoke=private)
        pledge = exchange(self.c, "In private", result)
        self.assertEqual(pledge["commitment"], "aye")

        def public(prompt, shape):
            self.assertNotIn("In private", prompt)
            self.assertEqual(
                shape["properties"]["ballots"]["properties"]["marshal"]["properties"]["vote"]["enum"],
                ["aye"],
            )
            return {
                "ballots": {r: {"vote": "aye", "reason": "For the peace."} for r in self.votes},
                "reactions": dict.fromkeys(self.votes, 0),
            }

        vote = audience(
            self.c,
            "council",
            "English",
            [],
            {},
            petition=True,
            motion="redress",
            commitments={"marshal": pledge["commitment"]},
            invoke=public,
        )
        self.assertEqual(vote["votes"]["marshal"], "aye")
        for room, ticket in [("marshal", 0), ("council", self.c.ticket), ("peer", self.c.ticket)]:
            with self.assertRaises(ValueError):
                audience(
                    self.c, room, "Test", [], {}, lobby=dict(self.lobby, ticket=ticket), invoke=private
                )

    def test_private_recollections_stay_with_the_witness(self):
        db = Chronicle(self.profile)
        self.addCleanup(db.db.close)
        db.record(self.c, "council", {"sealed": "oath"})
        db.record(self.c, "marshal", {"commitment": "aye", "ruler": "private letter"})
        for i in range(15):
            db.record(self.c, "council", {"ruler": str(i)})
        private = db.history(self.c, "marshal", True)
        self.assertEqual(len(private), 12)
        self.assertIn("private letter", json.dumps(private))
        for room in ["council", "steward"]:
            history = db.history(self.c, room, True)
            self.assertNotIn("private letter", json.dumps(history))
            self.assertEqual(history[0]["sealed"], "oath")
        new = copy.deepcopy(self.c)
        new.people["marshal"]["id"] = 999999
        self.assertEqual(db.history(new, "marshal", True), [])

    def test_pressure_can_win_or_backfire(self):
        from politics import response

        def private(prompt, shape):
            options = shape["properties"]["commitment"]["enum"]
            self.assertEqual(len(options), 1)
            return {
                "offer": "none",
                "lines": [{"role": "marshal", "speech": "I have answered."}],
                "reactions": {"marshal": 1},
                "commitment": options[0],
            }

        for skill, boldness, expected in [(60, -100, "aye"), (0, 100, "nay")]:
            self.c.identity["skills"]["martial"] = skill
            self.c.people["marshal"]["boldness"] = boldness
            result = audience(
                self.c,
                "marshal",
                "Do as I command.",
                [],
                {},
                lobby=self.lobby,
                invoke=private,
                approach="intimidate",
            )
            self.assertEqual(result["commitment"], expected)
            opinion, changes = response(result["outcomes"]["marshal"], 1)
            self.assertLess(opinion, 0)
            self.assertGreater(changes[-1], 0)

    def test_self_as_liege_is_an_invalid_report(self):
        self.c.people["liege"]["id"] = self.c.player_id
        with self.assertRaisesRegex(ValueError, "own audience"):
            check_report(self.c)

    def test_gallery_navigation_requires_live_action(self):
        path = self.profile / "events.txt"
        path.write_text("ENVOY|VISIT|123|marshal\n")
        f = Feed(self.profile)
        f.path = path
        self.assertEqual(list(f.resume()), [])
        with path.open("a") as stream:
            stream.write("ENVOY|VISIT|234|marshal\n")
        self.assertEqual(list(f.poll()), [("VISIT", ["234", "marshal"])])


@recorded
class WindowedCampaign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.log = ROOT / "validation/petition.txt"
        cls.reports = reports(cls.log)
        cls.entries = json.loads((ROOT / "validation/petition.json").read_text(encoding="utf-8"))

    def test_pledge_is_kept_and_audience_changes_opinion(self):
        first, private, again = self.entries[:3]
        self.assertEqual(first["ticket"], again["ticket"])
        self.assertEqual(private["commitment"], again["votes"]["marshal"])
        self.assertEqual(private["appeal"], again["measure"])
        self.assertNotIn(private["ruler"], json.dumps(again, ensure_ascii=False))
        c = next(c for c in self.reports if c.ticket == first["ticket"])
        feed = Feed(ROOT)
        feed.path = self.log
        actions = [(k, v) for k, v in feed.poll() if k in ("REACTION", "VISIT")]
        self.assertIn(("VISIT", [str(first["ticket"]), "marshal"]), actions)
        change = next(v for k, v in actions if k == "REACTION")
        self.assertEqual(change[1], "marshal")
        self.assertEqual(c.people["marshal"]["opinion"] + int(change[2]), int(change[3]))

    def test_amends_only_affect_supporters(self):
        before, after = self.reports[-4:-2]
        self.assertEqual(before.business, "redress")
        self.assertEqual(before.petitioner, "steward")
        self.assertIn("amends", after.states)
        for r, vote in self.entries[4]["division"].items():
            old = before.people[r]
            new = after.people[r]
            if vote == "aye":
                self.assertEqual(new["memory"]["trust"], old["memory"]["trust"] + 3)
                self.assertEqual(new["memory"]["grievance"], max(0, old["memory"]["grievance"] - 8))
                self.assertEqual(new["opinion"] - old["opinion"], 5)
            else:
                self.assertEqual(new["memory"], old["memory"])
                self.assertEqual(new["opinion"], old["opinion"])

    def test_paid_peace_conserves_money_and_costs_tyranny(self):
        before, after = self.reports[-2:]
        self.assertEqual(before.business, "tribute")
        self.assertEqual(before.petitioner, "peer")
        self.assertEqual(before.gold - after.gold, 15)
        self.assertEqual(after.people["peer"]["gold"] - before.people["peer"]["gold"], 15)
        self.assertEqual(after.identity["tyranny"] - before.identity["tyranny"], 5)
        self.assertEqual(list(self.entries[-1]["division"].values()).count("aye"), 3)
        self.assertIn("truce", after.people["peer"]["ties_to_ruler"])
        self.assertNotIn("peer", after.terms)
        self.assertEqual(self.log.read_text().count("ENVOY|SIGNED|"), 1)
        for c in self.reports:
            check_report(c)
