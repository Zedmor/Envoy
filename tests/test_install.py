"""Build disposable profiles from tiny invented templates, without Windows or Steam."""

import contextlib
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
            "gui/window_character.gui": 'window = { name = "character_window" }',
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
        for name, body in files.items():
            p = self.game / name
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_text(body)
        self.enterContext(patch.object(deploy, "GAME", self.game))
        self.enterContext(patch.object(deploy, "windows_path", Path.as_posix))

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
        deploy.configure(p, self.source, False)
        self.assertEqual(save.read_bytes(), b"untouched")
        self.assertEqual(prefs.read_text(), "custom")
        self.assertEqual(
            json.loads((p / "dlc_load.json").read_text())["enabled_mods"],
            ["mod/smarter.mod", "mod/living.mod"],
        )
        mod = p / "mod/living"
        self.assertEqual(
            (mod / "gui/window_character.gui").read_text().count('name = "envoy_write_letter"'), 1
        )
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

    def test_missing_anchors_prevent_install(self):
        for key in [
            "common/traits/00_traits.txt",
            "common/factions/00_factions.txt",
            "gui/interaction_declare_war.gui",
            "gui/window_intrigue.gui",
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
