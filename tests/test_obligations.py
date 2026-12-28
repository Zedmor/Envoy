"""Only the two signers can call in a recorded service. Either can propose a return."""

import json
import sys
import tempfile
import tkinter as tk
import unittest
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import obligations
from bargains import bargaining_position, choices, instruction, read_effect
from council import audience, exchange
from native import NativeCouncil, Panel

from lab import obligations as lab_returns
from lab.example_court import example


def record(c, role, code, rank):
    for service in ("owed", "backing", "relief"):
        c.add("BID", [role, code, rank, service])


class FavourTests(unittest.TestCase):
    def setUp(self):
        c = self.c = example()
        c.war = True
        c.people["liege"].update(gold=20, war=True)
        c.people["vassal"] = {**c.people["liege"], "id": 2001, "name": "Count Guy"}
        record(c, "liege", "call_watch", "liege")
        record(c, "liege", "repay_war", "liege")

    def controller(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name)
        (p / "mod/living/gui").mkdir(parents=True)
        (p / "run").mkdir()
        (p / "pdx_settings.txt").write_text("l_english")
        a = NativeCouncil(tk.Tcl(), p)
        self.addCleanup(a.close)
        a.receive("COURT", self.c)
        a.choose("liege")
        return a

    def test_every_source_role_and_direction(self):
        c = self.c
        self.assertIn("ENVOYTEST|PASS|returns", lab_returns.fixture())
        for rank in ("liege", "vassal"):
            for code, (call, deed) in obligations.CLAIMS.items():
                c.bids.clear()
                record(c, rank, code, rank)
                for service in obligations.RETURNS:
                    key = f"{rank}:{code}:{rank}:{service}"
                    item = choices(c, rank)[key]
                    self.assertIn(f"|{code}|{rank}|{service}", read_effect())
                    for ru in (False, True):
                        self.assertTrue(item.detail(ru))
                        self.assertTrue(item.question(ru))
                        self.assertTrue(obligations.summary(code, ru))
                        self.assertTrue(obligations.label(item, ru))
                    src = instruction(c, rank, item)
                    helper = "scope:envoy_signer" if call else "scope:envoy_partner"
                    debtor = "scope:envoy_partner" if call else "scope:envoy_signer"
                    lord = "scope:envoy_partner" if rank == "liege" else "scope:envoy_signer"
                    self.assertIn(f"DEBTOR = {debtor} HELPER = {helper} DEED = {deed}", src)
                    self.assertIn(
                        f"name = envoy_service_kind value = {3 if deed == 'watch' else 4}",
                        src,
                    )
                    self.assertNotIn("remove_opinion", src)
                    self.assertNotIn("add_hook", src)
                    if service == "backing":
                        self.assertIn(
                            f"envoy_back_at_court = {{ LORD = {lord} DEBTOR = {debtor} HELPER = {helper}",
                            src,
                        )
                    else:
                        self.assertIn(
                            f"{debtor} = {{ pay_short_term_gold = {{ target = {helper} gold = 5", src
                        )
                    stake = bargaining_position(c, rank, rank)["choices"][key]
                    self.assertIn("You owe the player" if call else "The player owes you", stake)

    def test_an_independent_ruler_has_no_lieges_court(self):
        c = self.c
        del c.people["liege"]
        c.add("CONTACT", ["senior_steward", "1000", "Ada"])
        c.add("CONTACT", ["previous", "1000", "Ada"])
        self.assertNotIn("senior_steward", c.contacts)
        self.assertIn("previous", c.contacts)

    def test_proof_and_need_are_independent(self):
        c = self.c
        key = "liege:call_watch:liege:relief"
        item = choices(c, "liege")[key]
        c.people["liege"]["gold"] = 14
        self.assertNotIn(key, choices(c, "liege"))
        c.people["liege"]["gold"] = 15
        c.war = False
        self.assertNotIn(key, choices(c, "liege"))
        c.gold = -1
        self.assertIn(key, choices(c, "liege"))
        self.assertNotIn("liege:repay_war:liege:relief", choices(c, "liege"))
        for change in ({"person": 33}, {"title": "vassal"}, {"place": "relief } add_gold = 999"}):
            with self.assertRaises(ValueError):
                instruction(c, "liege", replace(item, **change))
        c.bids.remove(["liege", "call_watch", "liege", "owed"])
        record(c, "liege", "call_watch", "vassal")
        self.assertNotIn(key, choices(c, "liege"))
        with self.assertRaises(ValueError):
            instruction(c, "liege", item)
        self.assertIn("liege:repay_war:liege:backing", choices(c, "liege"))

    def test_fresh_service_marks_the_correct_benefactor(self):
        for code, number in (("fund_home", 1), ("guard_liege", 1), ("ask_vassal", 2), ("aid_liege", 2)):
            value = obligations.record(code)
            given = "yes" if code in ("guard_liege", "aid_liege") else "no"
            self.assertIn(f"name = envoy_service_kind value = {number}", value)
            self.assertIn(f"name = envoy_player_helped value = {given}", value)
        for code in ("silver", "sponsor", "advance", "reeves", "endorse"):
            self.assertFalse(obligations.record(code))

    def test_unaffordable_return_is_still_remembered(self):
        c = self.c
        c.bids = [row for row in c.bids if row[-1] == "owed"]
        a = self.controller()
        self.assertIn("No return available", Panel(a).build())

        def invoke(prompt, schema):
            data = json.loads(prompt.splitlines()[-1])
            self.assertEqual(len(data["personal_obligations"]["unsettled"]), 2)
            self.assertFalse(data["personal_obligations"]["returns"])
            self.assertNotIn("liege:call_watch:liege:backing", schema["properties"]["offer"]["enum"])
            return {
                "lines": [{"role": "liege", "speech": "I remember. Have patience."}],
                "offer": "none",
                "reactions": {"liege": 0},
            }

        audience(c, "liege", "What of our old watch?", [], {}, invoke=invoke)

    def test_conversation_is_private_even_for_a_councillor(self):
        c = self.c
        c.people["visitor"] = {**c.people["vassal"], "id": 2981}
        c.here = {"visitor", "marshal"}
        record(c, "visitor", "repay_watch", "vassal")
        record(c, "marshal", "call_war", "vassal")
        self.assertFalse(obligations.records(c, "council"))
        self.assertFalse(obligations.records(c, "sitting"))
        key = "visitor:repay_watch:vassal:backing"
        item = choices(c, "meeting")[key]
        self.assertIn("envoy_running_meeting", instruction(c, "meeting", item))
        c.invited.add(c.people["marshal"]["id"])
        self.assertFalse(obligations.records(c, "meeting"))
        with self.assertRaises(ValueError):
            instruction(c, "meeting", item)
        c.invited.clear()
        c.plot = (22, "murder")
        self.assertFalse(obligations.records(c, "meeting"))

    def test_incoming_call_can_be_declined_or_settled(self):
        c = self.c
        a = self.controller()
        c.reason = "private"
        c.add("CONTACTING", ["50", str(c.people["liege"]["id"]), "13", "letter", "Vera"])
        c.add("INITIATED", ["yes"])
        key = "liege:repay_war:liege:backing"

        def invoke(prompt, schema):
            data = json.loads(prompt.splitlines()[-1])
            self.assertIn("The player owes you", data["personal_obligations"]["returns"][key])
            self.assertEqual(data["unsolicited"]["initiator"], "liege")
            return {
                "lines": [{"role": "liege", "speech": "I sent silver once. Will you speak for me now?"}],
                "offer": key,
                "reactions": {"liege": 0},
            }

        answer = audience(c, "liege", "English", [], {}, True, invoke=invoke)
        self.assertEqual(exchange(c, "", answer)["offer"]["terms"], "repay_war")
        a.remember_deal(c, "liege", answer)
        self.assertEqual(a.standing_key(), key)
        a.dispatch("decline", "")
        self.assertFalse((a.profile / "run/envoy_inbox.txt").exists())
        self.assertIn(key, a.proposals())
        a.remember_deal(c, "liege", answer)
        a.dispatch("approve", "")
        self.assertIn(
            "name = envoy_service_kind value = 4", (a.profile / "run/envoy_inbox.txt").read_text()
        )

    def test_ruler_can_remind_without_forcing_assent(self):
        c = self.c
        a = self.controller()
        key = "liege:call_watch:liege:backing"
        self.assertIn("They owe you", Panel(a).build())
        a.sidebar = "offers"
        self.assertIn("Ask for backing", Panel(a).build())
        a.dispatch("bid_" + str(list(a.proposals()).index(key)), "")
        self.assertIn("remember", a.attached.question())
        for response in ("none", key):

            def invoke(prompt, schema, answer=response):
                data = json.loads(prompt.splitlines()[-1])
                self.assertEqual(data["ruler_proposes"], key)
                self.assertIn("You owe the player", data["personal_obligations"]["returns"][key])
                self.assertIn(key, schema["properties"]["offer"]["enum"])
                return {
                    "lines": [{"role": "liege", "speech": "I will." if answer == key else "I dare not."}],
                    "offer": answer,
                    "reactions": {"liege": 0},
                }

            result = audience(c, "liege", "Remember the watch?", [], {}, invoke=invoke, requested=key)
            a.remember_deal(c, "liege", result)
            self.assertEqual(bool(a.active_deal()), response == key)
        posted = deepcopy(c)
        c.bids.clear()
        a.remember_deal(posted, "liege", result)
        self.assertIsNone(a.active_deal())
        self.assertFalse((a.profile / "run/envoy_inbox.txt").exists())
