"""Private commitments stay bound to a real person, office, target and set of witnesses."""

import copy
import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import intrigue
from bargains import choices, instruction, read_effect
from council import audience
from native import NativeCouncil, Panel
from research import Enquiries, build, report
from stream import Preview

from lab.example_court import example


class IntrigueTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name)
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "run").mkdir()
        (self.profile / "pdx_settings.txt").write_text("l_english")
        self.a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(self.a.close)
        c = self.c = example()
        c.add("BID", ["marshal", "murder_assassin", "123", "Baron Gerard"])
        c.add("BID", ["peer", "endorse", "1006", "Duchess Vera"])
        c.add("CONTACT", ["accomplice1", "1001", "Robert"])
        c.add("CONTACT", ["senior_marshal", "3077", "Baron Grant"])
        c.add("CONTACT", ["household1", "3344", "Guy"])
        self.a.receive("COURT", c)

    def test_only_agents_on_the_same_scheme_can_hear(self):
        c = self.c
        c.people["visitor"] = dict(c.people["marshal"])
        c.here = set(c.people)
        c.invited = {c.people["steward"]["id"]}
        key = "marshal:murder_assassin:123"
        self.assertIn(key, choices(c, "marshal"))
        self.assertNotIn(key, choices(c, "council"))
        self.assertNotIn(key, choices(c, "meeting"))
        c.bids.append(["steward", "murder_alibi", "124", "Baron Gerard"])
        self.assertNotIn(key, choices(c, "meeting"))
        c.bids[-1][2] = "123"
        opts = choices(c, "meeting")
        self.assertIn(key, opts)
        self.assertIn("steward:murder_alibi:123", opts)
        script = instruction(c, "meeting", opts[key])
        self.assertIn("envoy_running_meeting", script)
        self.assertIn(
            "any_scheme_agent_character = { this = scope:envoy_signer.var:envoy_steward }", script
        )
        self.assertNotIn("envoy_record_accord", script)
        c.invited.add(c.people["spouse"]["id"])
        with self.assertRaises(ValueError):
            instruction(c, "meeting", opts[key])

    def test_private_offers_and_enquiries_never_name_another_plot(self):
        c = self.c
        c.bids.append(["spouse", "abduct_muscle", "534", "Baron Lionel"])
        for room in ("council", "marshal", "spouse"):

            def invoke(prompt, schema, room=room):
                data = json.loads(prompt.splitlines()[-1])
                self.assertEqual("Baron Gerard" in prompt, room == "marshal")
                self.assertEqual("Baron Lionel" in prompt, room == "spouse")
                self.assertEqual("shared_intrigue" in data, room != "council")
                self.assertNotIn("accomplice", prompt)
                return {
                    "lines": [{"role": c.members(room)[0], "speech": "I must think."}],
                    "reactions": dict.fromkeys(c.members(room), 0),
                    "offer": "none",
                }

            audience(c, room, "Any news?", [], {}, invoke=invoke)
        a = self.a
        a.db.record(c, "marshal", {"sealed": "murder_assassin", "agreement": ["Baron Gerard", "Барон"]})
        self.assertFalse(a.db.history(c, "council", True))
        self.assertFalse(a.db.recall(c, "spouse"))
        self.assertTrue(a.db.recall(c, "marshal"))
        panel = Panel(a)
        gui = panel.build()
        self.assertIn("Liege’s court", gui)
        self.assertIn("envoy_senior_marshal", gui)
        self.assertNotIn("Baron Gerard", gui)

    def test_selected_scheme_restricts_conversation_even_with_identical_conspirators(self):
        c, a = self.c, self.a
        c.people["visitor"] = dict(c.people["marshal"])
        c.here = set(c.people)
        c.invited = {c.people["steward"]["id"]}
        c.bids.extend(
            [
                ["steward", "murder_alibi", "123", "Baron Gerard"],
                ["marshal", "abduct_thug", "124", "Baron Gerard"],
                ["steward", "abduct_muscle", "124", "Baron Gerard"],
            ]
        )
        c.add("PLOT", ["123", "Baron Gerard"])
        c.add("ABSENT", ["911", "Lady Elsewhere"])
        a.choose("meeting")
        options = choices(c, "meeting")
        self.assertEqual(set(options), {"marshal:murder_assassin:123", "steward:murder_alibi:123"})
        order = instruction(c, "meeting", options["steward:murder_alibi:123"])
        self.assertIn("var:envoy_meeting_plot ?= 123", order)
        gui = Panel(a).build()
        self.assertIn("Conspirators", gui)
        self.assertIn("Lady Elsewhere", gui)
        self.assertNotIn("envoy_ask_guest", gui)
        self.assertIn("envoy_excuse_guest", gui)

        def invoke(prompt, schema):
            data = json.loads(prompt.splitlines()[-1])
            self.assertEqual(data["scheme_conference"]["subject"], "Baron Gerard")
            self.assertNotIn("Lady Elsewhere", prompt)
            self.assertNotIn("abduct_thug", prompt)
            return {
                "lines": [{"role": "marshal", "speech": "My word stands."}],
                "reactions": dict.fromkeys(c.members("meeting"), 0),
                "offer": "none",
            }

        audience(c, "meeting", "Who stands with me?", [], {}, invoke=invoke)
        c.plot = (124, "Baron Gerard")
        with self.assertRaises(ValueError):
            instruction(c, "meeting", options["steward:murder_alibi:123"])

    def test_new_job_still_needs_consent_and_a_game_receipt(self):
        a, c = self.a, self.c
        a.choose("marshal")
        key = "marshal:murder_assassin:123"

        def agree(prompt, schema):
            self.assertIn(key, schema["properties"]["offer"]["enum"])
            return {
                "lines": [{"role": "marshal", "speech": "For five gold I shall take the lead."}],
                "reactions": {"marshal": 0},
                "offer": key,
            }

        answer = audience(c, "marshal", "Can we trust you?", [], {}, invoke=agree, requested=key)
        a.remember_deal(c, "marshal", answer)
        self.assertIn("Approve", Panel(a).build())
        self.assertFalse((self.profile / "run/envoy_inbox.txt").exists())
        a.dispatch("approve", "")
        script = (self.profile / "run/envoy_inbox.txt").read_text()
        for check in (
            "var:envoy_plot_serial ?= 123",
            "slot_character = scope:envoy_partner",
            "gold >= 5",
            "envoy_uncommissioned",
            "has_scheme_modifier = envoy_plot_decisive",
        ):
            self.assertIn(check, script)
        self.assertNotIn("Baron Gerard", script)
        self.assertNotIn("death =", script)
        self.assertFalse(a.db.history(c, "marshal"))
        a.receive("SIGNED", ["marshal", "murder_assassin", str(c.ticket), "13"])
        self.assertEqual(a.db.history(c, "marshal")[0]["sealed"], "murder_assassin")

    def test_catalogue_round_trip_for_every_slot(self):
        effects = read_effect()
        for code, (scheme, slot) in intrigue.JOBS.items():
            with self.subTest(job=code):
                c = example()
                c.bids = [["marshal", code, "2", "Lord Test } {"]]
                item = choices(c, "marshal")[f"marshal:{code}:2"]
                script = instruction(c, "marshal", item)
                self.assertIn(f"scheme_type = {scheme}", script)
                self.assertIn(f"is_agent_slot_type = agent_{slot}", script)
                self.assertIn(f"|{code}|", effects)
                self.assertNotIn("Lord Test", script)
                self.assertEqual(script.count("{"), script.count("}"))
                for ru in (True, False):
                    self.assertIn("Lord Test", item.question(ru))
                    self.assertIn("Lord Test", item.detail(ru))
        for serial in ("", "-1", "3 }", "01", "0", "9" * 12):
            c.bids = [["marshal", "murder_poisoner", serial, "Lord Test"]]
            self.assertFalse(any(x.code in intrigue.JOBS for x in choices(c, "marshal").values()))

    def test_endorsements_check_both_supporters_and_liege(self):
        c = self.c
        for code in intrigue.PATRONS:
            c.bids = [["peer", code, "1006", "Duchess Vera"]]
            item = choices(c, "peer")[f"peer:{code}:1006"]
            self.assertEqual("+50" in item.detail(), code.endswith("_second"))
            self.assertIn("Duchess Vera", item.question(True))
            self.assertIn("Duchess Vera", item.question())
            self.assertIn("envoy_can_" + intrigue.PATRONS[code], instruction(c, "peer", item))
            stale = copy.deepcopy(c)
            stale.bids[0][2] = "1007"
            with self.assertRaises(ValueError):
                instruction(stale, "peer", item)
            c.gold = 9
            self.assertEqual(item in choices(c, "peer").values(), code.startswith("endorse"))
            c.gold = 18

    def test_public_household_enquiry_is_distinct_from_scheme_knowledge(self):
        c = self.c
        tools = Enquiries(self.profile, c, "council", Preview(c, "council"))
        self.assertTrue(any(t["name"] == "court_connections" for t in tools.definitions))
        query = build(c, "council", "chancellor", "connections", "123456789012")
        self.assertIn("cp:councillor_marshal", query)
        self.assertNotIn("scheme_agent", query)
        self.assertIsNone(tools.call("court_connections", {"speaker": "peer"}))
        rows = [["courtier", "Thomas"], ["backing", "council"], ["agent", "John"], ["gold", "40"]]
        self.assertEqual(report(rows, "connections")["records"], rows[:2])

    def test_liege_profile_reports_only_current_support(self):
        a, c = self.a, self.c
        a.choose("liege")
        self.assertNotIn("Court introduction +8", Panel(a).build())
        c.add("BOND", ["liege", "introduced_at_court"])
        self.assertIn("Court introduction +8", Panel(a).build())
        c.add("BOND", ["liege", "recommended_by_councillor"])
        self.assertIn("Court and council +23", Panel(a).build())
        c.people["liege"]["ties_to_ruler"].remove("introduced_at_court")
        self.assertIn("Council backing +15", Panel(a).build())
        a.choose("marshal")
        self.assertNotIn("Council backing +15", Panel(a).build())
