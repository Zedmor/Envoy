"""Native interface regression tests without game processes or a model."""

import copy
import re
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))
from app import russian_settings
from bridge import Feed
from native import NativeCouncil, Panel, Speech, face, lines, literal, measure

from lab.example_court import example
from lab.visuals import samples
from simulate import reports

has_replays = (ROOT / "validation/defiance.txt").exists()
recorded = unittest.skipUnless(has_replays, "Local campaign replay")


class NativeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = Path(tmp.name)

    def test_fragmented_and_multiline(self):
        f = Feed(self.profile)
        f.path.parent.mkdir()
        f.path.write_bytes("ENVOY|WORDS|11|e01_speak|Начало\nENVOY|RESET|middle".encode())
        self.assertEqual(list(f.poll()), [])
        with f.path.open("ab") as out:
            out.write(b" $|ENDWORDS\r\nENVOY|NATIVE|11|e01_cancel|\n")
        self.assertEqual(
            list(f.poll()),
            [
                ("NATIVE", ["11", "e01_speak", "Начало\nENVOY|RESET|middle $"]),
                ("NATIVE", ["11", "e01_cancel", ""]),
            ],
        )
        self.assertEqual(list(Feed(self.profile).resume()), [])

    def test_guards(self):
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "pdx_settings.txt").write_text("l_russian")
        a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(a.close)
        c = example()
        a.receive("COURT", c)
        a.poll()
        key = next(k for k, v in a.actions.items() if v == "speak")
        with patch.object(a, "send") as spy:
            a.receive("NATIVE", ["0", key, "wrong court"])
            a.receive("NATIVE", [str(c.ticket), "confirm", "wrong action"])
            spy.assert_not_called()
            a.receive("NATIVE", [str(c.ticket), key, "Мир или война?"])
            a.receive("NATIVE", [str(c.ticket), key, "duplicate"])
            spy.assert_called_once()
            self.assertEqual(a.input.text, "Мир или война?")
        a.receive("COURT", c)
        self.assertFalse(a.actions)
        a.task = (None, c, "council", "", True)
        panel = Panel(a)
        panel.build()
        self.assertFalse(panel.actions)

    def controller(self):
        (self.profile / "mod/living/gui").mkdir(parents=True)
        (self.profile / "run").mkdir()
        (self.profile / "pdx_settings.txt").write_text('"language"={version=0 value="l_russian"}')
        a = NativeCouncil(tk.Tcl(), self.profile)
        self.addCleanup(a.close)
        a.receive("COURT", example())
        return a

    def test_hud_and_language(self):
        gui = (ROOT / "living/gui/envoy.gui").read_text()
        self.assertEqual(gui.count("button_standard ="), 2)
        self.assertIn("GetScriptedGui('envoy_receive_contact').IsValid", gui)
        self.assertIn("GetScriptedGui('envoy_pass_contact').Execute", gui)
        summons = gui.split('name = "envoy_summons"', 1)[1]
        self.assertIn("GetScriptedGui('envoy_attend_sitting').IsValid", summons)
        self.assertIn("GetScriptedGui('envoy_attend_sitting').Execute", summons)
        self.assertIn("GetScriptedGui('envoy_send_regrets').Execute", summons)
        self.assertIn("Not(GameHasMultiplePlayers)", summons)
        self.assertIn("Not(GetVariableSystem.Exists('envoy_panel'))", summons)
        self.assertNotIn("GetScriptedGui('envoy_call')", gui)
        self.assertNotIn('name = "envoy_open"', gui)
        for service in ("envoy_release", "envoy_stop_on_arrival", "envoy_post.txt", "envoy_research.txt"):
            self.assertIn(service, gui)
        self.assertNotIn("envoy_hear_petition", gui)
        a = self.controller()
        self.assertTrue(russian_settings(self.profile))
        self.assertFalse(a.ru)  # Active CK3 language wins over older settings on disk.
        a.poll()
        self.assertFalse(set(a.actions.values()) & {"hear", "lang", "refresh", "petition"})
        a.receive("LOCALE", ["ru"])
        self.assertTrue(a.ru)
        self.assertIn("Малый совет", Panel(a).build())
        a.receive("LOCALE", ["en"])
        self.assertFalse(a.ru)
        (self.profile / "pdx_settings.txt").write_text(
            '"other"={value="l_russian"} "language"={value="l_english"}'
        )
        self.assertFalse(russian_settings(self.profile))

    def test_lesson_highlights_live_composer_in_both_languages(self):
        a = self.controller()
        lesson = (ROOT / "living/common/tutorial_lessons/envoy.txt").read_text()
        self.assertIn("is_widgetid_open = envoy_composer", lesson)
        self.assertIn('highlight_widget = "envoy_composer"', lesson)
        for language in ("en", "ru"):
            a.receive("LOCALE", [language])
            gui = Panel(a).build()
            self.assertIn('tooltip = "game_concept_envoy_guide_desc"', gui)
            self.assertEqual(gui.count('name = "envoy_composer"'), 1)
            self.assertEqual(gui.count('widgetid = "envoy_composer"'), 1)

    def test_portrait_opens_focused_draft_and_f4_resumes_the_council(self):
        a = self.controller()
        a.reports = "business"
        c = example()
        c.reason = "private"
        c.ticket += 1
        c.people["guest"] = c.people["spouse"].copy()
        a.receive("COURT", c)
        self.assertFalse(a.reports)
        self.assertEqual(a.room, "spouse")
        owner = a.writer()
        panel = Panel(a)
        gui = panel.build()
        self.assertIn("CloseGameView('character')", gui)
        self.assertIn("focus_on_visible = yes", gui)
        self.assertIn("HasValue('envoy_writer','" + owner + "')", gui)
        self.assertNotIn("envoy_submit", gui.split("ontextedited = ")[1].splitlines()[0])
        a.actions = panel.actions
        a.receive("OPEN", [str(c.ticket)])
        self.assertEqual(a.room, "council")
        self.assertNotEqual(a.writer(), owner)
        self.assertFalse(a.actions)
        gui = Panel(a).build()
        self.assertIn("Set('envoy_reopened','" + a.reopen + "')", gui)
        self.assertNotIn(owner, gui)
        a.dispatch("room_spouse", "")
        self.assertEqual(a.writer(), owner)
        a.pending = (13, {"spouse"}, 0)
        a.receive("OPEN", [str(c.ticket)])
        self.assertEqual(a.room, "spouse")
        self.assertNotIn("focus_on_visible", Panel(a).build())

    def test_reopen_and_sync_protect_active_debate(self):
        a = self.controller()
        self.assertIn("envoy_auto_sync", Panel(a).build())
        a.reports = "domain"
        changed = copy.deepcopy(a.court)
        changed.reason = "sync"
        changed.ticket += 1
        changed.gold += 1
        a.receive("COURT", changed)
        self.assertEqual(a.reports, "domain")
        self.assertEqual(a.court.gold, 19)
        a.propose("chancellor")
        self.assertNotIn("envoy_auto_sync", Panel(a).build())
        a.dirty = False
        a.receive("OPEN", ["0"])
        self.assertFalse(a.dirty)
        a.receive("OPEN", [str(a.court.ticket)])
        self.assertTrue(a.dirty)
        self.assertEqual(a.motion, "chancellor")
        a.pending = (44, {"marshal"}, -100)
        a.poll()
        self.assertIsNone(a.pending)
        read = (a.profile / "run/envoy_inbox.txt").read_text()
        self.assertIn("REASON = sync", read)
        self.assertNotIn("envoy_sign", read)

    @recorded
    def test_hearing_once_and_no_replay(self):
        a = self.controller()
        event = next(c for c in reports(ROOT / "validation/native-events-en.txt") if c.reason == "petition")
        self.assertEqual(event.locale, "en")
        self.assertEqual(event.request, (event.petitioner_id, 5))
        self.assertTrue(event.accepts_request())
        with patch.object(a, "send") as spy:
            a.replaying = True
            a.receive("COURT", copy.deepcopy(event))
            a.poll()
            spy.assert_not_called()
            a.replaying = False
            stale = copy.deepcopy(event)
            stale.request = (event.petitioner_id + 1, 5)
            a.receive("COURT", stale)
            self.assertEqual(a.court.reason, "lapsed")
            a.poll()
            spy.assert_not_called()
            a.receive("COURT", event)
            a.poll()
            a.poll()
            spy.assert_called_once_with(True, opening=True)
            self.assertEqual(a.motion, "steward")

    @recorded
    def test_petition_receipts_do_not_replay(self):
        a = self.controller()
        a.feed.path = ROOT / "validation/native-events-en.txt"
        for kind, value in a.feed.poll():
            if kind in ("DEFER", "DISMISSED"):
                a.receive(kind, value)
                self.assertIn("No payment" if kind == "DEFER" else "5 opinion", a.status.text)
                self.assertIsNone(a.task)
        replay = Feed(self.profile)
        replay.path = a.feed.path
        self.assertTrue(all(kind not in ("DEFER", "DISMISSED", "OPEN") for kind, _ in replay.resume()))

    @recorded
    def test_real_game_results(self):
        en = reports(ROOT / "validation/native-events-en.txt")
        self.assertEqual([c.people["chancellor"]["opinion"] for c in en[1:4]], [-2, -2, -7])
        self.assertEqual([c.gold for c in en[1:4]], [18, 18, 18])
        ru = reports(ROOT / "validation/native-events-ru.txt")
        heard, stale = (c for c in ru if c.reason == "petition")
        self.assertTrue(heard.accepts_request())
        self.assertFalse(stale.accepts_request())
        signed = next(c for c in ru if c.reason == "sealed")
        self.assertEqual(heard.gold - signed.gold, 5)
        self.assertEqual(heard.people["marshal"]["opinion"] - signed.people["marshal"]["opinion"], 3)
        self.assertEqual(signed.people["chancellor"]["opinion"] - heard.people["chancellor"]["opinion"], 2)
        self.assertEqual(ru[-1].people["neighbor"]["opinion"], stale.people["neighbor"]["opinion"] - 5)

    def test_stale_terms_never_substitute_paid_peace(self):
        c = self.controller().court
        for offer, code in (("pact", 3), ("tribute", 6)):
            c.business = c.terms["peer"] = offer
            c.petitioner_id = c.people["peer"]["id"]
            c.request = c.petitioner_id, code
            self.assertTrue(c.accepts_request())
            c.request = c.petitioner_id, 9 - code
            self.assertFalse(c.accepts_request())

    def test_options_in_both_languages(self):
        event = (ROOT / "living/events/envoy_audience.txt").read_text().split("envoy_audience.2 = {")[1]
        self.assertEqual(event.count("option = {"), 3)
        self.assertEqual(event.count("trigger = { envoy_current_case = yes }"), 2)
        self.assertNotIn("envoy_sign =", event)
        self.assertEqual(event.count("REASON = petition"), 1)
        self.assertIn("modifier = envoy_dismissed years = 1", event)
        self.assertIn("name = envoy_petition_rest days = 60", event)
        for lang in ["english", "russian"]:
            loc = (ROOT / f"living/localization/{lang}/envoy_l_{lang}.yml").read_text()
            for key in set(re.findall(r"envoy_event_\w+", event)):
                self.assertEqual(loc.count(" " + key + ":"), 1, key)
            for num in ("−5", "−15", "+10", "−10%", "+15%", "+12%", "−50", "60"):
                self.assertIn(num, loc)
            for line in loc.splitlines():
                if "envoy_event_" in line:
                    self.assertEqual(len(re.findall(r"#(?:P|N|bold) ", line)), line.count("#!"))

    def test_safe_wrap(self):
        msg = "Владыка! " + "Щ" * 700 + " a [GetPlayer] #! $MALICIOUS$ @token! {} " + chr(34) + "\\"
        clean = literal(msg)
        self.assertFalse(set('[]#@$"{}\\') & set(clean))
        rows = lines(msg)
        self.assertEqual("".join(rows).replace(" ", ""), clean.replace(" ", ""))
        self.assertTrue(all(measure(row, 16) <= 674 for row in rows))

    def test_resource_dense_lines_leave_room_for_every_icon(self):
        from annotations import decorate

        for text in ("Gold, troops, levies, taxes, prestige. ", "Золото, войско, налоги, престиж. "):
            wrapped = lines(text * 12, 474, 18, resources=True)
            self.assertEqual(" ".join(wrapped), (text * 12).strip())
            for line in wrapped:
                self.assertLessEqual(measure(decorate(line, resources=True), 18), 474)

    def test_layout_matrix(self):
        panels = dict(samples(self.profile))
        self.assertEqual(len(panels), 48)
        self.assertIn("Unread · 1", panels["en-mailbox"])
        self.assertIn("Прочитанные", panels["ru-mailbox"])
        for name, gui in panels.items():
            with self.subTest(case=name):
                self.assertEqual(gui.count("{"), gui.count("}"))
                self.assertNotIn("onclick", gui)
                self.assertNotIn("on_start", gui)
                self.assertIn("layer = top", gui)
                self.assertIn('visible = "[GetPlayer.IsValid]"', gui)
                for x, y, w, h in re.findall(r"position = \{ (\d+) (\d+) \} size = \{ (\d+) (\d+) \}", gui):
                    self.assertLessEqual(int(x) + int(w), 1220)
                    self.assertLessEqual(int(y) + int(h), 710)
                for width, size, shown in re.findall(
                    r"size = \{ (\d+) \d+ \}\s*autoresize = no align = \w+ fontsize = (\d+)[^\n]*\s*[^\n]*raw_text = \"#\w+ (.*?)#!\"",
                    gui,
                ):
                    self.assertLessEqual(measure(shown, int(size)), int(width))
        self.assertIn("raw_tooltip", panels["en-long"])

    def test_right_hand_roster_matches_listeners_after_speaking_and_during_votes(self):
        from lab.example_court import war_assembly

        a = self.controller()
        c = war_assembly()
        c.reason = "settled"
        c.enemy = {}
        c.add("AWAY", ["marshal", "away"])
        a.receive("COURT", c)
        a.db.record(c, "council", {"ruler": "Let us consider this."})
        for a.ru in (False, True):
            for room, motion, ballot in (
                ("council", None, False),
                ("great", None, False),
                ("council", "oath", False),
                ("council", "oath", True),
            ):
                a.room = room
                a.motion = motion
                a.ballot = (
                    {
                        "measure": "oath",
                        "sponsor": "oath",
                        "votes": dict.fromkeys(c.members("council"), "aye"),
                    }
                    if ballot
                    else None
                )
                view = Panel(a)
                view.agenda()
                text = "".join(view.parts)
                pictured = re.findall(r'name = "envoy_likeness_(\w+)_\d+"', text)
                self.assertCountEqual(pictured, c.witnesses(room, motion))
                self.assertNotIn("marshal", pictured)
                self.assertEqual(
                    "Гости без голоса" in text if a.ru else "Advisory guests" in text,
                    room == "great" or bool(motion),
                )
                for role in pictured:
                    self.assertIn(c.people[role]["name"], text)
                    self.assertIn(a.role(role), text)
                for x, y, w, h in re.findall(
                    r"position = \{ (\d+) (\d+) \} size = \{ (\d+) (\d+) \}", text
                ):
                    self.assertLessEqual(int(x) + int(w), view.w)
                    self.assertLessEqual(int(y) + int(h), view.h)

    def test_opening_portraits_match_the_audience(self):
        a = self.controller()
        c = a.court
        for room in ("council", "spouse"):
            a.choose(room)
            panel = Panel(a)
            panel.record()
            gui = "".join(panel.parts)
            self.assertIn('name = "envoy_assembly"', gui)
            self.assertIn("councilchamber.dds" if room == "council" else "study.dds", gui)
            portraits = re.findall(r'name = "envoy_likeness_(\w+)_\d+"', gui)
            self.assertEqual(portraits, c.members(room))
            for role in portraits:
                self.assertIn(f"EqualTo_uint32(Character.GetID,'(uint32){c.people[role]['id']}')", gui)
        for role, cid in (("marshal }", 1001), ("guest", True), ("marshal", -1), ("marshal", 2**32)):
            self.assertEqual(face(role, cid, 1, 1, 25), "")

    def test_stream_keeps_the_latest_speaker_and_history_keeps_every_word(self):
        panel = Panel(self.controller())
        speech = " ".join(f"word{i}" for i in range(320))
        turns = [
            Speech("steward", "Ada", "Steward", "Earlier reply."),
            Speech("marshal", "Robert", "Marshal", speech),
        ]

        def display(height):
            return "".join(
                card for _, card in panel.exchange_cards(turns, panel.names, "Speaking…", 610, 17, height)
            )

        live = display(390)
        self.assertNotIn("Earlier reply.", live)
        self.assertIn("envoy_likeness_marshal_1001", live)
        self.assertIn("Speaking…", live)
        self.assertNotIn("word0 ", live)
        self.assertIn("word319", live)
        full = display(None)
        self.assertIn("Earlier reply.", full)
        self.assertEqual(re.findall(r"word\d+", full), speech.split())

    def test_split_ballot_shows_required_votes_and_links_to_voters(self):
        a = self.controller()
        votes = dict(zip(a.court.members("council"), ["aye", "aye", "aye", "nay", "nay", "abstain"]))
        a.ballot = {"sponsor": "steward", "measure": "survey", "votes": votes}
        panel = Panel(a)
        gui = panel.build()
        self.assertIn("Support 3 of 6 · Need 4", gui)
        self.assertIn("No majority", gui)
        self.assertFalse(any(x.startswith("propose_") for x in panel.actions.values()))
        self.assertEqual(gui.count(f"e{panel.rev}_room_marshal'"), 2)
        a.dispatch("room_marshal", "")
        self.assertEqual(a.room, "marshal")
        self.assertEqual(a.ballot["votes"], votes)
        a.court.routes["marshal"] = 2
        private = Panel(a).build()
        self.assertIn("Last vote", private)
        self.assertIn("Survey the demesne", private)
        self.assertNotIn("Call a muster", private)
        self.assertIn("Courier · 2 days each way", private)
        a.dispatch("solicit", "")
        appeal = Panel(a).build()
        self.assertIn("A private appeal", appeal)
        self.assertNotIn("Courier · 2 days each way", appeal)
        a.dispatch("room_council", "")
        self.assertIn("Support 3 of 6 · Need 4", Panel(a).build())

    def test_bottom_alignment_and_chronological_stream(self):
        a = self.controller()
        c = a.court
        a.db.record(c, "council", {"ruler": "Earlier words."})
        for width, height in ((1220, 710), (1700, 952)):
            a.dimensions = width, height
            a.task = (None, c, "council", "A question.", False)
            a.partial = [("steward", "First speaker."), ("marshal", "Second speaker.")]
            panel = Panel(a)
            panel.record()
            text = "".join(panel.parts)
            expected = ["Earlier words.", "A question.", "First speaker.", "Second speaker."]
            self.assertEqual(sorted(expected, key=text.index), expected)
            y, h = map(
                int,
                re.search(
                    r'name = "envoy_messages"\s+position = \{ \d+ (\d+) \} size = \{ \d+ (\d+) \}', text
                ).groups(),
            )
            self.assertGreater(y, 114)
            self.assertEqual(y + h, height - 206)
            a.partial.append(("marshal", "news " * 480 + "Last line."))
            panel = Panel(a)
            panel.record()
            text = "".join(panel.parts)
            self.assertIn("Last line.", text)
            self.assertNotIn("Earlier words.", text)
            self.assertNotIn("max =", text)
            a.task = None
            self.assertIn("Earlier words.", Panel(a).build())

    def test_scroll_history_speakers_and_drafts_follow_the_person(self):
        a = self.controller()
        c = a.court
        for i in range(15):
            a.db.record(
                c,
                "council",
                {"voices": [{"name": "Robert", "role": "marshal", "speech": f"Exchange {i}."}]},
            )
        gui = Panel(a).build()
        self.assertIn('name = "envoy_messages_tail"', gui)
        self.assertIn("Exchange 14.", gui)
        self.assertIn("Read history", gui)
        self.assertNotIn("Exchange 3.", gui)
        tail = gui.split('name = "envoy_messages_tail"', 1)[1]
        pane = int(re.search(r"size = \{ \d+ (\d+) \}", tail)[1])
        heights = re.findall(
            r"widget = \{ position = \{ 0 (-?\d+) \} size = \{ \d+ (\d+) \}",
            tail.split("Read history", 1)[0],
        )
        self.assertTrue(heights)
        self.assertTrue(all(int(y) >= 0 for y, _ in heights))
        self.assertEqual(sum(map(int, heights[-1])), pane)
        a.dispatch("scrollback", "")
        gui = Panel(a).build()
        self.assertEqual(gui.count("scrollarea = {"), 2)
        self.assertIn('name = "envoy_messages"', gui)
        transcript = Panel(a)
        transcript.record()
        self.assertIn("envoy_likeness_marshal_1001", "".join(transcript.parts))
        self.assertNotIn("Exchange 2.", gui)
        self.assertEqual(re.findall(r"Exchange (\d+)\.", gui), [str(i) for i in range(3, 15)])
        self.assertNotIn('name = "envoy_messages_tail"', gui)
        self.assertIn("envoy_draft_1234_101_council", gui)
        self.assertIn("onreturnpressed", gui)
        self.assertNotIn("SavePreset(", gui)
        self.assertNotIn("envoy_receipt", gui)
        a.dispatch("earlier", "")
        self.assertEqual(re.findall(r"Exchange (\d+)\.", Panel(a).build()), ["0", "1", "2"])
        a.dispatch("latest", "")
        self.assertIn('name = "envoy_messages_tail"', Panel(a).build())
        a.dispatch("scrollback", "")
        a.receive("OPEN", [str(c.ticket)])
        self.assertFalse(a.browsing)
        a.dispatch("room_marshal", "")
        self.assertIn("envoy_draft_1234_101_1001", Panel(a).build())
        replacement = copy.deepcopy(c)
        replacement.reason = "sync"
        replacement.people["marshal"]["id"] = 2000
        replacement.ticket += 1
        a.receive("COURT", replacement)
        self.assertEqual(a.room, "council")
        gui = Panel(a).build()
        self.assertIn("#ONCLICK:CHARACTER,1001 ", gui)
        self.assertNotIn("#ONCLICK:CHARACTER,2000 ", gui)
        transcript = Panel(a)
        transcript.record()
        self.assertNotIn("envoy_likeness_marshal_2000", "".join(transcript.parts))
        roster = Panel(a)
        roster.agenda()
        self.assertIn("envoy_likeness_marshal_2000", "".join(roster.parts))
        self.assertNotIn("_roster", str(a.db.history(c, "council", prompt=True)))

    def test_eligibility_and_duplicate_people_in_private_letters(self):
        a = self.controller()
        c = copy.deepcopy(a.court)
        c.reason = "private"
        c.add("CONTACT", ["previous", "842", "Lady Vera"])
        c.add("CONTACT", ["older", "882", "Duke James"])
        c.add("PERSON", ["guest", "1982", "Daughter", "95", "0", "0", "1", "0", "1"])
        c.add("BIO", ["guest", "West", "Eastern", "5"])
        c.add("BOND", ["guest", "child"])
        c.add("BOND", ["guest", "unlanded"])
        a.receive("COURT", c)
        self.assertEqual(a.room, "guest")
        gui = Panel(a).build()
        self.assertIn("envoy_draft_1234_101_1982", gui)
        self.assertIn("Age 5", gui)
        self.assertIn("envoy_previous", gui)
        self.assertIn("envoy_older", gui)
        self.assertNotIn("To council", gui)
        c = copy.deepcopy(c)
        c.people["guest"] = c.people["marshal"].copy()
        a.receive("COURT", c)
        self.assertEqual(a.room, "marshal")
        panel = Panel(a)
        gui = panel.build()
        self.assertIn("Robert", gui)
        self.assertEqual(list(panel.actions.values()).count("room_marshal"), 1)
        self.assertNotIn("room_guest", panel.actions.values())

    def test_resource_and_character_markup_is_allowlisted(self):
        from annotations import Names, decorate, directory
        from native import label

        c = example()
        c.add("FIRST", ["steward", "Ада"])
        c.add("FIRST", ["marshal", "Якоб"])
        c.add("FIRST", ["chancellor", "Robert"])
        c.add("SIBLING", ["Harald", "765"])
        names = Names(directory(c))
        rich = decorate("У Якоба 27 золотых и 12 воинов. Harald and Robert", names, True)
        for expected in (
            "#ONCLICK:CHARACTER,1001 ",
            "#TOOLTIP:CHARACTER,1001 ",
            "#L Якоба#!",
            "@gold_icon!",
            "@soldier_icon!",
            "#ONCLICK:CHARACTER,765 ",
        ):
            self.assertIn(expected, rich)
        self.assertNotIn("#L Robert", rich)
        self.assertNotIn("#L Якоб", names.link("Якобсон"))
        self.assertNotIn("#ONCLICK", Names([("3", "Ada", None)]).link("Ada"))
        self.assertIn("@popular_opinion_icon!", decorate("population", resources=True))
        bad = label(0, 0, 880, '#ONCLICK:CHARACTER,7 @fake! [GetPlayer] { " }', names=names, resources=True)
        for token in ("#ONCLICK", "@fake!", "[GetPlayer]"):
            self.assertNotIn(token, bad)

    def test_dimensions_and_bilingual_help(self):
        from native import chamber_size

        a = self.controller()
        for mode, resolution, scale, expected in [
            ("windowed", "1440x810", 0.9, (1536, 840)),
            ("fullscreen", "5120x1440", 1.3, (1700, 952)),
            ("fullscreen", "1280x780", 1, (1220, 720)),
        ]:
            (self.profile / "pdx_settings.txt").write_text(
                f'"display_mode"={{value="{mode}"}} "{mode}_resolution"={{value="{resolution}"}} "scale"={{value="{scale}"}}'
            )
            self.assertEqual(chamber_size(self.profile), expected)
        for locale, tip in [("ru", "Введите до 420"), ("en", "Write up to 420")]:
            a.receive("LOCALE", [locale])
            gui = Panel(a).build()
            self.assertIn(tip, gui)
            self.assertIn("raw_tooltip", gui)
            self.assertIn("@gold_icon!", gui)
            self.assertEqual(
                gui.count("button_standard = {"),
                len(
                    re.findall(
                        r'button_standard = \{(?:(?!button_standard).)*?raw_tooltip = "[^"]+"',
                        gui,
                        re.DOTALL,
                    )
                ),
            )
            self.assertIn("IsGameViewOpen('character')", gui)
