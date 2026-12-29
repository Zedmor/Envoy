"""Native assemblies, optional delegated duties and project authority."""

import json
import sys
import tempfile
import tkinter as tk
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import delegation
from bargains import choices, instruction, read_effect
from council import Chronicle, audience
from native import NativeCouncil, Panel
from research import Enquiries
from stream import Preview

from lab.example_court import example, war_assembly


class Delegation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name) / "play"
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "run").mkdir()
        (self.profile / "pdx_settings.txt").write_text("l_english")
        self.a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(self.a.close)
        self.c = c = example()
        c.gold = -1.9
        c.routes = dict.fromkeys(c.people, 3)
        c.add("DUTY", ["marshal", "train_commanders"])
        c.add("DUTY", ["steward", "collect_taxes"])
        c.add("SITE", ["market_fairs_1", "b_south", "South"])
        self.key = "steward:market_fairs_1:b_south"
        self.a.receive("COURT", c)
        self.inbox = self.profile / "run/envoy_inbox.txt"

    def test_explicit_military_authority_and_recall(self):
        c, a = self.c, self.a
        self.assertFalse(c.command)
        self.assertNotIn("order_delegate", Panel(a).build())
        a.dispatch("order_delegate", "")
        self.assertFalse(self.inbox.exists())
        a.dispatch("orders", "")
        panel = Panel(a)
        self.assertIn("You decide", panel.build())
        self.assertIn("order_delegate", panel.actions.values())
        a.dispatch("order_delegate", "")
        grant = self.inbox.read_text()
        self.assertIn("var:envoy_marshal = cp:councillor_marshal", grant)
        self.assertIn("var:envoy_ticket = 9876", grant)
        self.assertNotIn("remove_short_term_gold", grant)
        c = deepcopy(c)
        c.reason = "orders"
        c.ticket += 1
        c.add("COMMAND", ["9999"])
        self.assertFalse(c.command)
        c.add("COMMAND", ["1001"])
        a.receive("COURT", c)
        self.assertIn("Take back", Panel(a).build())
        a.dispatch("order_recall", "")
        self.assertIn("remove_variable = envoy_command", self.inbox.read_text())
        script = (ROOT / "living/common/scripted_effects/envoy_delegation.txt").read_text()
        for guard in (
            "envoy_expected",
            "county_control < county_control_baseline",
            "is_at_war = yes",
            "var:envoy_command ?= cp:councillor_marshal",
            "task_train_commanders",
        ):
            self.assertIn(guard, script)
        self.assertNotIn("remove_short_term_gold", script)

    def test_tool_proposes_without_spending_then_single_approval(self):
        a, c = self.a, self.c
        preview = Preview(c, "steward")
        tools = preview.tools = Enquiries(self.profile, c, "steward", preview, a.db)
        self.assertIsNone(tools.call("court_assignment", {"speaker": "marshal", "proposal": self.key}))
        self.assertIsNone(
            tools.call("court_assignment", {"speaker": "steward", "proposal": "start_building"})
        )
        self.assertIn(
            self.key,
            tools.call("court_assignment", {"speaker": "steward", "proposal": "review"})["choices"],
        )

        def prepare(prompt, shape):
            result = tools.call("court_assignment", {"speaker": "steward", "proposal": self.key})
            self.assertTrue(result["requires_ruler_approval"])
            return {
                "lines": [{"role": "steward", "speech": "When we have the gold."}],
                "reactions": {"steward": 0},
                "offer": self.key,
            }

        with patch.object(Preview, "__call__", side_effect=prepare):
            result = audience(c, "steward", "Build a market when we can afford it.", [], {}, invoke=preview)
        a.remember_deal(c, "steward", result)
        self.assertFalse(self.inbox.exists())
        a.deals.clear()
        a.private_offers.clear()
        a.dispatch("orders", "")
        panel = Panel(a)
        self.assertIn("When affordable", panel.build())
        self.assertIn("order_sign_steward_0", panel.actions.values())
        a.dispatch("order_sign_steward_0", "")
        text = self.inbox.read_text()
        self.assertIn("flag:market_fairs_1", text)
        self.assertIn("name = envoy_site value = title:b_south", text)
        self.assertIn("name = envoy_work_state value = 1", text)
        self.assertNotIn("remove_short_term_gold", text)
        self.assertNotIn("start_building_construction", text)
        a.receive("SIGNED", ["steward", "market_fairs_1", "9876", "-1.90"])
        self.assertFalse(list(delegation.drafts(a.db.db, c)))

    def test_queue_scoped_to_owner_and_site(self):
        a, c = self.a, self.c
        item = choices(c, "steward")[self.key]
        delegation.save(a.db.db, c, item, self.key)
        changed = deepcopy(c)
        changed.people["steward"]["id"] += 101
        self.assertFalse(list(delegation.drafts(a.db.db, changed)))
        with self.assertRaises(ValueError):
            instruction(changed, "steward", item)
        changed = deepcopy(c)
        changed.sites = []
        self.assertFalse(dict(delegation.drafts(a.db.db, changed))["steward"])
        c.add("SITE", ["market_fairs_1", "b_bad }", "Wrong"])
        self.assertEqual(list(delegation.proposals(c, "steward", "steward")), [self.key])
        text = read_effect().split("envoy_inspect_site = {", 1)[1]
        for guard in [
            "gold >= 30",
            "can_start_building_construction_for_owner = market_fairs_1",
            "has_ongoing_holding_construction = yes",
            "has_building_or_higher = market_fairs_1",
            "gold = scope:envoy_funds",
        ]:
            self.assertIn(guard, text)
        self.assertLess(
            text.index("name = envoy_work_state value = 4"),
            text.index("start_building_construction_for_holder"),
        )
        self.assertEqual(text.count("start_building_construction_for_holder = market_fairs_1"), 1)

    def test_pinned_legacy_request_is_review_only(self):
        a, c = self.a, self.c
        seq = a.db.record(c, "steward", {"ruler": "Build it later."})
        file = self.profile.parent / "assignment-draft.json"
        file.write_text(
            json.dumps(
                {
                    "campaign": c.campaign,
                    "ruler": c.player_id,
                    "person": 1000,
                    "choices": [self.key],
                    "turn": seq,
                }
            )
        )
        delegation.initialise(a.db.db, self.profile)
        self.assertFalse(file.exists())
        self.assertFalse(self.inbox.exists())
        self.assertTrue(list(delegation.drafts(a.db.db, c)))
        a.dispatch("orders", "")
        a.dispatch("order_drop_steward", "")
        self.assertFalse(list(delegation.drafts(a.db.db, c)))
        self.assertFalse(self.inbox.exists())

    def test_project_progress_and_cancel_only_before_charge(self):
        c, a = self.c, self.a
        a.dispatch("orders", "")
        for stage in range(1, 5):
            c.add("WORK", [str(stage), "1000", "Ada", "b_south", "South"])
            c.add("PROJECT", ["market_fairs_1"])
            panel = Panel(a)
            self.assertIn(delegation.STAGES[stage][0].split(" · ")[0], panel.build())
            self.assertEqual("order_stop_work" in panel.actions.values(), stage == 1)
            if stage == 1:
                self.assertIn("var:envoy_work_state ?= 1", delegation.authority(c, "stop_work"))
            else:
                with self.assertRaises(ValueError):
                    delegation.authority(c, "stop_work")

    def test_absent_councillors_are_correspondents_only(self):
        c, a = self.c, self.a
        c.add("AWAY", ["marshal", "travel"])
        self.assertNotIn("marshal", c.members("council"))
        self.assertIn("Travelling", Panel(a).build())
        a.dispatch("room_marshal", "")
        self.assertIn("Courier", Panel(a).build())
        a.dispatch("room_council", "")
        for role in c.seats():
            c.add("AWAY", [role, "away"])
        panel = Panel(a)
        self.assertIn("Empty seats", panel.build())
        self.assertNotIn("speak", panel.actions.values())
        a.dispatch("speak", "Hello")
        self.assertFalse(a.task)

    def test_assembly_keeps_private_matters_out_and_guests_do_not_vote(self):
        c, a = war_assembly(), self.a
        c.reason = "assembly"
        c.add("AGENDA", ["Equal succession"])
        c.enemy = {}
        c.add("AWAY", ["marshal", "travel"])
        a.db.record(c, "council", {"ruler": "private word"})
        a.db.record(c, "steward", {"ruler": "secret"})
        a.receive("COURT", c)
        self.assertEqual(a.room, "great")
        members = c.members("great")
        self.assertEqual(len(members), 8)
        self.assertFalse(a.db.history(c, "great", True))
        self.assertNotEqual(Chronicle.channel(c, "great"), "council")
        panel = Panel(a)
        gui = panel.build()
        self.assertIn("Great Council", gui)
        self.assertIn("Lady Anne", gui)
        self.assertIn("Equal succession", gui)
        self.assertNotIn("End meeting", gui)
        self.assertFalse(choices(c, "great"))
        self.assertFalse(delegation.proposals(c, "great", "steward"))
        with patch(
            "stream.Preview.__call__",
            return_value={
                "lines": [{"role": "magnate1", "speech": "Our rights!"}],
                "offer": "none",
                "reactions": dict.fromkeys(members, 0),
            },
        ) as model:
            a.poll()
            a.task[0].result(3)
            a.poll()
            data = json.loads(model.call_args.args[0].splitlines()[-1])
            self.assertEqual(data["assembly"]["question"], "Equal succession")
            self.assertNotIn("marshal", data["present"])
            self.assertNotIn("treasury", data["situation"])
        self.assertEqual(len(a.db.history(c, "great")), 1)
        a.dispatch("room_council", "")
        a.dispatch("room_great", "")
        self.assertEqual(a.room, "great")
        a.dispatch("propose_oath", "")
        self.assertEqual(a.motion, "oath")
        self.assertEqual(a.room, "council")
        seats = c.members("council")

        def ballot(prompt, shape):
            self.assertEqual(set(shape["properties"]["ballots"]["properties"]), set(seats))
            return {
                "ballots": {r: {"vote": "aye", "reason": "Peace."} for r in seats},
                "counsel": {r: {"speech": "Peace."} for r in c.great_guests()},
                "reactions": dict.fromkeys(members, 0),
            }

        vote = audience(c, "council", "English", [], {}, True, motion="oath", invoke=ballot)
        self.assertEqual(set(vote["votes"]), set(seats))
        self.assertEqual(c.witnesses("council", "steward"), members)
        self.assertEqual(c.witnesses("council", "survey"), members)
