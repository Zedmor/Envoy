"""Build disposable profiles from tiny invented templates, without Windows or Steam."""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))
from stream import run_server

import deploy
import doctor
from companion import staging
from event_windows import NOTICE, SELECT


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.game = self.base / "stock/game"
        self.profile = self.base / "play"
        self.source = self.base / "Documents"
        self.source.mkdir()
        self.settings = self.source / "pdx_settings.txt"
        self.settings.write_text(
            '"language"={value="l_russian"}\n"display_mode"={value="fullscreen"}\n"volume.vca:/Music"={value=0.500000 }\n'
        )
        files = {
            "gui/hud_notification_templates.gui": """
                visible = "[Not( PlayerMessageItem.GetType.HasFlags )]"
                flowcontainer = { name = "button_dismiss_all_toasts" }
                button = { name = "header" size = { 0 32 } onclick = "[FeedMessageItem.Expand]" }
                widget = { name = "message_feed_text_area" text_single = { text = "}" } }
                button = { name = "header" onclick = "[Other.Click]" }
            """,
            "gui/window_message_settings.gui": """
                type widget_message_settings_log_history_item = widget {
                    text_multi = { text = "[PlayerMessageItem.GetDescription]" }
                }
            """,
            "gui/window_council.gui": """
                window = { name = "council_window"
                    header_pattern = {
                        blockoverride "header_text" { text = "COUNCIL_WINDOW_TITLE" }
                        blockoverride "button_close" { onclick = "[CouncilWindow.Close]" }
                    }
                    widget = { blockoverride "header_text" { text = "other" } }
                }
                type widget_councillor_item = widget {
                    portrait = { name = "councillor_portrait" datacontext = "[ActiveCouncilTask.GetCouncillor]" }
                    block "replace_councillor" {}
                }
                type flowcontainer_council_position_tasks = flowcontainer {}
            """,
            "gui/window_factions.gui": """
                vbox = { datacontext = "[FactionItem.GetFaction]"
                    portrait = { datacontext = "[Faction.GetSpecialCharacterOrLeader]" }
                    text_multi = { text = "[Faction.GetSpecialCharacterTitle]" }
                    expand = {}
                    vbox = { name = "faction_members"
                        fixedgridbox = { name = "character_member_grid" addcolumn = 80 addrow = 90
                            datamodel = "[FactionItem.GetCharacterMembers]"
                            item = { container = { datacontext = "[FactionCharacterMember.GetMember]" } }
                        }
                        fixedgridbox = { name = "title_member_grid" addrow = 90 }
                    }
                }
            """,
            "gui/window_intrigue.gui": """
                widget = { name = "my_own_scheme"
                    hbox = { button_expandable_toggle_field = { name = "my_own_scheme_buttons" } }
                    fixedgridbox = { addrow = 152 item = { widget_scheme_agent_slot_item = {} } }
                }
                type widget_scheme_agent_slot_item = widget {
                    datacontext = "[SchemeAgentSlotItem.GetCharacter]"
                    size = { 96 150 }
                }
                widget = { name = "known_scheme_members" }
            """,
            "common/scripted_modifiers/00_building_modifiers.txt": "\n".join(
                f"ai_{k}_modifier = {{\n}}"
                for k in ("economical_building_preference", "military_context", "control_baseline_building")
            ),
            "common/factions/00_factions.txt": " ai_join_score = {\n }\n ai_create_score = {\n }",
            "common/scripted_modifiers/00_marriage_scripted_modifiers.txt": "marriage_ai_accept_modifier = {\n}",
            "common/traits/00_traits.txt": "kind = {\n category = personality\n}\nother = {\n category = unrelated\n}\n",
            "gui/interaction_declare_war.gui": 'name = _show\nbutton_standard_big = {\n name = "send_button"\n enabled = "[DeclareWarInteractionWindow.CanSend]"\n onclick = "[DeclareWarInteractionWindow.Send]"\n}',
            "gui/shared/event_windows.gui": "\n".join(
                [
                    f"type button_eventoption = button_event_standard {{\n {SELECT}\n\t}}",
                    f"type button_event_shortcut = button {{\n {SELECT}\n\t}}",
                    f"template Event_Window_Debug_OptionTooltips {{\n {SELECT}\n}}",
                ]
            ),
        }
        for kind, button in [
            ("character", "button_eventoption = {}"),
            ("letter", 'button = { name = "event_option_button" ' + SELECT + " }"),
        ]:
            files[f"gui/event_windows/{kind}_event.gui"] = (
                'window = {\n datacontext = "[EventWindow.AccessEventWindowData]"\n state = { name = _hide }\n list = { '
                + button
                + " }\n}\n"
            )
        for name, (marker, action, *_rest) in deploy.ASSEMBLIES.items():
            files[f"gui/{name}.gui"] = (
                "button_primary = { " + marker + '\n size = { 400 42 } onclick = "[' + action + ']" }'
            )
        for name, body in files.items():
            p = self.game / name
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_text(body)
        self.enterContext(patch.object(deploy, "GAME", self.game))
        self.enterContext(patch.object(deploy, "windows_path", Path.as_posix))

    def workshop_installer(self):
        spec = importlib.util.spec_from_file_location("setup_envoy", ROOT / "workshop/install.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        (self.game.parent / "binaries").mkdir()
        (self.game.parent / "binaries/ck3.exe").touch()
        return module

    def test_subscription_locates_library_and_respects_custom_game_folder(self):
        setup = self.workshop_installer()
        steam = self.base / "Steam Library/SteamApps"
        item = steam / "workshop/content/1158310/3865658952"
        self.assertEqual(setup.game_at(item), steam / "common/Crusader Kings III/game")
        self.assertEqual(setup.game_at(item, str(self.game)), self.game)
        self.assertIsNone(setup.game_at(self.base / "outside"))

    def test_setup_guards_the_install_and_releases_the_profile_lock(self):
        setup = self.workshop_installer()
        with (
            patch.object(setup.ctypes, "WinDLL", create=True) as dll,
            patch.object(setup.ctypes, "get_last_error", create=True, return_value=0) as error,
        ):
            kernel = dll.return_value
            kernel.CreateMutexW.return_value = 12
            with setup.between_sessions(self.base):
                kernel.CloseHandle.assert_not_called()
            kernel.CloseHandle.assert_called_once()
            error.return_value = 183
            with self.assertRaisesRegex(RuntimeError, "Close Envoy"), setup.between_sessions(self.base):
                self.fail("Setup entered a busy profile")
            self.assertEqual(kernel.CloseHandle.call_count, 2)

    def test_windows_setup_installs_then_updates_without_touching_settings_or_saves(self):
        setup = self.workshop_installer()
        home = self.base / "local data/CK3Envoy"
        home.parent.mkdir()
        pythonw = self.base / "pythonw.exe"
        pythonw.touch()
        launcher = setup.install(deploy, home, self.source, pythonw)
        self.assertEqual(launcher, home / "Envoy Launcher.cmd")
        self.assertIn(str(home.name) + "\\background.py", launcher.read_text(encoding="utf8"))
        self.assertIn(f"-userdir={(home / 'play').as_posix()}/", launcher.read_text(encoding="utf8"))
        self.assertIn(
            (home / "play/mod/living").as_posix(),
            (home / "play/mod/living.mod").read_text(encoding="utf8"),
        )
        for path in ("play/pdx_settings.txt", "play/save games/royal.ck3", "chronicle.db"):
            dest = home / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"player")
        (home / "native.py").write_bytes(b"older")
        setup.install(deploy, home, self.source, pythonw)
        self.assertEqual((home / "native.py").read_bytes(), (ROOT / "companion/native.py").read_bytes())
        for path in ("play/pdx_settings.txt", "play/save games/royal.ck3", "chronicle.db"):
            self.assertEqual((home / path).read_bytes(), b"player")
        self.assertFalse((home / staging.PENDING).exists())

    def test_failed_windows_setup_leaves_no_half_profile(self):
        setup = self.workshop_installer()
        home = self.base / "new"
        with self.assertRaisesRegex(RuntimeError, "pythonw"):
            setup.install(deploy, home, self.source, self.base / "missing")
        with (
            patch.object(deploy, "configure", side_effect=ValueError("bad template")),
            self.assertRaisesRegex(ValueError, "bad template"),
        ):
            setup.install(deploy, home, self.source, Path(sys.executable))
        self.assertFalse(home.exists())
        home.mkdir()
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            setup.install(deploy, home, self.source, Path(sys.executable))

    def test_launcher_is_opt_in_and_does_not_change_the_regular_shortcut(self):
        deploy.write_launchers(
            self.base, "pythonw.exe", "ck3.exe", deploy.game_options(self.profile, False)
        )
        regular = (self.base / "Play Envoy.cmd").read_text()
        menu = (self.base / "Envoy Launcher.cmd").read_text()
        stories = (self.base / "Play Envoy - Stories.cmd").read_text()
        self.assertIn("--launcher", menu)
        self.assertNotIn("--stories", menu)
        self.assertIn("--stories", stories)
        self.assertEqual(regular, menu.replace("--launcher ", ""))
        self.assertEqual(regular, stories.replace("--stories ", ""))
        for line in (regular, menu, stories):
            self.assertIn("-filewatcher", line)
            self.assertNotIn("-debug_mode", line)
            self.assertNotIn("-nosound", line)

    def test_play_uses_live_gui_without_debug_mode_or_lab_overrides(self):
        play = deploy.game_options(self.profile, lab=False)
        self.assertEqual(play, [f"-userdir={self.profile.as_posix()}/", "-filewatcher"])
        lab = self.base / "lab"
        options = deploy.game_options(lab, lab=True)
        self.assertIn(f"-userdir={lab.as_posix()}/", options)
        self.assertIn("-filewatcher", options)
        self.assertNotIn("-debug_mode", options)
        self.assertIn("-nosound", options)
        self.assertIn("-windowed", options)

    def test_deploy_rebuild_and_disarm(self):
        original = {p: p.read_bytes() for p in self.base.rglob("*") if p.is_file()}
        p = self.profile
        deploy.configure(p, self.source, False)
        prefs = p / "pdx_settings.txt"
        self.assertEqual(prefs.read_text(), self.settings.read_text())
        prefs.write_text("custom")
        for index in range(8):
            (p / f"run/envoy_answer_{index}.txt").write_text("old order")
        (p / "run/envoy_inbox.txt").write_text("old signature")
        save = p / "story.ck3"
        save.write_bytes(b"untouched")
        sheet = p / "mod/living/gui/window_character.gui"
        self.assertFalse(sheet.exists())
        sheet.write_text('button_standard = { name = "envoy_write_letter" }')
        deploy.configure(p, self.source, False)
        self.assertEqual(save.read_bytes(), b"untouched")
        self.assertEqual(prefs.read_text(), "custom")
        self.assertEqual(
            json.loads((p / "dlc_load.json").read_text())["enabled_mods"],
            ["mod/smarter.mod", "mod/living.mod"],
        )
        mod = p / "mod/living"
        self.assertFalse(sheet.exists())
        self.assertIn('name = "envoy_open"', (mod / "gui/window_council.gui").read_text())
        self.assertIn('name = "envoy_faction_member_write"', (mod / "gui/window_factions.gui").read_text())
        self.assertIn('supported_version="1.21.*"', (mod / "descriptor.mod").read_text())
        self.assertEqual((mod / "gui/envoy_event_types.gui").read_text().count(NOTICE + SELECT), 3)
        self.assertEqual((mod / "gui/event_windows/letter_event.gui").read_text().count(NOTICE + SELECT), 1)
        self.assertEqual(
            (mod / "gui/interaction_declare_war.gui").read_text().count('name = "envoy_war_debate"'), 1
        )
        checks = (mod / "common/scripted_effects/envoy_traits.txt").read_text()
        self.assertIn("has_trait = kind", checks)
        self.assertNotIn("has_trait = other", checks)
        for name in ["inbox", *(f"answer_{i}" for i in range(8))]:
            self.assertEqual(
                (p / f"run/envoy_{name}.txt").read_text(encoding="utf-8-sig").strip(),
                "save_scope_as = envoy_idle",
            )
        self.assertIn("ENVOY|IDLE", (p / "run/envoy_reply.txt").read_text())
        self.assertEqual({f: f.read_bytes() for f in original}, original)
        self.assertEqual(set(self.game.rglob("*.*")), set(original) - {self.settings})

    def test_lab_mutes_only_its_own_profile(self):
        with patch.dict(os.environ, ENVOY_TEST_ENGLISH="1"):
            deploy.configure(self.profile, self.source, False)
            deploy.configure(self.base / "lab", self.source, True)
        lab = (self.base / "lab/pdx_settings.txt").read_text()
        self.assertIn("windowed", lab)
        self.assertIn("l_english", lab)
        self.assertIn("0.000000", lab)
        self.assertEqual((self.profile / "pdx_settings.txt").read_text(), self.settings.read_text())

    def test_private_shortcuts_are_scoped_to_the_owned_scheme_and_occupied_agent(self):
        original = (self.game / "gui/window_intrigue.gui").read_text()
        gui = deploy.intrigue_window(original)
        self.assertEqual(gui.count('name = "envoy_talk_to_conspirators"'), 1)
        self.assertIn("AddScope('envoy_plot', SchemeItem.GetScheme.MakeScope)", gui)
        self.assertIn("AddScope('envoy_addressee', SchemeAgentSlotItem.GetCharacter.MakeScope)", gui)
        self.assertIn("Character.OpenPlayerInteraction('envoy_meet_interaction')", gui)
        self.assertIn("SchemeAgentSlotItem.IsFilled", gui)
        self.assertIn("Not(GameHasMultiplePlayers)", gui)
        self.assertEqual(gui.count("{"), gui.count("}"))
        self.assertEqual(gui.split("known_scheme_members")[1], original.split("known_scheme_members")[1])
        for bad in [
            original + original,
            gui,
            original.replace("SchemeAgentSlotItem.GetCharacter", "unknown"),
        ]:
            with self.assertRaises(ValueError):
                deploy.intrigue_window(bad)

    def test_letters_are_clickable_in_the_feed_banner_and_log_only(self):
        hud = (self.game / "gui/hud_notification_templates.gui").read_text()
        log = (self.game / "gui/window_message_settings.gui").read_text()
        linked = deploy.notifications_window(hud)
        self.assertEqual(linked.count("envoy_follow_mail"), 3)
        self.assertEqual(linked.count("FeedMessageItem.Expand"), 1)
        self.assertEqual(linked.count("PlayerMessageItem.GetType.HasFlag('envoy_mail')"), 4)
        self.assertIn("ToastMessageHandler.DismissMessage", linked)
        self.assertIn("FeedMessageItem.MarkToDelete", linked)
        self.assertIn('name = "header" onclick = "[Other.Click]" }', linked)
        self.assertIn("PlayerMessageItem.GetLeftCharacter.MakeScope", linked)
        history = deploy.message_history(log)
        self.assertIn("MessageSettingsWindow.CloseWithConfirmation", history)
        self.assertEqual(history.count("envoy_follow_mail"), 1)
        for build, text in [(deploy.message_history, history), (deploy.notifications_window, linked)]:
            with self.assertRaises(ValueError):
                build(text)
        types = (ROOT / "living/common/messages/envoy_mail.txt").read_text()
        self.assertIn("display = feed", types)
        self.assertIn("display = toast", types)
        self.assertNotIn("message_filter_type =", types)
        self.assertEqual(types.count("combine_into_one = no"), 3)
        self.assertEqual(types.count("flag = envoy_mail"), 2)

    def test_banner_accepts_only_the_current_local_invitation(self):
        hud = (self.game / "gui/hud_notification_templates.gui").read_text()
        linked = deploy.notifications_window(hud)
        visit = deploy.invitation_hit_area()
        self.assertEqual(linked.count(visit), 1)
        self.assertEqual(linked.count(deploy.VISIT_FLAG), 2)
        self.assertIn("PlayerMessageItem.GetLeftCharacter.MakeScope", visit)
        self.assertIn("PlayerMessageItem.GetDate.GetDateAsTotalDays", visit)
        self.assertIn("'(int32)30'", visit)
        self.assertIn("Not(GameHasMultiplePlayers)", visit)
        self.assertIn("GetScriptedGui('envoy_meet_inviter').IsValid", visit)
        self.assertLess(visit.index("envoy_meet_inviter').Execute"), visit.index("DismissMessage"))
        self.assertIn('onrightclick = "[ToastMessageHandler.DismissMessage]"', visit)
        self.assertNotIn("envoy_follow_mail", visit)
        self.assertNotIn("envoy_pass_contact", visit)
        common = ROOT / "living/common"
        types = (common / "messages/envoy_mail.txt").read_text().split("envoy_invitation_banner = {")[1]
        self.assertIn("flag = envoy_invitation", types)
        script = (common / "scripted_effects/envoy_incoming.txt").read_text()
        self.assertIn("type = envoy_invitation_banner", script)
        self.assertIn("left_icon = scope:envoy_inviter", script)
        gui = (common / "scripted_guis/envoy.txt").read_text()
        check = gui.split("envoy_meet_inviter = {")[1].split("envoy_pass_contact = {")[0]
        self.assertIn("envoy_contact_ready = yes", check)
        self.assertEqual(check.count("var:envoy_caller ?= scope:envoy_inviter"), 2)
        self.assertEqual(check.count("has_variable = envoy_contact_local"), 2)
        self.assertEqual(check.count("envoy_answer_contact = yes"), 1)

    def test_strength_comparison_is_captured_before_asking_for_a_vote(self):
        base = (self.game / "gui/interaction_declare_war.gui").read_text()
        text = deploy.war_window(base)
        before, after = text.split("GetScriptedGui('envoy_war_council').Execute")
        self.assertEqual(after.count("DeclareWarInteractionWindow.Send"), 1)
        for field in ("ViewerAlliesCount", "TargetAlliesCount"):
            self.assertIn("DeclareWarInteractionWindow.GetMilitaryStrengthInfo.Get" + field, before)
        for currency in ("gold", "prestige", "piety", "renown", "influence"):
            self.assertIn(f"DeclareWarInteractionWindow.GetSpecificCost('{currency}')", before)
        for who in ("Attacker", "Defender"):
            for field in (
                "GetCurrentNumberOfLevies",
                "GetCurrentNumberOfSoldiers",
                "GetUnraisedNumberOfSoldiers",
                "CalcQualityLevel",
            ):
                self.assertIn(f"Get{who}Character.GetComposition.{field}", before)

    def test_council_buttons_belong_to_their_own_tabs(self):
        text = (self.game / "gui/window_council.gui").read_text()
        gui = deploy.council_window(text)
        own, liege = gui.split('name = "envoy_join_liege"')
        self.assertEqual(own.count("GetScriptedGui('envoy_call').Execute"), 1)
        self.assertIn("CouncilWindow.IsPlayerCouncilShown", own)
        self.assertIn("CouncilWindow.IsLiegeCouncilShown", liege)
        self.assertIn("GetScriptedGui('envoy_attend_sitting').IsValid", liege)
        self.assertIn("GetScriptedGui('envoy_attend_sitting').Execute", liege)
        self.assertNotIn("Set('envoy_panel'", gui)
        for part in (own, liege):
            self.assertIn("Not(GameHasMultiplePlayers)", part)
            self.assertIn("Not(GetVariableSystem.Exists('diarchy_tab'))", part)
        self.assertEqual(gui.count("{"), gui.count("}"))
        self.assertEqual(
            gui[gui.index("blockoverride") : gui.index("type widget")],
            text[text.index("blockoverride") : text.index("type widget")],
        )
        self.assertIn("GetScriptedGui('envoy_can_sit').IsValid", gui)
        self.assertIn("envoy_absent_seat", gui)
        for bad in [text + text, gui, text.replace("header_text", "unknown")]:
            with self.assertRaises(ValueError):
                deploy.council_window(bad)

    def test_faction_contacts_are_private_and_counties_stay_unchanged(self):
        text = (self.game / "gui/window_factions.gui").read_text()
        gui = deploy.factions_window(text)
        for target in ("Faction.GetSpecialCharacterOrLeader", "FactionCharacterMember.GetMember"):
            self.assertEqual(gui.count(f"AddScope('envoy_addressee', {target}.MakeScope)"), 2)
        self.assertEqual(gui.count("Character.OpenPlayerInteraction('envoy_meet_interaction')"), 2)
        self.assertEqual(gui.count("Not(Character.IsPlayer)"), 2)
        self.assertEqual(gui.count("Not(GameHasMultiplePlayers)"), 2)
        self.assertIn("Faction.HasSpecialCharacterOrLeader", gui)
        self.assertEqual(gui.count("addrow = 128"), 1)
        self.assertEqual(gui.split("title_member_grid")[1], text.split("title_member_grid")[1])
        self.assertEqual(gui.count("{"), gui.count("}"))
        for bad in [
            text + text,
            gui,
            text.replace("addcolumn = 80", "addcolumn = 60"),
            text.replace("expand = {}", ""),
        ]:
            with self.assertRaises(ValueError):
                deploy.factions_window(bad)

    def test_great_council_consultation_preserves_original_actions(self):
        for name, (marker, action, *_) in deploy.ASSEMBLIES.items():
            original = (self.game / "gui" / f"{name}.gui").read_text()
            text = deploy.assembly_window(original, name)
            self.assertEqual(text.count("GetScriptedGui('envoy_assembly').Execute"), 1)
            self.assertEqual(text.count(f"[{action}]"), 1)
            self.assertEqual(text.count("{"), text.count("}"))
            self.assertLess(
                text.index("Set('envoy_agenda'"), text.index("GetScriptedGui('envoy_assembly').Execute")
            )
            for incompatible in (original.replace(marker, ""), text):
                with self.assertRaises(ValueError):
                    deploy.assembly_window(incompatible, name)

    def test_missing_anchors_prevent_install(self):
        for key in [
            "common/traits/00_traits.txt",
            "common/factions/00_factions.txt",
            "gui/interaction_declare_war.gui",
            "gui/window_intrigue.gui",
            "gui/window_council.gui",
            "gui/window_factions.gui",
            "gui/hud_notification_templates.gui",
            "gui/window_message_settings.gui",
            "gui/shared/event_windows.gui",
        ]:
            with self.subTest(template=key):
                file = self.game / key
                original = file.read_bytes()
                try:
                    file.write_text("changed")
                    with self.assertRaises(ValueError):
                        deploy.configure(self.profile, self.source, False)
                    self.assertFalse((self.profile / "dlc_load.json").exists())
                finally:
                    file.write_bytes(original)

    def make_install(self):
        deploy.configure(self.profile, self.source, False)
        for name in ("background.py", "native.py"):
            (self.base / name).write_text("previous version")
        (self.base / staging.SHEET).write_text('name = "envoy_write_letter"')
        (self.profile / "mod/living/gui/window_council.gui").unlink()

    def test_stage_defers_while_playing_and_keeps_runtime_files(self):
        self.make_install()
        (self.profile / "story.ck3").write_bytes(b"untouched")
        (self.profile / "audiences.sqlite3").write_bytes(b"untouched")
        for name in staging.RUNTIME:
            (self.base / name).write_text("in use")
        before = {p: p.read_bytes() for p in self.profile.rglob("*") if p.is_file()}
        changes = deploy.stage(self.base)
        self.assertEqual({p: p.read_bytes() for p in self.profile.rglob("*") if p.is_file()}, before)
        self.assertEqual((self.base / "native.py").read_text(), "previous version")
        self.assertNotIn("play/mod/living.mod", changes)
        self.assertIn(staging.SHEET, changes)
        self.assertFalse(staging.RUNTIME.intersection(changes))
        with self.assertRaises(ValueError):
            deploy.stage(self.base)
        staging.activate(self.base)
        staging.activate(self.base)
        self.assertFalse((self.base / staging.PENDING).exists())
        self.assertFalse((self.base / staging.SHEET).exists())
        self.assertIn("envoy_call", (self.profile / "mod/living/gui/window_council.gui").read_text())
        self.assertEqual(
            (self.base / "native.py").read_bytes(), (ROOT / "companion/native.py").read_bytes()
        )
        for path, original in before.items():
            if path != self.base / staging.SHEET:
                self.assertEqual(path.read_bytes(), original)
        self.assertEqual(deploy.stage(self.base), {})

    def test_damage_or_local_edits_block_the_whole_stage(self):
        self.make_install()
        deploy.stage(self.base)
        for path in (self.base / "native.py", self.base / staging.PENDING / "native.py"):
            original = path.read_bytes()
            path.write_text("local edit")
            with self.assertRaises(ValueError):
                staging.activate(self.base)
            self.assertTrue((self.base / staging.SHEET).exists())
            self.assertEqual(path.read_text(), "local edit")
            self.assertFalse((self.profile / "mod/living/gui/window_council.gui").exists())
            path.write_bytes(original)
        for name in (
            "play/run/queue.txt",
            "../native.py",
            "play/mod/living/../../prefs.txt",
            "play/save.ck3",
            *staging.RUNTIME,
        ):
            with self.assertRaises(ValueError):
                staging.target(self.base, name)

    def test_failed_install_restores_old_files_and_can_retry(self):
        self.make_install()
        deploy.stage(self.base)
        replace = staging.replace

        def fail_last(path, data):
            if path == self.base / staging.SHEET:
                raise OSError("file locked")
            replace(path, data)

        with patch.object(staging, "replace", side_effect=fail_last), self.assertRaises(OSError):
            staging.activate(self.base)
        self.assertEqual((self.base / "native.py").read_text(), "previous version")
        self.assertFalse((self.profile / "mod/living/gui/window_council.gui").exists())
        staging.activate(self.base)
        self.assertFalse((self.base / staging.PENDING).exists())

    def test_doctor_checks_templates_and_reports_failure(self):
        exe = self.game.parent / "binaries/ck3.exe"
        exe.parent.mkdir()
        exe.touch()
        with (
            patch.object(doctor, "GAME", self.game),
            patch.object(doctor.shutil, "which", return_value="/mock"),
            patch.object(doctor, "works", return_value=True),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(doctor.main(), 0)
            (self.game / "gui/shared/event_windows.gui").unlink()
            self.assertEqual(doctor.main(), 1)
            self.assertIn("FAIL CK3 templates", output.getvalue())
            self.assertFalse(self.profile.exists())

    def test_unavailable_program(self):
        for error in [FileNotFoundError(), subprocess.TimeoutExpired("test", 1)]:
            with patch.object(subprocess, "run", side_effect=error):
                self.assertFalse(doctor.works(["test"]))

    def test_codex_login_isolated_from_api_keys_and_tools(self):
        config = self.base / "config.toml"
        config.write_text("[mcp_servers.local]\n")
        with (
            patch.dict(
                os.environ, CODEX_HOME=str(self.base), OPENAI_API_KEY="dummy", CODEX_API_KEY="dummy"
            ),
            patch.object(os, "chdir"),
            patch.object(os, "execv") as launch,
        ):
            run_server()
            args = launch.call_args.args[1]
            self.assertEqual(
                args[:5], ["/usr/bin/codex", "app-server", "--stdio", "--forced-login-method", "chatgpt"]
            )
            for setting in (
                "mcp_servers.local.enabled=false",
                'sandbox_mode="read-only"',
                'web_search="disabled"',
            ):
                self.assertIn(setting, args)
            for key in ("CODEX_API_KEY", "OPENAI_API_KEY"):
                self.assertNotIn(key, os.environ)
            config.write_text('[mcp_servers."ambiguous.name"]\n')
            with self.assertRaises(ValueError):
                run_server()
            launch.assert_called_once()
