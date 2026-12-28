"""Replay selected dispatches captured in an isolated CK3 1.21.2 game."""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))
from bridge import Feed, prepare_accord, send_reactions
from council import Chronicle, audience, unpack_ballot, validate

from lab.example_court import example

has_replays = (ROOT / "validation/division.txt").exists()
recorded = unittest.skipUnless(has_replays, "Local replay data")


class CouncilVotes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name)
        (self.profile / "run").mkdir()
        (self.profile / "logs").mkdir()
        if not has_replays:
            self.before = example()
            self.members = self.before.members("council")
            self.votes = dict.fromkeys(self.members, "aye")
            self.votes.update(spouse="nay", chaplain="nay")
            self.review = self.after = example()
            self.after.terms.clear()
            return
        (self.profile / "logs/debug.log").write_bytes((ROOT / "validation/division.txt").read_bytes())
        self.events = list(Feed(self.profile).poll())
        self.start, self.before, self.after, self.review = [v for k, v in self.events if k == "COURT"]
        self.entries = json.loads((ROOT / "validation/division.json").read_text())
        self.entry = self.entries[0]
        self.votes = self.entry["votes"]
        self.members = self.before.members("council")

    @recorded
    def test_fresh_campaign_recovery(self):
        (self.profile / "logs/debug.log").write_bytes((ROOT / "validation/watch.txt").read_bytes())
        records = list(Feed(self.profile).poll())
        reports = [event for kind, event in records if kind == "COURT"]
        first = next(c for c in reports if c.reason == "settled")
        paid = next(c for c in reports if c.reason == "sealed")
        self.assertEqual(first.gold - paid.gold, 5)
        self.assertEqual(first.counties[-1]["baseline"], 36)
        self.assertEqual(paid.counties[-1]["baseline"], 46)
        self.assertEqual(paid.counties[-1]["control"], 36)
        self.assertEqual(reports[-1].counties[-1]["control"], 39)
        self.assertGreater(reports[-1].counties[-1]["baseline"], 46)
        self.assertEqual(sum(k == "SIGNED" for k, _ in records), 1)

    @recorded
    def test_live_ballot(self):
        self.assertEqual(self.before.people["guest"]["id"], self.before.people["chancellor"]["id"])
        self.assertEqual(set(self.votes), set(self.members))
        self.assertEqual(list(self.votes.values()).count("aye"), 4)
        self.assertEqual(self.before.terms["chancellor"], "reeves")
        self.assertEqual(self.before.gold - self.after.gold, 5)
        self.assertEqual(
            self.after.people["chancellor"]["gold"] - self.before.people["chancellor"]["gold"], 5
        )
        self.assertEqual(self.after.programme, "reeves")
        self.assertFalse(self.after.terms)
        target = self.before.district
        self.assertEqual(target, min(self.before.counties, key=lambda x: x["baseline"])["county"])
        for left, right in zip(self.before.counties, self.after.counties, strict=True):
            self.assertEqual(right["control"], left["control"])
            self.assertEqual(right["baseline"] - left["baseline"], 10 if left["county"] == target else 0)
        opinions = {v[1]: int(v[3]) for k, v in self.events if k == "REACTION" and v[0] == "8"}
        for member in self.members:
            delta = 2 if self.votes[member] == "aye" else -3
            self.assertEqual(self.after.people[member]["opinion"], opinions[member] + delta)

    def test_no_payment_without_sponsor_consent(self):
        votes = dict(self.votes, chancellor="nay")
        with self.assertRaises(ValueError):
            prepare_accord(self.profile, self.before, "chancellor", votes=votes)
        self.assertFalse((self.profile / "run/envoy_reply.txt").exists())
        reply = unpack_ballot(
            {
                "ballots": {r: {"reason": "I have spoken.", "vote": v} for r, v in votes.items()},
                "reactions": dict.fromkeys(self.members, 0),
            },
            self.members,
            "chancellor",
            True,
        )
        self.assertEqual(reply["offer"], "none")

    def test_no_arbitrary_ballot_script(self):
        for key in ("absent", "steward"):
            bad = {**self.votes, key: "aye } add_gold = 999"}
            with self.assertRaises(ValueError):
                prepare_accord(self.profile, self.before, "chancellor", votes=bad)
        votes = dict(self.votes, marshal="abstain")
        prepare_accord(self.profile, self.before, "chancellor", votes=votes, confirm=True)
        script = (self.profile / "run/envoy_inbox.txt").read_text(encoding="utf-8-sig")
        self.assertIn("exists = scope:envoy_ratified", script)
        self.assertNotIn("var:envoy_marshal", script)
        self.assertEqual(script.count("modifier = envoy_overruled"), 2)
        self.assertEqual(script.count("modifier = envoy_endorsed"), 3)
        self.assertLess(script.index("envoy_sign ="), script.index("envoy_overruled"))
        self.assertLess(script.index("envoy_overruled"), script.index("envoy_snapshot"))

    def test_vote_is_an_explicit_public_choice(self):
        with self.assertRaises(ValueError):
            audience(self.before, "steward", "Vote", [], {}, motion="steward")
        with self.assertRaises(ValueError):
            audience(self.after, "council", "Vote", [], {}, motion="chancellor")

        def cast(prompt, shape):
            data = json.loads(prompt.splitlines()[-1])
            self.assertEqual(data["motion"]["voting_order"][0], "chancellor")
            self.assertEqual(data["situation"]["county_for_local_watch"], self.before.district)
            self.assertEqual(set(shape["properties"]["ballots"]["required"]), set(self.members))
            return {
                "ballots": {r: {"vote": v, "reason": "I agree."} for r, v in self.votes.items()},
                "reactions": dict.fromkeys(self.members, 0),
            }

        result = audience(self.before, "council", "English", [], {}, True, invoke=cast, motion="chancellor")
        self.assertEqual(result["offer"], "chancellor")
        self.assertEqual(result["votes"], self.votes)

    @recorded
    def test_review_uses_actual_before_and_after(self):
        def review(prompt, shape):
            data = json.loads(prompt.splitlines()[-1])
            self.assertEqual(data["situation"]["when_sealed"]["gold"], 21)
            self.assertEqual(data["situation"]["treasury"], 20.65)
            self.assertEqual(data["situation"]["counties"][-1]["control"], 36.2)
            self.assertIn("watch", data["decrees_in_force"][self.before.player])
            return {
                "lines": [{"role": "steward", "speech": "The account is kept."}],
                "reactions": dict.fromkeys(self.members, 1),
                "offer": "none",
            }

        audience(self.review, "council", "Report.", self.entries[:2], {}, invoke=review)

    def test_ai_edict_is_distinct_from_intent(self):
        c = self.review
        c.add("EDICT", ["peer", "survey"])
        p = c.people["peer"]

        def reply(prompt, shape):
            data = json.loads(prompt.splitlines()[-1])
            self.assertIn("Already ordered", data["decrees_in_force"][p["name"]])
            self.assertNotIn(c.player, data["decrees_in_force"])
            self.assertEqual(data["present"]["peer"]["private_policy"], "rebuild")
            return {
                "lines": [{"role": "peer", "speech": "I ordered it."}],
                "offer": "none",
                "reactions": {"peer": -1},
            }

        audience(c, "peer", "What was ordered?", [], {p["id"]: "rebuild"}, invoke=reply)


class Integration(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.profile = Path(temporary.name)
        (self.profile / "run").mkdir()
        (self.profile / "logs").mkdir()
        self.path = self.profile / "logs/debug.log"
        if not has_replays:
            self.current, self.initial, self.sealed = example(), example(), example()
            self.sealed.terms.clear()
            self.path.write_bytes(b"placeholder" * 10 + b"\n")
            self.feed = Feed(self.profile)
            list(self.feed.poll())
            return
        self.path.write_bytes((ROOT / "validation/live.txt").read_bytes())
        self.feed = Feed(self.profile)
        self.events = list(self.feed.poll())
        self.initial, self.sealed, self.private, self.current = [v for k, v in self.events if k == "COURT"]

    @recorded
    def test_live_dispatches(self):
        self.assertFalse(self.feed.error)
        self.assertEqual(list(self.feed.poll()), [])
        self.assertEqual(len(self.current.members("council")), 6)
        self.assertEqual(self.current.programme, "survey")
        self.assertEqual(self.initial.gold - self.sealed.gold, 5)
        self.assertEqual(self.sealed.people["steward"]["gold"] - self.initial.people["steward"]["gold"], 5)
        self.assertFalse(self.sealed.terms)
        self.assertEqual(self.current.people["spouse"]["opinions_of_colleagues"]["marshal"], 30)
        self.assertEqual(len([1 for k, v in self.events if k == "SIGNED"]), 1)
        self.assertIn(("STALE", ["seal"]), self.events)

    @recorded
    def test_real_opinions(self):
        reactions = [v for k, v in self.events if k == "REACTION"]
        self.assertEqual(len(reactions), 9)
        for _, role, n, after in reactions[:6]:
            self.assertEqual(int(n) + self.initial.people[role]["opinion"], int(after))
            self.assertEqual(self.sealed.people[role]["opinion"], int(after))
        self.assertEqual(
            self.current.people["marshal"]["opinion"], self.initial.people["marshal"]["opinion"]
        )
        self.assertEqual(
            self.current.people["guest"]["opinion"], self.private.people["guest"]["opinion"] + 1
        )
        self.assertEqual(
            self.current.people["liege"]["opinion"], self.initial.people["liege"]["opinion"] + 1
        )

    @recorded
    def test_policy_transition(self):
        plans = [v[-1] for k, v in self.events if k == "PLAN" and v[0] == "39500"]
        self.assertEqual(plans[-3:], ["rebuild", "defend", "rebuild"])

    def test_partial_dispatch_and_reset(self):
        self.path.write_bytes(b"ENVOY|BEGIN|fresh|3|4|5|Test|1066|5|6|7|8\nENVOY|EN")
        self.assertEqual(list(self.feed.poll()), [("RESET", [])])
        with self.path.open("ab") as stream:
            stream.write(b"D\n")
        self.assertEqual(next(self.feed.poll())[1].ticket, 4)

    def test_privacy_and_office_succession(self):
        db = Chronicle(self.profile)
        self.addCleanup(db.db.close)
        c = self.current
        db.record(c, "council", {"public": True})
        db.record(c, "marshal", {"private": True})
        self.assertEqual(len(db.history(c, "marshal", True)), 2)
        self.assertEqual(len(db.history(c, "council", True)), 1)
        self.assertEqual(len(db.history(c, "spouse", True)), 1)
        replacement = copy.deepcopy(c)
        replacement.people["marshal"]["id"] = 111
        self.assertEqual(db.history(replacement, "marshal", True), [])
        self.assertEqual(db.history(replacement, "council", True), [])
        replacement.player_id += 1
        self.assertEqual(db.history(replacement, "council"), [])

    def test_foreign_ruler_does_not_see_accounts(self):
        def capture(prompt, shape):
            data = json.loads(prompt.splitlines()[-1])
            self.assertNotIn("treasury", data["situation"])
            self.assertNotIn("strength", data["situation"])
            self.assertEqual(data["present"]["liege"]["private_policy"], "rebuild")
            self.assertEqual(shape["properties"]["offer"]["enum"], ["none"])
            return {
                "lines": [{"role": "liege", "speech": "No."}],
                "offer": "none",
                "reactions": {"liege": -1},
            }

        audience(
            self.initial,
            "liege",
            "Give me your money.",
            [],
            {self.initial.people["liege"]["id"]: "rebuild"},
            invoke=capture,
        )

    def test_council_has_no_duplicate_witnesses(self):
        c = self.current
        c.people["spouse"]["id"] = c.people["spymaster"]["id"]
        self.assertEqual(len(c.members("council")), 5)

    def test_untrusted_responses(self):
        reply = {
            "lines": [{"role": "liege", "speech": "No."}],
            "offer": "steward",
            "reactions": {"liege": 1},
        }
        with self.assertRaises(ValueError):
            validate(reply, ["liege"], {"steward": "survey"})
        reply["offer"] = "none"
        for delta in (99, 0.0, True, "1", None, -3):
            reply["reactions"]["liege"] = delta
            with self.assertRaises(ValueError):
                validate(reply, ["liege"], {})
            with self.assertRaises(ValueError):
                send_reactions(self.profile, self.current, 10, reply["reactions"])
        with self.assertRaises(ValueError):
            send_reactions(self.profile, self.current, 10, {"liege } add_gold = 99": 1})
        self.assertFalse((self.profile / "run/envoy_inbox.txt").exists())

    def test_only_fixed_actions_cross_the_bridge(self):
        self.initial.people["marshal"]["name"] = "} add_gold = 9000"
        send_reactions(self.profile, self.initial, 44, {"marshal": -1})
        prepare_accord(
            self.profile, self.initial, "steward", votes={r: "aye" for r in self.initial.members("council")}
        )
        letter = (self.profile / "run/envoy_inbox.txt").read_text(encoding="utf-8-sig")
        seal = (self.profile / "run/envoy_reply.txt").read_text(encoding="utf-8-sig")
        self.assertIn("envoy_last_letter < 44", letter)
        self.assertIn("envoy_offence", letter)
        self.assertIn("envoy_sign = { ROLE = steward TERM = survey }", seal)
        for script in (letter, seal):
            self.assertIn(f"var:envoy_campaign = {self.initial.campaign}", script)
            self.assertIn(f"var:envoy_ticket = {self.initial.ticket}", script)
            self.assertNotIn("add_gold", script)
        with self.assertRaises(KeyError):
            prepare_accord(self.profile, self.sealed, "steward")
