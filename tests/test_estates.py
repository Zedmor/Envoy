"""The county, financial obligation, service and private counterparty stay bound together."""

import json
import sys
import tempfile
import tkinter as tk
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import estates
from bargains import bargaining_position, choices, instruction, read_effect
from council import audience, exchange
from native import NativeCouncil, Panel

from lab import service
from lab.example_court import example


class EstateTests(unittest.TestCase):
    def setUp(self):
        c = self.c = example()
        c.war = True
        c.people["liege"].update(gold=80, war=True)
        c.people["vassal"] = {**c.people["liege"], "id": 2244, "name": "Count Ellis"}
        for code, (lord, home) in estates.BUSINESS.items():
            r = "vassal" if lord else "liege"
            fields = ["c_river", "River"] if home else ["c_hill", "Hill"]
            c.add("BID", [r, code] + (fields if code in estates.WATCH else []))

    def test_both_roles_have_mirrored_terms(self):
        c = self.c
        self.assertIn("ENVOYTEST|PASS|service", service.fixture())
        for code, (lord, home) in estates.BUSINESS.items():
            role = "vassal" if lord else "liege"
            item = next(item for item in choices(c, role).values() if item.code == code)
            self.assertIn(f"|{code}", read_effect())
            for ru in (False, True):
                self.assertTrue(estates.label(item, ru))
                self.assertTrue(item.question(ru))
                self.assertTrue(item.detail(ru))
            source = instruction(c, role, item)
            upper, lower = (
                ("scope:envoy_signer", "scope:envoy_partner")
                if lord
                else ("scope:envoy_partner", "scope:envoy_signer")
            )
            beneficiary, helper = (
                ("scope:envoy_signer", "scope:envoy_partner")
                if home
                else ("scope:envoy_partner", "scope:envoy_signer")
            )
            self.assertIn(f"LORD = {upper} VASSAL = {lower}", source)
            self.assertIn("envoy_record_accord = yes", source)
            self.assertIn(f"ENVOY|SIGNED|{role}|{code}", source)
            if code in estates.WATCH:
                self.assertIn(f"{upper} = {{ remove_short_term_gold = 5 }}", source)
                self.assertIn(
                    f"{lower} = {{ add_character_modifier = {{ modifier = envoy_watch_service years = 3",
                    source,
                )
                self.assertIn(f"title:{item.title} = {{ holder ?= {beneficiary}", source)
                self.assertNotIn(item.place, source)
                self.assertEqual(item.place, "River" if home else "Hill")
            else:
                self.assertIn(
                    f"{helper} = {{ pay_short_term_gold = {{ target = {beneficiary} gold = 10", source
                )
                self.assertIn(
                    f"{beneficiary} = {{ add_opinion = {{ target = {helper} modifier = envoy_war_help years = 2",
                    source,
                )
                self.assertNotIn("start_war", source)

    def test_changed_ownership_money_war_or_sender(self):
        c = self.c
        item = choices(c, "vassal")["vassal:fund_home:c_river"]
        for bad in ("c_foo } add_gold = 900", "d_north", "", "c_a.b"):
            c.bids.append(["vassal", "fund_home", bad, "Unsafe"])
        c.bids.append(["vassal", "guard_liege", "c_hill", "Hill"])
        self.assertEqual(len(choices(c, "vassal")), 4)
        with self.assertRaises(ValueError):
            instruction(c, "vassal", replace(item, title="c_hill"))
        c.people["vassal"]["id"] += 1
        with self.assertRaises(ValueError):
            instruction(c, "vassal", item)
        c.gold = 4
        c.war = False
        self.assertNotIn("vassal:aid_vassal", choices(c, "vassal"))
        self.assertNotIn("liege:ask_liege", choices(c, "liege"))
        self.assertFalse(any(k.startswith("vassal:fund") for k in choices(c, "vassal")))
        c.gold = 50
        c.people["liege"]["war"] = False
        self.assertNotIn("liege:aid_liege", choices(c, "liege"))

    def test_ai_reserves_and_opinion_are_checked_again(self):
        c = self.c
        watch = "liege:guard_home:c_river"
        aid = "liege:ask_liege"
        for gold, opinion, can_watch, can_pay in (
            (19, 8, False, False),
            (20, 8, True, False),
            (29, 8, True, False),
            (30, -1, True, False),
            (30, 0, True, True),
        ):
            with self.subTest(gold=gold, opinion=opinion):
                c.people["liege"].update(gold=gold, opinion=opinion)
                options = choices(c, "liege")
                self.assertEqual(watch in options, can_watch)
                self.assertEqual(aid in options, can_pay)
        c.gold = 10
        self.assertIn("vassal:aid_vassal", choices(c, "vassal"))
        self.assertIn(
            "direct vassal", bargaining_position(c, "vassal", "vassal")["choices"]["vassal:aid_vassal"]
        )

    def test_private_only_and_even_a_vassal_outside_the_sidebar(self):
        c = self.c
        c.people["visitor"] = {**c.people["vassal"], "id": 3001}
        c.bids.append(["visitor", "fund_vassal", "c_east", "East"])
        c.here = {"visitor", "marshal"}
        key = "visitor:fund_vassal:c_east"
        item = choices(c, "meeting")[key]
        self.assertIn("envoy_running_meeting", instruction(c, "meeting", item))
        self.assertIn("your county", bargaining_position(c, "meeting", "visitor")["choices"][key])
        c.invited.add(c.people["marshal"]["id"])
        self.assertNotIn(key, choices(c, "meeting"))
        with self.assertRaises(ValueError):
            instruction(c, "meeting", item)
        c.bids.append(["marshal", "fund_vassal", "c_east", "East"])
        self.assertFalse(any(v.code in estates.BUSINESS for v in choices(c, "council").values()))

    def test_ai_can_offer_and_refuse_without_sending_an_order(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        profile = Path(tmp.name)
        (profile / "mod/living/gui").mkdir(parents=True)
        (profile / "run").mkdir()
        (profile / "pdx_settings.txt").write_text("l_english")
        a = NativeCouncil(tk.Tcl(), profile)
        self.addCleanup(a.close)
        c = self.c
        a.receive("COURT", c)
        a.choose("liege")
        a.sidebar = "offers"
        panel = Panel(a).build()
        self.assertIn("Realm affairs", panel)
        self.assertIn("Watch · River", panel)
        key = "liege:guard_home:c_river"
        for accept in (False, True):

            def invoke(prompt, schema, accept=accept):
                data = json.loads(prompt.splitlines()[-1])
                self.assertIn(key, data["realm_business"]["speaker_interests"])
                self.assertIn(key, schema["properties"]["offer"]["enum"])
                self.assertEqual(data["ruler_proposes"], key)
                return {
                    "lines": [
                        {"role": "liege", "speech": "Agreed." if accept else "I cannot spare the coin."}
                    ],
                    "offer": key if accept else "none",
                    "reactions": {"liege": 0},
                }

            answer = audience(c, "liege", "Will you fund the watch?", [], {}, invoke=invoke, requested=key)
            a.remember_deal(c, "liege", answer)
            self.assertEqual(bool(a.active_deal()), accept)
            self.assertEqual("offer" in exchange(c, "Watch?", answer), accept)
            self.assertFalse((profile / "run/envoy_inbox.txt").exists())
        a.dispatch("approve", "")
        self.assertIn("title:c_river", (profile / "run/envoy_inbox.txt").read_text())
