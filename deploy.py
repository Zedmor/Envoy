"""Deploy isolated CK3 profiles from WSL. Never write to the base game or default profile."""

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from companion import realm, staging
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
    if os.name == "nt":
        return Path(path).as_posix()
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


VERSION = "0.20.3"
SINGLE = "And(Not(GameHasMultiplePlayers), GetPlayer.IsLandedRuler)"
MAIL_FLAG = "PlayerMessageItem.GetType.HasFlag('envoy_mail')"
VISIT_FLAG = "PlayerMessageItem.GetType.HasFlag('envoy_invitation')"


def invitation_hit_area():
    """Only a current visitor's banner can accept their request."""
    scope = (
        "GuiScope.SetRoot(GetPlayer.MakeScope)"
        ".AddScope('envoy_inviter',PlayerMessageItem.GetLeftCharacter.MakeScope).End"
    )
    # Another request cannot arrive within 120 days. Prevent an old banner
    # from opening a later visit even if the same person asks again.
    age = "Subtract_int32(GetCurrentDate.GetDateAsTotalDays,PlayerMessageItem.GetDate.GetDateAsTotalDays)"
    current = f"And(Not(IsDateBefore(GetCurrentDate,PlayerMessageItem.GetDate)),LessThan_int32({age},'(int32)30'))"
    valid = f"GetScriptedGui('envoy_meet_inviter').IsValid({scope})"
    return f"""button = {{
        name = "envoy_invitation_toast"
        visible = "[And({VISIT_FLAG},And({SINGLE},PlayerMessageItem.GetLeftCharacter.IsValid))]"
        enabled = "[And({current},And(Not(GetVariableSystem.Exists('envoy_consulting')),{valid}))]"
        size = {{ 100% 100% }}
        button_ignore = none
        tooltip = "envoy_meet_inviter_tip"
        onmousehierarchyenter = "[ToastMessageHandler.StartDelayingMessage]"
        onmousehierarchyleave = "[ToastMessageHandler.StopDelayingMessage]"
        onclick = "[GetScriptedGui('envoy_meet_inviter').Execute({scope})]"
        onclick = "[ToastMessageHandler.DismissMessage]"
        onrightclick = "[ToastMessageHandler.DismissMessage]"
    }}
    """


def mail_hit_area(surface):
    """An invisible button over a letter, beneath the stock dismiss/settings controls."""
    scope = (
        "GuiScope.SetRoot(GetPlayer.MakeScope)"
        ".AddScope('envoy_addressee',PlayerMessageItem.GetLeftCharacter.MakeScope).End"
    )
    extra = {
        "toast": """onmousehierarchyenter = "[ToastMessageHandler.StartDelayingMessage]"
            onmousehierarchyleave = "[ToastMessageHandler.StopDelayingMessage]"
            onclick = "[ToastMessageHandler.DismissMessage]"
            onrightclick = "[ToastMessageHandler.DismissMessage]" """,
        "header": 'maximumsize = { 384 32 } onrightclick = "[FeedMessageItem.MarkToDelete]"',
        "body": 'onrightclick = "[FeedMessageItem.MarkToDelete]"',
        "history": 'maximumsize = { 501 214 } onclick = "[MessageSettingsWindow.CloseWithConfirmation]"',
    }[surface]
    return f"""button = {{
        name = "envoy_mail_{surface}"
        visible = "[And({MAIL_FLAG},And({SINGLE},PlayerMessageItem.GetLeftCharacter.IsValid))]"
        size = {{ 100% 100% }}
        button_ignore = none
        tooltip = "envoy_open_correspondence"
        onclick = "[GetVariableSystem.Set('envoy_letter_key',PlayerMessageItem.GetDescription)]"
        onclick = "[GetScriptedGui('envoy_follow_mail').Execute({scope})]"
        onclick = "[CloseGameView('character')]"
        onclick = "[CloseGameView('character_finder')]"
        {extra}
    }}
    """


def add_mail_click(text, anchor, surface):
    """Append to one widget without copying a game layout into the repository."""
    hits = list(re.finditer(anchor, text))
    if len(hits) != 1 or "envoy_mail_" + surface in text:
        raise ValueError(f"Unsupported CK3 mail layout for {surface}")
    start = hits[0].end()
    depth = 1
    for token in re.finditer(r'"(?:\\.|[^"\\])*"|#[^\n]*|[{}]', text[start:]):
        depth += {"{": 1, "}": -1}.get(token.group(), 0)
        if not depth:
            end = start + token.start()
            return text[:end] + mail_hit_area(surface) + text[end:]
    raise ValueError(f"Unclosed CK3 mail layout for {surface}")


def notifications_window(text):
    default = "Not( PlayerMessageItem.GetType.HasFlags )"
    dismiss = r'\bflowcontainer\s*=\s*\{\s*name\s*=\s*"button_dismiss_all_toasts"'
    anchors = list(re.finditer(dismiss, text))
    if text.count(default) != 1 or len(anchors) != 1 or "envoy_mail_toast" in text:
        raise ValueError("Unsupported CK3 toast layout")
    # Keep the original toast animations, portraits and close controls.
    pos = anchors[0].start()
    text = text[:pos] + mail_hit_area("toast") + invitation_hit_area() + text[pos:]
    text = text.replace(default, f"Or({default},Or({MAIL_FLAG},{VISIT_FLAG}))")
    text = add_mail_click(
        text,
        r'\bbutton\s*=\s*\{\s*name\s*=\s*"header"(?=[^{}]*\{[^{}]*\}[^{}]*FeedMessageItem\.Expand)',
        "header",
    )
    return add_mail_click(text, r'\bwidget\s*=\s*\{\s*name\s*=\s*"message_feed_text_area"', "body")


def message_history(text):
    return add_mail_click(
        text, r"\btype\s+widget_message_settings_log_history_item\s*=\s*widget\s*\{", "history"
    )


def council_window(text):
    """Keep the two audiences on their own F4 tabs, away from diarchy."""
    header = "header_pattern = {"
    title = 'text = "COUNCIL_WINDOW_TITLE"'
    card = "type widget_councillor_item = widget {"
    portrait = 'name = "councillor_portrait"'
    controls = 'block "replace_councillor"'
    anchors = (
        'name = "council_window"',
        header,
        title,
        'onclick = "[CouncilWindow.Close]"',
        card,
        portrait,
        controls,
    )
    if "envoy_call" in text or any(text.count(a) != 1 for a in anchors):
        raise ValueError("Unsupported council window. Check the installed CK3 version.")
    if (
        list(map(text.index, anchors)) != sorted(map(text.index, anchors))
        or text[text.index(header) : text.index(title)].count('blockoverride "header_text"') != 1
    ):
        raise ValueError("Unexpected council header")
    scope = "GuiScope.SetRoot(GetPlayer.MakeScope).End"
    show = f"And({SINGLE},Not(GetVariableSystem.Exists('diarchy_tab')))"
    attend = "GetScriptedGui('envoy_attend_sitting')"
    buttons = f"""button_standard = {{
        name = "envoy_open"
        parentanchor = left|vcenter
        position = {{ 12 0 }} size = {{ 164 36 }}
        visible = "[And({show},CouncilWindow.IsPlayerCouncilShown)]"
        enabled = "[Not(GetVariableSystem.Exists('envoy_consulting'))]"
        text = "envoy_request"
        tooltip = "envoy_request_desc"
        onclick = "[CloseGameView('character')]"
        onclick = "[GetScriptedGui('envoy_call').Execute({scope})]"
        onclick = "[CouncilWindow.Close]"
    }}
    button_standard = {{
        name = "envoy_join_liege"
        parentanchor = left|vcenter
        position = {{ 12 0 }} size = {{ 164 36 }}
        visible = "[And(And({show},CouncilWindow.IsLiegeCouncilShown),{attend}.IsValid({scope}))]"
        enabled = "[Not(GetVariableSystem.Exists('envoy_consulting'))]"
        text = "envoy_summons_button"
        tooltip = "envoy_summons_attend"
        onclick = "[{attend}.Execute({scope})]"
        onclick = "[CouncilWindow.Close]"
    }}
    """
    member = "GuiScope.SetRoot(GetPlayer.MakeScope).AddScope('envoy_member',ActiveCouncilTask.GetCouncillor.MakeScope).End"
    present = f"GetScriptedGui('envoy_can_sit').IsValid({member})"
    near = f"GetScriptedGui('envoy_is_nearby').IsValid({member})"
    badge = f"""text_single = {{
        name = "envoy_absent_seat"
        position = {{ 9 49 }} size = {{ 111 24 }}
        visible = "[And(And({show},CouncilWindow.IsPlayerCouncilShown),And(ActiveCouncilTask.GetCouncillor.IsValid,Not({present})))]"
        text = "[SelectLocalization({near},'envoy_seat_busy','envoy_seat_away')]"
        tooltip = "envoy_seat_hint"
        align = center fontsize = 15 autoresize = no
        background = {{ using = Background_Area_Dark }}
    }}"""
    # Append above the portrait layer after the tasks, outside their layout.
    following = "type flowcontainer_council_position_tasks = flowcontainer {"
    if (
        text.count(following) != 1
        or 'datacontext = "[ActiveCouncilTask.GetCouncillor]"'
        not in text[text.index(portrait) : text.index(controls)]
    ):
        raise ValueError("Unsupported council card.")
    end = text.rfind("}", text.index(controls), text.index(following))
    if end < 0:
        raise ValueError("Missing council card boundary.")
    return (text[:end] + badge + "\n" + text[end:]).replace(header, header + "\n" + buttons)


def contact_buttons(role, character, present, placement, side=38):
    """Use the pictured character for both the draft and CK3's invitation dialog."""
    recipient = (
        f"GuiScope.SetRoot(GetPlayer.MakeScope).AddScope('envoy_addressee', {character}.MakeScope).End"
    )
    write = "GetScriptedGui('envoy_correspond')"
    meet = "envoy_meet_interaction"
    available = f"And({present},And(Character.IsAlive,Not(Character.IsPlayer)))"
    tip = "envoy_agent_letter_tip" if role == "agent" else "envoy_faction_letter_tip"
    return f"""widget = {{
        datacontext = "[{character}]"
        name = "envoy_{role}_contacts"
        {placement}
        size = {{ {side * 2 + 6} {side} }}
        visible = "[And({SINGLE},{available})]"
        button_round = {{
            name = "envoy_{role}_write"
            size = {{ {side} {side} }}
            tooltip = "{tip}"
            enabled = "[And({present}, {write}.IsValid({recipient}))]"
            onclick = "[{write}.Execute({recipient})]"
            icon = {{
                parentanchor = center size = {{ {side - 10} {side - 10} }} alwaystransparent = yes
                texture = "gfx/interface/icons/character_interactions/scroll_scales.dds"
            }}
        }}
        button_round = {{
            name = "envoy_{role}_meet"
            parentanchor = right
            size = {{ {side} {side} }}
            tooltip = "[Character.GetPlayerInteractionTooltip('{meet}')]"
            enabled = "[And({present}, Character.IsPlayerInteractionValid('{meet}'))]"
            onclick = "[Character.OpenPlayerInteraction('{meet}')]"
            icon = {{
                parentanchor = center size = {{ {side - 10} {side - 10} }} alwaystransparent = yes
                texture = "gfx/interface/icons/character_interactions/council.dds"
            }}
        }}
    }}"""


def factions_window(text):
    """Add private contacts to the pictured claimant or leader and expanded members."""
    heading = 'text = "[Faction.GetSpecialCharacterTitle]"'
    grid = 'name = "character_member_grid"'
    member = 'datacontext = "[FactionCharacterMember.GetMember]"'
    county = 'name = "title_member_grid"'
    anchors = (
        'datacontext = "[FactionItem.GetFaction]"',
        'datacontext = "[Faction.GetSpecialCharacterOrLeader]"',
        heading,
        'name = "faction_members"',
        grid,
        member,
        county,
    )
    if "envoy_faction_" in text or any(text.count(a) != 1 for a in anchors):
        raise ValueError("Unsupported factions window. Check the installed CK3 version.")
    row = "addrow = 90"
    cells = text[text.index(grid) : text.index(county)]
    if (
        list(map(text.index, anchors)) != sorted(map(text.index, anchors))
        or cells.count(row) != 1
        or "FactionItem.GetCharacterMembers" not in cells
        or "addcolumn = 80" not in cells
    ):
        raise ValueError("Unexpected faction member grid")
    match = re.match(r"\s*}\s*(?=expand = \{\})", text[text.index(heading) + len(heading) :])
    if not match:
        raise ValueError("Unexpected faction portrait layout")
    lead = contact_buttons(
        "faction_lead",
        "Faction.GetSpecialCharacterOrLeader",
        "Faction.HasSpecialCharacterOrLeader",
        "margin_top = 8 margin_bottom = 6",
    )
    actions = contact_buttons(
        "faction_member",
        "FactionCharacterMember.GetMember",
        "FactionItem.HasCharacterMembers",
        "position = { 3 88 }",
        34,
    )
    cells = cells.replace(row, "addrow = 128").replace(member, member + "\n" + actions)
    before = text[: text.index(grid)].replace(heading + match[0], heading + match[0] + lead + "\n")
    return before + cells + text[text.index(county) :]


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
        visible = "[{SINGLE}]"
        enabled = "[And(SchemeItem.HasAgents, {gather}.IsValid({plot}))]"
        onclick = "[GetVariableSystem.Set('own_scheme_expand','yes')]"
        onclick = "[{gather}.Execute({plot})]"
    }}
    """
    buttons = contact_buttons(
        "agent",
        "SchemeAgentSlotItem.GetCharacter",
        "SchemeAgentSlotItem.IsFilled",
        "parentanchor = bottom|hcenter position = { 0 -3 }",
    )
    controls = f"""widget = {{
        size = {{ 96 194 }}
        widget_scheme_agent_slot_item = {{}}
        {buttons}
    }}"""
    return (text[:start] + group + text[start:]).replace(grid, "addrow = 196").replace(cell, controls)


# Inputs are local CK3 widget anchors, the original action, the matter, and the
# current on-screen label. The game retains every native cost and consent check.
ASSEMBLIES = {
    "window_change_law": (
        'name ="close_button"',
        "LawChangeWindow.GetSelectedLaw.Enact",
        "law",
        "LawChangeWindow.GetSelectedLaw.GetLaw.GetNameNoTooltip",
    ),
    "window_succession_designate_heir": (
        'name = "close_window_button"',
        "DesignateHeirWindow.Designate",
        "heir",
        "",
    ),
    "interaction_grant_titles": (
        'name = "send_offer_button"',
        "GrantTitlesInteractionWindow.Send",
        "grant",
        "GrantTitlesInteractionWindow.GetGrantTitleDescription",
    ),
    "interaction_revoke_title": (
        'name = "send_offer_button"',
        "RevokeTitlesInteractionWindow.Send",
        "revoke",
        "RevokeTitlesInteractionWindow.GetRevokeTitleDescription",
    ),
    "window_decisions_detail": (
        "# default step",
        "DecisionDetailView.Confirm",
        "decision",
        "DecisionDetailView.GetTitle",
    ),
}


def assembly_window(text, name):
    marker, action, kind, value = ASSEMBLIES[name]
    if text.count(marker) != 1 or text.count(f"[{action}]") != 1 or 'name = "envoy_assembly"' in text:
        raise ValueError(f"Unsupported council consultation in {name}")
    start = text.index(marker)
    if kind != "decision":
        start = text.rindex("button_", 0, start)
    topic = value or "Localize('envoy_succession_question')"
    ask = f"""button_standard = {{
        name = "envoy_assembly"
        size = {{ 190 38 }}
        visible = "[GetPlayer.IsLandedRuler]"
        text = "envoy_great"
        tooltip = "envoy_great_tip"
        onclick = "[GetVariableSystem.Set('envoy_agenda', {topic})]"
        onclick = "[GetScriptedGui('envoy_assembly').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )]"
    }}
    """
    if kind in ("grant", "revoke"):
        end = text.index("}", text.index(f"[{action}]", start)) + 1
        original = text[start:end]
        if "size = { 400 42 }" not in original or original.count("{") != original.count("}"):
            raise ValueError("Unexpected title action")
        original = original.replace("400 42", "250 42")
        return text[:start] + "hbox = { spacing = 8 " + ask + original + " }" + text[end:]
    return text[:start] + ask + text[start:]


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
    # Copy the same two prospective sides that power CK3's strength comparison.
    # Keep these apart from the rulers' own armies and never treat aid as pledged.
    comparison = "DeclareWarInteractionWindow.GetMilitaryStrengthInfo"
    military = {
        "attacking_allies": f"{comparison}.GetViewerAlliesCount",
        "defending_allies": f"{comparison}.GetTargetAlliesCount",
    }
    for currency in ("gold", "prestige", "piety", "renown", "influence"):
        military[f"cost_{currency}"] = (
            f"FixedPointToInt(DeclareWarInteractionWindow.GetSpecificCost('{currency}'))"
        )
    for side in ("Attacker", "Defender"):
        party = f"DeclareWarInteractionWindow.Get{side}Character"
        for key, field in (
            ("soldiers", "GetCurrentNumberOfSoldiers"),
            ("levies", "GetCurrentNumberOfLevies"),
            ("unraised", "GetUnraisedNumberOfSoldiers"),
            ("quality", "CalcQualityLevel"),
        ):
            military[f"{side.lower()}_{key}"] = f"{party}.GetComposition.{field}"
    strength = "\n                        ".join(
        f'''onclick = "[GetVariableSystem.Set('envoy_{field}',IntToString({expression}))]"'''
        for field, expression in military.items()
    )
    gate = f"Or( Not( GetPlayer.IsLandedRuler ), And( And( GetVariableSystem.Exists('envoy_hearing'), {valid} ), EqualTo_string( GetVariableSystem.Get('envoy_cause'), DeclareWarInteractionWindow.GetSelectedCasusBelliItem.GetLabel ) ) )"
    ask = f"""button_standard_big = {{
                        name = "envoy_war_debate"
                        visible = "[Not( {gate} )]"
                        enabled = "[And( DeclareWarInteractionWindow.CanSend, Not( {gate} ) )]"
                        onclick = "[GetVariableSystem.Set('envoy_cause', DeclareWarInteractionWindow.GetSelectedCasusBelliItem.GetLabel)]"
                        {strength}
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

        font = ImageFont.truetype(str(GAME / "fonts/Open_Sans/OpenSans-SemiBold.ttf"), 128)
    except (ImportError, OSError):
        # The chat renderer also supports estimated widths when the font is unavailable.
        return
    chars = map(chr, [*range(32, 384), *range(1024, 1328), *range(8192, 8304)])
    widths = {ch: round(font.getlength(ch) / 128, 4) for ch in chars if ch.isprintable()}
    (home / "advances.json").write_text(json.dumps(widths), encoding="utf-8")


def obsolete_sheet(path):
    return path.is_file() and 'name = "envoy_write_letter"' in path.read_text(encoding="utf-8-sig")


def configure(profile, source, lab, *, installed_path=None):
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
        desc = f'name="{name}"\nversion="{VERSION}"\nsupported_version="1.21.*"\n'
        (mod / "descriptor.mod").write_text(desc)
        entry = f"mod/{mod_id}.mod"
        installed = (installed_path or profile) / "mod" / mod_id
        (profile / entry).write_text(desc + f'path="{windows_path(installed)}"\n', encoding="utf-8")
        enabled.append(entry)
        if mod_id == "smarter":
            deploy_strategy(mod)
        else:
            (mod / "common/scripted_guis/envoy_visits.txt").unlink(missing_ok=True)
            install_events(GAME, mod)
            (mod / "common/on_action/envoy_wars.txt").write_text(realm.war_hooks(), encoding="utf-8-sig")
            (mod / "common/scripted_effects/envoy_options.txt").write_text(
                read_effect(GAME), encoding="utf-8-sig"
            )
            sheet = mod / "gui/window_character.gui"
            if obsolete_sheet(sheet):
                sheet.unlink()
            for name, build in (
                ("hud_notification_templates", notifications_window),
                ("window_message_settings", message_history),
                ("window_council", council_window),
                ("window_factions", factions_window),
                ("window_intrigue", intrigue_window),
                ("interaction_declare_war", war_window),
            ):
                path = f"gui/{name}.gui"
                (mod / path).write_text(
                    build((GAME / path).read_text(encoding="utf-8-sig")), encoding="utf-8-sig"
                )
            for name in ASSEMBLIES:
                path = f"gui/{name}.gui"
                (mod / path).write_text(
                    assembly_window((GAME / path).read_text(encoding="utf-8-sig"), name),
                    encoding="utf-8-sig",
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


def stage(home):
    """Build privately and publish one update for the next regular play launch."""
    if not (home / "play/mod/living/descriptor.mod").is_file() or not (home / "background.py").is_file():
        raise ValueError("Install Envoy before staging an update.")
    pending = home / staging.PENDING
    if pending.exists():
        raise ValueError("An update is already staged. Start Envoy or reinstall between sessions.")
    changes = {}
    with tempfile.TemporaryDirectory(dir=home) as temp:
        build = Path(temp)
        configure(build / "play", build, False, installed_path=home / "play")
        bundle = build / "bundle"
        bundle.mkdir()
        sources = {
            p.relative_to(build).as_posix(): p for p in (build / "play/mod").rglob("*") if p.is_file()
        }
        sources.update({p.name: p for p in (ROOT / "companion").glob("*.py")})
        for name, source in sources.items():
            if name in staging.RUNTIME or name in staging.BOOTSTRAP:
                continue
            current = staging.read(staging.target(home, name))
            data = source.read_bytes()
            if current != data:
                dest = bundle / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                changes[name] = (staging.digest(current), staging.digest(data))
        sheet = home / staging.SHEET
        if obsolete_sheet(sheet):
            changes[staging.SHEET] = (staging.digest(sheet.read_bytes()), None)
        (bundle / "changes.json").write_text(json.dumps(changes, indent=2))
        # The current process already loaded the launcher. Its child only imports
        # the companion, which remains untouched until the next play mutex holder.
        for name in staging.BOOTSTRAP:
            data = sources[name].read_bytes()
            if staging.read(home / name) != data:
                staging.replace(home / name, data)
        if changes:
            bundle.rename(pending)
    return changes


def write_launchers(home, pythonw, exe, command, *, installed_home=None):
    launchers = {
        "Council only": ["native.py"],
        "Envoy Launcher": ["background.py", "--launcher", exe, *command],
        "Play Envoy - Stories": ["background.py", "--stories", exe, *command],
    }
    for engine, title in LAUNCHERS.items():
        flags = [] if engine == "codex" else ["--engine", engine]
        launchers[title] = ["background.py", *flags, exe, *command]
    for title, files in launchers.items():
        line = subprocess.list2cmdline(
            [windows_path((installed_home or home) / files[0]).replace("/", "\\"), *files[1:]]
        )
        command_line = f'start "" "{pythonw}" {line}'.replace("%", "%%")
        (home / (title + ".cmd")).write_text(
            f"@echo off\nchcp 65001 >nul\n{command_line}\n", encoding="utf-8", newline="\r\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--lab", action="store_true", help="Use the separate smoke-test profile")
    parser.add_argument("--start", action="store_true", help="Launch CK3 after deployment")
    parser.add_argument("--stage", action="store_true", help="Apply an update at the next play launch")
    parser.add_argument("--engine", choices=LAUNCHERS, default="codex", help="Engine for --start only")
    args = parser.parse_args()
    if args.stage and (args.lab or args.start):
        parser.error("--stage is for a future play session. Omit --lab and --start.")
    if args.engine != "codex" and not args.start:
        parser.error("--engine requires --start. All play launchers are installed by default.")
    user = local_path(
        subprocess.check_output(
            ["cmd.exe", "/d", "/c", "echo %USERPROFILE%"], cwd="/mnt/c", text=True
        ).strip()
    )
    home = user / "AppData/Local/CK3Envoy"
    if args.stage:
        print(f"Staged {len(stage(home))} changes for the next play launch.")
        raise SystemExit(0)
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
        pending = home / staging.PENDING
        if (pending / "changes.json").is_file():
            shutil.rmtree(pending)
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
