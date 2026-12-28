"""Run the native controller with real storage and scripts, replacing only the model and CK3."""

import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))
from native import NativeCouncil, Panel

from lab.example_court import example, war_court


class Sessions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name)
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "run").mkdir()
        (self.profile / "pdx_settings.txt").write_text("l_english")
        self.a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(self.a.close)
        self.c = example()
        self.a.receive("COURT", self.c)
        self.roles = self.c.members("council")
        self.inbox = self.profile / "run/envoy_inbox.txt"
        self.reply = self.profile / "run/envoy_reply.txt"
        self.model = self.enterContext(patch("stream.Preview.__call__"))
        self.ballot()

    def ballot(self, nay=()):
        self.model.return_value = {
            "ballots": {
                r: {"vote": "nay" if r in nay else "aye", "reason": "I have heard the terms."}
                for r in self.roles
            },
            "reactions": dict.fromkeys(self.roles, 0),
        }

    def settle(self):
        self.a.task[0].result(timeout=3)
        self.a.poll()
        self.assertIsNone(self.a.task)
        if (err := self.profile / "native-error.log").exists():
            self.fail(err.read_text())

    def vote(self):
        self.a.dispatch("propose_chancellor", "")
        self.a.dispatch("vote", "")
        self.settle()
        self.assertEqual(self.a.offer, ("council", "chancellor"))
        self.assertNotIn("envoy_sign =", self.inbox.read_text())
        self.assertIn("prepare", self.a.actions.values())

    def test_sign_only_on_confirmation_and_record_once(self):
        self.vote()
        a = self.a
        a.dispatch("prepare", "")
        self.assertIn("envoy_sign =", self.reply.read_text())
        self.assertNotIn("envoy_sign =", self.inbox.read_text())
        a.dispatch("confirm", "")
        self.assertIn("envoy_sign =", self.inbox.read_text())
        a.cancel()
        a.receive("SIGNED", ["chancellor", "reeves", "0"])
        self.assertIsNotNone(a.seal)
        for _ in range(2):
            a.receive("SIGNED", ["chancellor", "reeves", str(self.c.ticket)])
        self.assertIsNone(a.seal)
        self.assertIn("envoy_idle", self.inbox.read_text())
        self.assertIn("ENVOY|IDLE", self.reply.read_text())
        records = [r for r in a.db.history(self.c, "council") if "sealed" in r]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["before"], self.c.accounts())
        self.assertEqual(records[0]["district"], "Brook")

    def test_cancel_and_timeout_never_resubmit(self):
        self.vote()
        a = self.a
        a.prepare()
        a.dispatch("cancel", "")
        a.confirm()
        self.assertIn("ENVOY|IDLE", self.reply.read_text())
        self.assertNotIn("envoy_sign =", self.inbox.read_text())
        self.vote()
        a.prepare()
        a.confirm()
        a.confirming = -100
        a.poll()
        a.confirm()
        self.assertIsNone(a.seal)
        self.assertIsNone(a.ballot)
        self.assertIn("REASON = sync", self.inbox.read_text())
        self.assertNotIn("envoy_sign =", self.inbox.read_text())
        self.assertFalse(any("sealed" in r for r in a.db.history(self.c, "council")))

    def test_private_appeal_requires_a_new_ballot(self):
        self.ballot(nay=["spouse"])
        self.vote()
        a = self.a
        a.dispatch("room_spouse", "")
        a.dispatch("solicit", "")
        self.assertTrue(a.soliciting)
        self.model.return_value = {
            "lines": [{"role": "spouse", "speech": "You have my word."}],
            "reactions": {"spouse": 1},
            "offer": "none",
            "commitment": "aye",
        }
        a.dispatch("speak", "Please support the watch.")
        self.settle()
        self.assertEqual(a.promises, {"spouse": "aye"})
        self.assertIsNotNone(a.pending)
        a.receive("REACTION", [str(a.pending[0]), "spouse", "1", "6"])
        a.dispatch("room_council", "")
        a.prepare()
        self.assertIsNone(a.seal)
        self.ballot()
        a.dispatch("vote", "")
        self.settle()
        self.assertFalse(a.promises)
        self.assertEqual(a.ballot["votes"]["spouse"], "aye")
        self.assertNotIn("You have my word.", self.model.call_args.args[0])
        self.assertEqual(
            self.model.call_args.args[1]["properties"]["ballots"]["properties"]["spouse"]["properties"][
                "vote"
            ]["enum"],
            ["aye"],
        )

    def test_authorization_only_applies_to_current_war(self):
        a = self.a
        c = war_court()
        a.receive("COURT", c)
        a.poll()
        self.settle()
        a.dispatch("enact", "")
        script = self.inbox.read_text()
        self.assertIn("ENVOY|MANDATE|", script)
        self.assertNotIn("start_war", script)
        a.receive("MANDATE", ["0", "approved"])
        self.assertFalse(a.released)
        a.receive("MANDATE", [str(c.ticket), "approved"])
        self.assertTrue(a.released)
        a.enact()
        self.assertIn("envoy_idle", self.inbox.read_text())
        a.receive("RESET", [])
        self.assertIsNone(a.court)
        self.assertFalse(a.actions)

    def test_private_truce_to_public_ballot(self):
        a = self.a
        self.c.terms["peer"] = "tribute"
        self.c.business = "tribute"
        self.c.petitioner_id = self.c.people["peer"]["id"]
        self.c.request = (self.c.petitioner_id, 6)
        self.c.reason = "petition"
        self.model.return_value = {
            "lines": [{"role": "peer", "speech": "A private offer."}],
            "reactions": {"peer": 0},
            "offer": "peer",
        }
        a.receive("COURT", self.c)
        a.poll()
        self.settle()
        self.assertEqual(a.offer, ("peer", "peer"))
        a.dispatch("submit", "")
        self.assertEqual(a.negotiate, (self.c.ticket, "peer"))
        self.ballot()
        a.dispatch("vote", "")
        self.settle()
        self.assertNotIn("A private offer.", self.model.call_args.args[0])
        self.assertEqual(a.ballot["measure"], "tribute")
        a.prepare()
        self.assertIn("TERM = tribute", self.reply.read_text())
        a.receive("STALE", ["seal"])
        a.confirm()
        self.assertNotIn("envoy_sign", self.inbox.read_text())

    def test_reports_and_refresh_are_free(self):
        a = self.a
        for locale in ("ru", "en"):
            a.receive("LOCALE", [locale])
            for view in ["reports", "domain", "return", "auto", "manner", "earlier", "latest"]:
                a.dispatch(view, "")
                text = Panel(a).build()
                self.assertEqual(text.count("{"), text.count("}"))
        self.model.assert_not_called()

    def test_interrupted_generation_has_no_side_effects(self):
        self.model.side_effect = RuntimeError("interrupted")
        self.a.dispatch("topic_safety", "")
        with self.assertRaises(RuntimeError):
            self.a.task[0].result(timeout=3)
        self.a.poll()
        self.assertIn("interrupted", self.a.status.text)
        self.assertIsNone(self.a.pending)
        self.assertFalse(self.inbox.exists())
        self.assertFalse(self.a.db.history(self.c, "council"))
