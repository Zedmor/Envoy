"""Run the native controller with real storage and scripts, replacing only the model and CK3."""

import copy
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

    def test_sound_out_preserves_floor_and_private_witnesses(self):
        a = self.a
        a.dispatch("propose_steward", "")
        a.dispatch("room_marshal", "")
        self.assertIn("Sound out", Panel(a).build())
        self.model.return_value = {
            "lines": [{"role": "marshal", "speech": "Keep my misgivings secret."}],
            "reactions": {"marshal": 1},
            "offer": "none",
            "inclination": "aye",
        }
        a.dispatch("sound", "")
        self.settle()
        self.assertEqual(a.tabled, "steward")
        self.assertEqual(a.leanings, {"marshal": "aye"})
        self.assertIsNone(a.ballot)
        self.assertFalse(a.promises)
        self.assertEqual(a.pending[1], {"marshal"})
        self.assertIn("prospective_motion", self.model.call_args.args[0])
        self.assertFalse(a.db.history(self.c, "council"))
        a.receive("REACTION", [str(a.pending[0]), "marshal", "1", "6"])
        a.dispatch("sound", "")
        self.assertEqual(self.model.call_count, 1)
        a.dispatch("room_council", "")
        self.assertEqual(a.motion, "steward")
        self.assertIn("Private indications", Panel(a).build())
        self.ballot(nay=["marshal"])
        a.dispatch("vote", "")
        self.settle()
        self.assertNotIn("Keep my misgivings secret.", self.model.call_args.args[0])
        self.assertEqual(a.ballot["votes"]["marshal"], "nay")
        self.assertIn("changed sides", Panel(a).build())
        a.dispatch("room_chaplain", "")
        self.model.return_value = {
            "lines": [{"role": "chaplain", "speech": "I shall pray."}],
            "reactions": {"chaplain": 1},
            "offer": "none",
        }
        a.dispatch("speak", "A blessing, please.")
        self.settle()
        a.receive("REACTION", [str(a.pending[0]), "chaplain", "1", "6"])
        a.dispatch("room_council", "")
        self.assertEqual(a.ballot["sponsor"], "steward")
        self.assertIn("Review terms", Panel(a).build())
        a.dispatch("withdraw", "")
        self.assertFalse(a.leanings)
        self.assertIsNone(a.tabled)

    def test_inbox_preserves_private_offer_while_consulting_an_adviser(self):
        a, c = self.a, self.c
        c.terms["peer"] = "tribute"
        c.add("LEVER", ["peer", "weak_hook"])
        c.add("LEVER", ["peer", "sway"])
        c.add("LEVER", ["peer", "unseen_plot"])
        a.dispatch("room_peer", "")
        self.model.return_value = {
            "lines": [{"role": "peer", "speech": "The pine grove is our secret."}],
            "reactions": {"peer": -1},
            "offer": "peer",
        }
        a.dispatch("speak", "Shall we have peace?")
        self.settle()
        a.receive("REACTION", [str(a.pending[0]), "peer", "-1", "4"])
        self.assertIn("Peer -1", Panel(a).build())
        self.assertEqual(a.private_offers, {"peer": "tribute"})
        a.dispatch("dealings", "")
        actions = Panel(a).build()
        self.assertIn("Sway in progress", actions)
        self.assertIn("Weak hook", actions)
        self.assertNotIn("unseen_plot", actions)
        self.assertNotIn("SendPlayerInteraction", actions)
        self.assertIn("Character.OpenPlayerInteraction('envoy_meet_interaction')", actions)
        self.assertIn("Character.IsPlayerInteractionValid('envoy_meet_interaction')", actions)
        self.assertIn("GetPlayerInteractionTooltip('sway_interaction')", actions)
        self.assertIn("Character.OpenPlayerInteraction('sway_interaction')", actions)
        self.assertIn("EqualTo_uint32(Character.GetID,'(uint32)1007')", actions)
        self.assertIn("IsPlayerInteractionShown('sway_interaction')", actions)
        a.dispatch("confidants", "")
        selection = Panel(a)
        self.assertNotIn('name = "envoy_message"', selection.build())
        self.assertIn("consult_spymaster", selection.actions.values())
        self.assertNotIn("consult_peer", selection.actions.values())
        a.dispatch("consult_spymaster", "")
        self.assertEqual(a.room, "spymaster")
        self.assertEqual(a.inquiry, "peer")
        self.assertTrue(a.writer().endswith("_1003_1007"))
        self.assertFalse(a.disclose)
        self.model.return_value = {
            "lines": [{"role": "spymaster", "speech": "Speak to a merchant."}],
            "reactions": {"spymaster": 1},
            "offer": "none",
        }
        a.dispatch("ask_risk", "")
        self.settle()
        prompt = self.model.call_args.args[0]
        self.assertIn("in_confidence_about", prompt)
        self.assertNotIn("pine grove", prompt)
        self.assertNotIn("weak_hook", prompt)
        self.assertNotIn("shared_by_ruler", prompt)
        self.assertNotIn("_roster", prompt)
        self.assertEqual(a.pending[1], {"spymaster"})
        a.receive("REACTION", [str(a.pending[0]), "spymaster", "1", "6"])
        a.dispatch("disclose", "")
        self.assertIn("Will disclose", Panel(a).build())
        a.dispatch("speak", "Which favour shall we call in?")
        self.settle()
        self.assertIn("weak_hook", self.model.call_args.args[0])
        self.assertNotIn("pine grove", self.model.call_args.args[0])
        self.assertFalse(a.disclose)
        a.receive("REACTION", [str(a.pending[0]), "spymaster", "1", "7"])
        self.assertNotIn("merchant", str(a.db.history(c, "peer", True)))
        self.assertNotIn("weak_hook", str(a.db.history(c, "council", True)))
        a.dispatch("business", "")
        inbox = Panel(a).build()
        self.assertIn("Offers awaiting you", inbox)
        self.assertIn("Schemes and hooks", inbox)
        self.assertIn("Recent conversations", inbox)
        self.assertNotIn("merchant", inbox)
        a.dispatch("room_peer", "")
        self.assertIn("To council", Panel(a).build())
        self.assertIsNone(a.inquiry)
        self.assertFalse(a.disclose)
        a.dispatch("submit", "")
        self.assertFalse(a.private_offers)
        self.ballot(["spouse", "marshal", "steward", "chaplain"])
        a.dispatch("vote", "")
        self.settle()
        self.assertNotIn("weak_hook", self.model.call_args.args[0])
        self.assertNotIn("merchant", self.model.call_args.args[0])
        a.dispatch("business", "")
        inbox = Panel(a).build()
        self.assertIn("Need 2 more", inbox)
        self.assertIn("Speak privately", inbox)
        self.assertNotIn("Offers awaiting you", inbox)
        self.assertEqual(self.model.call_count, 4)

    def test_private_business_expires_on_new_court_and_identity_change(self):
        from confidences import confidants, confidence

        c, a = self.c, self.a
        c.terms["peer"] = "tribute"
        c.people["liege"]["ties_to_ruler"] = ["friend"]
        self.assertIn("liege", confidants(c, "peer"))
        c.people["liege"]["age"] = "6"
        self.assertNotIn("liege", confidants(c, "peer"))
        with self.assertRaises(ValueError):
            confidence(c, "peer", "peer", True)
        a.private_offers["peer"] = "tribute"
        a.dispatch("act_peer", "")
        self.assertEqual(a.sidebar, "dealings")
        self.assertEqual(a.offer, ("peer", "peer"))
        a.dispatch("aside_peer", "")
        self.assertIsNone(a.offer)
        a.private_offers["peer"] = "tribute"
        a.dispatch("consult_spymaster", "")
        a.dispatch("disclose", "")
        changed = copy.deepcopy(c)
        changed.reason = "sync"
        changed.ticket += 1
        changed.people["peer"]["id"] += 500
        a.receive("COURT", changed)
        self.assertFalse(a.private_offers)
        self.assertIsNone(a.inquiry)
        self.assertFalse(a.disclose)
        self.model.assert_not_called()

    def test_new_seat_does_not_inherit_a_vote_or_armed_signature(self):
        self.vote()
        a = self.a
        a.dispatch("prepare", "")
        panel = Panel(a)
        panel.build()
        self.assertEqual(set(panel.actions.values()), {"confirm", "cancel"})
        changed = copy.deepcopy(self.c)
        changed.reason = "sync"
        changed.people["marshal"]["id"] += 500
        a.receive("COURT", changed)
        self.assertIsNone(a.ballot)
        self.assertIsNone(a.seal)
        self.assertIsNone(a.offer)
        a.dispatch("business", "")
        self.assertIn("No pending terms", Panel(a).build())
        self.assertNotIn("envoy_sign =", self.inbox.read_text())

    def test_changed_facts_need_a_new_disclosure_and_a_motion_pauses_sync(self):
        a = self.a
        self.c.leverage["peer"] = {"weak_hook"}
        a.dispatch("propose_chancellor", "")
        a.dispatch("room_peer", "")
        self.assertNotIn("envoy_auto_sync", Panel(a).build())
        a.dispatch("consult_spymaster", "")
        a.dispatch("disclose", "")
        self.assertTrue(a.disclose)
        changed = copy.deepcopy(self.c)
        changed.reason = "sync"
        changed.leverage["peer"].add("known_secret")
        a.receive("COURT", changed)
        self.assertEqual(a.inquiry, "peer")
        self.assertFalse(a.disclose)
        self.assertEqual(a.tabled, "chancellor")
        changed = copy.deepcopy(changed)
        changed.ticket += 1
        a.receive("COURT", changed)
        self.assertIsNone(a.tabled)
        self.model.assert_not_called()

    def test_failed_message_is_not_acknowledged_and_success_is_once(self):
        a, c = self.a, self.c
        a.dispatch("room_marshal", "")

        def write(text):
            a.poll()
            cmd = next(k for k, v in a.actions.items() if v == "speak")
            for _ in range(2):
                a.receive("NATIVE", [str(c.ticket), cmd, text])
            return cmd

        self.model.side_effect = RuntimeError("interrupted")
        write("Peace?")
        with self.assertRaises(RuntimeError):
            a.task[0].result(timeout=3)
        a.poll()
        self.assertIsNone(a.sent_cmd)
        self.assertNotIn("envoy_receipt", Panel(a).build())
        self.model.side_effect = None
        self.model.return_value = {
            "lines": [{"role": "marshal", "speech": "Keep the peace."}],
            "offer": "none",
            "reactions": {"marshal": 1},
        }
        cmd = write("Peace?")
        self.settle()
        self.assertEqual(a.sent_cmd, (cmd, a.writer()))
        self.assertIn("envoy_receipt", Panel(a).build())
        self.assertIn("envoy_draft_1234_101_1001", Panel(a).build())
        self.assertEqual(self.model.call_count, 2)
        seq = str(a.pending[0])
        a.receive("REACTION", [seq, "marshal", "1", "6"])
        a.receive("REACTION", [seq, "marshal", "-1", "6"])
        self.assertEqual(a.db.history(c, "marshal")[-1]["_receipts"], {"marshal": 1})
        for i in range(12):
            a.db.record(c, "marshal", {"ruler": str(i), "approach": "intimidate"})
        recalled = a.db.history(c, "marshal", True)
        self.assertEqual(len(recalled), 12)
        self.assertNotIn("_roster", str(recalled))
        self.assertNotIn("_receipts", str(recalled))
