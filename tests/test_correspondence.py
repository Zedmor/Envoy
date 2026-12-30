"""Exercise the actual chat, mail queue, memory, briefing and ballot controllers offline."""

import copy
import json
import sys
import tempfile
import threading
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

from bridge import Feed, resolution_script, send_reactions
from council import audience
from courier import Post, script
from features import configure_stories
from native import NativeCouncil, Panel
from politics import majority, war_interests
from research import Enquiries, build, parse, permitted, report
from stream import Preview

from lab.example_court import example, war_assembly, war_court


def meeting():
    c = example()
    c.reason = "meeting"
    c.people["visitor"] = dict(c.people["spouse"])
    c.people["pin1"] = dict(c.people["peer"])
    c.here = {"visitor", "pin1", "steward", "spouse", "marshal"}
    c.routes = dict.fromkeys(c.people, 3)
    return c


def words(*roles, offer="none"):
    return {
        "lines": [{"role": r, "speech": "Words of " + r} for r in roles],
        "reactions": dict.fromkeys(roles, 1),
        "offer": offer,
    }


class Conversations(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name)
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "pdx_settings.txt").write_text("l_english")
        (self.profile / "run").mkdir()
        self.a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(self.a.close)
        self.c = meeting()
        self.a.receive("COURT", self.c)
        self.model = self.enterContext(patch("stream.Preview.__call__"))
        self.a.poll()

    def settle(self):
        self.a.task[0].result(timeout=3)
        self.a.poll()
        self.assertIsNone(self.a.task)
        err = self.profile / "native-error.log"
        if err.exists():
            self.fail(err.read_text())

    def answer(self, role, result):
        c = copy.deepcopy(self.a.court)
        c.ticket += 1
        p = c.people[role]
        c.add("INVITEE", [str(p["id"]), p["name"]])
        if result == "left":
            c.invited.remove(p["id"])
        elif result == "yes":
            c.add("ATTENDS", [str(p["id"])])
        elif result == "no":
            c.add("DECLINED", [str(p["id"]), p["name"]])
        self.a.receive("COURT", c)
        return c

    def test_thinking_names_the_actual_guest_or_group_in_both_languages(self):
        a, c = self.a, self.c
        a.dispatch("room_meeting", "")
        (role,) = c.members("meeting")
        name = c.people[role].get("first") or c.people[role]["name"]
        a.task = (None, c, "meeting", "Your advice?", False)
        try:
            gui = Panel(a).build()
            self.assertIn(name + " is considering", gui.replace("#!", ""))
            self.assertNotIn("council is considering", gui)
            a.ru = True
            gui = Panel(a).build()
            self.assertIn(name + " обдумывает", gui.replace("#!", ""))
            self.assertNotIn("Совет обдумывает", gui)
            c.invited.add(c.people["marshal"]["id"])
            self.assertIn("Собеседники обдумывают", Panel(a).build())
            a.ru = False
            self.assertIn("Your guests are considering", Panel(a).build())
            self.assertIn("council", a.waiting_for_reply(c, "council"))
        finally:
            a.task = None

    def test_end_meeting_releases_guests_and_preserves_history(self):
        a = self.a
        c = self.answer("steward", "yes")
        a.db.record(c, "meeting", {"ruler": "What have we decided?"})
        gui = Panel(a).build()
        self.assertIn('raw_text = "End meeting"', gui)
        button = gui.split('name = "envoy_end_meeting"', 1)[1].split("\n        }", 1)[0]
        self.assertIn(f"(CFixedPoint){c.ticket}", button)
        self.assertIn(f"(uint32){c.people['visitor']['id']}", button)
        self.assertIn("GetScriptedGui('envoy_end_meeting').Execute", button)
        self.assertIn("Clear('envoy_panel')", button)
        self.assertNotIn("OnPause", button)
        a.pending = (21, {"steward"}, 0)
        self.assertNotIn("GetScriptedGui('envoy_end_meeting').Execute", Panel(a).build())
        a.pending = None
        a.dispatch("room_council", "")
        self.assertNotIn("envoy_end_meeting", Panel(a).build())
        a.dispatch("room_meeting", "")
        end = example()
        end.reason = "adjourned"
        end.ticket = c.ticket + 1
        a.receive("COURT", end)
        self.assertEqual(a.room, "council")
        self.assertFalse(a.court.available_guests())
        self.assertIn("What have we decided?", str(a.db.history(c, "meeting")))
        self.assertNotIn("What have we decided?", Panel(a).build())
        self.model.assert_not_called()

    def test_refusal_prevents_attendance_and_does_not_disclose_a_private_exchange(self):
        a = self.a
        a.input.insert("1.0", "A private draft")
        old_writer = a.writer()
        old_ticket = a.court.ticket
        a.db.record(a.court, "meeting", {"ruler": "From before the invitation"})
        a.dispatch("join_marshal", "")
        self.assertEqual(a.court.members("meeting"), ["spouse"])
        c = self.answer("marshal", "no")
        self.assertIn("declined", a.status.text)
        self.assertEqual(a.writer(), old_writer)
        self.assertEqual(a.input.text, "A private draft")
        self.assertEqual(c.members("meeting"), ["spouse"])
        self.assertNotIn("envoy_listener_marshal", Panel(a).build())
        self.assertIn("Declined", Panel(a).build())
        self.assertIn("envoy_listener_steward", Panel(a).build())
        c = self.answer("steward", "yes")
        self.assertIn("joined", a.status.text)
        self.assertEqual(a.db.history(c, "meeting", True), [])
        self.assertEqual(a.input.text, "")
        a.db.record(c, "meeting", {"ruler": "First public words"})
        self.assertEqual(a.db.recall(c, "marshal"), [])
        self.assertNotIn("From before", str(a.db.recall(c, "steward")))
        self.assertIn("First public words", str(a.db.recall(c, "steward")))
        a.receive("NATIVE", [str(old_ticket), "join_marshal", ""])
        self.assertEqual(c.members("meeting"), ["spouse", "steward"])
        self.assertNotIn("envoy_listener_marshal", Panel(a).build())
        a.receive("COURT", meeting())
        self.assertIn("envoy_listener_marshal", Panel(a).build())

    def test_outsider_and_full_table_are_validated_by_identity(self):
        a, c = self.a, self.c
        for n in range(6, 13):
            role = f"pin{n}"
            c.add("PERSON", [role, str(300 + n), "Local guest", "10", "0", "0", "0", "0", "0"])
            c.add("HERE", [role])
            c.add("ATTENDS", [str(300 + n)])
        self.assertEqual(len(c.members("meeting")), 8)
        panel = Panel(a).build()
        self.assertEqual(panel.count("GetScriptedGui('envoy_excuse_guest')"), 7)
        self.assertNotIn("GetScriptedGui('envoy_ask_guest')", panel)
        self.assertIn("Eight guests", panel)
        c.people["pin12"]["id"] = 305
        self.assertNotIn("pin12", c.members("meeting"))
        self.assertIn("GetScriptedGui('envoy_ask_guest')", Panel(a).build())

    def test_refusal_preserves_only_a_current_offer_to_the_same_group(self):
        self.answer("steward", "yes")
        self.a.offer = ("meeting", "steward")
        self.answer("marshal", "no")
        self.assertEqual(self.a.offer, ("meeting", "steward"))
        self.answer("peer", "yes")
        self.assertIsNone(self.a.offer)

    def test_admission_and_individual_drafts(self):
        a, c = self.a, self.c
        self.assertEqual(a.room, "meeting")
        self.assertEqual(c.available_guests(), ["spouse", "steward", "marshal", "peer"])
        self.assertEqual(c.members("meeting"), ["spouse"])
        a.input.insert("1.0", "Only for Matilda")
        owner = a.writer()
        a.dispatch("join_spymaster", "")
        a.dispatch("join_spouse", "")
        self.assertEqual(a.writer(), owner)
        c = self.answer("marshal", "yes")
        self.assertNotEqual(a.writer(), owner)
        self.assertEqual(a.input.text, "")
        self.assertEqual(c.members("meeting"), ["spouse", "marshal"])
        c = self.answer("marshal", "left")
        self.assertEqual(a.input.text, "Only for Matilda")
        c = self.answer("peer", "yes")
        self.assertEqual(c.members("meeting"), ["spouse", "peer"])
        self.assertEqual(a.input.text, "")
        for ru in (True, False):
            a.ru = ru
            panel = Panel(a)
            text = panel.build()
            self.assertIn("envoy_listener_peer", text)
            self.assertIn("GetScriptedGui('envoy_excuse_guest')", text)
            self.assertNotIn("envoy_listener_spymaster", text)
            self.assertNotIn("Only for Matilda", text)
            self.assertEqual(text.count("{"), text.count("}"))
        new = copy.deepcopy(c)
        new.reason = "sync"
        new.here.clear()
        new.ticket += 1
        a.receive("COURT", new)
        self.assertEqual(a.room, "council")
        self.assertNotIn("room_meeting", Panel(a).build())
        self.assertEqual(a.input.text, "")

    def test_visit_only_offers_local_listeners_when_available(self):
        a, c = self.a, self.c
        c.traveller = "visitor"
        c.people["steward"]["name"] = "Guillaume (Évreux)"
        panel = Panel(a).build()
        self.assertIn("Your guest has arrived", panel)
        self.assertIn("Invite someone nearby", panel)
        self.assertIn('raw_text = "+ Guillaume"', panel)
        self.assertIn('raw_tooltip = "Guillaume (Évreux)', panel)
        c.traveller = "player"
        c.here = {"visitor"}
        panel = Panel(a).build()
        self.assertIn("You have arrived", panel)
        self.assertIn("You are alone together", panel)
        self.assertNotIn("Invite someone nearby", panel)
        self.assertNotIn("to invite others", panel)

    def test_sponsor_to_ballot_no_transcript_no_automatic_payment(self):
        a, c = self.a, self.c
        self.model.return_value = words("spouse", "steward", offer="steward")
        c = self.answer("steward", "yes")
        a.dispatch("speak", "Keep this secret")
        self.settle()
        self.assertEqual(a.offer, ("meeting", "steward"))
        inbox = self.profile / "run/envoy_inbox.txt"
        self.assertIn("envoy_nearby_listener", inbox.read_text())
        self.assertIn("name = envoy_listeners target = var:envoy_steward", inbox.read_text())
        self.assertIn("envoy_running_meeting = yes", inbox.read_text())
        self.assertIn("var:envoy_meeting_guest = var:envoy_spouse", inbox.read_text())
        seq = str(a.pending[0])
        for r in c.members("meeting"):
            a.receive("REACTION", [seq, r, "1", "6"])
        a.poll()
        self.assertIn("submit", a.actions.values())
        a.dispatch("submit", "")
        self.assertEqual((a.room, a.motion), ("council", "steward"))
        members = c.members("council")
        self.model.return_value = {
            "ballots": {r: {"vote": "aye", "reason": "A fair price."} for r in members},
            "reactions": dict.fromkeys(members, 0),
        }
        a.dispatch("vote", "")
        self.settle()
        self.assertNotIn("Keep this secret", self.model.call_args.args[0])
        self.assertEqual(a.ballot["measure"], "survey")
        self.assertNotIn("envoy_sign =", inbox.read_text())
        a.dispatch("prepare", "")
        self.assertNotIn("envoy_sign =", inbox.read_text())
        a.dispatch("confirm", "")
        self.assertIn("envoy_sign =", inbox.read_text())

    def test_visitor_direction_follows_the_person_even_if_they_also_hold_an_office(self):
        c = self.c
        self.model.return_value = words("spouse")
        for traveller, sender, receiver in (
            ("player", c.player, "Matilda"),
            ("visitor", "Matilda", c.player),
        ):
            c.add("TRAVELLER", [traveller])
            audience(c, "meeting", "How are you?", [], {})
            data = json.loads(self.model.call_args.args[0].splitlines()[-1])
            self.assertEqual(data["visit"], {"travelled_here": sender, "receiving_them": receiver})
            audience(c, "spouse", "By letter", [], {}, letter=True)
            data = json.loads(self.model.call_args.args[0].splitlines()[-1])
            self.assertNotIn("visit", data)

    def test_no_guest_vote_no_unheard_offer(self):
        c = self.c
        c.invited.add(c.people["steward"]["id"])
        with self.assertRaises(ValueError):
            audience(c, "meeting", "Question", [], {}, motion="war")
        with self.assertRaises(ValueError):
            audience(
                c, "meeting", "Question", [], {}, invoke=lambda *_: words("spouse", "steward", offer="peer")
            )
        with self.assertRaises(ValueError):
            send_reactions(self.profile, c, 15, {"spouse": 1}, meeting=True)
        self.model.return_value = words("spouse", "steward", offer="steward")
        self.a.dispatch("speak", "our proposal")
        self.settle()
        self.a.pending = None
        self.answer("steward", "left")
        self.a.dispatch("submit", "")
        self.assertIsNone(self.a.offer)
        self.assertIsNone(self.a.motion)

    def test_recall_by_witness_and_subject(self):
        a, c = self.a, self.c
        a.db.record(
            c, "spouse", {"ruler": "orchard personal", "commitment": "aye", "_receipts": {"spouse": 1}}
        )
        c.invited.add(c.people["steward"]["id"])
        a.db.record(c, "meeting", {"ruler": "orchard shared", "sealed": "survey"})
        a.db.record(c, "council", {"ruler": "orchard public"})
        for _ in range(100):
            a.db.record(c, "meeting", {"ruler": "something else"})
        self.assertNotIn("orchard", str(a.db.history(c, "meeting", True)))
        preview = a.inference(c, "meeting")
        heard = a.executor.submit(
            preview.tools.call, "court_remember", {"speaker": "steward", "about": "orchard"}
        ).result(timeout=3)
        self.assertIn("orchard shared", str(heard))
        self.assertNotIn("personal", str(heard))
        self.assertNotIn("orchard public", str(heard))
        private = str(a.db.recall(c, "spouse", "orchard"))
        self.assertIn("personal", private)
        self.assertIn("orchard public", private)
        self.assertNotIn("_receipts", private)
        self.assertNotIn("_roster", private)
        c.people["spouse"]["id"] += 500
        self.assertEqual(a.db.recall(c, "spouse"), [])
        c.campaign += 1
        self.assertEqual(a.db.recall(c, "steward"), [])

    def test_war_brief_does_not_duplicate_voters_or_authority(self):
        c = war_court()
        c.add("CROWN", ["ruler", "1"])
        c.add("CROWN", ["liege", "4"])
        c.add("CROWN", ["ruler", "5"])
        for role in ("marshal", "peer"):
            c.add("MAGNATE", [str(c.people[role]["id"]), c.people[role]["name"]])
        facts = war_interests(c)
        self.assertIn("weak", facts["ruler_authority"])
        self.assertIn("external", facts["liege_authority"])
        self.assertEqual([p["council_seat"] for p in facts["powerful_direct_vassals"]], ["marshal", None])
        seats = c.members("council")
        self.model.return_value = {
            "ballots": {r: {"vote": "aye", "reason": "Agreed."} for r in seats},
            "reactions": dict.fromkeys(seats, 0),
        }
        self.a.receive("COURT", c)
        self.a.poll()
        self.settle()
        self.assertEqual(set(self.a.ballot["votes"]), set(seats))
        self.assertIn("Powerful vassals", Panel(self.a).build())
        prompt = json.loads(self.model.call_args.args[0].splitlines()[-1])
        self.assertEqual(prompt["motion"]["interests"], facts)
        self.assertNotIn("1001", str(facts))
        c.crown.clear()
        self.assertIn("custom", war_interests(c)["ruler_authority"])

    def test_war_guests_speak_first_and_hear_only_their_own_sitting(self):
        a, c = self.a, war_assembly()
        seats = c.members("council")
        guests = c.war_guests()
        self.assertEqual(len(guests), 3)
        self.assertEqual(len(c.war_lords()), 5)
        a.db.record(c, "council", {"ruler": "unwitnessed council"})
        a.db.record(c, "steward", {"ruler": "unwitnessed pledge"})
        a.receive("COURT", example())
        a.input.insert("1.0", "unwitnessed draft")
        writer = a.writer()
        a.receive("COURT", c)
        self.assertNotEqual(a.writer(), writer)
        self.assertEqual(a.input.text, "")
        a.plans[c.people["magnate1"]["id"]] = "unwitnessed plan"
        votes = {r: "aye" if i < 3 else "nay" for i, r in enumerate(seats)}
        response = {
            "counsel": {r: {"speech": "Protect the harvest."} for r in guests},
            "ballots": {r: {"vote": votes[r], "reason": "Weigh the cost."} for r in seats},
            "reactions": dict.fromkeys(guests + seats, 0),
        }
        self.model.return_value = response
        a.poll()
        self.settle()
        prompt, shape = self.model.call_args.args
        self.assertNotIn("unwitnessed", prompt)
        data = json.loads(prompt.splitlines()[-1])
        self.assertEqual(data["motion"]["guest_order"], guests)
        self.assertEqual(data["motion"]["voting_order"], seats)
        self.assertNotIn("intelligence", data["situation"])
        self.assertNotIn("committed_votes", data["motion"])
        self.assertNotIn("opinions_of_colleagues", prompt.splitlines()[-1])
        self.assertEqual(list(shape["properties"]), ["counsel", "ballots", "reactions"])
        self.assertEqual(list(shape["properties"]["ballots"]["properties"]), seats)
        self.assertEqual([v["role"] for v in a.ballot["voices"]], guests + seats)
        self.assertEqual(a.ballot["votes"], votes)
        self.assertFalse(majority(votes))
        self.assertNotIn("envoy_ballot_magnate", resolution_script(c, "war", votes))
        self.assertNotIn("REACTION", (self.profile / "run/envoy_inbox.txt").read_text())
        self.assertIn("Votes 6 · Guests 3", Panel(a).build())
        a.receive("LOCALE", ["ru"])
        gui = Panel(a).build()
        for phrase in ("Голосов 6 · Гостей 3", "Гость совета · без голоса", "Гость · Lady Anne"):
            self.assertIn(phrase, gui)
        response["reactions"] = dict.fromkeys(guests + seats, 1)
        a.dispatch("speak", "I will protect your harvest.")
        self.settle()
        self.assertIn("Protect the harvest.", self.model.call_args.args[0])
        self.assertNotIn("unwitnessed", self.model.call_args.args[0])
        script = (self.profile / "run/envoy_inbox.txt").read_text()
        self.assertEqual(script.count("envoy_can_attend_war_council"), 3)
        self.assertEqual(script.count("ENVOY|REACTION|"), 9)
        self.assertNotIn("envoy_ballot_magnate", script)
        self.assertEqual(a.pending[1], set(seats + guests))
        c.people["guest"] = c.people["magnate1"].copy()
        memory = str(a.db.recall(c, "guest"))
        self.assertIn("your harvest", memory)
        self.assertNotIn("unwitnessed", memory)
        self.assertNotIn("harvest", str(a.db.recall(c, "peer")))
        c.people["magnate1"]["id"] = 2004
        c.magnates[2004] = "New lord"
        self.assertEqual(a.db.history(c, "council", True, motion="war"), [])

    def test_war_draft_stays_with_invited_listeners(self):
        a, c = self.a, war_assembly()
        a.replaying = True
        a.receive("COURT", c)
        key = a.writer()
        a.input.insert("1.0", "For the great lords")
        a.choose("marshal")
        self.assertEqual(a.input.text, "")
        a.input.insert("1.0", "Between us")
        a.choose("council")
        self.assertEqual(a.input.text, "For the great lords")
        a.propose(None)
        self.assertNotEqual(a.writer(), key)
        self.assertEqual(a.input.text, "")
        a.input.insert("1.0", "For sitting members only")
        a.propose("war")
        self.assertEqual(a.writer(), key)
        self.assertEqual(a.input.text, "For the great lords")
        self.model.return_value = words(*c.members("council"))
        result = audience(c, "council", "Other business", [], {})
        self.assertEqual(set(result["reactions"]), set(c.members("council")))
        self.assertNotIn("Lady Anne", self.model.call_args.args[0])

    def test_war_summons_reject_ineligible_people_and_extra_votes(self):
        c = war_assembly()
        seats = c.members("council")
        votes = dict.fromkeys(seats, "aye")
        counsel = {r: {"speech": "Wait."} for r in c.war_guests()}
        reply = {
            "counsel": counsel,
            "ballots": {r: {"vote": v, "reason": "Yes."} for r, v in votes.items()},
            "reactions": dict.fromkeys(c.witnesses("council", "war"), 0),
        }
        with self.assertRaises(ValueError):
            resolution_script(c, "war", dict(votes, magnate1="aye"))
        for invalid in ({}, dict(counsel, magnate1={"speech": "Wait.", "vote": "nay"})):
            with self.assertRaises(ValueError):
                audience(
                    c,
                    "council",
                    "English",
                    [],
                    {},
                    True,
                    invoke=lambda *_, invalid=invalid: dict(reply, counsel=invalid),
                    motion="war",
                )
        with self.assertRaises(ValueError):
            send_reactions(self.profile, c, 1, {"magnate1": 1}, votes=votes)
        with self.assertRaises(ValueError):
            audience(c, "magnate1", "A private word", [], {})
        self.assertEqual(c.witnesses("council", "oath"), c.members("great"))
        self.assertEqual(c.witnesses("council", "redress"), seats)
        self.assertEqual(c.witnesses("steward", "war"), ["steward"])
        c.add("MAGNATE", ["9999", "Fourth"])
        self.assertNotIn(9999, c.magnates)
        for cid in (c.player_id, c.enemy["id"], c.people["marshal"]["id"], 2002, 9999):
            c.people["magnate1"]["id"] = cid
            c.magnates = {cid: "First", 2002: "Second", 2003: "Third"}
            if cid == 9999:
                del c.magnates[cid]
            self.assertEqual(len(c.war_guests()), 2)
        c.reason = "settled"
        self.assertFalse(c.war_guests())

    def test_launcher_story_flag(self):
        dest = self.profile / "mod/living/common/scripted_triggers/envoy_features.txt"
        dest.parent.mkdir(parents=True)
        configure_stories(self.profile, True)
        self.assertIn("always = yes", dest.read_text())
        configure_stories(self.profile)
        self.assertEqual(
            dest.read_text(encoding="utf-8-sig"),
            (ROOT / "living/common/scripted_triggers/envoy_features.txt").read_text(encoding="utf-8-sig"),
        )
        self.assertFalse(dest.with_suffix(".new").exists())
        self.assertIn("envoy_settle_oath", (ROOT / "living/common/on_action/envoy_court.txt").read_text())

    def test_enquiry_scope_and_parsing(self):
        c = self.c
        self.assertTrue(permitted(c, "meeting", "spouse", "family"))
        self.assertTrue(permitted(c, "meeting", "spouse", "tutors"))
        c.invited.add(c.people["steward"]["id"])
        preview = self.a.inference(c, "meeting")
        tools = preview.tools
        self.assertFalse(permitted(c, "meeting", "spouse", "family"))
        self.assertFalse(permitted(c, "meeting", "steward", "estates"))
        self.assertFalse(permitted(c, "peer", "peer", "estates"))
        self.assertFalse(permitted(c, "council", "marshal", "estates"))
        self.assertIsNone(tools.call("court_estates", {"speaker": "steward"}))
        self.assertIsNone(tools.call("court_matches", {"speaker": "peer"}))
        self.assertIsNone(tools.call("court_matches", {"speaker": "spouse", "source": "secret"}))
        c.people["steward"]["ties_to_ruler"] = ["rival"]
        self.assertFalse(permitted(c, "steward", "steward", "estates"))
        with self.assertRaises(ValueError):
            build(c, "meeting", "spouse", "family", "000000000000")
        with self.assertRaises(ValueError):
            build(c, "peer", "peer", "neighbours", "dangerous")
        nonce = "000000000001"
        lines = [
            "start|101",
            "speaker|1001",
            "tutor|Lady Ada|15|20|faith|culture",
            "tutor|Lady Ada|15|20|faith|culture",
            "secret|none",
            "end",
        ]
        raw = "\n".join(f"ENVOYREAD|{nonce}|{v}" for v in lines)
        self.assertIsNone(parse(raw, nonce, 101, 1009))
        self.assertIsNone(parse(raw[:-3], nonce, 101, 1001))
        self.assertEqual(len(report(parse(raw, nonce, 101, 1001), "tutors")["records"]), 1)
        self.assertEqual(report(None, "family"), {"unavailable": True})
        self.assertEqual(
            report([["match", "orphan"], ["ruler", "local", "Duke"], ["match", "Alex"]], "matches")[
                "records"
            ],
            [["local", "Duke", "Alex"]],
        )
        with patch.object(Enquiries, "query", return_value={"result": 1}) as live:
            for _ in range(2):
                self.assertTrue(tools.call("court_matches", {"speaker": "spouse"}))
            live.assert_called_once()
            self.assertEqual(preview.activity, "thinking")
            preview.cancel()
            self.assertIsNone(tools.call("court_matches", {"speaker": "spouse"}))

    def test_reads_live_answer_only_for_requesting_id(self):
        c = self.c
        preview = Preview(c, "spouse")
        tools = Enquiries(self.profile, c, "spouse", preview)
        path = self.profile / "logs/debug.log"
        path.parent.mkdir(exist_ok=True)
        path.write_text("ENVOYREAD|abc|old")
        scriptfile = self.profile / "run/envoy_research.txt"

        def reply(_):
            self.assertEqual(preview.activity, "family")
            cmd = scriptfile.read_text()
            nonce = cmd.split("ENVOYREAD|")[1].split("|")[0]
            with path.open("a") as log:
                for row in ("start|101", "speaker|1005", "child|John|6|he", "end"):
                    log.write(f"\nENVOYREAD|{nonce}|{row}")

        with patch("research.time.sleep", side_effect=reply):
            result = tools.call("court_family", {"speaker": "spouse"})
        self.assertEqual(result["records"], [["child", "John", "6", "he"]])
        self.assertIn("envoy_idle", scriptfile.read_text())
        self.model.return_value = words("spouse")
        preview.tools = tools
        audience(c, "spouse", "Who can teach?", [], {}, invoke=preview)
        payload = json.loads(self.model.call_args.args[0].splitlines()[-1])
        self.assertNotIn("treasury", payload["situation"])
        self.assertNotIn("intelligence", payload["situation"])
        self.assertIn("lookup_rules", payload)

    def post(self):
        a = self.a
        a.dispatch("room_steward", "")
        a.dispatch("speak", "Please discuss the accounts")
        self.model.assert_not_called()
        return a.post.active(self.c)[0][0]

    def ack(self, seq, phase, who=1000):
        self.a.receive("MAIL", ["1234", "101", str(seq), phase, str(who), "7 Feb 1100"])

    def test_followup_by_letter_keeps_consent_and_obeys_the_actual_opinion_receipt(self):
        a, c = self.a, self.c
        a.choose("steward")
        a.remember_deal(c, "steward", words("steward", offer="steward"))
        seq = self.post()
        self.assertIsNone(a.active_deal())
        self.ack(seq, "out")
        self.ack(seq, "reading")
        self.model.return_value = words("steward", offer="stand")
        a.post.poll()
        a.post.worker.submit(lambda: None).result(timeout=3)
        a.post.poll()
        receipt = ["1234", "101", str(seq), "delivered", "1000", "7 Feb 1100"]
        a.receive("MAIL", receipt + ["42"])
        self.assertFalse(a.db.history(c, "steward"))
        a.receive("MAIL", receipt + ["0"])
        a.receive("MAIL", receipt + ["1"])
        self.assertEqual(a.standing_key(), "steward")
        (record,) = a.db.history(c, "steward")
        self.assertNotIn("offer", record)
        self.assertNotIn("_receipts", record)

    def answer_mail(self, seq, text, role="steward", person=1000):
        self.ack(seq, "out", person)
        self.ack(seq, "reading", person)
        result = words(role)
        result["lines"][0]["speech"] = text
        self.model.return_value = result
        self.a.post.poll()
        self.a.post.worker.submit(lambda: None).result(timeout=3)
        self.a.post.poll()
        self.ack(seq, "delivered", person)

    def test_reply_to_a_kept_letter_outside_recent_history_uses_one_courier(self):
        a, c = self.a, self.c
        fields = ["1234", "101", "1000", c.date, "Ada", "My lord,", "The charter is sealed.", "Ada"]
        a.receive("KEPT", fields)
        (letter,) = a.post.letters(c)
        for i in range(85):
            a.db.record(c, "steward", {"ruler": f"Other business {i}", "voices": []})
        a.dispatch("business", "")
        a.dispatch(f"letter_{letter.turn}", "")
        self.assertIn("charter", Panel(a).build())
        self.assertIn("Reply to CK3 letter", Panel(a).build())
        self.assertFalse(a.post.original(c, "marshal", letter.turn))
        a.dispatch("room_marshal", "")
        self.assertIsNone(a.post.reply_to)
        a.dispatch("business", "")
        a.dispatch(f"letter_{letter.turn}", "")
        a.dispatch("speak", "Where is the charter?")
        self.model.assert_not_called()
        self.assertIsNone(a.post.reply_to)
        (outgoing,) = a.post.active(c)
        self.answer_mail(outgoing[0], "The abbey holds it.")
        self.model.assert_called_once()
        request = json.loads(self.model.call_args.args[0].splitlines()[-1])
        self.assertEqual(request["in_reply_to"], {"date": c.date, "text": letter.text})
        self.assertNotIn("charter", str(request["recent_history"]))
        self.assertEqual(len(a.post.unread(c)), 1)
        self.assertEqual(len(list(a.post.letters(c))), 1)
        self.assertIn("abbey", a.db.history(c, "steward")[-1]["voices"][0]["speech"])

    def test_queued_native_letters_arrive_in_order_with_prior_replies_only(self):
        a, c = self.a, self.c
        first = self.post()
        panel = Panel(a)
        self.assertIn("Queue letter", panel.build())
        a.actions = panel.actions
        cmd = next(k for k, v in a.actions.items() if v == "speak")
        follow = [str(c.ticket), cmd, "What of the mills?"]
        a.receive("NATIVE", follow)
        a.receive("NATIVE", follow)
        self.assertEqual(a.sent_cmd, (cmd, a.writer()))
        self.assertFalse(a.input.get("1.0", "end").strip())
        a.dispatch("speak", "Count the barley.")
        self.assertEqual(len(a.post.active(c)), 1)
        self.assertEqual(a.post.waiting(c, 1000), 2)
        self.assertEqual([e["queued"] for e in a.post.pending(c, "steward")], [0, 1, 2])
        gui = Panel(a).build()
        self.assertIn("2 queued", gui)
        self.assertIn("Queued · 2", gui)
        self.assertLess(gui.index("What of the mills?"), gui.index("Count the barley."))
        a.reports = "business"
        a.ru = True
        self.assertIn("В очереди 2", Panel(a).build())
        a.ru = a.reports = False
        self.assertNotIn("Count the barley", a.post.path.read_text())
        self.ack(first + 1, "out")
        self.ack(first + 1, "delivered")
        self.assertFalse(a.post.unread(c))
        self.assertEqual(a.post.waiting(c, 1000), 2)
        self.model.assert_not_called()

        a.post.close()
        a.post = Post(a)
        a.post.poll()
        c.ticket += 1
        c.routes["steward"] = 7
        c.date = "6 Feb 1100"
        self.answer_mail(first, "We have coin.")
        self.ack(first, "delivered")
        second = a.post.status(c, "steward")
        self.assertEqual((second[0], second[2], second[4], second[5]), (first + 1, 0, "posting", 7))
        self.assertEqual(a.post.waiting(c, 1000), 1)
        self.assertIn(f"var:envoy_post_0_receipt ?= {first}", a.post.path.read_text())
        self.assertNotIn("What of the mills?", self.model.call_args.args[0])
        self.answer_mail(first + 1, "One mill remains.")
        prompt = self.model.call_args.args[0]
        self.assertIn("We have coin.", prompt)
        self.assertIn("What of the mills?", prompt)
        self.assertNotIn("Count the barley.", prompt)
        self.assertEqual(a.post.waiting(c, 1000), 0)
        self.answer_mail(first + 2, "Twelve bushels.")
        self.assertEqual(self.model.call_count, 3)
        self.assertFalse(a.post.active(c))
        self.assertEqual(
            [v["ruler"] for v in a.db.history(c, "steward")],
            ["Please discuss the accounts", "What of the mills?", "Count the barley."],
        )
        replies = list(a.post.letters(c, unread=True))
        self.assertEqual(
            [x.text for x in reversed(replies)], ["We have coin.", "One mill remains.", "Twelve bushels."]
        )
        a.dispatch("business", "")
        a.dispatch("letter_" + str(replies[1].turn), "")
        self.assertEqual([x[0] for x in a.post.unread(c)], [first + 2, first])

    def test_read_receipt_waits_if_outgoing_letters_push_the_reply_offscreen(self):
        a, c = self.a, self.c
        first = self.post()
        for i in range(4):
            a.dispatch("speak", f"Letter {i}. " + "Where is the harvest? " * 25)
        self.answer_mail(first, "In the granary.")
        self.assertNotIn("envoy_read_receipt", Panel(a).build())
        (letter,) = a.post.letters(c, unread=True)
        a.dispatch("business", "")
        a.dispatch("letter_" + str(letter.turn), "")
        self.assertEqual(a.turn, 4)
        self.assertIn("In the granary.", Panel(a).build())
        self.assertFalse(a.post.unread(c))
        self.assertEqual(a.post.waiting(c, 1000), 3)

    def test_other_correspondents_keep_moving_when_all_slots_are_busy(self):
        a, c = self.a, self.c
        first = self.post()
        for role in ("marshal", "spouse", "peer"):
            a.post.send(c, role, "Attend to your own affairs.")
        a.post.send(c, "visitor", "One further question.")
        a.post.send(c, "steward", "Wait for my seal.")
        self.assertEqual(len(a.post.active(c)), 4)
        self.assertEqual(a.post.waiting(c, 1005), 1)
        self.assertEqual(a.post.waiting(c, 1000), 1)
        a.post.send(c, "chancellor", "No free messenger.")
        self.assertIsNone(a.post.status(c, "chancellor"))
        self.answer_mail(first + 1, "I will.", "marshal", 1001)
        self.assertEqual(a.post.status(c, "steward")[0], first)
        self.assertNotIn("Wait for my seal.", self.model.call_args.args[0])
        a.post.send(c, "chancellor", "A messenger has returned.")
        self.assertEqual(a.post.status(c, "chancellor")[2], 1)
        other = copy.deepcopy(c)
        other.player_id += 1
        self.assertFalse(a.post.pending(other, "steward"))
        self.assertFalse(a.post.waiting(other, 1005))

    def test_queued_proposal_cannot_bind_a_replacement_steward(self):
        a, c = self.a, self.c
        first = self.post()
        index = list(a.proposals()).index("steward")
        a.dispatch(f"bid_{index}", "")
        self.assertIsNotNone(a.attached)
        a.dispatch("speak", "Examine the records.")
        self.assertEqual(a.post.load(first + 1)[1]["requested"], "steward")
        c.people["steward"]["id"] = 2000
        self.answer_mail(first, "Very well.")
        self.assertIsNone(a.post.status(c, "steward"))
        self.assertNotIn("value = var:envoy_steward", a.post.path.read_text())
        draft, data, _ = a.post.load(first + 1)
        self.assertEqual(draft.people["guest"]["id"], 1000)
        self.assertFalse(draft.bids or draft.terms or data["requested"])
        self.answer_mail(first + 1, "I have left that office.", "guest")
        self.assertEqual(len(a.post.unread(c)), 2)
        self.assertFalse(a.db.history(c, "steward"))
        self.assertFalse(a.private_offers)
        with self.assertRaises(ValueError):
            script(c, "steward", 0, 2, "posting", relay=2)

    def test_failed_letter_frees_the_queue_and_restart_recovers_between_deliveries(self):
        a, c = self.a, self.c
        seq = self.post()
        a.dispatch("speak", "Send the horses.")
        self.ack(seq, "out")
        self.ack(seq, "reading")
        self.model.side_effect = RuntimeError("No connection")
        a.post.poll()
        a.post.worker.submit(lambda: None).result(timeout=3)
        a.post.poll()
        self.assertEqual(a.post.status(c, "steward")[0], seq + 1)
        self.assertNotIn("add_opinion", a.post.path.read_text())
        self.model.side_effect = None
        a.dispatch("speak", "Send the riders.")
        with patch.object(a.post, "advance"):
            self.answer_mail(seq + 1, "They are ready.")
        self.assertFalse(a.post.active(c))
        a.post.close()
        a.post = Post(a)
        a.post.poll()
        self.assertEqual(a.post.status(c, "steward")[0], seq + 2)
        self.assertEqual(a.post.load(seq + 2)[1]["relay"], seq + 1)
        a.dispatch("speak", "Where are the riders?")
        c.people["steward"]["id"] = 50000
        self.ack(seq + 2, "lost")
        self.assertFalse(a.post.active(c))
        self.assertFalse(a.post.waiting(c, 1000))
        self.assertEqual(len(a.post.unread(c)), 1)

    def test_courier_two_legs_replay_and_confirmed_consequences(self):
        a, c = self.a, self.c
        seq = self.post()
        self.assertEqual(a.post.status(c, "steward")[4], "posting")
        self.assertNotIn("Inbox ·", Panel(a).build())
        self.assertIn("Please discuss", str(a.post.pending(c, "steward")))
        self.ack(seq, "reading")
        self.assertFalse(a.post.jobs)
        a.receive("ROUTE", ["1234", "101", str(seq), "out", "4000"])
        self.ack(seq, "out")
        self.assertIn("progressbar_standard", Panel(a).build())
        a.reports = "business"
        self.assertIn("GetCurrentDate.GetDateAsTotalDays,'(int32)4000'", Panel(a).build())
        a.reports = False
        a.post.close()
        a.post = Post(a)
        a.post.poll()
        self.model.assert_not_called()
        self.assertIn("envoy_post_0_wait", a.post.path.read_text())
        self.ack(seq, "reading")
        self.model.return_value = words("steward", offer="steward")
        a.post.poll()
        a.post.worker.submit(lambda: None).result(timeout=3)
        a.post.poll()
        self.assertEqual(a.post.status(c, "steward")[4], "back")
        a.receive("ROUTE", ["1234", "101", str(seq), "back", "4009"])
        self.assertIn("GetCurrentDate.GetDateAsTotalDays,'(int32)4009'", Panel(a).build())
        self.assertNotIn("Inbox ·", Panel(a).build())
        self.assertIn("add_opinion", a.post.path.read_text())
        self.assertIn("days = 3", a.post.path.read_text())
        self.assertNotIn("Please discuss", a.post.path.read_text())
        self.assertNotIn("envoy_sign", a.post.path.read_text())
        self.assertFalse(a.db.history(c, "steward"))
        self.assertFalse(a.post.unread(c))
        self.assertFalse(a.private_offers)
        self.ack(seq, "delivered")
        self.ack(seq, "delivered")
        self.assertEqual(len(a.post.unread(c)), 1)
        self.assertEqual(len(a.db.history(c, "steward")), 1)
        self.assertEqual(a.db.history(c, "steward")[0]["_receipts"], {"steward": 1})
        self.assertEqual(a.private_offers, {"steward": "survey"})
        self.assertEqual(a.offer, ("steward", "steward"))
        panel = Panel(a)
        gui = panel.build()
        self.assertIn("Inbox · 1", gui)
        self.assertNotIn("Inbox · 2", gui)
        self.assertIn("envoy_read_receipt", gui)
        self.assertEqual(len(a.post.unread(c)), 1)
        a.actions = panel.actions
        ack = next(k for k, v in panel.actions.items() if v == f"read_{seq}")
        a.receive("NATIVE", [str(c.ticket), ack, ""])
        self.assertFalse(a.post.unread(c))
        self.assertNotIn("Inbox ·", Panel(a).build())
        self.assertTrue(a.private_offers)
        a.dispatch("room_steward", "")
        self.assertEqual(a.post.unread(c), [])
        a.dispatch("submit", "")
        self.assertEqual(a.motion, "steward")
        self.model.assert_called_once()

    def deliver_reply(self, body):
        a, c = self.a, self.c
        a.post.send(c, "steward", "Did the rents arrive?")
        seq = a.post.active(c)[0][0]
        self.answer_mail(seq, body)
        return seq

    def test_feed_or_toast_selects_exact_exchange_without_opening_council(self):
        a, c = self.a, self.c
        old = self.deliver_reply("The first harvest.")
        new = self.deliver_reply("The next harvest.")
        a.dispatch("room_chancellor", "")
        path = self.profile / "logs/debug.log"
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"ENVOY|MAILBOX|1234|101|1000|Прочесть письмо №{2 * old}\n", encoding="utf-8")
        (click,) = list(Feed(self.profile).poll())
        self.assertEqual(click[0], "MAILBOX")
        a.receive(*click)
        self.assertTrue(a.reopen)
        self.assertEqual(a.room, "steward")
        gui = Panel(a).build()
        self.assertIn("The first harvest.", gui)
        self.assertNotIn("The next harvest.", gui)
        self.assertNotIn("envoy_read_receipt", gui)
        self.assertIn("envoy_reopened", gui)
        a.receive(*click)
        self.assertEqual([row[0] for row in a.post.unread(c)], [new])
        a.receive("MAILBOX", ["1234", "101", "1000", f"Read letter №{new * 2}"])
        self.assertFalse(a.post.unread(c))
        self.assertIn("The next harvest.", Panel(a).build())
        self.assertEqual(self.model.call_count, 2)

    def test_message_history_can_open_an_older_letter_without_expanding_ai_memory(self):
        a, c = self.a, self.c
        first = self.deliver_reply("Earlier harvest.")
        for i in range(91):
            a.db.record(c, "steward", {"ruler": f"Recent exchange {i}.", "voices": []})
        self.assertEqual(len(a.db.history(c, "steward")), 80)
        self.assertNotIn("Earlier harvest.", str(a.db.history(c, "steward", True)))
        a.receive("MAILBOX", ["1234", "101", "1000", f"Read letter №{first * 2}"])
        self.assertEqual(a.turn, 91)
        gui = Panel(a).build()
        self.assertIn("Earlier harvest.", gui)
        self.assertNotIn("Recent exchange", gui)
        a.dispatch("latest", "")
        self.assertIn("Recent exchange 90.", Panel(a).build())

    def test_mail_links_cannot_change_campaign_redirect_or_read_unrelated_mail(self):
        a, c = self.a, self.c
        seq = self.deliver_reply("For your eyes only.")
        a.dispatch("room_chancellor", "")
        fields = ["1234", "101", "1000", f"Read letter №{seq * 2}"]
        for i, bad in enumerate(("50", "202", "1001", "Missing seal")):
            action = fields.copy()
            action[i] = bad
            a.receive("MAILBOX", action)
            self.assertIsNone(a.mail_link)
            self.assertEqual(a.room, "chancellor")
            self.assertEqual(len(a.post.unread(c)), 1)
        a.replaying = True
        a.receive("MAILBOX", fields)
        a.replaying = False
        self.assertEqual(a.room, "chancellor")
        c.people["steward"]["id"] = 999
        a.receive("MAILBOX", fields)
        text = Panel(a).build()
        self.assertIn("envoy_notice_from", text)
        self.assertIn("envoy_follow_letter", text)
        self.assertIn("envoy_correspond", text)
        self.assertEqual(len(a.post.unread(c)), 1)
        fresh = copy.deepcopy(c)
        fresh.reason = "private"
        fresh.ticket += 1
        fresh.people["guest"] = dict(c.people["steward"], id=1000)
        fresh.routes["guest"] = 3
        a.receive("COURT", fresh)
        self.assertEqual(a.room, "guest")
        self.assertFalse(a.post.unread(fresh))
        self.assertTrue(a.db.history(fresh, "guest"))
        self.assertFalse(a.db.history(fresh, "steward"))

    def test_mailbox_reads_the_selected_reply_only_and_reopens_the_right_turn(self):
        a, c = self.a, self.c
        old = self.deliver_reply("First harvest.")
        new = self.deliver_reply("Second harvest.")
        a.dispatch("business", "")
        panel = Panel(a)
        gui = panel.build()
        self.assertIn("Unread · 2", gui)
        self.assertNotIn("envoy_read_receipt", gui)
        fresh = list(a.post.letters(c, unread=True))
        self.assertEqual([x.courier for x in fresh], [new, old])
        self.assertIn("7 Feb 1100", gui)
        self.assertLess(gui.index("Second harvest."), gui.index("First harvest."))
        a.dispatch("letter_" + str(fresh[1].turn), "")
        self.assertEqual(a.room, "steward")
        gui = Panel(a).build()
        self.assertIn("First harvest.", gui)
        self.assertNotIn("Second harvest.", gui)
        self.assertNotIn("envoy_read_receipt", gui)
        self.assertEqual([x[0] for x in a.post.unread(c)], [new])
        a.dispatch("business", "")
        gui = Panel(a).build()
        self.assertLess(gui.index("Unread · 1"), gui.index("Second harvest."))
        self.assertLess(gui.index("Second harvest."), gui.index("Already read"))
        self.assertLess(gui.index("Already read"), gui.index("First harvest."))
        a.dispatch("letter_" + str(fresh[0].turn), "")
        a.dispatch("business", "")
        a.ru = True
        gui = Panel(a).build()
        for text in ("Непрочитанные · 0", "Нет непрочитанных сообщений", "Прочитанные", "Перечитать"):
            self.assertIn(text, gui)
        self.assertFalse(a.post.unread(c))
        self.assertEqual(self.model.call_count, 2)

    def test_only_latest_reply_can_be_auto_acknowledged(self):
        a, c = self.a, self.c
        old = self.deliver_reply("An earlier reply.")
        new = self.deliver_reply("The latest reply.")
        a.dispatch("room_steward", "")
        panel = Panel(a)
        self.assertIn("envoy_read_receipt", panel.build())
        self.assertEqual([k for k in panel.actions.values() if k.startswith("read_")], [f"read_{new}"])
        a.dispatch(f"read_{new}", "")
        self.assertNotIn("envoy_read_receipt", Panel(a).build())
        self.assertEqual([x[0] for x in a.post.unread(c)], [old])
        other = copy.deepcopy(c)
        other.player_id += 1
        self.assertFalse(list(a.post.letters(other, unread=True)))
        a.post.read(other, old)
        self.assertEqual(len(a.post.unread(c)), 1)

    def test_legacy_read_flags_and_paging_survive_restart(self):
        from council import Chronicle

        a, c = self.a, self.c
        for i in range(6):
            seq = self.deliver_reply(f"Letter number {i}.")
            if i != 2:
                a.post.read(c, seq)
        with a.db.db:
            a.db.db.execute("DROP TABLE mailbox")
        a.post.close()
        a.db.db.close()
        a.db = Chronicle(self.profile)
        a.post = Post(a)
        a.dispatch("business", "")
        gui = Panel(a).build()
        self.assertIn("Unread · 1", gui)
        self.assertEqual(len(list(a.post.letters(c))), 5)
        self.assertIn("Letter number 5.", gui)
        self.assertNotIn("Letter number 0.", gui)
        a.dispatch("mail_older", "")
        gui = Panel(a).build()
        self.assertIn("Letter number 2.", gui)
        self.assertIn("Letter number 0.", gui)
        self.assertNotIn("Letter number 5.", gui)
        a.dispatch("mail_newer", "")
        self.assertIn("Letter number 5.", Panel(a).build())

    def test_no_redirection_to_new_steward(self):
        a, c = self.a, self.c
        seq = self.post()
        self.ack(seq, "out")
        self.ack(seq, "reading")
        c.people["steward"]["id"] = 50000
        self.model.return_value = words("steward", offer="steward")
        a.post.poll()
        a.post.worker.submit(lambda: None).result(timeout=3)
        a.post.poll()
        self.ack(seq, "delivered")
        self.assertFalse(a.private_offers)
        self.assertEqual(a.post.unread(c)[0][1], 1000)
        self.assertFalse(a.db.history(c, "steward"))
        a.reports = "business"
        view = Panel(a)
        self.assertIn("Words of steward", view.build())
        a.dispatch("read_" + str(seq), "")
        self.assertFalse(a.post.unread(c))

    def test_pending_letters_do_not_block_live_dialogue(self):
        a = self.a
        seq = self.post()
        self.ack(seq, "out")
        self.ack(seq, "reading")
        waiting = threading.Event()
        release = threading.Event()

        def delayed(*_):
            waiting.set()
            release.wait(timeout=5)
            return words("steward")

        self.model.side_effect = delayed
        try:
            a.post.poll()
            self.assertTrue(waiting.wait(timeout=2))
            self.assertFalse(a.post.jobs[seq][0].done())
            self.assertEqual(a.executor.submit(lambda: "ready").result(timeout=2), "ready")
        finally:
            release.set()
            a.post.worker.submit(lambda: None).result(timeout=3)
        a.post.poll()
        self.assertFalse(a.post.jobs)

    def test_gui_never_runs_two_console_commands_at_the_same_time(self):
        for block in (ROOT / "living/gui/envoy.gui").read_text().split("state = {"):
            self.assertLessEqual(block.count("ExecuteConsoleCommand"), 1)

    def test_failed_route_or_provider_never_applies_opinion(self):
        a, c = self.a, self.c
        seq = self.post()
        self.ack(seq, "out", 4444)
        self.assertFalse(a.post.active(c))
        seq = self.post()
        self.ack(seq, "out")
        self.ack(seq, "reading")
        self.model.side_effect = RuntimeError("No connection")
        a.post.poll()
        a.post.worker.submit(lambda: None).result(timeout=3)
        a.post.poll()
        self.assertFalse(a.post.active(c))
        self.assertNotIn("add_opinion", a.post.path.read_text())
        self.assertFalse(a.db.history(c, "steward"))
        for args in [
            ("unknown", 0, 1, "out"),
            ("steward", 5, 1, "out"),
            ("steward", 0, "text", "out"),
            ("steward", 0, 1, "back", 3),
        ]:
            with self.assertRaises(ValueError):
                script(c, *args)

    def test_new_feed_tokens_and_cancellation(self):
        path = self.profile / "logs/debug.log"
        path.parent.mkdir(exist_ok=True)
        path.write_text("ENVOY|MAIL|1|2|3|out|4|today\n")
        self.assertEqual(list(Feed(self.profile).poll()), [("MAIL", ["1", "2", "3", "out", "4", "today"])])
        self.post()
        self.c.campaign = 987654
        self.a.post.poll()
        self.assertFalse(self.a.post.active(self.c))
        self.assertIn("envoy_idle", self.a.post.path.read_text())
