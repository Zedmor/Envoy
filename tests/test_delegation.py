"""Native assemblies, optional delegated duties and project authority."""

import json
import re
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

    def proposal(self, room="steward", key=None):
        key = key or self.key
        self.a.choose(room)
        self.a.remember_deal(self.c, room, {"offer": key.split(":")[0], "choice": key})
        self.a.render()

    def click(self, action):
        self.a.poll()
        (cmd,) = [k for k, value in self.a.actions.items() if value == action]
        event = [str(self.a.court.ticket), cmd, ""]
        self.a.receive("NATIVE", event)
        return event

    def test_approve_in_private_after_council_and_profile_reopen(self):
        self.proposal("council")
        self.assertIn("envoy_assignment_card", Panel(self.a).build())
        reopened = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(reopened.close)
        self.a = a = reopened
        c = deepcopy(self.c)
        c.ticket += 1
        a.receive("COURT", c)
        a.dispatch("room_steward", "")
        a.input.insert("1.0", "A separate letter")
        self.assertIn("When affordable", Panel(a).build())
        click = self.click("approve")
        self.assertEqual(a.room, "steward")
        self.assertFalse(a.reports or a.ballot)
        self.assertEqual(a.input.text, "A separate letter")
        self.assertFalse(a.post.active(c))
        self.assertIn("name = envoy_work_state value = 1", self.inbox.read_text())
        self.assertNotIn("remove_short_term_gold", self.inbox.read_text())
        self.assertNotIn("envoy_assignment_card", Panel(a).build())
        self.assertFalse(a.db.history(c, "steward"))
        a.receive("NATIVE", click)
        a.receive("SIGNED", ["steward", "market_fairs_1", str(c.ticket), "-1.90"])
        a.receive("NATIVE", click)
        self.assertIn("Order confirmed", Panel(a).build())
        self.assertNotIn("envoy_assignment_card", Panel(a).build())
        self.assertEqual(len(a.db.history(c, "steward")), 1)
        self.assertFalse(list(delegation.drafts(a.db.db, c)))
        self.assertNotIn("envoy_work_state", self.inbox.read_text())

    def test_private_draft_never_follows_a_new_listener(self):
        a, c = self.a, self.c
        self.proposal()
        a.choose("council")
        self.assertIsNone(a.active_deal())
        a.choose("marshal")
        self.assertIsNone(a.active_deal())
        c.people["visitor"] = dict(c.people["steward"])
        c.here = {"visitor", "marshal"}
        a.choose("meeting")
        self.assertEqual(a.active_deal().title, "b_south")
        c.invited.add(c.people["marshal"]["id"])
        self.assertIsNone(a.active_deal())
        self.proposal("meeting")
        self.assertIn("envoy_assignment_card", Panel(a).build())
        c.invited.clear()
        c.here.add("chaplain")
        c.invited.add(c.people["chaplain"]["id"])
        self.assertIsNone(a.active_deal())
        a.choose("steward")
        self.click("decline")
        self.assertFalse(list(delegation.drafts(a.db.db, c)))
        self.assertFalse(self.inbox.exists())
        a.remember_deal(c, "steward", {"offer": "steward", "choice": self.key, "standing": True})
        self.assertIsNone(a.active_deal())

    def test_button_bound_to_displayed_assignment_and_recipient(self):
        a, c = self.a, self.c
        c.add("SITE", ["market_fairs_1", "b_north", "North"])
        self.proposal()
        a.poll()
        (cmd,) = [k for k, value in a.actions.items() if value == "approve"]
        other = "steward:market_fairs_1:b_north"
        a.remember_deal(c, "steward", {"offer": "steward", "choice": other})
        a.receive("NATIVE", [str(c.ticket), cmd, ""])
        self.assertFalse(self.inbox.exists())
        self.assertIn("North", Panel(a).build())
        self.click("approve")
        self.assertIn("title:b_north", self.inbox.read_text())
        a.remember_deal(c, "steward", {"offer": "steward", "choice": self.key})
        a.receive("SIGNED", ["steward", "market_fairs_1", str(c.ticket), "0"])
        self.assertEqual(a.active_deal().title, "b_south")
        c.people["steward"]["id"] += 1
        self.assertIsNone(a.active_deal())

    def test_changed_duty_or_funding_requires_fresh_terms(self):
        a, c = self.a, self.c
        self.proposal()
        c.gold = 90
        c.add("BID", ["steward", "market_fairs_1", "b_south", "South"])
        self.assertFalse(a.active_deal())
        a.dispatch("approve", "")
        self.assertFalse(self.inbox.exists())
        c.add("BID", ["marshal", "organize_levies"])
        self.proposal("marshal", "marshal:organize_levies")
        self.assertIn("Replaces Train commanders", Panel(a).build())
        c.duties.pop("marshal")
        self.assertFalse(a.active_deal())
        self.assertFalse(self.inbox.exists())

    def test_new_council_assignment_replaces_old_letter_and_allows_auto_sync(self):
        a, c = self.a, self.c
        self.proposal()
        self.assertIn("steward", a.private_offers)
        c.add("SITE", ["market_fairs_1", "b_north", "North"])
        self.proposal("council", "steward:market_fairs_1:b_north")
        self.assertNotIn("steward", a.private_offers)
        self.assertNotIn("steward", a.deals)
        self.assertIn("envoy_auto_sync", Panel(a).build())
        fresh = deepcopy(c)
        fresh.ticket += 1
        fresh.reason = "sync"
        a.receive("COURT", fresh)
        self.assertEqual(a.active_deal().title, "b_north")
        self.click("approve")
        self.assertIn(f"var:envoy_ticket = {fresh.ticket}", self.inbox.read_text())

    def test_one_off_duty_in_person_uses_meeting_checks(self):
        a, c = self.a, self.c
        c.add("BID", ["marshal", "organize_levies"])
        c.people["visitor"] = dict(c.people["marshal"])
        c.here = {"visitor"}
        self.proposal("meeting", "marshal:organize_levies")
        self.click("approve")
        script = self.inbox.read_text()
        for token in ("envoy_running_meeting", "task_train_commanders", "task_organize_levies"):
            self.assertIn(token, script)
        self.assertNotIn("name = envoy_command", script)
        self.assertEqual(a.room, "meeting")
        a.receive("REFUSED", ["marshal", "organize_levies"])
        self.assertFalse(a.db.history(c, "meeting"))
        self.assertNotIn("envoy_assignment_card", Panel(a).build())

    def test_card_layout_and_history_guards(self):
        a, c = self.a, self.c
        self.proposal()
        a.db.record(
            c,
            "steward",
            {
                "voices": [
                    {"name": "Ada", "role": "steward", "speech": "A long letter. " * 120 + "A market here."}
                ]
            },
        )
        for a.ru in (False, True):
            for a.dimensions in ((1220, 710), (1700, 952)):
                panel = Panel(a)
                text = panel.build()
                self.assertIn("market here.", text)
                self.assertIn("Одобрить" if a.ru else "Approve", text)
                self.assertIn("Снять" if a.ru else "Dismiss", text)
                self.assertEqual(list(panel.actions.values()).count("approve"), 1)
                self.assertIn(
                    "gold_icon",
                    text.split('name = "envoy_assignment_card"')[1].split('name = "envoy_messages_tail"')[
                        0
                    ],
                )
                x, y, w, h = map(
                    int,
                    re.search(
                        r'name = "envoy_assignment_card"\s+position = \{ (\d+) (\d+) \} size = \{ (\d+) (\d+) \}',
                        text,
                    ).groups(),
                )
                self.assertLessEqual(x + w, panel.cx + panel.cw)
                self.assertLessEqual(y + h, panel.h - 206)
                # With CK3's font widths the whole letter can fit the wide panel.
                viewport = re.search(
                    r'name = "envoy_messages(_tail)?"\s+position = \{ \d+ (\d+) \} size = \{ \d+ (\d+) \}',
                    text,
                )
                self.assertIsNotNone(viewport)
                extra = 36 if viewport[1] else 0
                self.assertLessEqual(int(viewport[2]) + int(viewport[3]) + extra, y)
        a.dimensions = (1220, 710)
        self.assertIn("envoy_messages_tail", Panel(a).build())
        a.dispatch("scrollback", "")
        self.assertNotIn("envoy_assignment_card", Panel(a).build())
        a.dispatch("latest", "")
        self.assertIn("envoy_assignment_card", Panel(a).build())
        a.tabled = "oath"
        self.assertNotIn("envoy_assignment_card", Panel(a).build())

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
