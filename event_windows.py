"""Apply small UI additions to the player's installed CK3 event templates at deploy time."""

from pathlib import Path

WINDOWS = ("character_event", "letter_event")
MAX_CHOICES = 8

# Bind only the labels that CK3 actually renders. Keep the engine's original
# option, shortcut and Select function untouched. Mark disabled replies separately.
BIND_OPTION = """
    state = {
        name = "envoy_reply_available"
        trigger_when = "[And(EventWindow.IsOnTop, EventOption.IsValid)]"
        on_start = "[GetVariableSystem.Set(Concatenate('envoy_opt_', IntToString(PdxGuiWidget.GetIndexInDataModel)), EventOption.GetText)]"
        duration = 0.05
        alpha = 1
    }
    state = {
        name = "envoy_reply_blocked"
        trigger_when = "[And(EventWindow.IsOnTop, Not(EventOption.IsValid))]"
        on_start = "[GetVariableSystem.Set(Concatenate('envoy_opt_', IntToString(PdxGuiWidget.GetIndexInDataModel)), '-')]"
        duration = 0.05
        alpha = 1
    }
"""


# Observe only committed selections from an explicitly consulted event. The game
# supplies the numeric row index. No label or generated text is a console input.
SELECT = 'onclick = "[EventOption.Select]"'
NOTICE = """onclick = "[ExecuteConsoleCommand(Select_CString(And(GetVariableSystem.Exists('envoy_consulted'),And(EventOption.IsValid,GetVariableSystem.HasValue(Concatenate('envoy_opt_', IntToString(PdxGuiWidget.GetIndexInDataModel)), EventOption.GetText))),Concatenate(Concatenate('run envoy_answer_',IntToString(PdxGuiWidget.GetIndexInDataModel)),'.txt'),''))]"
        onclick = "[GetVariableSystem.Clear('envoy_consulted')]"
        """


def keep_letter():
    """Archiving is opt-in, even on a letter with only one acknowledgement."""
    sender = "EventWindowData.GetPortraitCharacter('sender')"
    scope = f"GuiScope.SetRoot(GetPlayer.MakeScope).AddScope('envoy_addressee',{sender}.MakeScope).End"
    valid = f"GetScriptedGui('envoy_keep_letter').IsValid({scope})"
    visible = f"And(EventWindowData.ShouldShowPortraitInfo('sender'),And({sender}.IsValid,{valid}))"
    visible = f"And(And(EventWindow.IsOnTop,Not(GameHasMultiplePlayers)),{visible})"
    visible = f"And({visible},Not(GetVariableSystem.Exists('envoy_panel')))"
    # Stacked letters can reuse a description. Never show a different
    # correspondent's letter as already kept.
    writer = "GetPlayer.MakeScope.Var('envoy_kept_writer')"
    kept = f"And({writer}.IsSet,EqualTo_uint32({writer}.Char.GetID,{sender}.GetID))"
    for key, value in (("text", "Description"), ("opening", "Opening"), ("signature", "Signature")):
        kept = f"And(GetVariableSystem.HasValue('envoy_kept_{key}',EventWindowData.Get{value}),{kept})"
    return f"""
    button_standard = {{
        name = "envoy_keep_letter"
        parentanchor = top|right
        position = {{ -252 -43 }}
        size = {{ 230 38 }}
        raw_text = "[Select_CString({kept},Localize('envoy_letter_kept'),Localize('envoy_keep_letter'))]"
        tooltip = "envoy_keep_letter_tip"
        visible = "[{visible}]"
        visible_at_creation = no
        enabled = "[Not({kept})]"
        onclick = "[GetVariableSystem.Set('envoy_kept_opening',EventWindowData.GetOpening)]"
        onclick = "[GetVariableSystem.Set('envoy_kept_signature',EventWindowData.GetSignature)]"
        onclick = "[GetVariableSystem.Set('envoy_kept_text',EventWindowData.GetDescription)]"
        onclick = "[GetScriptedGui('envoy_keep_letter').Execute({scope})]"
    }}
"""


def event_types(shared):
    """Isolate the three stock controls used by our two windows. Do not override shared types."""

    def extract(marker, end):
        if shared.count(marker) != 1:
            raise ValueError(f"Unsupported event control {marker}")
        start = shared.index(marker)
        part = shared[start : shared.index(end, start) + len(end)]
        if part.count(SELECT) != 1:
            raise ValueError(f"Unexpected selection handlers in {marker}")
        return part.replace(SELECT, NOTICE + SELECT)

    button = extract("type button_eventoption = button_event_standard", "\n\t}")
    shortcut = extract("type button_event_shortcut = button {", "\n\t}")
    preview = extract("template Event_Window_Debug_OptionTooltips", "\n}")
    return rename_controls("types Events {\n" + shortcut + "\n" + button + "\n}\n" + preview + "\n")


def rename_controls(text):
    return (
        text.replace("button_eventoption =", "button_envoy_option =")
        .replace("button_event_shortcut =", "button_envoy_shortcut =")
        .replace("Event_Window_Debug_OptionTooltips", "Envoy_Debug_OptionTooltips")
    )


def patch_event(text, name):
    if name not in WINDOWS:
        raise ValueError("Unsupported event window")
    if name == "letter_event":
        anchor = 'name = "event_option_button"'
        heading = (
            "Concatenate(Concatenate(EventWindowData.GetOpening, '   —   '), EventWindowData.GetSignature)"
        )
    else:
        anchor = "button_eventoption = {}"
        heading = "EventWindowData.GetTitle"
    for marker in (anchor, "name = _hide", 'datacontext = "[EventWindow.AccessEventWindowData]"'):
        if text.count(marker) != 1:
            raise ValueError(f"Unexpected CK3 template in {name} at {marker}")
    if "envoy_consult" in text:
        raise ValueError("Already patched")
    if name == "letter_event" and SELECT in text:
        if text.count(SELECT) != 1:
            raise ValueError("Unexpected letter selection handlers")
        text = text.replace(SELECT, NOTICE + SELECT)
    binding = anchor + BIND_OPTION if name == "letter_event" else anchor[:-1] + BIND_OPTION + "    }"
    text = text.replace(
        "name = _hide",
        """name = _hide
        on_start = "[GetVariableSystem.Clear('envoy_consulted')]"
        on_start = "[GetVariableSystem.Clear('envoy_consulting')]" """,
    )
    if name == "letter_event":
        clears = "".join(
            f'''\n        on_start = "[GetVariableSystem.Clear('envoy_kept_{field}')]"'''
            for field in ("opening", "signature", "text")
        )
        text = text.replace("name = _hide", "name = _hide" + clears)
    end = text.index("\n}\n")
    size = "GetDataModelSize(EventWindowData.GetOptions)"
    visible = "And(EventWindow.IsOnTop, And(GetPlayer.IsLandedRuler, Not(GameHasMultiplePlayers)))"
    visible = f"And({visible},And(GreaterThan_int32({size}, '(int32)1'),LessThanOrEqualTo_int32({size}, '(int32){MAX_CHOICES}')))"
    visible = f"And({visible},And(Not(GetVariableSystem.Exists('envoy_panel')), Not(GetPlayer.MakeScope.Var('envoy_petition_open').IsSet)))"
    widget = f"""
    button_standard = {{
        name = "envoy_consult"
        parentanchor = top|right
        position = {{ -12 -43 }}
        size = {{ 230 38 }}
        text = "envoy_consult"
        tooltip = "envoy_consult_tip"
        visible = "[{visible}]"
        visible_at_creation = no
        onclick = "[GetVariableSystem.Set('envoy_consulted', 'yes')]"
        onclick = "[GetVariableSystem.Set('envoy_subject', {heading})]"
        onclick = "[GetVariableSystem.Set('envoy_account', EventWindowData.GetDescription)]"
        onclick = "[GetVariableSystem.Set('envoy_count', IntToString({size}))]"
        onclick = "[GetVariableSystem.Set('envoy_consulting', Concatenate('after_', GetVariableSystem.Get('envoy_last_case')))]"
        onclick = "[GetScriptedGui('envoy_consult').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )]"
    }}
"""
    if name == "letter_event":
        widget += keep_letter()
    # Resolve the outer window before adding the nested button template.
    return rename_controls((text[:end] + widget + text[end:]).replace(anchor, binding))


def install_events(game: Path, mod: Path):
    shared = (game / "gui/shared/event_windows.gui").read_text(encoding="utf-8-sig")
    (mod / "gui").mkdir(parents=True, exist_ok=True)
    (mod / "gui/envoy_event_types.gui").write_text(event_types(shared), encoding="utf-8-sig")
    for name in WINDOWS:
        rel = Path("gui/event_windows") / (name + ".gui")
        script = patch_event((game / rel).read_text(encoding="utf-8-sig"), name)
        (mod / rel).parent.mkdir(parents=True, exist_ok=True)
        (mod / rel).write_text(script, encoding="utf-8-sig")
