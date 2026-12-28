"""Deploy isolated CK3 profiles from WSL. Never write to the base game or default profile."""

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from companion.bargains import read_effect
from event_windows import install_events

ROOT = Path(__file__).resolve().parent
LAUNCHERS = {
    "codex": "Play Envoy",
    "claude": "Play Envoy - Claude",
    "claude-code": "Play Envoy - Claude Code",
}
GAME = Path(
    os.getenv("CK3_GAME", "/mnt/c/Program Files (x86)/Steam/steamapps/common/Crusader Kings III/game")
)


def windows_path(path):
    return subprocess.check_output(["wslpath", "-m", str(path)], text=True).strip()


def local_path(path):
    return Path(subprocess.check_output(["wslpath", "-u", path], text=True).strip())


def game_options(profile, lab):
    # CK3 can reload the streamed council GUI independently of developer mode.
    options = [f"-userdir={windows_path(profile)}/", "-filewatcher"]
    if lab:
        options.extend(
            ["-windowed", "-nosound", "-skip", "-bookmark=bm_1066_hastings", "-play=c_campulung"]
        )
    return options


def character_window(text):
    """Let the player write to the character on the sheet, including distant courtiers."""
    marker = 'name = "character_window"'
    if text.count(marker) != 1 or "envoy_write_letter" in text:
        raise ValueError("Unsupported character window. Check the installed CK3 version.")
    scope = "GuiScope.SetRoot( GetPlayer.MakeScope ).AddScope( 'envoy_addressee', CharacterWindow.GetCharacter.MakeScope ).End"
    gui = "GetScriptedGui('envoy_correspond')"
    button = f"""
    button_standard = {{
        name = "envoy_write_letter"
        parentanchor = top|right
        position = {{ 228 105 }}
        size = {{ 220 35 }}
        text = "envoy_write"
        tooltip = "envoy_audience_interaction_desc"
        visible = "[And(Not(GameHasMultiplePlayers), And(GetPlayer.IsLandedRuler, And(CharacterWindow.GetCharacter.IsAlive, Not(CharacterWindow.GetCharacter.IsPlayer))))]"
        enabled = "[{gui}.IsValid( {scope} )]"
        onclick = "[{gui}.Execute( {scope} )]"
    }}
"""
    return text.replace(marker, marker + button)


def intrigue_window(text):
    """Extend only the player's own cards and occupied agent slots in the installed UI."""
    toggle = 'name = "my_own_scheme_buttons"'
    grid = "addrow = 152"
    slot = "type widget_scheme_agent_slot_item = widget {"
    cell = "widget_scheme_agent_slot_item = {}"
    size = "size = { 96 150 }"
    if "envoy_gather_agents" in text or any(text.count(a) != 1 for a in (toggle, slot, grid, cell, size)):
        raise ValueError("Unsupported intrigue window. Check the installed CK3 version.")
    start = text.rfind("hbox = {", 0, text.index(toggle))
    if not 0 <= start < text.index(grid) < text.index(cell) < text.index(slot) < text.index(size):
        raise ValueError("Unexpected scheme card layout")
    if (
        'name = "my_own_scheme"' not in text[:start]
        or "SchemeAgentSlotItem.GetCharacter" not in text[text.index(slot) : text.index(size)]
    ):
        raise ValueError("Missing scheme or agent context")

    single = "And(Not(GameHasMultiplePlayers), GetPlayer.IsLandedRuler)"
    plot = (
        "GuiScope.SetRoot(GetPlayer.MakeScope).AddScope('envoy_plot', SchemeItem.GetScheme.MakeScope).End"
    )
    gather = "GetScriptedGui('envoy_gather_agents')"
    group = f"""button_standard = {{
        name = "envoy_talk_to_conspirators"
        size = {{ 490 38 }}
        margin_bottom = 5
        text = "envoy_agents_talk"
        tooltip = "envoy_agents_talk_tip"
        visible = "[{single}]"
        enabled = "[And(SchemeItem.HasAgents, {gather}.IsValid({plot}))]"
        onclick = "[GetVariableSystem.Set('own_scheme_expand','yes')]"
        onclick = "[{gather}.Execute({plot})]"
    }}
    """
    recipient = "GuiScope.SetRoot(GetPlayer.MakeScope).AddScope('envoy_addressee', SchemeAgentSlotItem.GetCharacter.MakeScope).End"
    write = "GetScriptedGui('envoy_correspond')"
    meet = "envoy_meet_interaction"
    controls = f"""widget = {{
    size = {{ 96 194 }}
    widget_scheme_agent_slot_item = {{}}

    widget = {{
        datacontext = "[SchemeAgentSlotItem.GetCharacter]"
        name = "envoy_agent_contacts"
        parentanchor = bottom|hcenter
        position = {{ 0 -3 }}
        size = {{ 86 38 }}
        visible = "[And({single}, SchemeAgentSlotItem.IsFilled)]"
        button_round = {{
            name = "envoy_agent_write"
            size = {{ 38 38 }}
            tooltip = "envoy_agent_letter_tip"
            enabled = "[And(SchemeAgentSlotItem.IsFilled, {write}.IsValid({recipient}))]"
            onclick = "[{write}.Execute({recipient})]"
            icon = {{
                parentanchor = center size = {{ 28 28 }} alwaystransparent = yes
                texture = "gfx/interface/icons/character_interactions/scroll_scales.dds"
            }}
        }}
        button_round = {{
            name = "envoy_agent_meet"
            parentanchor = right
            size = {{ 38 38 }}
            tooltip = "[Character.GetPlayerInteractionTooltip('{meet}')]"
            enabled = "[And(SchemeAgentSlotItem.IsFilled, Character.IsPlayerInteractionValid('{meet}'))]"
            onclick = "[Character.OpenPlayerInteraction('{meet}')]"
            icon = {{
                parentanchor = center size = {{ 28 28 }} alwaystransparent = yes
                texture = "gfx/interface/icons/character_interactions/council.dds"
            }}
        }}
    }}
    }}"""
    return (text[:start] + group + text[start:]).replace(grid, "addrow = 196").replace(cell, controls)


def war_window(text):
    """Gate the original send action, including its keyboard shortcut, in this window only."""
    text = text.replace("size = { 640 965 }", "size = { 640 780 }", 1)
    anchor = 'name = "send_button"'
    enabled = 'enabled = "[DeclareWarInteractionWindow.CanSend]"'
    if any(
        text.count(a) != 1
        for a in (anchor, 'onclick = "[DeclareWarInteractionWindow.Send]"', "name = _show")
    ):
        raise ValueError("Unsupported declaration window. Check the installed CK3 version.")
    start = text.rindex("button_standard_big = {", 0, text.index(anchor))
    if enabled not in text[start : text.index('onclick = "[DeclareWarInteractionWindow.Send]"')]:
        raise ValueError("Expected the native CK3 declaration checks")
    scope = "GuiScope.SetRoot( GetPlayer.MakeScope ).AddScope( 'envoy_enemy', DeclareWarInteractionWindow.GetDefenderCharacter.GetCharacter.MakeScope ).End"
    valid = f"GetScriptedGui('envoy_war_authorized').IsValid( {scope} )"
    gate = f"Or( Not( GetPlayer.IsLandedRuler ), And( And( GetVariableSystem.Exists('envoy_hearing'), {valid} ), EqualTo_string( GetVariableSystem.Get('envoy_cause'), DeclareWarInteractionWindow.GetSelectedCasusBelliItem.GetLabel ) ) )"
    ask = f"""button_standard_big = {{
                        name = "envoy_war_debate"
                        visible = "[Not( {gate} )]"
                        enabled = "[And( DeclareWarInteractionWindow.CanSend, Not( {gate} ) )]"
                        onclick = "[GetVariableSystem.Set('envoy_cause', DeclareWarInteractionWindow.GetSelectedCasusBelliItem.GetLabel)]"
                        onclick = "[GetScriptedGui('envoy_war_council').Execute( {scope} )]"
                        onclick = "[GetVariableSystem.Set('envoy_hearing', 'yes')]"
                        text = "envoy_war_council"
                        tooltip = "envoy_war_tip"
                        shortcut = confirm
                    }}
                    """
    original = text[start:].replace(
        enabled,
        f'visible = "[{gate}]"\n                        enabled = "[And( DeclareWarInteractionWindow.CanSend, {gate} )]"',
        1,
    )
    text = text[:start] + ask + original
    clear = "\"[GetVariableSystem.Clear('envoy_hearing')]\""
    text = text.replace("name = _show", "name = _show\n        on_start = " + clear, 1)
    return re.sub(
        r'(?m)^(\s*)onclick = "\[(CasusBelli(?:Title)?Item.OnClick|DeclareWarInteractionWindow.ToggleHookCheckbox)\]"',
        lambda m: m[0] + "\n" + m[1] + "onclick = " + clear,
        text,
    )


def deploy_strategy(mod):
    # Inject at exact named blocks in this installation, retaining vanilla scoring
    # and all blocking conditions. Abort on changed/ambiguous upstream anchors.
    def patch(relative, edits):
        text = (GAME / "common" / relative).read_text(encoding="utf-8-sig")
        for anchor, addition in edits.items():
            pattern = re.compile("^" + anchor, flags=re.MULTILINE)
            matches = list(pattern.finditer(text))
            if not matches:
                raise ValueError(f"Unsupported CK3 data: {relative}: {anchor}")
            text = pattern.sub(lambda m, patch=addition: m.group() + "\n" + patch + "\n", text)
        dest = mod / "common" / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8-sig")

    patch(
        "scripted_modifiers/00_building_modifiers.txt",
        {
            r"ai_economical_building_preference_modifier = \{": """
    modifier = {
        add = 22
        scope:holder = { has_variable = envoy_plan var:envoy_plan = 2 }
    }""",
            r"ai_military_context_modifier = \{": """
    modifier = {
        add = 15
        scope:holder = { has_variable = envoy_plan var:envoy_plan = 1 gold >= 50 }
    }
    modifier = {
        add = -12
        scope:holder = { has_variable = envoy_plan var:envoy_plan = 2 gold < 60 }
    }""",
            r"ai_control_baseline_building_modifier = \{": """
    modifier = {
        add = 14
        county.county_control_baseline < 50
        scope:holder = { has_variable = envoy_plan var:envoy_plan = 4 }
    }""",
        },
    )
    patch(
        "factions/00_factions.txt",
        {
            r"[ \t]+ai_(?:join|create)_score = \{": """
        modifier = { add = -35 has_variable = envoy_plan var:envoy_plan = 1 }
        modifier = { add = -18 has_variable = envoy_plan var:envoy_plan = 2 }
        modifier = { add = 25 has_variable = envoy_plan var:envoy_plan = 3 }
        modifier = { add = -60 has_variable = envoy_pledged liege ?= var:envoy_pledged }
        modifier = { add = 45 has_variable = envoy_conspirator liege ?= var:envoy_conspirator }
        """
        },
    )
    patch(
        "scripted_modifiers/00_marriage_scripted_modifiers.txt",
        {
            r"marriage_ai_accept_modifier = \{": """
    modifier = {
        scope:recipient = { has_variable = envoy_plan var:envoy_plan = 1 }
        scope:puppet_or_actor.current_military_strength > scope:recipient.current_military_strength
        scope:puppet_or_actor = scope:secondary_actor
        add = 12
        desc = envoy_defensive_match
    }
    """
        },
    )


def measure_font(home):
    """Measure the installed English/Russian typeface once. No fonts are copied."""
    try:
        from PIL import ImageFont
    except ImportError:
        return
    font = ImageFont.truetype(str(GAME / "fonts/Open_Sans/OpenSans-SemiBold.ttf"), 128)
    chars = map(chr, [*range(32, 384), *range(1024, 1328), *range(8192, 8304)])
    widths = {ch: round(font.getlength(ch) / 128, 4) for ch in chars if ch.isprintable()}
    (home / "advances.json").write_text(json.dumps(widths), encoding="utf-8")


def configure(profile, source, lab):
    profile.mkdir(parents=True, exist_ok=True)
    (profile / "run").mkdir(exist_ok=True)
    wide = lab and os.getenv("ENVOY_TEST_WIDE") == "1"
    enabled = []
    for mod_id, name in (("smarter", "Smarter Kingdoms"), ("living", "Living Characters")):
        mod = profile / "mod" / mod_id
        if mod_id == "living":
            (mod / "gui/event_window_widgets/envoy_speech.gui").unlink(missing_ok=True)
            (mod / "events/envoy.txt").unlink(missing_ok=True)
        for path in (ROOT / mod_id).rglob("*"):
            if path.is_file():
                dest = mod / path.relative_to(ROOT / mod_id)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(path.read_text(encoding="utf-8-sig"), encoding="utf-8-sig")
        desc = f'name="{name}"\nversion="0.16.0"\nsupported_version="1.21.*"\n'
        (mod / "descriptor.mod").write_text(desc)
        entry = f"mod/{mod_id}.mod"
        (profile / entry).write_text(desc + f'path="{windows_path(mod)}"\n')
        enabled.append(entry)
        if mod_id == "smarter":
            deploy_strategy(mod)
        else:
            (mod / "common/scripted_guis/envoy_visits.txt").unlink(missing_ok=True)
            install_events(GAME, mod)
            (mod / "common/scripted_effects/envoy_options.txt").write_text(
                read_effect(), encoding="utf-8-sig"
            )
            sheet = "gui/window_character.gui"
            (mod / sheet).write_text(
                character_window((GAME / sheet).read_text(encoding="utf-8-sig")), encoding="utf-8-sig"
            )
            intrigue = "gui/window_intrigue.gui"
            (mod / intrigue).write_text(
                intrigue_window((GAME / intrigue).read_text(encoding="utf-8-sig")), encoding="utf-8-sig"
            )
            war = "gui/interaction_declare_war.gui"
            (mod / war).write_text(
                war_window((GAME / war).read_text(encoding="utf-8-sig")), encoding="utf-8-sig"
            )
            traits = (GAME / "common/traits/00_traits.txt").read_text(encoding="utf-8-sig")
            checks = []
            for key, body in re.findall(r"^(\w+)\s*=\s*\{(.*?)^\}", traits, re.MULTILINE | re.DOTALL):
                if re.search(r"^\s*category\s*=\s*(personality|education)\b", body, re.MULTILINE):
                    checks.append(
                        f'    if = {{ limit = {{ has_trait = {key} }} debug_log = "ENVOY|TRAIT| $ROLE$ |{key}" }}'
                    )
            if not checks:
                raise ValueError("No CK3 personality traits found")
            (mod / "common/scripted_effects/envoy_traits.txt").write_text(
                "envoy_traits = {\n" + "\n".join(checks) + "\n}\n", encoding="utf-8-sig"
            )
    (profile / "dlc_load.json").write_text(json.dumps({"enabled_mods": enabled, "disabled_dlcs": []}))
    settings = profile / "pdx_settings.txt"
    if (lab or not settings.exists()) and (source / "pdx_settings.txt").exists():
        text = (source / "pdx_settings.txt").read_text(encoding="utf-8-sig")
        if lab:
            if os.getenv("ENVOY_TEST_ENGLISH") == "1":
                text = text.replace('value="l_russian"', 'value="l_english"')
            for key, value in {
                "display_mode": "windowed",
                "windowed_resolution": "5120x1440" if wide else "1440x810",
                "scale": "1.3" if wide else "0.9",
                "texture_quality": "low",
                "setting_framerate_cap": "30",
            }.items():
                text = re.sub(
                    f'("{re.escape(key)}"=\\{{[^}}]*?value=)"[^"]+"',
                    lambda m, setting=value: m[1] + f'"{setting}"',
                    text,
                )
            text = re.sub(r'("volume.vca:/Music"=\{[^}]*?value=)\S+', r"\g<1>0.000000", text)
            text = re.sub(r'("volume.bus:/"=\{[^}]*?value=)\S+', r"\g<1>0.000000", text)
        settings.write_text(text, encoding="utf-8", newline="\r\n")
    reply = profile / "run/envoy_reply.txt"
    (profile / "run/envoy_research.txt").write_text("save_scope_as = envoy_idle\n", encoding="utf-8-sig")
    (profile / "run/envoy_post.txt").write_text("save_scope_as = envoy_idle\n", encoding="utf-8-sig")
    inbox = profile / "run/envoy_inbox.txt"
    for index in range(8):
        (profile / "run" / f"envoy_answer_{index}.txt").write_text(
            "save_scope_as = envoy_idle\n", encoding="utf-8-sig"
        )
    inbox.write_text("save_scope_as = envoy_idle\n", encoding="utf-8-sig")
    reply.write_text('debug_log = "ENVOY|IDLE"\n', encoding="utf-8-sig")


def write_launchers(home, pythonw, exe, command):
    launchers = {
        "Council only": ["native.py"],
        "Envoy Launcher": ["background.py", "--launcher", exe, *command],
        "Play Envoy - Stories": ["background.py", "--stories", exe, *command],
    }
    for engine, title in LAUNCHERS.items():
        flags = [] if engine == "codex" else ["--engine", engine]
        launchers[title] = ["background.py", *flags, exe, *command]
    for title, files in launchers.items():
        line = subprocess.list2cmdline([windows_path(home / files[0]).replace("/", "\\"), *files[1:]])
        (home / (title + ".cmd")).write_text(f'@echo off\nstart "" "{pythonw}" {line}\n', newline="\r\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lab", action="store_true", help="Use the separate smoke-test profile")
    parser.add_argument("--start", action="store_true", help="Launch CK3 after deployment")
    parser.add_argument("--engine", choices=LAUNCHERS, default="codex", help="Engine for --start only")
    args = parser.parse_args()
    if args.engine != "codex" and not args.start:
        parser.error("--engine requires --start. All play launchers are installed by default.")
    user = local_path(
        subprocess.check_output(
            ["cmd.exe", "/d", "/c", "echo %USERPROFILE%"], cwd="/mnt/c", text=True
        ).strip()
    )
    home = user / "AppData/Local/CK3Envoy"
    profile = home / ("lab" if args.lab else "play")
    configure(profile, user / "Documents/Paradox Interactive/Crusader Kings III", args.lab)
    measure_font(home)
    for file in (ROOT / "companion").glob("*.*"):
        shutil.copy2(file, home / file.name)
    exe = windows_path(GAME.parent / "binaries/ck3.exe")
    command = game_options(profile, args.lab)
    if not args.lab:
        pythonw = windows_path(Path(shutil.which("pythonw.exe"))).replace("/", "\\")
        write_launchers(home, pythonw, exe, command)
    argv = subprocess.list2cmdline(command)
    print(profile, argv)
    if args.start:

        def quote_ps(value):
            return "'" + value.replace("'", "''") + "'"

        if args.lab:
            subprocess.run(
                [
                    "python.exe",
                    windows_path(home / "background.py"),
                    "--engine",
                    args.engine,
                    exe,
                    *command,
                ],
                check=True,
            )
            raise SystemExit(0)
        launcher = LAUNCHERS[args.engine] + ".cmd"
        launch = f"Start-Process -FilePath {quote_ps(windows_path(home / launcher))} -WindowStyle Hidden"
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", launch], check=True)
