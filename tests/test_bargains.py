"""Negotiations can create a narrow offer, never a general command channel."""

import copy
import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

from bargains import (
    ACCORDS,
    DEALS,
    DUTIES,
    FORMS,
    LOCAL,
    WORKS,
    choices,
    instruction,
    price,
    read_effect,
)
from council import audience
from native import NativeCouncil, Panel
from research import Enquiries, build, counsel, permitted, report
from stream import Preview

from lab import agreements
from lab.example_court import example


def court():
    c = example()
    c.gold = 80
    c.terms["peer"] = "tribute"
    c.add("DUTY", ["steward", "collect_taxes"])
    for bid in (
        ["steward", "develop_county", "c_north", "North"],
        ["steward", "market_fairs_1", "b_south", "South"],
        ["peer", "silver"],
        ["peer", "negotiate_alliance_interaction"],
    ):
        c.add("BID", bid)
    return c


def reply(key, *members):
    return {
        "lines": [{"role": role, "speech": "I will consider these terms."} for role in members],
        "offer": key,
        "reactions": dict.fromkeys(members, 1),
    }


class ContractTests(unittest.TestCase):
    def test_savings_scenarios_and_witnessed_costs(self):
        c = court()
        p = Preview(c, "council")
        tools = p.tools = Enquiries(ROOT, c, "council", p)
        rows = [
            ["gold", "19"],
            ["income", "1,77", "expenses", "0.03"],
            ["county", "North", "control", "25", "baseline", "47"],
        ]
        proof = {
            "date": c.date,
            "meeting": "council",
            "sealed": "survey",
            "before": dict(c.accounts(), counties=[{"county": "North", "control": 20}]),
        }

        def ask(prompt, schema):
            self.assertNotIn("before", json.loads(prompt.splitlines()[-1])["recent_history"][0])
            return reply("none", *c.members("council"))

        ask.tools = tools
        audience(c, "council", "How long to save for a duchy?", [proof], {}, invoke=ask)
        with patch.object(tools, "query", return_value=report(rows, "estates")) as query:

            def budget(reserve):
                return tools.call("court_estates", {"speaker": "steward", "reserve": reserve})

            now = budget(15)
            self.assertEqual(now["net_per_month"], 1.74)
            self.assertEqual(now["available_above_target"], 4)
            self.assertEqual(
                now["scenarios"][1],
                {"outlay": 5, "remaining": 14, "keeps_reserve": False, "months_to_afford_with_reserve": 1},
            )
            self.assertIn("0.14", now["survey_break_even"])
            self.assertEqual(
                now["districts"], [{"county": "North", "recoverable_control": 22, "control_change": 5}]
            )
            self.assertEqual(now["since_last_agreement"]["treasury_change"], -61)
            self.assertEqual(now["since_last_agreement"]["net_monthly_change"], 0.74)
            self.assertEqual(
                [r["months_to_afford_with_reserve"] for r in budget(150)["scenarios"][:2]], [76, 79]
            )
            for bad in (True, -1, 1.3, 1000001):
                self.assertIsNone(budget(bad))
            query.assert_called_once()
        rows[1][1] = "0"
        self.assertIsNone(
            counsel(report(rows, "estates"), "estates", {}, 150)["scenarios"][0][
                "months_to_afford_with_reserve"
            ]
        )
        self.assertEqual(counsel({"unavailable": True}, "estates", {}), {"unavailable": True})

    def test_marshal_sees_recoverable_control_without_accounts(self):
        c = court()
        self.assertTrue(permitted(c, "council", "marshal", "order"))
        self.assertFalse(permitted(c, "council", "steward", "order"))
        self.assertFalse(permitted(c, "marshal", "marshal", "estates"))
        command = build(c, "marshal", "marshal", "order", "123456abcdef", mail=(0, 77))
        self.assertIn("cp:councillor_marshal = var:envoy_post_0_peer", command)
        self.assertIn("county_control_baseline", command)
        self.assertNotIn("GetGold", command)
        rows = [
            ["gold", "721"],
            ["assignment", "steward", "collect_taxes"],
            ["county", "West", "control", "47", "baseline", "47"],
            ["corruption", "West"],
        ]
        result = counsel(report(rows, "order"), "order", choices(c, "marshal"))
        self.assertEqual(result["districts"][0]["recoverable_control"], 0)
        self.assertEqual(result["records"], rows[2:])
        self.assertNotIn("721", str(result))
        c.people["marshal"]["ties_to_ruler"] = ["rival"]
        self.assertFalse(permitted(c, "marshal", "marshal", "order"))

    def test_witnesses_need_a_reason_and_stale_consent_is_invalid(self):
        c = court()

        def hearing(*_):
            result = reply("none", "marshal")
            result["reactions"] = dict.fromkeys(c.members("council"), 1)
            result["reactions"]["spouse"] = -2
            return result

        changes = audience(c, "council", "Why?", [], {}, invoke=hearing)["reactions"]
        self.assertEqual((changes["marshal"], changes["steward"], changes["spouse"]), (1, 0, -2))
        repeated = audience(c, "council", "Why?", [{"date": c.date, "ruler": "why?"}], {}, invoke=hearing)
        self.assertEqual(repeated["reactions"]["marshal"], 0)
        with self.assertRaises(ValueError):
            audience(
                c, "peer", "Why?", [], {}, invoke=lambda *_: reply("stand", "peer"), standing="peer:missing"
            )

    def test_catalogue_round_trip_and_guards(self):
        c = court()
        c.duties.clear()
        c.bids = []
        for code, (role, *_) in DUTIES.items():
            c.bids.append([role, code] + (["c_county", "North"] if code in LOCAL else []))
        for code in WORKS:
            c.bids.append(["steward", code, "b_port", "Port"])
        for code in (*FORMS, *DEALS, *ACCORDS):
            c.bids.append(["peer", code])
        checks = read_effect()
        self.assertEqual(checks.count("{"), checks.count("}"))
        self.assertIn("can_marry_character_trigger", checks)
        for room in ("council", "peer"):
            for item in choices(c, room).values():
                with self.subTest(code=item.code):
                    for ru in (True, False):
                        self.assertTrue(item.question(ru))
                        self.assertTrue(item.detail(ru))
                    if item.code in FORMS:
                        with self.assertRaises(ValueError):
                            instruction(c, room, item)
                        continue
                    text = instruction(c, room, item)
                    self.assertEqual(text.count("{"), text.count("}"))
                    self.assertNotIn("envoy_ballot", text)
                    self.assertIn("var:envoy_ticket = 9876", text)
                    if item.code in WORKS:
                        self.assertIn("can_start_building_construction_for_owner = " + item.code, text)
                        self.assertIn("gold = scope:envoy_funds", text)
                        self.assertIn("remove_short_term_gold = " + str(price(item.code)), text)
                    elif item.code in DUTIES:
                        self.assertIn("set_council_task", text)
                        self.assertIn("is_performing_council_task = task_" + item.code, text)
                    else:
                        self.assertIn("TERM = " + item.code, text)
        self.assertIn("ENVOYTEST|PASS|bargains", agreements.fixture())

    def test_no_forged_scope_or_unheard_terms(self):
        c = court()
        c.bids.extend(
            [
                ["peer", "collect_taxes"],
                ["steward", "develop_county", "c_bad } add_gold = 900", "Bad"],
                ["peer", "silver", "b_port", "bogus"],
                ["peer", "bogus"],
            ]
        )
        self.assertEqual(
            set(choices(c, "peer")), {"peer", "peer:silver", "peer:negotiate_alliance_interaction"}
        )
        item = choices(c, "steward")["steward:market_fairs_1:b_south"]
        c.gold = 29
        with self.assertRaises(ValueError):
            instruction(c, "steward", item)
        for forged in ("steward:market_fairs_1:b_south", "peer:silver", "steward:develop_county:c_bad"):
            with self.assertRaises(ValueError):
                audience(c, "steward", "yes", [], {}, invoke=lambda *_, key=forged: reply(key, "steward"))

        def silent(*_):
            return dict(
                reply("steward:develop_county:c_north", "marshal"),
                reactions=dict.fromkeys(c.members("council"), 1),
            )

        with self.assertRaises(ValueError):
            audience(c, "council", "yes", [], {}, invoke=silent)
        with self.assertRaises(ValueError):
            audience(c, "peer", "yes", [], {}, requested="peer:missing", invoke=lambda *_: self.fail())

    def test_bargaining_tool_only_speaks_for_the_named_party(self):
        c = court()
        c.people["peer"].update(greed=40, honor=50, war=True, troops=700, opinion=-60)
        p = Preview(c, "peer")
        tools = Enquiries(ROOT, c, "peer", p)
        self.assertIsNone(tools.call("court_bargain", {"speaker": "steward"}))
        answer = tools.call("court_bargain", {"speaker": "peer"})
        self.assertEqual(set(answer["choices"]), set(choices(c, "peer")))
        self.assertIn("greater strength", str(answer))
        self.assertNotIn("North", str(answer))
        self.assertIn("You receive 15", answer["choices"]["peer"])
        self.assertNotIn("troops", str(answer))
        self.assertEqual(p.activity, "thinking")


class DirectChat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "mod/living/gui").mkdir(parents=True)
        (self.folder / "run").mkdir()
        (self.folder / "pdx_settings.txt").write_text("l_english")
        self.inbox = self.folder / "run/envoy_inbox.txt"
        self.a = NativeCouncil(tk.Tcl(), self.folder)
        self.addCleanup(self.a.close)
        self.c = court()
        self.a.receive("COURT", self.c)
        self.model = self.enterContext(patch("stream.Preview.__call__"))

    def settle(self):
        a = self.a
        a.task[0].result(timeout=5)
        a.poll()
        self.assertIsNotNone(a.pending, a.status.text)
        a.dispatch("approve", "")
        self.assertFalse(a.seal)
        seq, roles, _ = a.pending
        for role in list(roles):
            a.receive("REACTION", [str(seq), role, "1", "6"])
        a.poll()

    def attach(self, key):
        a = self.a
        a.dispatch("offers", "")
        panel = Panel(a)
        self.assertIn("envoy_terms", panel.build())
        action = "bid_" + str(list(a.proposals()).index(key))
        self.assertIn(action, panel.actions.values())
        a.dispatch(action, "")
        self.assertIn("Propose", Panel(a).build())
        self.assertFalse(a.task)

    def test_another_listener_can_question_the_cost_without_losing_the_offer(self):
        a, c = self.a, self.c
        key = "steward:develop_county:c_north"
        self.model.return_value = reply(key, *c.members("council"))
        a.dispatch("speak", "How can we prosper?")
        self.settle()
        self.assertEqual(a.standing_key(), key)
        followup = reply("stand", "marshal")
        followup["reactions"] = dict.fromkeys(c.members("council"), 0)
        self.model.return_value = followup
        a.dispatch("speak", "Marshal, would you do this?")
        a.task[0].result(timeout=5)
        a.poll()
        self.assertNotIn("add_opinion", self.inbox.read_text())
        self.assertNotIn("envoy_shift", self.inbox.read_text())
        seq, roles, _ = a.pending
        for r in list(roles):
            a.receive("REACTION", [str(seq), r, "0", "5"])
        a.poll()
        self.assertEqual(a.standing_key(), key)
        log = a.db.history(c, "council")
        self.assertEqual(sum("offer" in turn for turn in log), 1)
        self.assertNotIn("_receipts", log[-1])
        self.assertIn("approve", a.actions.values())
        self.model.return_value = reply("none", *c.members("council"))
        a.dispatch("speak", "Let it go.")
        self.settle()
        self.assertIsNone(a.standing_key())
        self.assertNotIn("set_council_task", self.inbox.read_text())

    def test_counteroffers_are_voluntary_and_require_approval(self):
        a, c = self.a, self.c
        for code in ("halfyear", "surety"):
            c.bids.insert(0, ["peer", code])
        a.choose("peer")
        for code in ("halfyear", "surety"):
            key = "peer:" + code
            self.assertNotIn(key, a.proposals())
            self.assertIn(key, a.options())
            with self.assertRaises(ValueError):
                audience(c, "peer", "yes", [], {}, requested=key, invoke=lambda *_: self.fail())
        self.attach("peer:silver")
        self.model.return_value = reply("peer:halfyear", "peer")
        a.dispatch("speak", "I can offer little for peace.")
        self.settle()
        self.assertEqual(a.active_deal().code, "halfyear")
        self.assertNotIn("envoy_sign", self.inbox.read_text())
        self.assertIn("six months", Panel(a).build())
        a.dispatch("approve", "")
        self.assertIn("TERM = halfyear", self.inbox.read_text())

    def test_construction_requires_the_human_and_exact_receipt(self):
        a, c = self.a, self.c
        key = "steward:market_fairs_1:b_south"
        self.attach(key)
        a.dispatch("detach", "")
        self.assertIsNone(a.attached)
        self.attach(key)
        self.model.return_value = reply(key, *c.members("council"))
        a.dispatch("speak", "Mind the cost")
        self.settle()
        data = json.loads(self.model.call_args.args[0].splitlines()[-1])
        self.assertEqual(data["ruler_proposes"], key)
        self.assertIn("Mind the cost", data["ruler_says"])
        self.assertNotIn("start_building", self.inbox.read_text())
        self.assertIn("approve", a.actions.values())
        self.assertNotIn("submit", a.actions.values())
        a.dispatch("submit", "")
        self.assertIsNone(a.motion)
        a.dispatch("approve", "")
        self.assertIsNone(a.ballot)
        text = self.inbox.read_text()
        self.assertIn("title:b_south.holder", text)
        self.assertNotIn("Mind the cost", text)
        self.assertIn("start_building_construction_for_holder = market_fairs_1", text)
        self.assertNotIn("tyranny", text)
        self.assertNotIn("Overrule", Panel(a).build())
        a.receive("SIGNED", ["steward", "survey", "9876", "75"])
        self.assertTrue(a.seal)
        for _ in range(2):
            a.receive("SIGNED", ["steward", "market_fairs_1", "9876", "50"])
        records = [r for r in a.db.history(c, "council") if r.get("sealed")]
        self.assertEqual(len(records), 1)
        self.assertIn("South", records[0]["agreement"][0])
        self.assertIn("South", Panel(a).build())
        self.assertNotIn("start_building", self.inbox.read_text())

    def test_counteroffer_and_refusal(self):
        a = self.a
        a.choose("peer")
        self.attach("peer:silver")
        self.model.return_value = reply("peer", "peer")
        a.dispatch("speak", "")
        self.settle()
        self.assertEqual(a.active_deal().code, "tribute")
        panel = Panel(a).build()
        self.assertIn("Approve", panel)
        self.assertIn("15", panel)
        a.dispatch("decline", "")
        a.dispatch("approve", "")
        self.assertFalse(a.private_offers)
        self.assertNotIn("envoy_sign", self.inbox.read_text())
        self.model.return_value = reply("none", "peer")
        a.dispatch("speak", "I insist")
        self.settle()
        self.assertFalse(a.offer)
        self.assertNotIn("approve", a.actions.values())

    def test_native_form_is_not_an_executed_treaty(self):
        a = self.a
        a.choose("peer")
        self.model.return_value = reply("peer:negotiate_alliance_interaction", "peer")
        a.dispatch("speak", "Shall we ally?")
        self.settle()
        self.assertIn("Character.OpenPlayerInteraction('negotiate_alliance_interaction')", Panel(a).build())
        a.dispatch("approve", "")
        self.assertFalse(a.seal)
        self.assertNotIn("envoy_sign", self.inbox.read_text())
        self.assertIn("Final terms", Panel(a).build())
        a.dispatch("business", "")
        self.assertIn("Offers awaiting you", Panel(a).build())

    def test_face_to_face_order_does_not_call_a_vote(self):
        a, c = self.a, self.c
        c.reason = "meeting"
        c.people["visitor"] = dict(c.people["peer"])
        c.here = {"visitor", "steward"}
        c.invited = {c.people["steward"]["id"]}
        a.receive("COURT", c)
        self.assertEqual(a.room, "meeting")
        self.model.return_value = reply("steward:develop_county:c_north", "peer", "steward")
        a.dispatch("speak", "Prosperity")
        self.settle()
        a.dispatch("approve", "")
        text = self.inbox.read_text()
        for name in (
            "envoy_running_meeting",
            "envoy_nearby_listener",
            "task_collect_taxes",
            "task_develop_county",
            "title:c_north.title_province",
        ):
            self.assertIn(name, text)
        a.receive("REFUSED", ["steward", "develop_county"])
        fresh = copy.deepcopy(c)
        fresh.reason = "refused"
        fresh.ticket += 1
        a.receive("COURT", fresh)
        self.assertEqual(a.room, "meeting")
        self.assertFalse(a.offer)
        self.assertFalse(a.seal)
        self.assertFalse(any(r.get("sealed") for r in a.db.history(c, "meeting")))

    def test_letter_card_survives_reopening_and_approves_without_another_courier(self):
        a, c = self.a, self.c
        c.routes["steward"] = 3
        a.choose("steward")
        a.dispatch("speak", "Can you build the market?")
        seq = a.post.active(c)[0][0]

        def ack(phase):
            a.receive("MAIL", ["1234", "101", str(seq), phase, "1000", "9 Mar"])

        ack("out")
        ack("reading")
        self.model.return_value = reply("steward:market_fairs_1:b_south", "steward")
        a.post.poll()
        a.post.worker.submit(lambda: None).result(timeout=5)
        a.post.poll()
        self.assertNotIn("envoy_assignment_card", Panel(a).build())
        a.choose("council")
        ack("delivered")
        self.assertNotIn("envoy_assignment_card", Panel(a).build())
        changed = copy.deepcopy(c)
        changed.ticket += 1
        changed.reason = "private"
        changed.people["guest"] = dict(c.people["steward"])
        a.receive("COURT", changed)
        self.assertEqual(a.room, "steward")
        gui = Panel(a).build()
        self.assertIn("envoy_assignment_card", gui)
        self.assertIn("Village market", gui)
        self.assertIn("South", gui)
        self.assertIn("Pay once", gui)
        self.assertFalse(a.post.active(changed))
        a.dispatch("approve", "")
        self.assertIn("start_building_construction_for_holder = market_fairs_1", self.inbox.read_text())
        self.assertFalse(a.post.active(changed))
        self.model.assert_called_once()

    def test_delayed_terms_require_the_same_person_and_duty(self):
        a, c = self.a, self.c
        key = "steward:develop_county:c_north"
        c.routes["steward"] = 3
        a.choose("steward")
        self.attach(key)
        a.dispatch("speak", "")
        seq = a.post.active(c)[0][0]
        posted, data, _ = a.post.load(seq)
        self.assertEqual(data["requested"], key)
        self.assertNotIn("peer", str(posted.bids))

        def ack(phase):
            a.receive("MAIL", ["1234", "101", str(seq), phase, "1000", "9 Mar"])

        ack("out")
        ack("reading")
        self.model.return_value = reply(key, "steward")
        a.post.poll()
        a.post.worker.submit(lambda: None).result(timeout=5)
        a.post.poll()
        self.assertFalse(a.offer)
        self.assertIn(key, self.model.call_args.args[0])
        c.duties.clear()
        ack("delivered")
        self.assertFalse(a.offer)
        self.assertFalse(a.private_offers)
        old, data, answer = a.post.load(seq)
        c.duties = dict(old.duties)
        c.people["steward"]["id"] += 1
        a.remember_deal(old, "steward", answer)
        self.assertFalse(a.active_deal())
        c.people["steward"]["id"] -= 1
        a.remember_deal(old, "steward", answer)
        self.assertEqual(a.active_deal().code, "develop_county")
