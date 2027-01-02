"""CK3 owns every visible widget. The hidden process relays authenticated game actions."""

import argparse
import ctypes
import json
import re
import secrets
import time
import tkinter as tk
import traceback
from dataclasses import dataclass
from pathlib import Path

import delegation
import diplomacy
import estates
import incoming
import intrigue
import obligations
import separate_peace
import sittings
from annotations import ICON, MARKUP, Names, decorate, directory
from annotations import TERMS as RESOURCE_WORDS
from app import Council
from bargains import DUTIES, FORMS, WORKS, choices
from bridge import ALL_ROLES, COUNCIL, RULERS, TERMS, WAR_GUESTS, write_run
from chamber import MANNERS, MEASURES, TRAITS
from confidences import INTERACTIONS, LEVERAGE, QUESTIONS, caution, confidants
from courier import Post
from deliberation import Hearing
from hints import HINTS
from politics import POLICIES, SPECIAL, blocs, disposition, dossier, majority
from research import TOPICS, Enquiries
from rulings import forecast
from stream import ENGINE_LABELS, ENGINES

HOME = Path(__file__).resolve().parent


# The only executable strings in the panel are authored here. Character names,
# messages and replies may only appear in sanitised raw_text properties.
def literal(value):
    s = " ".join(str(value).split())
    return re.sub(r"[^\w .,!?:;…—–−+/%()«»’\'‑·→↔“”№&=‹›-]", " ", s).strip()


metrics = HOME / "advances.json"
ADVANCES = json.loads(metrics.read_text(encoding="utf-8")) if metrics.exists() else {}


def measure(s, size):
    extra = 0
    if "#" in s or "@" in s:
        s = MARKUP.sub("", s)
        extra = len(ICON.findall(s)) * size * 1.25
        s = ICON.sub("", s)
    return extra + size * sum(
        ADVANCES.get(ch, 0.35 if ch == " " else 1 if ch.isupper() or ord(ch) > 1327 else 0.72) for ch in s
    )


def fitted(s, width, size, minimum):
    # Reserve room for pixel rounding, bold faces and UI scaling.
    full = literal(s)
    width = max(1, width * 0.94)
    while size > minimum and measure(full, size) > width:
        size -= 1
    if measure(full, size) <= width:
        return full, size
    lo, hi = 0, len(full)
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if measure(full[:mid] + "…", size) <= width:
            lo = mid
        else:
            hi = mid
    return full[:lo].rstrip() + "…", size


def label(
    x,
    y,
    w,
    s,
    style="high",
    size=16,
    height=23,
    align="left",
    tip=None,
    *,
    names=None,
    resources=False,
    prefix=None,
    flavor=False,
    passive=False,
    tooltip_key=None,
):
    plain = literal(s)
    rich = decorate(plain, names, resources, prefix)
    allowance = len(ICON.findall(rich)) * (size * 1.35 + 2)
    shown, size = fitted(plain, w - 3 - allowance, size, 12)
    rich = decorate(shown, names, resources, prefix)
    full = literal(tip or s)
    helptext = (
        f'raw_tooltip = "{full}"'
        if tip or full != shown
        else ("" if "#" in rich else "alwaystransparent = yes")
    )
    if tooltip_key:
        helptext = f'tooltip = "{tooltip_key}"'
    if passive:
        helptext = "alwaystransparent = yes"
    return f"""text_single = {{
        {"using = Font_Type_Flavor" if flavor else ""}
        position = {{ {x} {y} }} size = {{ {w} {height} }}
        autoresize = no align = {align} fontsize = {size} fontsize_min = 11
        {helptext} raw_text = "#{style} {rich}#!"
    }}\n"""


def plate(x, y, w, h, skin="Dark"):
    return f"""widget = {{
        position = {{ {x} {y} }} size = {{ {w} {h} }}
        alwaystransparent = yes background = {{ using = Background_Area_{skin} }}
    }}\n"""


def lines(s, width=674, size=16, *, resources=False):
    # Split even unbroken names. Preserve every character across transcript pages.
    rest = literal(s)
    icons = {m.start() for m in RESOURCE_WORDS.finditer(rest)} if resources else set()
    offset = 0
    rows = []
    while rest:
        taken = 0
        used = 0
        for ch in rest:
            if offset + taken in icons:
                used += size * 1.8 + 2
            used += measure(ch, size)
            if used > width * 0.92:
                break
            taken += 1
        if taken < len(rest):
            sep = rest.rfind(" ", 0, taken + 1)
            if sep > 0:
                taken = sep
        n = max(1, taken)
        rows.append(rest[:n].rstrip())
        remainder = rest[n:].lstrip()
        offset += len(rest) - len(remainder)
        rest = remainder
    return rows or [""]


def ribbon(x, y, w, h):
    return f"""widget = {{
        position = {{ {x} {y} }} size = {{ {w} {h} }} alwaystransparent = yes
        background = {{ using = Background_Header }}
        background = {{ using = Background_Header_Pattern }}
    }}"""


def glyph(x, y, size, key):
    return f"""icon_flat_standard_gold = {{ position = {{ {x} {y} }} size = {{ {size} {size} }}
        texture = "gfx/interface/icons/flat_icons/{key}.dds"
        alwaystransparent = yes }}"""


def backdrop(x, y, w, h, art, alpha=0.85):
    return f"""icon = {{
        position = {{ {x} {y} }} size = {{ {w} {h} }}
        texture = "gfx/interface/illustrations/event_scenes/{art}.dds"
        alpha = {alpha} alwaystransparent = yes
        modify_texture = {{
            texture = "gfx/interface/component_masks/mask_fade_vertical.dds"
            blend_mode = alphamultiply
        }}
    }}"""


def face(role, cid, x, y, side, *, passive=False):
    # A past office is not an identity. Recheck the live character before
    # drawing a portrait, including during an asynchronous seat change.
    if type(cid) is not int or not 0 < cid < 2**32:
        return ""
    if role == "player":
        character = "GetPlayer"
    elif role in (
        *ALL_ROLES,
        *WAR_GUESTS,
        *sittings.BENCH,
        "previous",
        "older",
        *intrigue.NETWORK,
        *intrigue.AGENT_LINKS,
    ):
        character = f"GetPlayer.MakeScope.Var('envoy_{role}').Char"
    else:
        return ""
    return f"""widget = {{
        name = "envoy_likeness_{role}_{cid}"
        position = {{ {x} {y} }} size = {{ {side} {side} }}
        datacontext = "[{character}]"
        visible = "[And(Character.IsValid,EqualTo_uint32(Character.GetID,'(uint32){cid}'))]"
        alwaystransparent = {"yes" if passive else "no"}
        background = {{ using = Background_Area_Solid }}
        portrait_button = {{
            parentanchor = bottom|hcenter
            size = {{ {side} {round(side * 1.21)} }}
            using = portrait_base
            portrait_texture = "[Character.GetPortrait('environment_head','camera_head','idle',PdxGetWidgetScreenSize(PdxGuiWidget.Self))]"
            mask = "gfx/portraits/portrait_mask_head_small.dds"
            alwaystransparent = {"yes" if passive else "no"}
        }}
        widget_portrait_frame = {{ alwaystransparent = yes }}
    }}"""


@dataclass(frozen=True)
class Speech:
    role: str
    name: str
    office: str
    text: str
    tint: str = "medium"


def note(row, style="high"):
    return (style, row)


def colour(v):
    return {"aye": "P", "nay": "N", "abstain": "weak", "unbound": "weak"}.get(v, "high")


def paginate(rows, capacity=13):
    pages = []
    while rows:
        end = min(capacity, len(rows))
        if end < len(rows):
            # Keep a heading and the first line of the speech on the same page.
            while end > 1 and rows[end - 1][0] != "high":
                end -= 1
        pages.append(rows[:end])
        rows = rows[end:]
    return pages or [[]]


def transcript(a, history, width, size):
    def wrap(text):
        return lines(text, width, size, resources=True)

    c = a.court
    rows = []
    for e in history:
        turn = []
        if "ruling" in e:
            for heading, value, style in [
                ("", e["subject"], "bold"),
                (a.tr("Your answer", "Ваш ответ"), e["ruling"], "high"),
                (a.tr("Heeded", "Выслушаны"), ", ".join(e["heeded"]), "P"),
                (a.tr("Overruled", "Не поддержаны"), ", ".join(e["overruled"]), "N"),
                (
                    a.tr("Common cause", "Объединились"),
                    "   /   ".join(" + ".join(pair) for pair in e["alliances"]),
                    "N",
                ),
            ]:
                if value:
                    turn.extend(
                        note(x, style) for x in wrap((heading + "   ·   " if heading else "") + value)
                    )
        if "matter" in e:
            turn.extend(note(x, "bold") for x in wrap(e["matter"]["title"]))
            for k, reply in e["matter"]["replies"].items():
                turn.extend(note(x) for x in wrap(k + ". " + reply))
        if "confidence" in e:
            title = a.tr("In confidence about ", "По секрету о персонаже ") + e["confidence"]["subject"]
            if e["confidence"]["disclosed"]:
                title += (
                    "  ·  "
                    + a.tr("Disclosed", "Сообщено")
                    + " — "
                    + ", ".join(
                        a.tr(*LEVERAGE[k][:2]) for k in e["confidence"]["disclosed"] if k in LEVERAGE
                    )
                )
            turn.extend(note(part, "weak") for part in wrap(title))
        if e.get("initiated") and e.get("topic") in incoming.TOPICS:
            turn.append(note(a.tr(*incoming.TOPICS[e["topic"]][:2]), "bold"))
        if e.get("ruler"):
            if position := e.get("queued"):
                turn.append(note(a.tr(f"Queued · {position}", f"В очереди · {position}"), "weak"))
            if e.get("sent"):
                turn.append(note(a.tr("Sent ", "Отправлено ") + e["sent"], "weak"))
            turn.append(Speech("player", c.player, a.tr(*MANNERS[e.get("approach", "speak")]), e["ruler"]))
        if "measure" in e:
            turn.append(note(a.tr(*MEASURES[e["measure"]]) + " · " + a.tally(e["votes"]), "bold"))
        for speaker in e.get("voices", []):
            r = speaker["role"]
            vote = e.get("votes", {}).get(r)
            office = a.role(r)
            if e.get("positions", {}).get(r) in sittings.POLICIES:
                office += " · " + sittings.POLICIES[e["positions"][r]][a.ru]
            if vote:
                office += "  ·  " + a.vote_name(vote)
            if r in e.get("advice", {}):
                office += "  ·  " + preference(a, e["advice"][r])
            turn.append(
                Speech(r, speaker["name"], office, speaker["speech"], colour(vote) if vote else "medium")
            )
        if "inclination" in e:
            turn.append(
                note(
                    a.tr("Indication only", "Предварительно")
                    + "   ·   "
                    + a.tr(*MEASURES[e["proposal"]])
                    + "   ·   "
                    + a.vote_name(e["inclination"]),
                    colour(e["inclination"]),
                )
            )
        if "commitment" in e:
            turn.append(
                note(
                    a.tr("Private answer", "Личный ответ") + "    ·    " + a.vote_name(e["commitment"]),
                    colour(e["commitment"]),
                )
            )
        if "sealed" in e:
            title = a.tr(*e["agreement"]) if "agreement" in e else a.tr(*MEASURES[e["sealed"]])
            status = (
                a.tr("Order confirmed", "Поручение принято")
                if e.get("assignment")
                else a.tr("Sealed", "Скреплено печатью")
            )
            terms = (status, title, e.get("district"), e.get("partner"))
            turn.extend(note(part, "P") for part in wrap(" · ".join(filter(None, terms))))
        if e.get("_receipts"):
            changes = "  ·  ".join(f"{a.role(r)} {change:+}" for r, change in e["_receipts"].items())
            turn.extend(note(part, "effects") for part in lines(changes, width - 44, 15))
        if turn:
            rows.append((e["date"], turn, Names(e["_roster"]) if "_roster" in e else None))
    return rows


def chamber_size(profile):
    """Use CK3 logical pixels so windowed and scaled displays both fit."""
    settings = (profile / "pdx_settings.txt").read_text(encoding="utf-8-sig")

    def value(key):
        found = re.search(r'"' + key + r'"\s*=\s*\{[^}]*?\bvalue\s*=\s*"([^"]+)"', settings)
        return found[1] if found else ""

    mode = "windowed" if value("display_mode") == "windowed" else "fullscreen"
    try:
        scale = float(value("scale") or 1)
        width, height = map(int, value(mode + "_resolution").split("x"))
        return max(1220, min(1700, int(width / scale) - 64)), max(710, min(952, int(height / scale) - 60))
    except (ValueError, ZeroDivisionError):
        return 1220, 710


class Panel:
    def __init__(self, a):
        self.a = a
        self.c = a.court
        self.names = Names(directory(self.c))
        self.w, self.h = a.dimensions
        self.cx, self.cw = 262, self.w - 532
        self.tr = a.tr
        self.rev = secrets.token_hex(6)
        self.parts = []
        self.actions = {}
        self.deal = None
        self.busy = bool(a.task or a.order or a.pending or a.confirming)
        if getattr(a, "advice", None) and a.advice.job:
            self.busy = True
        self.add = self.parts.append

    def button(
        self,
        x,
        y,
        w,
        title,
        action=None,
        h=34,
        selected=False,
        raw=None,
        wrap=False,
        hint=None,
        card=None,
        symbol=None,
        list_row=False,
    ):
        if action and not self.busy and (not self.a.seal or action in ("confirm", "cancel")):
            key = f"e{self.rev}_{action}"
            self.actions[key] = action
            calls = [
                f"GetVariableSystem.Set('envoy_cmd','{key}')",
                "GetScriptedGui('envoy_native').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )",
            ]
        else:
            calls = raw or []
        fn = "\n".join(f'onclick = "[{s}]"' for s in calls)
        full = literal(title)
        if action and action.startswith("room_") and action[5:] in self.c.people:
            title = full.split(" (", 1)[0].split(" of ", 1)[0]
        shown, _ = fitted(title, w - 20, 16, 12)
        rows = []
        if wrap and measure(full, 16) > w - 28:
            rows = lines(full, w - 18, 14)
            shown = ""
        detail = self.consequence(hint or action)
        if not calls:
            detail = (detail + " " + self.tr(*HINTS["busy" if self.busy else "unavailable"])).strip()
        explanation = full + (" — " + detail if detail else "")
        if card:
            explanation = card + " — " + detail
            shown = ""
        tip = f'raw_tooltip = "{decorate(literal(explanation), resources=True)}"'
        shown = decorate(shown, resources="tyranny" in shown or "тирани" in shown)
        kind = "button_list" if list_row else "button_standard"
        if symbol:
            shown = ""
        markup = f'''{kind} = {{
            position = {{ {x} {y} }} size = {{ {w} {h} }}
            raw_text = "{shown}" {tip}
            enabled = {"yes" if calls else "no"} down = {"yes" if selected else "no"}
            {fn}
        }}\n'''
        if card:
            return markup
        self.add(markup)
        if symbol:
            self.add(glyph(x + 10, y + (h - 23) // 2, 23, symbol))
            self.add(label(x + 43, y, w - 51, full, "clickable" if calls else "weak", 16, h, passive=True))
        if rows:
            for i, row in enumerate(rows[:2]):
                if i == 1 and len(rows) > 2:
                    row += "…"
                self.add(
                    label(
                        x + 8,
                        y + (12 if len(rows) == 1 else 3 + i * 18),
                        w - 16,
                        row,
                        "high",
                        14,
                        18,
                        "center",
                        passive=True,
                    )
                )

    def consequence(self, action):
        t = self.tr
        if action and action.startswith("order_"):
            return t(*HINTS["orders"])
        if action and action.startswith("cast_"):
            choice = action[5:]
            hint = t(*HINTS["room_sitting"])
            if choice == "abstain":
                return t(
                    "The other voices decide. No opinion change for abstaining.",
                    "Решат остальные. Воздержание не изменит мнения о вас.",
                )
            if choice in sittings.POLICIES:
                return sittings.POLICIES[choice][2 + self.a.ru] + ". " + hint
        if action == "decline" and delegation.assignment(self.deal):
            return t(
                "Remove this proposal from chat and Assignments. The current duty and treasury stay unchanged.",
                "Убрать предложение из беседы и поручений. Текущее задание и казна не изменятся.",
            )
        if action == "approve" and (item := self.deal):
            return item.detail(self.a.ru) + " " + t(*HINTS[action])
        if action and action.startswith("act_"):
            return t(*HINTS["dealings"])
        if action in HINTS:
            return t(*HINTS[action])
        if action and action.startswith("consult_"):
            r = action[8:]
            detail = t(*HINTS["confidants"])
            if r in self.c.people and caution(self.c, r):
                detail += t(
                    " This person has reason to resent or distrust you.",
                    " У этого человека есть основания для обиды или недоверия.",
                )
            return detail
        if action and action.startswith("ask_") and action[4:] in QUESTIONS and self.a.inquiry:
            return t(*QUESTIONS[action[4:]][2:]).format(name=self.c.people[self.a.inquiry]["name"]) + t(
                " Sends now. Only your adviser reacts.",
                " Отправить сразу. Отреагирует только ваш советник.",
            )
        if action and action.startswith("room_"):
            return t(*HINTS["recent"]) + t(
                " A message can change opinion by 1–2 for one year.",
                " Письмо может изменить мнение на 1–2 на год.",
            )
        if action and action.startswith("propose_"):
            role = action[8:]
            impact = self.a.describe(self.c.terms[role]) if role in self.c.terms else t(*HINTS[role])
            return (
                t(
                    "Put this on the agenda. If approved and enacted, ",
                    "Внести на обсуждение. При принятии решения — ",
                )
                + impact
            )
        if action in ("withdraw", "cancel"):
            return t(
                "No agreement, payment or new opinion change. Earlier reactions to your words remain.",
                "Без договора, платы и новых изменений мнения. Реакция на ваши прежние слова сохранится.",
            )
        if action == "prepare":
            return t(
                "Inspect the terms. Nothing is signed yet.", "Проверьте условия. Договор ещё не заключён."
            )
        if action == "confirm" and self.a.seal:
            terms = self.a.describe(self.c.terms[self.a.seal[1]])
            impact = t(
                "For 1 year, supporters gain 2 opinion and dissenters lose 3. Abstainers are unaffected.",
                "На год сторонники получат +2 к мнению, противники −3. У воздержавшихся мнение не изменится.",
            )
            if not majority(self.a.ballot["votes"]):
                impact += t(
                    " Overruling costs 5 base tyranny.",
                    " Вопреки решению совета вы получите 5 базовой тирании.",
                )
            return terms + " " + impact
        if action == "enact" and self.a.ballot["measure"] == "redress":
            return t(
                "Spend 50 prestige. Supporters leave the opposition, gain 5 opinion for 1 year, 3 trust and 1 respect, and lose up to 8 grievance and 2 fear. Dissenters are unchanged.",
                "Потратьте 50 престижа. Сторонники покинут оппозицию. Мнение +5 на год, доверие +3, уважение +1, обида до −8, страх до −2. У противников ничего не меняется.",
            )
        if action == "enact":
            return t(*HINTS[self.a.ballot["measure"]])
        return ""

    def engine_label(self, x, y, width):
        title = ENGINE_LABELS[self.a.engine]
        if self.a.engine == "claude-code":
            tip = self.tr(
                "Claude Code in Ubuntu sends dialogue and relevant history to Anthropic. Your Claude plan and usage settings apply.",
                "Claude Code в Ubuntu передаёт диалоги и связанную историю в Anthropic. Действуют лимиты и настройки вашего тарифа Claude.",
            )
        elif self.a.engine == "claude":
            tip = self.tr(
                "This session uses the Anthropic API. Dialogue and relevant history go to Claude. API usage is billed separately.",
                "Сеанс использует API Anthropic. Диалоги и связанные с ними воспоминания передаются Claude. За запросы взимается отдельная плата.",
            )
        else:
            tip = self.tr(
                "This session uses Codex. Dialogue and relevant history use your ChatGPT allowance.",
                "Сеанс использует Codex. Диалоги и связанные с ними воспоминания расходуют лимит ChatGPT.",
            )
        self.add(label(x, y, width, title, "weak", 14, 19, tip=tip))

    def header(self):
        c, t = self.c, self.tr
        self.add(ribbon(1, 0, self.w - 2, 58))
        self.add("""coa_title_tiny = { position = { 17 22 }
            datacontext = "[GetPlayer.GetPrimaryTitle]" }""")
        self.add(label(65, 6, self.w // 2 - 275, c.player, "high", 18, 25, names=self.names))
        self.add(label(65, 30, self.w // 2 - 275, c.date, "weak", 15, 21))
        self.add(
            label(
                self.w // 2 - 198,
                7,
                396,
                t("Envoy", "Посланник"),
                "high",
                27,
                42,
                "center",
                flavor=True,
                tooltip_key="game_concept_envoy_guide_desc",
            )
        )
        self.add(
            label(
                self.w - 441,
                10,
                376,
                f"{c.gold:g} "
                + t("gold", "золота")
                + f"  ({c.income - c.expenses:+.2f})    ·    {c.strength} "
                + t("troops", "воинов"),
                "high",
                17,
                35,
                "right",
                tip=t(
                    "Treasury, monthly income after expenses and army strength at the last council report. The top bar can show a different estimate while paused.",
                    "Казна, доход за вычетом расходов за месяц и численность войска по последнему отчёту совета. На паузе оценка на верхней панели может отличаться.",
                ),
                resources=True,
            )
        )
        self.add(f"""button_close = {{
            name = "envoy_close"
            position = {{ {self.w - 48} 11 }} size = {{ 34 34 }}
            raw_tooltip = "{literal(t(*HINTS["hide_meeting" if self.a.room == "meeting" else "close"]))}"
            onclick = "[{self.close_calls()[0]}]"
            onclick = "[{self.close_calls()[1]}]"
        }}""")

    def close_calls(self):
        return [
            "GetVariableSystem.Clear('envoy_panel')",
            f"GetVariableSystem.Set('envoy_dismiss','{self.c.ticket}')",
        ]

    def end_meeting(self):
        c, t = self.c, self.tr
        tip = t(*HINTS["end_meeting"])
        enabled, calls = "no", ""
        if self.busy or self.a.seal or self.a.hearing:
            tip += " " + t(*HINTS["busy"])
        elif c.members("meeting"):
            guest = c.people["visitor"]["id"]
            scope = "GuiScope.SetRoot(GetPlayer.MakeScope).End"
            end = "GetScriptedGui('envoy_end_meeting')"
            current = f"EqualTo_CFixedPoint(GetPlayer.MakeScope.Var('envoy_ticket').GetValue,'(CFixedPoint){c.ticket}')"
            same = f"EqualTo_uint32(GetPlayer.MakeScope.Var('envoy_meeting_guest').Char.GetID,'(uint32){guest}')"
            enabled = f'"[And({current},And({end}.IsValid({scope}),{same}))]"'
            calls = "\n".join(
                f'onclick = "[{call}]"' for call in [f"{end}.Execute({scope})", *self.close_calls()]
            )
        self.add(f"""button_standard = {{
            name = "envoy_end_meeting"
            position = {{ {self.cx + self.cw - 208} 68 }} size = {{ 194 33 }}
            raw_text = "{t("End meeting", "Завершить встречу")}"
            raw_tooltip = "{literal(tip)}"
            enabled = {enabled}
            {calls}
        }}""")

    def scroll(self, name, x, y, w, h, cards):
        self.add(f"""scrollarea = {{
            name = "{name}"
            position = {{ {x} {y} }} size = {{ {w} {h} }}
            scrollbarpolicy_horizontal = always_off
            scrollbar_vertical = {{ using = Scrollbar_Vertical }}
            scrollwidget = {{
                vbox = {{
                    spacing = 2
                    {"".join(cards)}
                    expand = {{ layoutpolicy_vertical = growing }}
                }}
            }}
        }}""")

    def assignment_card(self, item, width):
        """Keep one actionable proposal at the latest edge of the conversation."""
        t = self.tr
        name = self.c.people[item.role]["name"]
        title = t("Proposed by ", "Предлагает ") + name + " · " + self.a.role(item.role)
        if item.deferred:
            effect = t(
                "No gold reserved. Starts once the funds and site are available.",
                "Без резерва. Стройка начнётся, когда хватит золота и место будет свободно.",
            )
        elif item.code in WORKS:
            effect = t(
                "Pay once if construction starts. Completion takes time.",
                "Разовая оплата при начале стройки. Завершение займёт время.",
            )
        else:
            effect = t(
                "Changes this duty once. Progress on the old task may be lost.",
                "Разовая смена задания. Прогресс прежнего задания может быть потерян.",
            )
        detail = item.detail(self.a.ru)
        text_width = width - 216
        terms = lines(detail, text_width, 16, resources=True)
        notes = lines(effect, text_width, 14, resources=True)
        height = max(96, 37 + 21 * len(terms) + 19 * len(notes))
        offset = height + 6
        self.add(f"""widget = {{
            name = "envoy_assignment_card"
            position = {{ {self.cx + 18} {self.h - 206 - height} }} size = {{ {width} {height} }}
            background = {{ using = Background_Area_Light }}
        """)
        self.add(face(item.role, item.person, 10, (height - 46) // 2, 46))
        self.add(label(67, 4, text_width, title, "bold", 16, 23, tip=title, names=self.names))
        y = 28
        for line in terms:
            self.add(label(67, y, text_width, line, "high", 16, 21, tip=detail, resources=True))
            y += 21
        for line in notes:
            self.add(label(67, y, text_width, line, "weak", 14, 19, tip=effect, resources=True))
            y += 19
        self.button(width - 139, height // 2 - 36, 128, t("Approve", "Одобрить"), "approve")
        self.button(width - 139, height // 2 + 2, 128, t("Dismiss", "Снять"), "decline")
        self.add("}")
        return offset

    def record(self):
        a, t, c = self.a, self.tr, self.c
        public = a.room == "council"
        meeting = a.room == "meeting"
        great = a.room == "great" or (public and c.major(a.motion or (a.ballot or {}).get("measure")))
        guests = c.great_guests() if great else []
        heading = (
            t("Liege’s council", "Совет сюзерена") + " · " + c.people["liege"]["name"]
            if a.room == "sitting"
            else t("Conspirators", "Заговорщики") + " · " + c.plot[1]
            if meeting and c.plot
            else t("Meeting", "Встреча")
            if meeting
            else t("Great Council", "Большой совет")
            if great
            else t("Small Council", "Малый совет")
            if public
            else c.people[a.room]["name"]
        )
        self.add(plate(self.cx, 62, self.cw, self.h - 257))
        self.add(ribbon(self.cx, 62, self.cw, 45))
        self.add(
            glyph(
                self.cx + 14,
                72,
                26,
                "council" if public else "character_interactions" if meeting else "history",
            )
        )
        self.add(
            label(
                self.cx + 48,
                68,
                self.cw - (411 if meeting else 270),
                heading,
                "bold",
                21,
                34,
                flavor=True,
                names=self.names,
                tip=t(*HINTS["messages"]) if public else None,
            )
        )
        if a.room == "sitting":
            who = t("Your seat · ", "Ваша роль · ") + a.role(c.sitting["office"])
            hint = "room_sitting"
        elif meeting:
            n = len(c.members(a.room))
            who = t("In private", "Наедине") if n == 1 else t(f"{n} listeners", f"Слушателей — {n}")
            hint = "conspirators" if c.plot else "attend"
        elif a.room == "great":
            who = t(f"Present · {len(c.members('great'))}", f"Присутствуют · {len(c.members('great'))}")
            hint = "room_great"
        elif public:
            seats = len(c.members("council"))
            if guests:
                who = t(f"Votes {seats} · Guests {len(guests)}", f"Голосов {seats} · Гостей {len(guests)}")
                hint = "war_guests"
            else:
                who = t(f"Present · {seats}", f"Присутствуют · {seats}")
                hint = "room_council"
        elif a.soliciting or a.sounding or a.inquiry:
            who = t("In confidence", "Наедине")
            hint = "solicit" if a.soliciting else "confidants" if a.inquiry else "leaning"
        else:
            who, hint = t("Private letter", "Личное письмо"), "recent"
        if meeting:
            self.end_meeting()
            self.add(
                label(self.cx + self.cw - 352, 71, 133, who, "high", 15, 29, "right", tip=t(*HINTS[hint]))
            )
        else:
            self.add(
                label(self.cx + self.cw - 216, 71, 198, who, "high", 15, 29, "right", tip=t(*HINTS[hint]))
            )
        width = self.cw - 62
        body = 18 if self.w >= 1440 else 17
        # Wrap only the visible page, especially while streaming a long debate.
        pending = a.post.pending(c, a.room)
        # Deep links may point beyond the most recent 80 turns. Fetch the
        # relevant slice without increasing the amount of history sent to AI.
        skip = 0 if a.task else max(0, a.turn - len(pending))
        history = a.db.history(c, a.room, offset=skip) + pending
        count = len(history) + skip
        start = 0 if a.task else min(max(0, a.turn), max(0, count - 1))
        a.turn = start
        end = count - start
        entries = transcript(a, history[max(0, end - (11 if a.task else 12)) : end], width - 12, body)
        reserved = 0
        if delegation.assignment(self.deal) and not (
            start > len(pending) or a.browsing or a.task or a.attached or a.sidebar == "confidants"
        ):
            reserved = self.assignment_card(self.deal, width)
        height = self.h - 320 - reserved
        if a.task:
            rows = []
            if not a.task[4]:
                rows.append(Speech("player", c.player, t(*MANNERS[a.approach]), a.task[3]))
            for role, speech in a.partial:
                rows.append(Speech(role, c.people[role]["name"], a.role(role), speech))
            if not a.partial:
                rows.append(note(t("Awaiting a reply…", "Ждём ответа…"), "weak"))
            entries.append((c.date, rows, self.names))
        if not entries:
            self.welcome(*self.opening(), height, body)
            return
        # The chronicle is already chronological, even for same-day entries.
        cards = []
        pending_height = 0
        reply_height = 0
        for index, (day, items, names) in enumerate(entries):
            live = bool(a.task and index == len(entries) - 1)
            tag = t("Speaking…", "Идёт беседа") if live else day
            group = self.exchange_cards(
                items, names or self.names, tag, width, body, height if live else None, reserved=reserved
            )
            cards.extend(group)
            if index >= len(entries) - len(pending):
                pending_height += sum(h + 2 for h, _ in group)
            elif index == len(entries) - len(pending) - 1 and a.room in c.people and not a.task:
                # Count the actual reply and reaction, including long, wrapped speeches.
                last = next((i for i in reversed(range(len(items))) if isinstance(items[i], Speech)), None)
                if last is not None:
                    reply = self.exchange_cards(items[last:], names or self.names, day, width, body, None)
                    reply_height = sum(h + 2 for h, _ in reply) - 2
        total = sum(h + 2 for h, _ in cards) - 2
        # Reading history frees the proposal's space. Keep Latest available
        # even when the transcript now fits without scrolling.
        more = (count > 12 or start > 0 or total > height or a.browsing) and not a.task
        viewport = height - (36 if more else 0)
        pinned = total > viewport and not (a.browsing or a.task)
        # Keep the unread marker if pending letters hide the last response.
        if (
            a.room in c.people
            and not (start or self.busy or a.browsing)
            and 0 < reply_height <= viewport - pending_height
        ):
            seq = a.post.latest_unread(c, c.people[a.room]["id"])
            if seq is not None:
                key = f"e{self.rev}_read_{seq}"
                self.actions[key] = f"read_{seq}"
                self.add(f"""widget = {{ state = {{
                    name = "envoy_read_receipt"
                    trigger_when = "[{self.visible}]"
                    on_start = "[GetVariableSystem.Set('envoy_cmd','{key}')]"
                    on_start = "[GetScriptedGui('envoy_native').Execute(GuiScope.SetRoot(GetPlayer.MakeScope).End)]"
                    duration = 0.05
                    alpha = 1
                }} }}""")
        if a.task:
            # A reload can reset the scroll thumb on every token. Pin the
            # preview to the bottom, keeping as much preceding dialogue as fits.
            while len(cards) > 1 and total > viewport:
                total -= cards.pop(0)[0] + 2
        if pinned:
            # CK3 resets the scroll thumb while measuring the children. Place
            # the bottom edge of the last card explicitly, including on reopen.
            y = viewport
            visible_cards = []
            for h, card in reversed(cards):
                if h > y:
                    # Never show an orphaned line or a cropped speaker name.
                    break
                y -= h
                visible_cards.append(card.replace("widget = {", f"widget = {{ position = {{ 0 {y} }}", 1))
                if y <= 0:
                    break
                y -= 2
            self.add(f"""widget = {{
                name = "envoy_messages_tail"
                position = {{ {self.cx + 18} 114 }} size = {{ {self.cw - 30} {viewport} }}
                scissor = yes
                {"".join(reversed(visible_cards))}
            }}""")
        else:
            self.scroll(
                "envoy_messages",
                self.cx + 18,
                114 + max(0, viewport - total),
                self.cw - 30,
                min(total, viewport),
                [card for _, card in cards],
            )
        if more:
            y = self.h - 235 - reserved
            self.button(
                self.cx + 16,
                y,
                156,
                t("Read history", "Вся беседа") if pinned else t("Older", "Ранее"),
                "scrollback" if pinned else "earlier" if start + 12 < count else None,
                30,
                hint="scrollback" if pinned else "earlier",
            )
            self.button(
                self.cx + 180,
                y,
                154,
                t("Newer letters", "Новые письма"),
                "later" if start else None,
                30,
                hint="later",
            )
            self.button(
                self.cx + 343,
                y,
                149,
                t("Latest", "К последним"),
                "latest" if start or a.browsing else None,
                30,
                hint="latest",
            )

    def opening(self):
        a, c, t = self.a, self.c, self.tr
        if a.room == "council":
            if not c.members("council"):
                return t("Empty seats", "В зале никого нет"), t(
                    "Your councillors must be here and available. Select a name to write privately.",
                    "Советники должны быть рядом и свободны. Выберите имя, чтобы написать письмо.",
                )
            return t("What shall we discuss?", "Что будем обсуждать?"), t(
                "Tell your council what is at stake. Try “How can we raise rents and still keep ten gold in reserve?”",
                "Объясните, что для вас важно. Например, «Как поднять доход и сохранить десять золотых в запасе?»",
            )
        if a.room == "great":
            if not c.members("great"):
                return t("Empty seats", "В зале никого нет"), t(
                    "Nobody is available here. Write to those away or wait for their return.",
                    "Никого нет. Напишите отсутствующим или дождитесь их возвращения.",
                )
            return c.agenda or t("A matter for the realm", "Дело всей державы"), t(
                "Who stands to lose if we change the succession? What would win their support?",
                "Кто потеряет больше всех при смене порядка наследования? Как заручиться их поддержкой?",
            )
        if a.room == "sitting":
            return t("Your liege calls for counsel", "Сюзерен просит совета"), t(
                "You have one vote. Hear the chair, challenge a colleague or make your own case.",
                "У вас один голос. Выслушайте сюзерена, возразите советнику или изложите свои доводы.",
            )
        if a.room == "meeting":
            if c.plot:
                return t("In confidence", "Между нами"), t(
                    "Only the agents listed here can hear you. Ask who still stands by the plan and what could change their mind.",
                    "Вас слышат только собравшиеся агенты. Спросите, кто ещё верен замыслу и что может поколебать их решимость.",
                )
            arrival = {
                "player": t("You have arrived", "Вы на месте"),
                "visitor": t("Your guest has arrived", "Гость прибыл"),
            }.get(c.traveller, t("You have the floor", "Вам слово"))
            if len(c.members("meeting")) > 1:
                invitation = t(
                    "Only those listed can hear you. New guests cannot read earlier exchanges.",
                    "Вас слышат только присутствующие. Новым гостям недоступны прежние беседы.",
                )
            elif any(c.people[r]["id"] not in c.declined for r in c.available_guests()[1:]):
                invitation = t(
                    "Use + to invite someone nearby. Only people who accept will hear what you say next.",
                    "Нажмите +, чтобы позвать кого-то ещё. Дальнейшую беседу услышат только те, кто согласится.",
                )
            else:
                invitation = t(
                    "You are alone together. Keep the game paused while you talk.",
                    "Вы наедине. Оставьте игру на паузе во время беседы.",
                )
            return arrival, invitation
        if a.soliciting:
            return t("A private appeal", "Личная просьба"), t(*HINTS["solicit"])
        if a.inquiry or a.sounding:
            return t("In confidence", "Наедине"), t(
                "Only this adviser hears you. Keep the game paused while you talk.",
                "Вас слышит только этот советник. Оставьте игру на паузе во время беседы.",
            )
        return t("A private correspondence", "Личная переписка"), t(
            "Only this person receives your message. Your tone and words can change their opinion of you.",
            "Письмо получит лишь этот человек. Ваш тон и слова могут изменить его мнение о вас.",
        )

    def welcome(self, title, detail, h, body):
        c, a = self.c, self.a
        audience = c.witnesses(a.room, a.motion)
        art = "councilchamber" if a.room in ("council", "meeting", "sitting", "great") else "study"
        w = self.cw - 4
        self.add(f"""widget = {{ name = "envoy_assembly"
            position = {{ {self.cx + 2} 108 }} size = {{ {w} {h} }}
            """)
        self.add(backdrop(0, 0, w, min(h, round(w * 0.532)), art))
        people = len(audience)
        side = min(94, (w - 48) // max(1, people) - 14)
        distance = side + 14
        y = h // 2 - side // 2 - 18
        for i, r in enumerate(audience):
            self.add(face(r, c.people[r]["id"], (w - distance * people) // 2 + i * distance + 7, y, side))
        top = y + side + 20
        self.add(label(12, top, w - 24, title, "high", 24, 36, "center", flavor=True))
        width = min(620, w - 96)
        for j, line in enumerate(lines(detail, width, body, resources=True)):
            self.add(
                label(
                    (w - width) // 2,
                    top + 46 + j * (body + 6),
                    width,
                    line,
                    "high",
                    body,
                    body + 5,
                    "center",
                    resources=True,
                )
            )
        self.add("}")

    def exchange_cards(self, items, names, tag, width, body, live_height, *, reserved=0):
        """Render speeches as units. Keep the newest words and their speaker in view while streaming."""
        cards = []
        pitch = body + 5

        def push(height, content):
            cards.append((height, f"widget = {{ size = {{ {width} {height} }} {content} }}"))

        for index, item in enumerate(items):
            if not isinstance(item, Speech):
                if not cards and not live_height:
                    push(21, label(5, 0, width - 10, tag, "medium", 14, 20))
                style, text = item
                effect = style == "effects"
                push(
                    pitch + 3,
                    label(
                        6,
                        1,
                        width - 12,
                        text,
                        "weak" if effect else style,
                        15 if effect else body,
                        pitch,
                        names=names,
                        resources=style in ("high", "P"),
                        prefix="opinion" if effect else None,
                        tip=self.tr(*HINTS["effects"]) if effect else None,
                    ),
                )
                continue
            player = item.role == "player"
            cid = self.c.player_id if player else names.ids.get(item.name)
            person = self.c.people.get(item.role, {})
            portrait = (
                item.role
                if player or cid == person.get("id")
                else next((r for r, p in self.c.people.items() if p["id"] == cid), None)
            )
            face_size = 50 if self.w >= 1440 else 43
            inset = face_size + 25 if portrait and cid else 12
            text_width = width - inset - 13
            wrapped = lines(item.text, text_width, body, resources=True)
            if live_height:
                wrapped = wrapped[-max(1, (live_height - 62) // pitch) :]
            # Avoid splitting a long live reply into a second heading.
            # One complete card must fit the smallest history viewport.
            space = self.h - 320 - 36 - 36 - reserved
            if reserved:
                space -= 44  # Divider and opinion receipt above the pinned proposal.
            block = len(wrapped) if live_height else min(14, max(1, space // pitch))
            while wrapped:
                chunk, wrapped = wrapped[:block], wrapped[block:]
                h = max(face_size + 20, 36 + pitch * len(chunk))
                bits = []
                if player:
                    bits.append(plate(0, 1, width, h - 2, "Light"))
                if portrait and cid:
                    bits.append(face(portrait, cid, 9, 11, face_size))
                show_stamp = index == len(items) - 1 if live_height else not cards
                stamp = tag if show_stamp else ""
                room = text_width - (
                    min(text_width // 3, max(116, round(measure(stamp, 14)) + 8)) if stamp else 0
                )
                role_w = min(room // 2, round(measure(item.office, 15)) + 14)
                name_w = min(room - role_w - 12, round(measure(item.name, body)) * 11 // 10 + 9)
                bits.append(label(inset, 6, name_w, item.name, "clickable", body, 25, names=names))
                bits.append(label(inset + name_w + 7, 7, role_w, item.office, item.tint, 15, 23))
                if stamp:
                    bits.append(
                        label(
                            inset + room,
                            7,
                            text_width - room,
                            stamp,
                            "P" if live_height else "weak",
                            14,
                            22,
                            "right",
                        )
                    )
                for j, line in enumerate(chunk):
                    bits.append(
                        label(
                            inset,
                            31 + j * pitch,
                            text_width,
                            line,
                            "high",
                            body,
                            pitch,
                            names=names,
                            resources=True,
                        )
                    )
                push(h, "".join(bits))
        if live_height:
            while len(cards) > 1 and sum(h + 2 for h, _ in cards) > live_height:
                cards.pop(0)
        else:
            push(10, plate(0, 4, width, 1, "Light"))
        return cards

    def journey(self, status, x, y, width):
        seq, _, _, _, phase, days, _ = status
        if phase not in ("out", "back"):
            return ""
        start = self.a.post.departure(seq, phase)
        if start is None:
            return ""
        elapsed = f"Subtract_int32(GetCurrentDate.GetDateAsTotalDays,'(int32){start}')"
        elapsed = f"Min_int32('(int32){days}',Max_int32('(int32)0',{elapsed}))"
        days_label = self.tr("days", "дн.")
        tip = self.tr(
            "Journey measured in game days. Pausing stops travel.",
            "Путь в игровых днях. На паузе гонец останавливается.",
        )
        return f"""progressbar_standard = {{
            name = "envoy_journey_{seq}"
            position = {{ {x} {y} }} size = {{ {width - 114} 13 }}
            min = 0 max = {days} value = "[IntToFloat({elapsed})]"
            raw_tooltip = "{tip}"
        }}
        text_single = {{
            position = {{ {x + width - 109} {y - 6} }} size = {{ 109 24 }}
            fontsize = 15 align = right|vcenter autoresize = no
            raw_text = "[{elapsed}] / {days} {days_label}"
            raw_tooltip = "{tip}"
        }}"""

    def business(self):
        a, c, t = self.a, self.c, self.tr
        w = self.cw - 60
        cards = []

        def section(title, tip):
            heading = label(0, 3, w, title, "bold", 19, 30, tip=tip)
            cards.append("widget = { size = { " + str(w) + " 39 } " + heading + " }")

        def entry(heading, detail, title, action, dismiss=None, journey=None, *, letter=None):
            content = []
            if letter:
                fresh = letter.unread
                if fresh:
                    content.append(plate(0, 0, w, 59, "Light"))
                content.append(
                    label(
                        6,
                        3,
                        w - 347,
                        heading,
                        "bold" if fresh else "high",
                        17,
                        24,
                        tip=heading,
                        names=self.names,
                    )
                )
                content.append(label(w - 338, 3, 144, letter.day, "weak", 14, 24, "right", tip=letter.day))
            else:
                content.append(label(1, 3, w - 192, heading, "bold", 17, 24, names=self.names))
            y = 32
            for part in lines(detail, w - 199, 16, resources=True):
                content.append(
                    label(
                        6 if letter else 1,
                        y,
                        w - 199,
                        part,
                        "weak" if letter and not letter.unread else "high",
                        15 if letter else 16,
                        22,
                        names=self.names,
                        resources=True,
                    )
                )
                y += 23
            if journey and (bar := self.journey(journey, 1, y + 6, w - 200)):
                content.append(bar)
                y += 26
            if letter and not action:
                content.append(
                    label(w - 179, 6, 178, title, "weak", 16, 32, "center", tip=t(*HINTS["archive"]))
                )
            else:
                self.button(w - 179, 6, 178, title, action, 32, hint="mail_open" if letter else None)
                content.append(self.parts.pop())
            if dismiss:
                self.button(w - 179, 42, 178, t("Set aside", "Отложить"), dismiss, 30, hint="aside")
                content.append(self.parts.pop())
                y = max(y, 74)
            content.append(plate(0, y + 6, w, 1, "Light"))
            cards.append(f"widget = {{ size = {{ {w} {y + 16} }} {''.join(content)} }}")

        self.add(plate(self.cx, 62, self.cw, self.h - 76))
        self.add(ribbon(self.cx, 62, self.cw, 45))
        self.add(glyph(self.cx + 14, 72, 26, "history"))
        self.add(
            label(
                self.cx + 48,
                68,
                w,
                t("Assignments", "Поручения") if a.reports == "orders" else t("Inbox", "Входящие"),
                "bold",
                21,
                32,
                tip=self.consequence("orders" if a.reports == "orders" else "business"),
                flavor=True,
            )
        )
        if a.reports == "orders":
            self.assignments(section, entry)
            self.scroll("envoy_assignments", self.cx + 18, 111, self.cw - 30, self.h - 187, cards)
            self.button(
                self.cx + 17, self.h - 61, 260, t("Back to conversation", "Вернуться к беседе"), "return"
            )
            return
        waiting = bool(c.incoming and not c.incoming.get("accepted"))
        unread = list(a.post.letters(c, unread=True, limit=-1))
        count = len(unread) + int(waiting)
        section(t(f"Unread · {count}", f"Непрочитанные · {count}"), t(*HINTS["business"]))
        if waiting:
            info = c.incoming
            visit = info["kind"] == "meeting"
            medium = t("Meeting request", "Просьба о встрече") if visit else t("New letter", "Новое письмо")
            content = [
                plate(0, 0, w, 86, "Light"),
                label(6, 2, w - 192, info["name"], "bold", 17, 26, names=self.names, tip=info["name"]),
            ]
            content.append(label(1, 32, w - 192, t(*incoming.TOPICS[info["topic"]][:2]), "high", 16, 23))
            content.append(
                label(
                    6,
                    58,
                    w - 192,
                    medium + " · " + t("30 days from arrival", "30 дней с момента прибытия"),
                    "weak",
                    15,
                    21,
                )
            )
            for i, (title, gui) in enumerate(
                [
                    (
                        t("Meet privately", "Принять") if visit else t("Read letter", "Прочесть"),
                        "receive_contact",
                    ),
                    (t("Decline", "Отклонить"), "pass_contact"),
                ]
            ):
                call = f"GetScriptedGui('envoy_{gui}').Execute(GuiScope.SetRoot(GetPlayer.MakeScope).End)"
                self.button(
                    w - 179,
                    6 + 37 * i,
                    178,
                    title,
                    None,
                    32,
                    hint=gui,
                    raw=[] if self.busy or a.seal or a.ballot or a.motion or a.tabled else [call],
                )
                content.append(self.parts.pop())
            valid = (
                "GetScriptedGui('envoy_receive_contact').IsValid(GuiScope.SetRoot(GetPlayer.MakeScope).End)"
            )
            valid = f"And({valid},EqualTo_CFixedPoint(GetPlayer.MakeScope.Var('envoy_contact_number').GetValue,'(CFixedPoint){info['serial']}'))"
            valid = f"And({valid},EqualTo_uint32(GetPlayer.MakeScope.Var('envoy_caller').Char.GetID,'(uint32){info['person']}'))"
            cards.append(f"""widget = {{ size = {{ {w} 90 }} visible = "[{valid}]" {"".join(content)} }}""")
        by_id = {p["id"]: r for r, p in reversed(list(c.people.items())) if r in ALL_ROLES and c.members(r)}

        def letter_card(letter):
            role = by_id.get(letter.person)
            row = a.post.letter_position(c, letter.turn) if role else None
            can_open = bool(row)
            if can_open:
                preview = " ".join(letter.text.split())
                detail = fitted(preview, w - 202, 15, 15)[0]
                action = "letter_" + str(letter.turn)
                title = t("Read", "Прочесть") if letter.unread else t("Read again", "Перечитать")
            else:
                # An old letter remains readable when its sender has died or
                # left the court. Never open their successor's correspondence.
                detail = letter.text
                title = t("Mark read", "Прочитано") if letter.unread else t("Read", "Прочитано")
                action = "read_" + str(letter.courier) if letter.unread else None
            entry(letter.name, detail, title, action, letter=letter)

        for letter in unread:
            letter_card(letter)
        if not unread and not waiting:
            cards.append(
                "widget = { size = { "
                + str(w)
                + " 31 } "
                + label(1, 0, w, t("No unread messages", "Нет непрочитанных сообщений"), "weak", 16, 25)
                + " }"
            )
        archived = list(a.post.letters(c, offset=a.mail_page * 4, limit=5))
        if not archived and a.mail_page:
            a.mail_page = 0
            archived = list(a.post.letters(c, limit=5))
        if archived:
            section(t("Already read", "Прочитанные"), t(*HINTS["archive"]))
            for letter in archived[:4]:
                letter_card(letter)
            if a.mail_page or len(archived) > 4:
                nav = []
                for index, (title, action) in enumerate(
                    [
                        (t("Newer", "Новее"), "mail_newer" if a.mail_page else None),
                        (t("Older", "Старее"), "mail_older" if len(archived) > 4 else None),
                    ]
                ):
                    self.button(index * 161, 0, 156, title, action, 30, hint="archive")
                    nav.append(self.parts.pop())
                cards.append(f"widget = {{ size = {{ {w} 36 }} {''.join(nav)} }}")
        if a.post.active(c):
            section(
                t("Messengers", "Гонцы"),
                t("Advance the game to deliver letters.", "Для доставки писем снимите паузу."),
            )
        for journey in a.post.active(c):
            _, cid, *_, name = journey
            entry(
                name,
                a.post.label(c, journey),
                t("Letter", "Письмо"),
                "room_" + by_id[cid] if cid in by_id else None,
                journey=journey,
            )
        motion = a.tabled or a.motion
        vote = a.ballot
        if vote or motion:
            section(t("Before the council", "На обсуждении"), self.consequence("vote"))
            term = vote["measure"] if vote else c.terms.get(motion, motion)
            if vote:
                votes = vote["votes"]
                shortfall = max(0, len(votes) // 2 + 1 - sum(v == "aye" for v in votes.values()))
                detail = (
                    a.tally(votes)
                    + " · "
                    + (
                        t(
                            f"Need {shortfall} more for a majority.",
                            f"До большинства не хватает {shortfall}.",
                        )
                        if shortfall
                        else t("Majority reached.", "Большинство есть.")
                    )
                )
                if a.promises:
                    detail += " " + t(
                        "Call a fresh vote to count promises.",
                        "Проведите новое голосование, чтобы учесть обещания.",
                    )
                if vote["sponsor"] in COUNCIL and votes.get(vote["sponsor"]) != "aye":
                    detail += " " + t(
                        "You still need the sponsor's support.", "Ещё нужно согласие инициатора."
                    )
            else:
                detail = t(
                    "No vote yet. Ask privately or return to the council.",
                    "Голосования ещё не было. Поговорите наедине или вернитесь в совет.",
                )
            entry(t(*MEASURES[term]), detail, t("Resume debate", "К обсуждению"), "room_council")
            for r in c.members("council"):
                if r in a.promises:
                    detail = t("Private answer", "Личный ответ") + " · " + a.vote_name(a.promises[r])
                elif vote and votes[r] != "aye" and r not in a.canvassed:
                    detail = (
                        a.vote_name(votes[r])
                        + " · "
                        + t("You can still ask for their vote.", "Можно попросить голос лично.")
                    )
                elif not vote and r in a.leanings:
                    detail = t("Tentative", "Предварительно") + " · " + a.vote_name(a.leanings[r])
                else:
                    continue
                entry(c.people[r]["name"], detail, t("Speak privately", "Написать лично"), "room_" + r)
        if a.private_offers:
            section(t("Offers awaiting you", "Предложения для вас"), self.consequence("business"))
            for r, term in a.private_offers.items():
                item = a.deals.get(r)
                entry(
                    c.people[r]["name"] + (" · " + t(*MEASURES[term]) if term in MEASURES else ""),
                    item.detail(a.ru) if item else a.describe(term),
                    t("Read letter", "Читать письмо"),
                    "room_" + r,
                    "aside_" + r,
                )
        if not (a.private_offers or vote or motion or a.post.active(c) or unread or archived or waiting):
            entry(
                t("No pending terms", "Нет открытых предложений"),
                t(
                    "Propose a measure or write privately to a ruler.",
                    "Внесите предложение или напишите правителю.",
                ),
                t("Small Council", "Малый совет"),
                "room_council",
            )
        unique = {str(cid): r for cid, r in by_id.items()}
        known = [r for r in unique.values() if c.leverage.get(r)]
        if known:
            section(t("Schemes and hooks", "Схемы и влияние"), self.consequence("dealings"))
            for r in known:
                detail = " · ".join(t(*LEVERAGE[k][:2]) for k in sorted(c.leverage[r]))
                entry(c.people[r]["name"], detail, t("Actions", "Действия"), "act_" + r)
        recent = [(key, day) for key, day in a.db.recent(c) if key == "council" or key in unique]
        if recent:
            section(t("Recent conversations", "Недавние беседы"), self.consequence("messages"))
            for key, day in recent:
                r = "council" if key == "council" else unique[key]
                name = t("Small Council", "Малый совет") if r == "council" else c.people[r]["name"]
                entry(name, day, t("Open chat", "К беседе"), "room_" + r)
        self.scroll("envoy_business", self.cx + 18, 111, self.cw - 30, self.h - 187, cards)
        self.button(
            self.cx + 17, self.h - 61, 260, t("Back to conversation", "Вернуться к беседе"), "return"
        )

    def assignments(self, section, entry):
        a, c, t = self.a, self.c, self.tr
        tip = self.consequence("orders")
        w = c.work
        if w.get("code") in WORKS:
            section(t("Commissioned work", "Заказанные работы"), tip)
            text = (
                t(*delegation.STAGES[w["state"]])
                + " · "
                + w["place"]
                + f" · {delegation.price(w['code'])}"
                + t(" gold", " золота")
            )
            entry(
                w["name"] + " · " + WORKS[w["code"]][1 + a.ru],
                text,
                t("Cancel order", "Отменить") if w["state"] == 1 else t("Accounts", "Казна"),
                "order_stop_work" if w["state"] == 1 else "domain",
            )
        for role, options in delegation.drafts(a.db.db, c):
            section(c.people[role]["name"] + t(" · Awaiting approval", " · Ждёт решения"), tip)
            if not options:
                entry(
                    t("Terms unavailable", "Недоступно"),
                    t(
                        "No eligible site or task. No order is active.",
                        "Нет подходящего места или задания. Поручение не выдано.",
                    ),
                    t("Write", "Написать"),
                    "room_" + role,
                )
            for i, item in enumerate(options):
                detail = item.detail(a.ru)
                if item.deferred:
                    detail += t(
                        ". Starts once funds and site allow. No money reserved.",
                        ". Начнёт при наличии средств и подходящего места. Деньги не резервируются.",
                    )
                entry(
                    item.place or a.role(role),
                    detail,
                    t("Approve", "Одобрить"),
                    "order_sign_" + role + "_" + str(i) if not (a.motion or a.tabled or a.ballot) else None,
                )
            entry(
                t("Keep control", "Решить самому"),
                t("Discard this draft.", "Снять предложение."),
                t("Dismiss", "Снять"),
                "order_drop_" + role,
            )
        section(t("Standing authority", "Постоянные полномочия"), tip)
        if "marshal" in c.people:
            who = c.people["marshal"]["name"]
            active = bool(c.command)
            entry(
                who + " · " + a.role("marshal"),
                (t("Delegated. ", "Поручено. ") if active else t("You decide. ", "Решаете вы. "))
                + t(
                    "Organise levies in war. In peace restore control or train commanders. No spending or declarations of war. Reclaiming authority leaves the current duty in place.",
                    "На войне собирает ополчение. В мирное время восстанавливает контроль или обучает командиров. Не тратит деньги и не объявляет войн. При отзыве полномочий текущее задание сохранится.",
                ),
                t("Take back", "Отозвать") if active else t("Delegate", "Поручить"),
                "order_recall"
                if active
                else "order_delegate"
                if c.duties.get("marshal") in DUTIES
                else None,
            )
        else:
            entry(
                t("Marshal", "Маршал"), t("Office vacant", "Место свободно"), t("Back", "Назад"), "return"
            )
        section(t("Current duties", "Текущие задания"), tip)
        for role in c.seats():
            if role == "spouse" and role not in c.duties:
                continue
            duty = c.duties.get(role)
            desc = (
                DUTIES[duty][1 + a.ru]
                if duty in DUTIES
                else t("See F4 for current duty", "Задание указано на экране F4")
            )
            entry(
                c.people[role]["name"] + " · " + a.role(role), desc, t("Write", "Написать"), "room_" + role
            )

    def rooms(self):
        a, t, c = self.a, self.tr, self.c
        self.add(plate(10, 62, 245, self.h - 76))
        self.add(ribbon(14, 66, 237, 46))
        formal = c.major(a.motion or a.tabled or (a.ballot or {}).get("measure"))
        self.button(
            19,
            72,
            227,
            t("Resume debate", "К обсуждению") if formal else t("Small Council", "Малый совет"),
            "room_council",
            37,
            a.room == "council" and not a.reports,
            symbol="council",
        )
        self.button(
            19,
            113,
            227,
            t("Great Council", "Большой совет"),
            "room_great",
            37,
            a.room == "great" and not a.reports,
            symbol="county_crown",
        )
        self.button(
            19,
            155,
            227,
            t("Find a character", "Найти персонажа"),
            raw=[] if self.busy or a.seal else [*self.close_calls(), "OpenGameView('character_finder')"],
            hint="find",
            symbol="search",
        )
        unread = a.post.unread(c)
        deliveries = {person for _, person, *_ in unread}
        in_transit = a.post.active(c)
        messengers = {person for _, person, *_ in in_transit}
        # The inbox also tracks outgoing couriers, offers and votes. None of
        # those is a new arrival, even when a reply contains an offer.
        count = len(unread) + int(bool(c.incoming and not c.incoming.get("accepted")))
        self.button(
            19,
            195,
            227,
            t("Inbox", "Входящие") + (f"   ·   {count}" if count else ""),
            "business" if not a.seal else None,
            34,
            a.reports == "business",
            hint="business",
            symbol="history",
        )
        self.button(
            19,
            235,
            227,
            t("Assignments", "Поручения"),
            "orders",
            34,
            a.reports == "orders",
            symbol="ledger",
        )
        cards = []
        assigned = {r for r, _ in delegation.drafts(a.db.db, c)}
        if c.command:
            assigned.add("marshal")
        if c.work.get("state") in (1, 2) and c.work.get("person") == c.people.get("steward", {}).get("id"):
            assigned.add("steward")
        seen = set()

        def section(title):
            cards.append(
                "widget = { size = { 208 33 } "
                + label(3, 3, 202, title, "high", 17, 27, "center", tip=t(*HINTS["rooms"]), flavor=True)
                + " }"
            )

        def person(name, role, description, style="weak", calls=None, contact=None):
            selected = role == a.room and not a.reports
            scope, cid = contact or (role, c.people.get(role, {}).get("id"))
            if role in ("meeting", "sitting"):
                scope = c.members(role)[0]
                cid = c.people[scope]["id"]
            text = name.split(" (", 1)[0].split(" of ", 1)[0]
            mail = (
                t("Unread reply", "Новый ответ")
                if cid in deliveries
                else t("Courier on the road", "Гонец в пути")
                if cid in messengers
                else ""
            )
            appearance = face(scope, cid, 6, 7, 43, passive=True)
            x = 56 if appearance else 8
            width = (177 if mail else 202) - x
            if measure(text, 15) > width * 0.94:
                first = c.people.get(scope, {}).get("first")
                if role not in ("meeting", "sitting") and first and self.names.ids.get(first) == cid:
                    text = first
            tip = " · ".join(filter(None, (name, description, mail)))
            if role in a.leanings and not a.ballot:
                tip += " · " + t(*HINTS["leaning"])
            control = self.button(
                0,
                0,
                207,
                name,
                "room_" + role if role else None,
                57,
                selected,
                raw=calls,
                hint="recent" if not role else None,
                card=tip,
                list_row=True,
            )
            field = description
            opinion = ""
            marker = ""
            # The opinion shares the portrait frame, as it does in the character sheet.
            score = re.search(r" ([+-]\d+)$", description) if role in c.people else None
            if score:
                field = description[: score.start()].strip()
                value = score[1]
                shade = "P" if int(value) > 0 else "N" if int(value) < 0 else "medium"
                opinion = plate(13, 36, 38, 19, "Solid") + label(
                    13, 36, 38, value, shade, 14, 19, "center", passive=True
                )
            elif role in COUNCIL:
                result = description.removeprefix(a.role(role)).strip()
                if result:
                    field = result
            if mail:
                marker = glyph(180, 6, 20, "history" if cid in deliveries else "make_request_interaction")
            cards.append(
                "widget = { size = { 208 57 } "
                + (
                    f"""visible = "[And(GetPlayer.MakeScope.Var('envoy_{scope}').Char.IsValid,EqualTo_uint32(GetPlayer.MakeScope.Var('envoy_{scope}').Char.GetID,'(uint32){cid}'))]" """
                    if contact
                    else ""
                )
                + (ribbon(0, 0, 207, 57) + plate(0, 0, 207, 57, "Light") if selected else "")
                + control
                + appearance
                + opinion
                + marker
                + label(
                    x,
                    4,
                    width,
                    text,
                    "clickable" if selected or cid in deliveries else "high",
                    16,
                    25,
                    passive=True,
                )
                + label(x, 28, 202 - x, field, "medium" if style == "weak" else style, 15, 22, passive=True)
                + " }"
            )

        if c.members("sitting"):
            person(t("Liege’s council", "Совет сюзерена"), "sitting", a.role(c.sitting["office"]))
        if c.available_guests():
            person(
                t("Conspirators", "Заговорщики") if c.plot else t("Resume meeting", "Вернуться к встрече"),
                "meeting",
                c.people[c.members("meeting")[0]]["name"],
            )
        section(t("Council seats", "Члены совета"))
        for r in c.seats():
            p = c.people[r]
            seen.add(p["id"])
            title = a.role(r) + "   "
            vote = (a.ballot or {}).get("votes", {}).get(r)
            style = "weak"
            if p.get("away"):
                title += {
                    "away": t("Away", "В отъезде"),
                    "travel": t("Travelling", "В пути"),
                    "busy": t("Unavailable", "Занят"),
                }[p["away"]]
                style = "N"
            elif r in a.promises:
                title += t("Word · ", "Слово · ") + a.vote_name(a.promises[r])
                style = colour(a.promises[r])
            elif vote and a.room != "council":
                title += a.vote_name(vote)
                style = colour(vote)
            elif r in a.leanings and not a.ballot:
                title += a.vote_name(a.leanings[r]) + ("?" if a.leanings[r] != "unbound" else "")
                style = colour(a.leanings[r])
            elif r in assigned:
                title += t("Order", "Дело")
                style = "P"
            elif "opposition" in p.get("ties_to_ruler", ()):
                title += t("Opposition", "Оппозиция")
                style = "N"
            else:
                title += f"{p['opinion']:+}"
            person(p["name"], r, title, style)
        section(t("Private letters", "Личная переписка"))
        for r in ("guest", "previous", "older", *RULERS):
            if r in c.contacts:
                cid, name = c.contacts[r]
                if cid in seen or any(p["id"] == cid and c.members(r) for r, p in c.people.items()):
                    continue
                seen.add(cid)
                scope = f"GuiScope.SetRoot( GetPlayer.MakeScope ).AddScope( 'envoy_addressee', GetPlayer.MakeScope.Var('envoy_{r}').Char.MakeScope ).End"
                calls = (
                    []
                    if self.busy or a.seal or a.ballot or a.motion or a.tabled
                    else [f"GetScriptedGui('envoy_correspond').Execute( {scope} )"]
                )
                person(name, None, t("Recent", "Недавно"), calls=calls, contact=(r, cid))
            elif r in c.people:
                p = c.people[r]
                if p["id"] in seen:
                    continue
                seen.add(p["id"])
                key = next((k for k in RULERS if k in c.people and c.people[k]["id"] == p["id"]), r)
                role = a.role(key) if key != "guest" else t("Correspondent", "Собеседник")
                person(p["name"], key, role + f"    {p['opinion']:+d}")
        for title, slots in (
            (t("My agents", "Мои агенты"), intrigue.AGENT_LINKS),
            (t("Liege’s court", "Двор сюзерена"), intrigue.NETWORK),
        ):
            started = False
            for slot in slots:
                if slot not in c.contacts:
                    continue
                cid, name = c.contacts[slot]
                if cid in seen:
                    continue
                seen.add(cid)
                if not started:
                    section(title)
                    started = True
                if slot in intrigue.AGENT_LINKS:
                    description = t("Scheme agent", "Агент схемы")
                elif slot in intrigue.HOUSEHOLD:
                    description = t("Courtier", "Придворный")
                else:
                    description = a.role(slot.removeprefix("senior_"))
                who = f"GetPlayer.MakeScope.Var('envoy_{slot}').Char"
                scope = f"GuiScope.SetRoot( GetPlayer.MakeScope ).AddScope( 'envoy_addressee', {who}.MakeScope ).End"
                calls = (
                    []
                    if self.busy or a.seal or a.ballot or a.motion or a.tabled
                    else [f"GetScriptedGui('envoy_correspond').Execute( {scope} )"]
                )
                person(name, None, description, calls=calls, contact=(slot, cid))
        enabled = c.diplomacy.get("ready") and not a.released
        self.scroll("envoy_people", 23, 277, 224, self.h - (429 if enabled else 388), cards)
        if enabled:
            self.button(
                19,
                self.h - 140,
                227,
                t("Diplomacy", "Дипломатия"),
                "diplomacy",
                35,
                a.reports == "missions",
                symbol="ledger",
            )
        self.button(
            19,
            self.h - 99,
            227,
            t("Reports & accounts", "Отчёты и казна"),
            "reports",
            35,
            a.reports in (True, "domain"),
            symbol="ledger",
        )
        self.button(
            19,
            self.h - 58,
            227,
            t("War & debt hearings", "Война и долги") + (" +" if a.automatic.get() else " −"),
            "auto",
            34,
            a.automatic.get(),
            symbol="other_laws",
        )

    def missions(self):
        a, t, c = self.a, self.tr, self.c
        x, w = self.cx, self.cw
        cards = []
        self.add(ribbon(x, 64, w, 40))
        self.add(
            label(
                x + 12,
                69,
                w - 24,
                t("Diplomacy", "Дипломатия") + "  ·  " + c.date,
                "bold",
                18,
                28,
                tip=t(*HINTS["diplomacy"]),
            )
        )

        def paragraph(text, style="high"):
            rows = lines(text, w - 48, 15, resources=True)
            body = "".join(
                label(9, 4 + 22 * i, w - 48, part, style, 15, 22, tip=text, resources=True)
                for i, part in enumerate(rows)
            )
            cards.append(f"widget = {{ size = {{ {w - 28} {8 + 22 * len(rows)} }} {body} }}")

        for text in diplomacy.summary(c, a.ru):
            paragraph(text)
        pending = a.mission_review
        actions = diplomacy.options(c)
        if pending and pending[:2] == (c.campaign, c.ticket) and pending[2] in actions:
            paragraph(t("Review your orders", "Проверка поручения"), "bold")
            paragraph(diplomacy.explain(c, pending[2], a.ru))
            if pending[2].kind in (1, 2, 3):
                paragraph(
                    t(
                        "The chancellor may sign on return within this limit. Funds are not reserved. A higher demand needs a new approval.",
                        "Канцлер вправе подписать договор по возвращении в пределах лимита. Золото не резервируется. Большая сумма требует вашего согласия.",
                    ),
                    "medium",
                )
            if a.ballot or c.reason == "war":
                paragraph(
                    t(
                        "This adjourns the hearing. Close Declare War, allow time for dispatches and call a new hearing before declaring.",
                        "Заседание завершится. Закройте окно объявления войны, дождитесь ответа и вновь созовите совет.",
                    ),
                    "medium",
                )
            self.button(
                x + self.cw // 2 + 5,
                self.h - 60,
                w // 2 - 12,
                t("Confirm", "Подтвердить"),
                "mission_confirm",
                36,
                hint="mission_confirm",
            )
        else:
            if not c.diplomacy.get("stage"):
                paragraph(t("Choose instructions", "Выберите поручение"), "bold")
                if c.reason == "war":
                    paragraph(
                        t(
                            "A request goes to the strongest eligible ally. Only the next war against this ruler is covered, whatever the cause.",
                            "Просьба направляется сильнейшему доступному союзнику. Только для следующей войны с этим правителем по любому поводу.",
                        ),
                        "medium",
                    )
                else:
                    paragraph(
                        t(
                            "Write to a landed ruler from their portrait to include them here. A chancellor can negotiate eligible truces. All rulers may refuse.",
                            "Откройте письмо землевладельцу через портрет, чтобы добавить его сюда. Канцлер может заключить доступное перемирие. Собеседник вправе отказать.",
                        ),
                        "medium",
                    )
            if not actions:
                paragraph(
                    t(
                        "No eligible mission for this hearing.",
                        "Нет доступных поручений для этого заседания.",
                    ),
                    "weak",
                )
            for i, item in enumerate(actions):
                title = diplomacy.explain(c, item, a.ru)
                rows = lines(title, w - 60, 15, resources=True)
                h = 16 + 21 * len(rows)
                button = self.button(
                    0, 0, w - 32, title, "mission_pick_" + str(i), h, hint="diplomacy", card=title
                )
                body = "".join(
                    label(12, 7 + 21 * j, w - 60, part, "high", 15, 21, resources=True, passive=True)
                    for j, part in enumerate(rows)
                )
                cards.append(f"widget = {{ size = {{ {w - 28} {h + 3} }} {button}{body} }}")
        self.scroll("envoy_diplomatic_orders", x, 112, w, self.h - 189, cards)
        self.button(x + 4, self.h - 60, w // 2 - 12, t("Back", "Назад"), "mission_back", 36, hint="return")

    def intelligence(self):
        a, t, c = self.a, self.tr, self.c
        self.add(plate(244, 193, 707, 370))
        self.add(
            label(
                261,
                207,
                670,
                t("Politics  ·  ", "Политика  ·  ")
                + t("Tyranny ", "Тирания ")
                + f"{c.identity.get('tyranny', 0):g}     "
                + t("Dread ", "Ужас ")
                + str(c.identity.get("dread", 0)),
                "bold",
                19,
                resources=True,
            )
        )
        self.add(
            label(
                261,
                239,
                670,
                t("Heir   ", "Наследник   ") + (c.heir or "—") + "      " + (c.sibling or ""),
                names=self.names,
            )
        )
        groups = blocs(c)
        self.add(label(261, 268, 670, t("Common interests", "Общие интересы"), "bold"))
        self.add(
            label(
                261,
                292,
                670,
                "    /    ".join(", ".join(a.role(r) for r in g) for g in groups)
                or t("No clear alignment", "Явных союзов нет"),
            )
        )
        self.add(label(261, 329, 665, t("Foreign reports", "Донесения"), "bold"))
        y = 355
        seen = set()
        for r in (*RULERS, "guest"):
            p = c.people.get(r)
            if not p or "land" not in p or p["id"] in seen:
                continue
            seen.add(p["id"])
            d = dossier(c, r, a.plans)
            ties = [t("Truce", "Перемирие") if b == "truce" else t("Ally", "Союз") for b in d["treaties"]]
            if d["fighting"]:
                ties.append(t("At war", "Воюет"))
            if d.get("suspected_priority"):
                ties.append(t("Rumour: ", "Слух: ") + t(*POLICIES[d["suspected_priority"]]))
            self.add(
                label(
                    260,
                    y,
                    670,
                    "   ·   ".join([p["name"], str(d["troops"]) + t(" troops", " воинов"), *ties]),
                    names=self.names,
                    resources=True,
                )
            )
            y += 31
        self.button(260, 517, 250, t("Return to the debate", "Вернуться к беседе"), "return")
        self.button(528, 517, 390, t("Domain and accounts", "Владения и казна"), "domain")

    def accounts(self):
        a, t, c = self.a, self.tr, self.c
        self.add(plate(244, 193, 707, 370))
        self.add(
            label(
                260,
                201,
                670,
                t("Domain and accounts", "Владения и казна") + "   ·   " + c.date,
                "bold",
                19,
                27,
            )
        )
        current = c.accounts()
        signed = (
            next(
                (
                    e
                    for e in reversed(a.db.history(c, "council"))
                    if e.get("sealed") == c.programme and e.get("before")
                ),
                None,
            )
            if c.programme
            else None
        )
        before = signed["before"] if signed else {}
        heading = (
            t("No active programme", "Нет действующих указов")
            if not c.programme
            else t(*MEASURES[c.programme])
        )
        if signed:
            heading += "   ·   " + t("Since ", "Со дня принятия, ") + signed["date"]
        self.add(label(260, 233, 670, heading, "P" if c.programme else "weak"))
        for i, (key, en, ru) in enumerate(
            [
                ("gold", "Gold", "Золото"),
                ("monthly", "Monthly", "В месяц"),
                ("soldiers", "Troops", "Войско"),
            ]
        ):
            text = (
                t(en, ru) + "   " + (f"{before[key]:g} → " if key in before else "") + f"{current[key]:g}"
            )
            self.add(
                label(
                    260 + 223 * i,
                    260,
                    215,
                    text,
                    "high",
                    16,
                    prefix="soldiers" if key == "soldiers" else "gold",
                )
            )
        for x, width, en, ru in (
            (260, 310, "County", "Графство"),
            (583, 133, "Control", "Контроль"),
            (731, 195, "Baseline", "Базовый контроль"),
        ):
            self.add(
                label(
                    x, 294, width, t(en, ru), "bold", 16, prefix="county_control" if x > 260 else "domain"
                )
            )
        old = {county["county"]: county["baseline"] for county in before.get("counties", [])}
        rows = sorted(c.counties, key=lambda v: v["baseline"])
        pages = max(1, (len(rows) + 6) // 7)
        a.ledger_page = max(0, min(pages - 1, a.ledger_page))
        for i, v in enumerate(rows[a.ledger_page * 7 :][:7]):
            y = 323 + i * 26
            name, control, base = v["county"], v["control"], v["baseline"]
            prior = old.get(name, base)
            self.add(label(260, y, 310, name))
            self.add(label(583, y, 133, f"{control:g}", "N" if control < base else "high"))
            self.add(
                label(
                    731,
                    y,
                    195,
                    (f"{prior:g} → " if prior != base else "") + f"{base:g}",
                    "P" if base > prior else "high",
                )
            )
        self.button(260, 517, 211, t("Reports", "Донесения"), "reports")
        self.button(481, 517, 203, t("Debate", "К беседе"), "return")
        self.button(703, 517, 65, "‹", "county_prev" if a.ledger_page else None, hint="county_prev")
        self.add(label(772, 521, 84, f"{a.ledger_page + 1} / {pages}", "high", 16, 23, "center"))
        self.button(
            859, 517, 65, "›", "county_next" if a.ledger_page + 1 < pages else None, hint="county_next"
        )

    def private_actions(self):
        """Only a player click can open an original CK3 interaction."""
        a, c, t = self.a, self.c, self.tr
        r, p = a.room, c.people[a.room]
        x = self.w - 251
        self.add(
            label(x, 77, 226, t("Dealings", "Действия"), "bold", 18, 26, tip=self.consequence("dealings"))
        )
        cards = []

        def info(text, style="weak", prefix=None, tip=None):
            cards.append(
                "widget = { size = { 210 24 } "
                + label(0, 0, 210, text, style, 15, 23, prefix=prefix, tip=tip)
                + " }"
            )

        info(t("Your records", "Ваши сведения"), "bold", tip=self.consequence("disclose"))
        facts = c.leverage.get(r, ())
        if not facts:
            info(t("No known leverage", "Нет сведений"), tip=self.consequence("disclose"))
        for code in sorted(facts):
            en, ru, badge = LEVERAGE[code]
            info(t(en, ru), "N" if code == "hook_on_me" else "high", badge)
        for code, en, ru, badge in [
            ("ally", "Ally", "Союзник", "alliance"),
            ("truce", "Truce", "Перемирие", None),
            ("friend", "Friend", "Друг", "friend"),
            ("family", "Close family", "Близкий родственник", None),
            ("rival", "Rival", "Соперник", "rival"),
            ("opposition", "Opposition", "В оппозиции", None),
        ]:
            if code in p.get("ties_to_ruler", ()):
                info(t(en, ru), "high", badge, tip=t("Relationship with you", "Отношения с вами"))
        info(t("Open in CK3", "Открыть в игре"), "bold", tip=self.consequence("dealings"))
        if self.busy or a.seal:
            info(t(*HINTS["busy"]))
        else:
            self.button(
                0,
                0,
                209,
                t("Manage schemes", "Мои схемы"),
                raw=[
                    "GetScriptedGui('envoy_note_action').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )",
                    "ToggleGameViewData('intrigue_window', GetPlayer.GetID)",
                    *self.close_calls(),
                ],
                hint="manage_schemes",
            )
            cards.append("widget = { size = { 210 36 } " + self.parts.pop() + " }")
            for action, title in INTERACTIONS.items():
                valid = f"And(Character.IsValid,EqualTo_uint32(Character.GetID,'(uint32){p['id']}'))"
                calls = [
                    "GetScriptedGui('envoy_note_action').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )",
                    f"Character.OpenPlayerInteraction('{action}')",
                    *self.close_calls(),
                ]
                events = "\n".join(f'onclick = "[{call}]"' for call in calls)
                cards.append(f"""widget = {{
                    size = {{ 210 35 }}
                    datacontext = "[GetPlayer.MakeScope.Var('envoy_{r}').Char]"
                    visible = "[And({valid}, Character.IsPlayerInteractionShown('{action}'))]"
                    button_standard = {{
                        name = "envoy_deal_{action}"
                        size = {{ 209 33 }}
                        raw_text = "{t(*title)}"
                        enabled = "[And({valid}, Character.IsPlayerInteractionValid('{action}'))]"
                        tooltip = "[Character.GetPlayerInteractionTooltip('{action}')]"
                        {events}
                    }}
                }}""")
        self.scroll("envoy_dealings", x, 110, 233, self.h - 182, cards)
        self.button(x, self.h - 60, 229, t("Back to portrait", "К портрету"), "profile")

    def private_advisers(self):
        a, c, t = self.a, self.c, self.tr
        x = self.w - 251
        self.add(
            label(
                x,
                77,
                226,
                t("Ask in confidence", "Спросить наедине"),
                "bold",
                18,
                27,
                tip=self.consequence("confidants"),
            )
        )
        self.add(label(x, 109, 226, c.people[a.room]["name"], "high", 16, 25, names=self.names))
        cards = []
        for r in confidants(c, a.room):
            p = c.people[r]
            title = (
                a.role(r) if r in c.members("council") else t("Close contact", "Близкий человек")
            ) + f"    {p['opinion']:+}"
            self.button(0, 24, 209, p["name"], "consult_" + r, 33)
            item = self.parts.pop()
            wary = caution(c, r)
            desc = label(
                1,
                0,
                205,
                title,
                "N" if wary else "weak",
                14,
                22,
                tip=self.consequence("consult_" + r),
                prefix="opinion",
            )
            cards.append("widget = { size = { 210 59 } " + desc + item + " }")
        self.scroll("envoy_confidants", x, 143, 233, self.h - 298, cards)
        for i, line in enumerate(
            lines(
                t(
                    "Choose one adviser. Your letter stays sealed. Red marks strained relations.",
                    "Выберите советника. Письмо останется у вас. Красный цвет означает напряжённые отношения.",
                ),
                220,
                14,
            )[:4]
        ):
            self.add(
                label(
                    x, self.h - 148 + 20 * i, 223, line, "weak", 14, 20, tip=self.consequence("confidants")
                )
            )
        self.button(x, self.h - 60, 229, t("Back to portrait", "К портрету"), "profile")

    def private_inquiry(self):
        a, c, t = self.a, self.c, self.tr
        x = self.w - 251
        y = 76

        def row(text, style="high", badge=None, tip=None):
            nonlocal y
            self.add(label(x, y, 225, text, style, 15, 23, names=self.names, prefix=badge, tip=tip))
            y += 24

        def button(text, key, selected=False):
            nonlocal y
            self.button(x, y, 227, text, key, 33, selected)
            y += 37

        row(t("Your confidant", "Ваш советник"), "bold", tip=self.consequence("confidants"))
        row(c.people[a.room]["name"])
        if caution(c, a.room):
            row(
                t("Strained relations", "Не вполне надёжен"), "N", tip=self.consequence("consult_" + a.room)
            )
        row(t("About", "О ком"), "weak")
        row(c.people[a.inquiry]["name"])
        y += 8
        row(t("Ask now", "Спросить сейчас"), "bold", tip=self.consequence("ask_risk"))
        for code, words in QUESTIONS.items():
            button(t(*words[:2]), "ask_" + code)
        y += 11
        row(t("Your records", "Ваши сведения"), "bold", tip=self.consequence("disclose"))
        facts = c.leverage.get(a.inquiry, ())
        if facts:
            for code in sorted(facts):
                en, ru, badge = LEVERAGE[code]
                row(t(en, ru), "high" if a.disclose else "weak", badge)
            button(
                t("Share in next letter", "Сообщить в письме")
                if not a.disclose
                else t("Keep to yourself", "Скрыть сведения"),
                "disclose",
                a.disclose,
            )
        else:
            row(t("No known leverage", "Нет сведений"), "weak", tip=self.consequence("disclose"))
        if a.disclose:
            notice = t(
                "The next message reveals the facts above. Your adviser can remember them.",
                "В следующем письме вы раскроете сведения выше. Советник может их запомнить.",
            )
        else:
            notice = t(
                "No letters or private records are forwarded. Type your own question below.",
                "Письма и личные записи не передаются. Свой вопрос можно написать внизу.",
            )
        for line in lines(notice, 222, 15):
            if y < self.h - 42:
                row(line, "N" if a.disclose else "weak", tip=self.consequence("disclose"))

    def liege_council(self):
        c, t, a = self.c, self.tr, self.a
        votes = sittings.positions(a)
        final = c.sitting.get("ruling")
        cards = []

        def row(text, style="high", hint=None):
            cards.append(
                "widget = { size = { 212 23 } " + label(0, 0, 210, text, style, 15, 23, tip=hint) + " }"
            )

        row(
            t("War council", "Военный совет")
            if "enemy" in c.sitting
            else t("The treasury", "Казна сюзерена"),
            "bold",
        )
        if "enemy" in c.sitting:
            row(c.sitting["enemy"], "high", c.sitting["enemy"])
        policy = c.sitting.get("policy")
        if policy:
            row(
                t("In force · ", "Действует · ") + sittings.POLICIES[policy][a.ru],
                "P",
                sittings.POLICIES[policy][2 + a.ru],
            )
        for code in sittings.options(c):
            item = sittings.POLICIES[code]
            row(item[a.ru], "bold", t(*HINTS["room_sitting"]))
            for line in lines(item[2 + a.ru], 208, 15):
                row(line, "medium", t(*HINTS["room_sitting"]))
        row(t("Votes cast", "Голоса") if final else t("Where they stand", "Мнения советников"), "bold")
        for role in c.members("sitting"):
            p = c.people[role]
            vote = votes.get(role)
            title = a.role(role)
            position = sittings.POLICIES[vote][a.ru] if vote else t("Listening", "Слушает")
            detail = p["name"] + " · " + title + " · " + position + f" · {p['opinion']:+}"
            cards.append(
                "widget = { size = { 212 49 } "
                + face(role, p["id"], 0, 4, 40)
                + label(45, 0, 167, p.get("first") or p["name"], "high", 15, 22, tip=detail)
                + label(45, 22, 167, position, "medium", 14, 21, tip=detail)
                + " }"
            )
        for line in lines(
            t(
                "Your liege breaks ties. A decree replaces the last one for 180 days.",
                "При равенстве решает сюзерен. Новый указ заменяет прежний на 180 дней.",
            ),
            208,
            15,
        ):
            row(line, "weak", t(*HINTS["room_sitting"]))
        self.scroll("envoy_sitting_roll", self.w - 250, 77, 232, self.h - 106, cards)

    def meeting_guests(self):
        """CK3 decides each request. The next snapshot names the actual witnesses."""
        c, t = self.c, self.tr
        present = c.members("meeting")
        cards = []

        def row(text, style="high", tip=None):
            cards.append(
                "widget = { size = { 212 22 } " + label(1, 0, 210, text, style, 15, 22, tip=tip) + " }"
            )

        def guest(r, seated):
            p = c.people[r]
            name = p["name"]
            title = ("− " if seated else "+ ") + name.split(" (", 1)[0]
            shown, _ = fitted(title, 151, 16, 12)
            permitted = seated or len(present) < 8
            hint = "excuse" if seated else "attend" if permitted else "capacity"
            tip = literal(name + " — " + self.consequence(hint))
            gui = "envoy_excuse_guest" if seated else "envoy_ask_guest"
            char = f"GetPlayer.MakeScope.Var('envoy_{r}').Char"
            scope = f"GuiScope.SetRoot(GetPlayer.MakeScope).AddScope('envoy_listener',{char}.MakeScope).End"
            calls = ""
            if permitted and not self.busy and not self.a.seal:
                valid = f"And(EqualTo_CFixedPoint(GetPlayer.MakeScope.Var('envoy_ticket').GetValue,'(CFixedPoint){c.ticket}'),And({char}.IsValid,EqualTo_uint32({char}.GetID,'(uint32){p['id']}')))"
                calls = f"""enabled = "[{valid}]" onclick = "[GetScriptedGui('{gui}').Execute({scope})]" """
            cards.append(f"""widget = {{
                size = {{ 212 42 }}
                {face(r, p["id"], 2, 4, 34)}
                button_standard = {{
                    name = "envoy_listener_{r}" position = {{ 42 3 }} size = {{ 170 36 }}
                    raw_text = "{shown}" raw_tooltip = "{tip}"
                    {calls or "enabled = no"} down = {"yes" if seated else "no"}
                }}
            }}""")

        row(t("Who can hear you", "Кто вас слышит") + f" · {len(present)}/8", "bold")
        if present:
            name = c.people[present[0]]["name"]
            kind = {
                "player": t("You travelled to meet them", "Вы приехали на встречу"),
                "visitor": t("They travelled to meet you", "Гость приехал на встречу с вами"),
            }.get(c.traveller, t("Meeting nearby", "Встреча поблизости"))
            row(name.split(" (", 1)[0], "P", name + " · " + kind)
        for code in obligations.records(c, "meeting"):
            row(obligations.summary(code, self.a.ru), "P", t(*HINTS["favours"]))
        for r in present[1:]:
            guest(r, True)
        nearby = [
            r for r in c.available_guests()[1:] if r not in present and c.people[r]["id"] not in c.declined
        ]
        if nearby and not c.plot:
            row(t("Invite someone nearby", "Кого позвать"), "bold")
            for r in nearby:
                guest(r, False)
        if c.declined:
            row(t("Declined", "Отказ от встречи"), "N")
            for name in sorted(c.declined.values()):
                row(name.split(" (", 1)[0], "weak", name + " — " + self.consequence("declined"))
        if c.plot and c.absent:
            row(t("Away or unavailable", "Не смогли прийти"), "weak")
            for name in sorted(c.absent.values()):
                row(name.split(" (", 1)[0], "weak", name)
        for text in lines(
            t(
                "Closed meeting. For an absent agent, use Write or Meet on their scheme card.",
                "Закрытая встреча. Отсутствующим можно написать или назначить встречу в окне схемы.",
            )
            if c.plot
            else t(
                "Right-click anyone nearby to invite them to this meeting.",
                "Чтобы позвать другого человека поблизости, нажмите правой кнопкой на его портрет.",
            ),
            209,
            15,
        ):
            row(text, "weak", self.consequence("conspirators" if c.plot else "attend"))
        self.scroll("envoy_listeners", self.w - 250, 77, 232, self.h - 106, cards)

    def proposals(self):
        a, c, t = self.a, self.c, self.tr
        x = self.w - 250
        cards = []

        def row(text, style="high", tip=None):
            cards.append(
                "widget = { size = { 212 22 } " + label(1, 0, 209, text, style, 15, 22, tip=tip) + " }"
            )

        self.add(ribbon(self.w - 260, 64, 246, 38))
        self.add(
            label(
                x,
                70,
                222,
                t("Propose terms", "Предложить условия"),
                "bold",
                18,
                26,
                tip=t(*HINTS["offers"]),
            )
        )
        self.add(
            label(
                x,
                103,
                226,
                t("Choose, then send in chat", "Выберите и отправьте"),
                "weak",
                15,
                21,
                tip=t(*HINTS["offers"]),
            )
        )
        last = None
        for i, item in enumerate(a.proposals().values()):
            code = item.code
            if code in separate_peace.PRICES:
                section = t("Leave this war", "Выход из войны")
            elif code in intrigue.JOBS:
                section = t("Conspiracy", "Заговор")
            elif code in intrigue.PATRONS:
                section = t("At court", "При дворе")
            elif code in obligations.CLAIMS:
                section = obligations.summary(code, a.ru)
            elif code in estates.BUSINESS:
                section = t("Realm affairs", "Дела державы")
            elif code in DUTIES:
                section = t("Duties", "Поручения")
            elif code in WORKS:
                section = t("Build", "Строительство")
            elif code in FORMS:
                section = t("Discuss in CK3", "Оформить в игре")
            else:
                section = t("Terms", "Условия")
            name = c.people[item.role]["name"]
            if (name, section) != last:
                last = name, section
                if code in obligations.CLAIMS:
                    row(section, "bold", t(*HINTS["favours"]))
                else:
                    row(section + " · " + name.split(" (")[0], "bold", name + " · " + section)
            detail = item.detail(a.ru)
            if code in separate_peace.PRICES:
                title = separate_peace.label(item, a.ru)
            elif code in intrigue.JOBS or code in intrigue.PATRONS:
                title = intrigue.title(item, a.ru)
            elif code in obligations.CLAIMS:
                title = obligations.label(item, a.ru)
            elif code in estates.BUSINESS:
                title = estates.label(item, a.ru)
            elif code in WORKS:
                title = detail.split(" · ", 1)[1]
            elif code in FORMS:
                title = t(*FORMS[code])
            elif code in MEASURES and code not in ("pact", "tribute", "pledge", "patronage"):
                title = t(*MEASURES[code])
            else:
                title = detail.split(t(" · Replaces ", " · Заменит "))[0]
            body = lines(title, 189, 14, resources=True)
            height = 10 + 18 * len(body)
            button = self.button(
                0,
                0,
                211,
                title,
                "bid_" + str(i),
                height,
                a.attached == item,
                hint="offers",
                card=name + " · " + detail,
            )
            labels = "".join(
                label(7, 5 + 18 * n, 196, part, "high", 14, 18, "center", resources=True, passive=True)
                for n, part in enumerate(body)
            )
            cards.append(f"widget = {{ size = {{ 212 {height + 1} }} {button} {labels} }}")
        if not cards:
            row(t("No current terms", "Нет доступных условий"), "weak")
        self.scroll("envoy_terms", x, 136, 232, self.h - 161, cards)

    def attendance(self, y, *, great=False, voting=False):
        """Keep the people who can hear the ruler visible after the first message."""
        a, c, t = self.a, self.c, self.tr
        seats = c.members("council")
        guests = c.great_guests() if great else []
        left = self.w - 260

        def title(text, tip):
            nonlocal y
            self.add(ribbon(left, y, 246, 29))
            self.add(label(left + 6, y, 234, text, "high", 17, 29, "center", tip=tip, flavor=True))
            y += 32

        def portraits(roles):
            nonlocal y
            for i, role in enumerate(roles):
                p = c.people[role]
                name = p.get("first") or p["name"].split(" (")[0].split(" of ")[0]
                guest = role in WAR_GUESTS
                tip = (t("Guest · ", "Гость · ") if guest else "") + p["name"] + " · " + a.role(role)
                if not guest and "powerful_vassal" in p.get("ties_to_ruler", ()):
                    tip += t(" · Powerful vassal", " · Влиятельный вассал")
                start = 3 * (i // 3)
                width = min(3, len(roles) - start)
                x = left + (246 - width * 80) // 2 + (i % 3) * 80
                top = y + (i // 3) * 66
                self.add(face(role, p["id"], x + 20, top + 7, 40))
                self.add(label(x + 1, top + 47, 78, name, "high", 14, 19, "center", tip=tip))
            y += ((len(roles) + 2) // 3) * 66 + 4

        if not voting:
            title(
                t(f"Present · {len(seats)}", f"Присутствуют · {len(seats)}")
                if not great
                else t(f"Councillors present · {len(seats)}", f"Советники на месте · {len(seats)}"),
                t(*HINTS["attendance"]),
            )
            if seats:
                portraits(seats)
            else:
                self.add(
                    label(
                        left + 4,
                        y,
                        238,
                        t("No councillors here", "Советников нет"),
                        "weak",
                        15,
                        26,
                        "center",
                        tip=t(*HINTS["attendance"]),
                    )
                )
                y += 30
        if great:
            tip = t(*HINTS["war_guests"])
            title(
                t(f"Advisory guests · {len(guests)}", f"Гости без голоса · {len(guests)}"),
                t("Powerful vassals", "Влиятельные вассалы") + " · " + tip,
            )
            if guests:
                portraits(guests)
            else:
                self.add(
                    label(
                        left + 4, y, 238, t("None present", "Никого нет"), "weak", 15, 25, "center", tip=tip
                    )
                )
                y += 28
        return y

    def agenda(self):
        a, c, t = self.a, self.c, self.tr
        self.add(plate(self.w - 262, 62, 250, self.h - 76))
        y = 77

        def row(s, style="high", tip=None, prefix=None, resources=False):
            nonlocal y
            self.add(
                label(self.w - 248, y, 222, s, style, 15, 22, tip=tip, prefix=prefix, resources=resources)
            )
            y += 23

        def btn(title, key, enabled=True):
            nonlocal y
            self.button(
                self.w - 254,
                y,
                234,
                title,
                key if enabled else None,
                32,
                a.motion is not None and key == "propose_" + a.motion,
                hint=key,
            )
            y += 36

        if a.sidebar == "offers" and not (a.seal or a.ballot or a.motion):
            return self.proposals()
        if a.room == "great":
            y = self.attendance(64, great=True)
            if c.agenda:
                for line in lines(c.agenda, 220, 15)[:3]:
                    row(line, "bold", tip=c.agenda)
                y += 5
            if a.ballot or a.tabled:
                btn(t("Resume debate", "К обсуждению"), "room_council")
            elif c.members("council"):
                for role, available in (
                    ("succession", c.successor and "recognised" not in c.states),
                    ("oath", "oath" not in c.states),
                    ("steward", c.terms.get("steward") == "survey"),
                    ("marshal", c.terms.get("marshal") == "muster"),
                    ("chancellor", c.terms.get("chancellor") == "reeves"),
                ):
                    if available and (role in SPECIAL or role in c.members("council")) and y < self.h - 53:
                        btn(t(*MEASURES[c.terms.get(role, role)]), "propose_" + role)
            return
        if a.room == "sitting":
            self.liege_council()
            return
        if a.room == "meeting":
            self.meeting_guests()
            return
        if a.room != "council":
            if a.inquiry:
                return self.private_inquiry()
            if a.sidebar == "dealings":
                return self.private_actions()
            if a.sidebar == "confidants":
                return self.private_advisers()
            self.button(
                self.w - 254,
                self.h - 100,
                234,
                t("Ask in confidence", "Спросить наедине"),
                "confidants" if confidants(c, a.room) and not (a.seal or a.soliciting) else None,
                34,
                hint="confidants",
            )
            self.button(
                self.w - 254,
                self.h - 60,
                234,
                t("Actions & intrigue", "Действия и интриги"),
                "dealings",
                34,
            )
            r = a.room
            p = c.people[r]
            rank = a.role(r) if r != "guest" else t("Correspondent", "Собеседник")
            for slot in intrigue.NETWORK:
                if c.contacts.get(slot, (None,))[0] == p["id"]:
                    post = (
                        t("Courtier", "Придворный")
                        if slot in intrigue.HOUSEHOLD
                        else a.role(slot.removeprefix("senior_"))
                    )
                    rank = post + t(" · Liege’s court", " · Двор сюзерена")
                    break
            self.add(backdrop(self.w - 260, 64, 246, 126, "study"))
            self.add(face(r, p["id"], self.w - 185, y - 5, 94))
            y += 97
            row(
                rank + f"    {p['opinion']:+}",
                "bold",
                prefix="opinion",
            )
            row(
                p.get("land") or p.get("culture", ""),
                tip=t("Primary title or culture", "Основной титул или культура"),
            )
            if p.get("age"):
                row(
                    t("Age ", "Возраст ") + str(p["age"]),
                    tip=t("Age at the time of this exchange.", "Возраст на момент беседы."),
                )
            row(p.get("faith", ""), tip=t("Faith", "Вера"))
            for part in lines(
                ", ".join(
                    TRAITS.get(x, x) if a.ru else x for x in p["traits"] if not x.startswith("education_")
                ).replace("_", " "),
                221,
                15,
            )[:3]:
                row(
                    part,
                    tip=t(
                        "Personality affects how this person judges you.",
                        "Свойства личности влияют на оценку ваших поступков.",
                    ),
                )
            y += 7
            for (en, ru), value in zip(
                [("Trust", "Доверие"), ("Respect", "Уважение"), ("Fear", "Страх"), ("Grievance", "Обида")],
                disposition(c, r).values(),
            ):
                self.add(label(self.w - 247, y, 155, t(en, ru), "medium", 15, 22, tip=self.consequence(en)))
                color = "medium" if not value else "P" if en in ("Trust", "Respect") and value > 0 else "N"
                self.add(
                    label(
                        self.w - 89, y, 60, f"{value:+d}", color, 16, 22, "right", tip=self.consequence(en)
                    )
                )
                y += 23
            for i, (skill, value) in enumerate(p.get("skills", {}).items()):
                self.add(
                    label(self.w - 248 + i * 45, y, 45, str(value), "high", 14, 22, prefix=skill + "_skill")
                )
            y += 28
            if p.get("public_programme") and y < 492:
                row(t("Decree · ", "Указ · ") + t(*MEASURES[p["public_programme"]]), "P")
            ties = p.get("ties_to_ruler", ())
            if y + 23 <= self.h - 108:
                introduced = "introduced_at_court" in ties
                endorsed = "recommended_by_councillor" in ties
                if introduced or endorsed:
                    if introduced and endorsed:
                        support = t("Court and council +23", "Двор и совет +23")
                    elif introduced:
                        support = t("Court introduction +8", "Представление +8")
                    else:
                        support = t("Council backing +15", "Поручительство +15")
                    row(
                        support,
                        "P",
                        tip=t(
                            "Already included in opinion. Each endorsement lasts three years. Gain 50 prestige when both are active together. You must still request an office.",
                            "Уже учтено в мнении. Каждый вид поддержки действует три года. Получив оба сразу, вы заслужите 50 престижа. О должности нужно просить отдельно.",
                        ),
                    )
            if a.ballot and r in a.ballot["votes"]:
                vote = a.ballot["votes"][r]
                row(t(*MEASURES[a.ballot["measure"]]), "bold", tip=t(*HINTS["division"]))
                row(
                    t("Last vote · ", "Голос · ") + a.vote_name(vote),
                    colour(vote),
                    tip=t(*HINTS["division"]),
                )
                if r in a.promises:
                    answer = a.promises[r]
                    row(
                        t("Private answer · ", "Личный ответ · ") + a.vote_name(answer),
                        colour(answer),
                        tip=t(*HINTS["solicit"]),
                    )
                elif not a.soliciting and not a.released:
                    for line in lines(
                        t(
                            "Choose Seek vote to make a private appeal.",
                            "Нажмите «Просить голос», чтобы заручиться поддержкой.",
                        ),
                        220,
                        15,
                    ):
                        if y + 23 <= self.h - 108:
                            row(line, "medium", tip=t(*HINTS["solicit"]))
            elif a.tabled and not a.ballot and r in c.members("council"):
                row(t("On the table", "На обсуждении"), "bold", tip=t(*HINTS["leaning"]))
                row(t(*MEASURES[c.terms.get(a.tabled, a.tabled)]))
                if r in a.leanings:
                    row(
                        t("Indication · ", "Склоняется · ") + a.vote_name(a.leanings[r]),
                        colour(a.leanings[r]),
                    )
                else:
                    btn(t("Sound out", "Узнать мнение"), "sound")
            elif favours := obligations.records(c, r):
                row(t("Favours", "Услуги"), "bold", tip=t(*HINTS["favours"]))
                for code in favours:
                    if y + 26 < self.h - 135:
                        row(obligations.summary(code, a.ru), "high", tip=t(*HINTS["favours"]))
                if y + 36 < self.h - 92:
                    if any(item.code in obligations.CLAIMS for item in a.proposals().values()):
                        btn(t("Discuss a favour", "Обсудить услугу"), "offers")
                    else:
                        row(
                            t("No return available", "Пока нечем ответить"),
                            "weak",
                            tip=t(*HINTS["favours"]),
                        )
            elif service := [item for item in a.proposals().values() if item.code in estates.BUSINESS]:
                row(t("Realm affairs", "Дела державы"), "bold", tip=t(*HINTS["service"]))
                for item in service[:2]:
                    if y + 26 < self.h - 135:
                        row(estates.label(item, a.ru), "high", tip=item.detail(a.ru))
                if y + 36 < self.h - 92:
                    btn(t("Discuss terms", "Обсудить условия"), "offers")
            elif mandates := [
                (index, item)
                for index, item in enumerate(a.proposals().values())
                if item.code in intrigue.JOBS or item.code in intrigue.PATRONS
            ]:
                row(t("Private business", "Личные дела"), "bold", tip=t(*HINTS["mandates"]))
                for index, item in mandates[:2]:
                    if y + 36 <= self.h - 108:
                        if item.code in intrigue.PATRONS:
                            name = intrigue.SUPPORT[intrigue.PATRONS[item.code]][a.ru]
                        else:
                            scheme, slot = intrigue.JOBS[item.code]
                            name = (
                                t(*intrigue.SCHEMES[scheme][:2]) + " · " + intrigue.AGENTS[slot][1 + a.ru]
                            )
                        key = "bid_" + str(index)
                        self.add(
                            self.button(
                                self.w - 254, y, 234, name, key, 32, card=item.detail(a.ru), hint="offers"
                            )
                        )
                        self.add(
                            label(
                                self.w - 249,
                                y,
                                224,
                                name,
                                "clickable" if key else "weak",
                                15,
                                32,
                                "center",
                                passive=True,
                            )
                        )
                        y += 36
                        if y + 23 <= self.h - 108:
                            row(item.place, "medium", tip=item.detail(a.ru))
            elif r in c.terms:
                row(t(*MEASURES[c.terms[r]]), "bold")
                description = a.describe(c.terms[r])
                parts = lines(description, 220, 15)
                available_rows = max(1, (self.h - 108 - y) // 23)
                for j, msg in enumerate(parts[:available_rows]):
                    row(
                        " ".join(parts[j:]) if j == available_rows - 1 else msg,
                        tip=description,
                        resources=True,
                    )
            return
        ordinary = not (a.motion or a.ballot or a.seal)

        def band(title, tip):
            nonlocal y
            self.add(ribbon(self.w - 260, y, 246, 38))
            self.add(label(self.w - 251, y, 229, title, "high", 19, 38, "center", tip=tip, flavor=True))
            y += 43

        great = c.major(a.motion or (a.ballot or {}).get("measure"))
        y = 64 if a.ballot else self.attendance(64, great=great)
        if ordinary:
            band(t("Ask the council", "Спросить совет"), t(*HINTS["room_council"]))
            for code, en, ru, icon in [
                ("rents", "Rents and taxes", "Доходы и налоги", "income"),
                ("safety", "Readiness for war", "Готовность к войне", "army"),
                ("review", "Review our accord", "Итоги договора", "history"),
            ]:
                self.button(
                    self.w - 254,
                    y,
                    234,
                    t(en, ru),
                    "topic_" + code if c.members("council") else None,
                    37,
                    symbol=icon,
                )
                y += 42
            y += 9
        if not a.ballot:
            band(t("Motions", "На голосование"), t(*HINTS["motions"]))
        available = bool(c.members("council")) and not a.seal and not a.ballot
        motions = [r for r in c.members("council") if r in c.terms]
        if c.reason == "war" and c.enemy and not a.released:
            motions.insert(0, "war")
        if c.successor and "recognised" not in c.states:
            motions.append("succession")
        if "oath" not in c.states:
            motions.append("oath")
        if c.business == "redress" and c.petitioner:
            motions.insert(0, "redress")
        icons = {
            "survey": "stewardship",
            "muster": "army",
            "reeves": "domain",
            "war": "declare_war",
            "succession": "county_crown",
            "oath": "war_outcome_white_peace",
            "redress": "relation",
        }
        step = min(39, (self.h - y - 16) // max(1, len(motions)))
        for r in [] if a.ballot else motions:
            code = c.terms.get(r, r)
            key = "propose_" + r
            if ordinary:
                self.add(plate(self.w - 254, y, 234, step - 3, "Light"))
                self.button(
                    self.w - 254,
                    y,
                    234,
                    t(*MEASURES[code]),
                    key if available else None,
                    step - 3,
                    hint=key,
                    symbol=icons.get(code, "other_laws"),
                    list_row=True,
                )
                y += step
            else:
                btn(t(*MEASURES[code]), key, available)
        if a.ballot:
            votes = a.ballot["votes"]
            total = len(votes)
            band(t(*MEASURES[a.ballot["measure"]]), t(*HINTS["division"]))
            passed = majority(votes)
            needed = total // 2 + 1
            yes = sum(v == "aye" for v in votes.values())
            row(
                t("Majority", "Большинство") if passed else t("No majority", "Нет большинства"),
                "P" if passed else "N",
                tip=t(*HINTS["division"]),
            )
            row(
                t(f"Support {yes} of {total}  ·  Need {needed}", f"За {yes} из {total}  ·  Нужно {needed}"),
                tip=t(*HINTS["division"]),
            )
            y += 7
            row(
                t(f"Present · {total} voters", f"Присутствуют · {total} с голосом"),
                "bold",
                tip=t(*HINTS["attendance"]),
            )
            for role in c.members("council"):
                if role not in votes:
                    continue
                person = c.people[role]
                v = votes[role]
                name = person.get("first") or person["name"].split(" (")[0]
                tip = " · ".join([person["name"], a.role(role), a.vote_name(v)])
                self.add(
                    self.button(self.w - 254, y, 234, name, "room_" + role, 35, card=tip, list_row=True)
                )
                self.add(face(role, person["id"], self.w - 250, y + 4, 27, passive=True))
                self.add(label(self.w - 215, y, 111, name, "high", 15, 35, passive=True))
                self.add(
                    label(
                        self.w - 104,
                        y,
                        78,
                        a.vote_name(v),
                        "medium" if v == "abstain" else colour(v),
                        15,
                        35,
                        "right",
                        passive=True,
                    )
                )
                y += 36
            y = self.attendance(y, great=great, voting=True)
            if a.promises:
                row(t("Call a new vote", "Голосуйте снова"), "bold")
            elif not a.seal and not a.released:
                for line in lines(
                    t("Choose a voter to speak privately.", "Выберите советника для личной беседы."),
                    220,
                    15,
                ):
                    row(line, "medium", tip=t(*HINTS["solicit"]))
            y += 8
        if c.major(a.motion or (a.ballot or {}).get("measure")):
            tip = t(*HINTS["war_guests"])
            for key, title in (
                ("ruler", t("Your crown", "Ваша корона")),
                ("liege", t("Liege’s crown", "Корона сюзерена")),
            ):
                if key in c.crown and y < self.h - 50:
                    row(title + " · " + str(c.crown[key]) + "/4", "bold", tip=t(*HINTS["crown"]))
        for key, en, ru in [
            ("conspiracy", "A plot is afoot", "Зреет заговор"),
            ("oath", "Peace oath in force", "Действует клятва мира"),
            ("broken", "Oath broken", "Клятва нарушена"),
            ("honoured", "Oath kept", "Клятва сдержана"),
            ("recognised", "Heir recognised", "Наследник признан"),
            ("amends", "Amends made", "Принесены извинения"),
        ]:
            if key in c.states and y < self.h - 50:
                row(t(en, ru), "N" if key in ("conspiracy", "broken") else "P")

        if a.leanings and not a.ballot and y < self.h - 94:
            row(t("Private indications", "Личные мнения"), "bold")
            row(a.tally(a.leanings))
            row(t("No one is bound.", "Это не обещание."), "weak", tip=t(*HINTS["leaning"]))
        if a.ballot and a.leanings:
            for r, v in a.leanings.items():
                if v != "unbound" and a.ballot["votes"].get(r) != v and y < self.h - 55:
                    row(a.role(r) + t(" changed sides", " изменил решение"), "N")
        if a.motion and not a.ballot and y < self.h - 100:
            for line in lines(
                t(
                    "Choose a councillor and sound them out before the vote.",
                    "Выберите советника слева и узнайте его мнение до голосования.",
                ),
                220,
                15,
            ):
                row(line, "weak")

    def composer(self, journey):
        # CK3 exposes a mutable edit buffer in the in-game rule view. Borrow only
        # its unsaved string and put it back on close. Never save or select a preset.
        a, t = self.a, self.tr
        owner = a.writer()
        action = f"e{self.rev}_speak"
        self.actions[action] = "speak"
        vs = "GetVariableSystem"
        content = "GetGameRules.GetPresetSaveName"
        ready = f"{vs}.HasValue('envoy_writer','{owner}')"
        valid = ready if a.attached else f"And({ready},Not(EqualTo_string({content},'')))"
        submit = f"{vs}.Set('envoy_submit',Select_CString({valid},'{action}',''))"
        target = t("Propose", "Предложить") if a.attached else t("Send", "Отправить")
        tip = t(
            "Enter to send. Words can change opinion by up to 2 for one year. Goodwill can rise once per person per day.",
            "Enter — отправить. Мнение может измениться на 1–2 на год. Улучшить его беседой можно раз в день с каждым собеседником.",
        )
        if journey:
            target = t("Queue letter", "В очередь")
            tip = t(
                "Enter to queue a letter. The same messenger takes the next letter when the previous reply arrives. You can keep writing.",
                "Enter — добавить письмо в очередь. Гонец отвезёт следующее письмо, когда вернётся с ответом. Можно писать дальше.",
            )
        self.add(f"""widget = {{
            name = "envoy_composer"
            widgetid = "envoy_composer"
            position = {{ {self.cx + 10} {self.h - 132} }} size = {{ {self.cw - 20} 44 }}
            state = {{
                name = "envoy_bind"
                trigger_when = "[And({self.visible},Not({ready}))]"
                on_start = "[{vs}.Set(Select_CString({vs}.Exists('envoy_writer'),{vs}.Get('envoy_writer'),'envoy_saved_label'),{content})]"
                on_start = "[AccessGameRules.OnPresetSaveNameChange({vs}.Get('{owner}'))]"
                on_start = "[{vs}.Set('envoy_writer','{owner}')]"
                duration = 0.05
                alpha = 1
            }}
            editbox_standard = {{
                size = {{ {self.cw - 158} 42 }}
                visible = "[{ready}]"
                datacontext = "[AccessGameRules]"
                blockoverride "editbox_properties" {{
                    name = "envoy_message"
                    focus_on_visible = yes
                    raw_tooltip = "{t(*HINTS["write"])}"
                    text = "[JominiGameRules.GetPresetSaveName]"
                    multiline = no
                    maxcharacters = 420
                    fontsize = 18
                    ontextedited = "[JominiGameRules.OnPresetSaveNameEdit]"
                    onreturnpressed = "[{submit}]"
                }}
            }}
            button_standard = {{
                name = "envoy_send"
                background = {{ using = Background_Header }}
                position = {{ {self.cw - 150} 0 }} size = {{ 130 42 }}
                raw_text = "{target}"
                raw_tooltip = "{decorate(tip, resources=True)}"
                enabled = "[{valid}]"
                onclick = "[{submit}]"
            }}
            state = {{
                name = "envoy_dispatch"
                trigger_when = "[And({self.visible},And({valid},{vs}.HasValue('envoy_submit','{action}')))]"
                on_start = "[{vs}.Clear('envoy_submit')]"
                on_start = "[{vs}.Set('envoy_speech_cmd','{action}')]"
                on_start = "[{vs}.Set('envoy_body',{content})]"
                on_start = "[GetScriptedGui('envoy_speak').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )]"
                duration = 0.05
                alpha = 1
            }}
        }}""")

    def decisions(self):
        a, c, t = self.a, self.c, self.tr
        b = a.ballot
        votes = b["votes"] if b else {}
        passed = majority(votes) if votes else False
        self.add(plate(self.cx, self.h - 188, self.cw, 174, "Light"))
        public = a.room == "council"
        if a.sidebar == "confidants" and not public and not a.inquiry:
            self.add(
                label(
                    self.cx + 14,
                    self.h - 172,
                    self.cw - 28,
                    t("Choose an adviser on the right.", "Выберите советника справа."),
                    "bold",
                    18,
                    31,
                    tip=self.consequence("confidants"),
                )
            )
            self.add(
                label(
                    self.cx + 14,
                    self.h - 135,
                    self.cw - 28,
                    t(
                        "Your original letter stays here until you return.",
                        "Ваше исходное письмо останется здесь до вашего возвращения.",
                    ),
                )
            )
            self.button(
                self.cx + 14, self.h - 88, 256, t("Back to letter", "Вернуться к письму"), "profile"
            )
            return
        sponsor = b["sponsor"] if b and (public or a.soliciting) else a.motion
        if a.offer and a.offer[0] == a.room:
            sponsor = a.offer[1]
        if a.seal:
            sponsor = a.seal[1]
        term = c.terms.get(sponsor, sponsor)
        message = (
            t(
                "The Great Council hears you. Guests advise. Only councillors vote.",
                "Вас слышит Большой совет. Голосуют только советники.",
            )
            if a.room == "great" or (public and c.major(term))
            else t("Everyone marked above hears you.", "Вас слышат все отмеченные собеседники.")
            if a.room in ("meeting", "sitting")
            else t(
                "Address the Small Council   ·   Everyone present will hear you."
                if public
                else f"Private letter to {c.people[a.room]['name']}",
                "Сообщение совету   ·   Вас услышат все присутствующие."
                if public
                else f"Личное письмо · {c.people[a.room]['name']}",
            )
        )
        status = None
        if a.room in c.routes and not (a.sounding or a.soliciting or a.inquiry):
            status = a.post.status(c, a.room)
            d = c.routes[a.room]
            message = (
                a.post.label(c, status)
                if status
                else t(
                    f"Courier · {d} day{'s' if d != 1 else ''} each way", f"Гонец · {d} дн. в одну сторону"
                )
            )
        if term in TERMS:
            message = a.describe(term)
            if sponsor not in COUNCIL:
                message = c.people[sponsor]["name"] + "   ·   " + message
        elif term == "war":
            own = c.war_balance.get("attacker", {}).get("total")
            enemy = c.war_balance.get("defender", {}).get("total")
            comparison = (
                t(f"Estimated · {own} vs {enemy}", f"Оценка · {own} против {enemy}")
                if own is not None and enemy is not None
                else ""
            )
            message = " · ".join(
                filter(
                    None,
                    (
                        c.enemy["name"],
                        t(
                            f"Own armies · {c.strength} vs {c.enemy['troops']}",
                            f"Свои войска · {c.strength} против {c.enemy['troops']}",
                        ),
                        comparison,
                        c.cause,
                    ),
                )
            )
            if "oath" in c.states:
                message = t("Break oath −20", "Нарушение клятвы −20") + "    ·    " + message
        elif term == "succession":
            message = (
                c.heir
                + "    ·    "
                + t(
                    "3 years of support (+15) or opposition (−10). Succession law stays unchanged.",
                    "На 3 года сторонникам +15 к мнению о наследнике, противникам −10. Закон не меняется.",
                )
            )
        elif term == "oath":
            message = t(
                "One year without declaring war. Keeping the oath gives +8 opinion. Breaking it costs 20 opinion.",
                "Год без объявления войны. Сдержите клятву и получите +8 к мнению, нарушите — −20.",
            )
        elif term == "redress":
            message = t(
                "−50 prestige. Supporters leave the opposition and gain +5 opinion for 1 year. The petitioner and a majority must agree.",
                "−50 престижа. Сторонники покинут оппозицию и получат +5 к мнению на год. Нужны согласие просителя и большинство.",
            )
        buttons = [(t(*MANNERS[a.approach]), "manner")]
        # Assignment terms and actions already live with the conversation.
        item = None if delegation.assignment(self.deal) else self.deal
        concluded = a.room == "sitting" and "ruling" in c.sitting
        if a.room == "sitting":
            codes = sittings.options(c)
            if concluded:
                message = t("Decree · ", "Указ · ") + sittings.receipt(c, a.ru)
                buttons = [(t("Return to my council", "Вернуться к моему совету"), "room_council")]
            elif sittings.positions(a):
                buttons += [(sittings.POLICIES[k][a.ru], "cast_" + k) for k in codes]
                buttons.append((t("Abstain", "Воздержаться"), "cast_abstain"))
                message = t(
                    "Vote once or argue further. Those who agree with your vote gain +2 opinion. Opponents lose 2 for one year.",
                    "Обсудите вопрос или голосуйте. На год мнение единомышленников о вас +2, противников −2.",
                )
            else:
                buttons.append((t("Hear the chair", "Выслушать сюзерена"), "hear_chair"))
                message = t(
                    "You speak here as your liege’s councillor.",
                    "Вы участвуете в заседании как советник сюзерена.",
                )
        elif incoming.sender(c, a.room) and incoming.opening(c, a.room, a.db.history(c, a.room)):
            message = t(*incoming.TOPICS[c.incoming["topic"]][:2])
            buttons = [
                (
                    t("Hear them out", "Выслушать")
                    if a.room == "meeting"
                    else t("Read letter", "Прочесть письмо"),
                    "hear_caller",
                )
            ]
        elif a.signing:
            message = a.signing.detail(a.ru)
            buttons = [(t("Awaiting CK3", "Ждём ответа игры"), None)]
        elif a.attached and a.attached in a.options().values():
            message = (
                t("Propose · ", "Предложить · ")
                + c.people[a.attached.role]["name"]
                + " · "
                + a.attached.detail(a.ru)
            )
            buttons.append((t("Remove terms", "Убрать условия"), "detach"))
        elif item:
            message = c.people[item.role]["name"] + " · " + item.detail(a.ru)
            buttons = [
                (t("Open in CK3", "Открыть в CK3"), "form")
                if item.code in FORMS
                else (t("Approve", "Одобрить"), "approve"),
                (t("Set aside", "Отложить"), "decline"),
            ]
            if item.code == c.terms.get(item.role):
                buttons.append((t("To council", "На совет"), "submit"))
        elif a.room == "meeting":
            message = t("Present · ", "Вас слышат · ") + ", ".join(
                c.people[r]["name"] for r in c.members("meeting")
            )
            buttons.append((t("Give the floor", "Дать слово"), "floor"))
        elif a.seal:
            buttons = [
                (
                    t("Sign", "Подписать")
                    if passed
                    else t("Overrule  +5 base tyranny", "Вопреки совету  +5 базовой тирании"),
                    "confirm",
                ),
                (t("Cancel", "Отменить"), "cancel"),
            ]
        elif a.inquiry:
            subject = c.people[a.inquiry]["name"]
            message = (
                t("For ", "Кому — ") + c.people[a.room]["name"] + t(" · About ", " · О ком — ") + subject
            )
            if a.disclose:
                message += (
                    " · "
                    + t("Will disclose", "Передадим")
                    + " — "
                    + ", ".join(t(*LEVERAGE[k][:2]) for k in sorted(c.leverage.get(a.inquiry, ())))
                )
            buttons.append((t("Return to letter", "Вернуться к письму"), "room_" + a.inquiry))
        elif public and (b or a.motion):
            if not b or a.promises:
                buttons.append((t("Vote", "Голосовать"), "vote"))
            elif term in SPECIAL:
                eligible = (
                    term == "war"
                    or term == "succession"
                    or passed
                    and (
                        term == "oath" or ("can_apologise" in c.states and votes.get(c.petitioner) == "aye")
                    )
                )
                if eligible:
                    title = {
                        "war": t("Authorise", "Разрешить"),
                        "oath": t("Swear", "Поклясться"),
                        "succession": t("Recognise", "Признать"),
                        "redress": t("Apologise", "Извиниться"),
                    }[term]
                    if not passed:
                        cost = 10 if term == "war" else 5
                        title = t("Overrule", "Настоять")
                        message = (
                            t(
                                f"Defy the vote (+{cost} base tyranny)",
                                "Вопреки совету (+" + str(cost) + " базовой тирании)",
                            )
                            + " · "
                            + message
                        )
                    buttons.append((title, "enact"))
            elif a.offer == ("council", sponsor):
                buttons.append((t("Review terms", "К печати"), "prepare"))
            elif sponsor in COUNCIL and votes.get(sponsor) != "aye":
                message = t(
                    "Sponsor refused. Argue your case or seek support in private.",
                    "Советник отказал. Приведите доводы или поговорите с ним наедине.",
                )
            buttons.append((t("Withdraw", "Отозвать"), "withdraw"))
        elif a.offer and a.offer[0] == a.room and a.room not in a.deals:
            buttons.append((t("To council", "На совет"), "submit"))
        elif not public and a.room in votes:
            if a.soliciting:
                message = t(
                    "Make a private appeal for their vote on ", "Попросите о поддержке лично. "
                ) + t(*MEASURES[term])
            elif a.room not in a.canvassed:
                buttons.append((t("Seek vote", "Просить голос"), "solicit"))
            buttons.append((t("Council", "На совет"), "room_council"))
        elif not public and a.tabled:
            buttons.append((t("Back to council", "На совет"), "room_council"))
        elif not b and a.room not in c.routes:
            buttons.append((t("Give the floor", "Дать слово"), "floor"))
        if (a.proposals() or a.sidebar == "offers") and not a.reports:
            buttons.append(
                (t("Back", "Назад") if a.sidebar == "offers" else t("Offers", "Предложения"), "offers")
            )
        if a.task:
            message = (
                (t("Speaking… ", "Слово держит ") + c.people[a.partial[-1][0]]["name"])
                if a.partial
                else a.waiting_for_reply(a.task[1], a.task[2])
            )
        if a.task and a.activity in TOPICS:
            message = t(*TOPICS[a.activity][1:])
            if a.room == "meeting" and len(c.members("meeting")) == 1:
                person = c.people[c.members("meeting")[0]]
                message = (person.get("first") or person["name"]) + " · " + message
        width = self.cw - 26
        parts = lines(message, width, 16, resources=True)
        if status and len(parts) == 1 and not term and not self.busy:
            self.add(self.journey(status, self.cx + 13, self.h - 155, width))
        for i, part in enumerate(parts[:2]):
            self.add(
                label(
                    self.cx + 13,
                    self.h - 183 + i * 22,
                    width,
                    part if not i else " ".join(parts[1:]),
                    "high",
                    16,
                    22,
                    tip=message if len(parts) > 2 else None,
                    names=self.names,
                    resources=True,
                )
            )
        if concluded:
            self.add(
                label(
                    self.cx + 13,
                    self.h - 129,
                    width,
                    t(
                        "Sitting adjourned. The decree applies to your liege for 180 days.",
                        "Заседание окончено. Указ действует во владениях сюзерена 180 дней.",
                    ),
                    "P",
                    16,
                    32,
                )
            )
        elif a.room in ("great", "council") and not c.members(a.room) and not a.reports:
            self.add(
                label(
                    self.cx + 13,
                    self.h - 132,
                    width,
                    t(
                        "No one can attend. Select a councillor to send a letter.",
                        "Сейчас никто не может прийти. Выберите советника, чтобы написать письмо.",
                    ),
                    "weak",
                    16,
                    36,
                )
            )
        elif not (self.busy or a.seal or a.reports):
            self.composer(status)
        elif a.seal and not a.signing:
            self.add(
                label(
                    self.cx + 13,
                    self.h - 129,
                    width,
                    t("Review the costs before signing.", "Проверьте условия перед подписанием."),
                    "bold",
                    17,
                    34,
                )
            )
        elif self.busy:
            self.add(label(self.cx + 13, self.h - 129, width, a.status.text, "weak", 17, 34))
        else:
            self.button(
                self.cx + 12, self.h - 128, 265, t("Return to conversation", "К переписке"), "return"
            )
        bw = (self.cw - 16) // len(buttons)
        for i, (title, action) in enumerate(buttons):
            x = self.cx + 10 + bw * i
            if action == "form" and item and item.code in FORMS and not self.busy:
                valid = f"And(Character.IsValid,EqualTo_uint32(Character.GetID,'(uint32){item.person}'))"
                valid = f"And({valid},EqualTo_CFixedPoint(GetPlayer.MakeScope.Var('envoy_ticket').GetValue,'(CFixedPoint){c.ticket}'))"
                self.add(f"""widget = {{
                    position = {{ {x} {self.h - 82} }} size = {{ {bw - 5} 34 }}
                    datacontext = "[GetPlayer.MakeScope.Var('envoy_{item.role}').Char]"
                    button_standard = {{
                        size = {{ {bw - 5} 34 }} raw_text = "{title}"
                        enabled = "[And({valid},And(Character.IsPlayerInteractionShown('{item.code}'),Character.IsPlayerInteractionValid('{item.code}')))]"
                        tooltip = "[Character.GetPlayerInteractionTooltip('{item.code}')]"
                        onclick = "[GetScriptedGui('envoy_note_action').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )]"
                        onclick = "[Character.OpenPlayerInteraction('{item.code}')]"
                        onclick = "[{self.close_calls()[0]}]"
                        onclick = "[{self.close_calls()[1]}]"
                    }}
                }}""")
            else:
                self.button(x, self.h - 82, bw - 5, title, action, 34)
        if not self.busy:
            style = "high" if a.room == "meeting" and c.invitee else "weak"
            self.engine_label(self.cx + 14, self.h - 40, 218)
            self.add(label(self.cx + 241, self.h - 44, width - 227, a.status.text, style, 15, 26, "right"))

    def follow_letter(self):
        """Ask CK3 to load a missing correspondent or open a ready original once."""
        a, c = self.a, self.c
        link = a.mail_link
        if not link or not a.reopen or self.busy or a.seal or a.ballot or a.motion or a.tabled:
            return
        root = "GetPlayer.MakeScope"
        sender = f"{root}.Var('envoy_notice_from').Char"
        scope = f"GuiScope.SetRoot({root})"
        checks = [
            "Not(GameHasMultiplePlayers)",
            f"EqualTo_uint32(GetPlayer.GetID,'(uint32){c.player_id}')",
            f"EqualTo_CFixedPoint({root}.Var('envoy_campaign').GetValue,'(CFixedPoint){c.campaign}')",
            f"EqualTo_uint32({sender}.GetID,'(uint32){link.person}')",
        ]
        if link.turn:
            gui = "envoy_correspond"
            scope += f".AddScope('envoy_addressee',{sender}.MakeScope)"
        else:
            gui = "envoy_receive_contact"
            checks.extend(
                [
                    f"{root}.Var('envoy_letter_ready').IsSet",
                    f"Not({root}.Var('envoy_contact_local').IsSet)",
                    f"EqualTo_uint32({root}.Var('envoy_caller').Char.GetID,'(uint32){link.person}')",
                    f"EqualTo_CFixedPoint({root}.Var('envoy_contact_number').GetValue,'(CFixedPoint){link.serial}')",
                    f"EqualTo_CFixedPoint({root}.Var('envoy_ink').GetValue,'(CFixedPoint){link.ink}')",
                ]
            )
        valid = f"GetScriptedGui('{gui}').IsValid({scope}.End)"
        for check in checks:
            valid = f"And({check},{valid})"
        self.add(f"""widget = {{ state = {{
            name = "envoy_follow_letter"
            trigger_when = "[And(Not(GetVariableSystem.HasValue('envoy_followed','{a.reopen}')),{valid})]"
            on_start = "[GetVariableSystem.Set('envoy_followed','{a.reopen}')]"
            on_start = "[GetScriptedGui('{gui}').Execute({scope}.End)]"
            duration = 0.05
            alpha = 1
        }} }}""")

    def build(self):
        self.deal = self.a.active_deal()
        opened = "GetVariableSystem.Exists('envoy_panel')"
        # F4 must wait for the correct audience before displaying or focusing
        # the composer. A private draft may still be in the previous layout.
        if self.a.reopen:
            opened = f"Or({opened},Not(GetVariableSystem.HasValue('envoy_reopened','{self.a.reopen}')))"
        if self.c.reason in (
            "audience",
            "assembly",
            "war",
            "private",
            "meeting",
            "summoned",
            "ruled",
            "hearing",
            "authorised",
            "sealed",
            "refused",
            "lapsed",
            "seat_lapsed",
        ):
            opened = f"Or({opened},Not(GetVariableSystem.HasValue('envoy_dismiss','{self.c.ticket}')))"
        visible = f"And(GetPlayer.IsValid,And({opened},Not(GetPlayer.MakeScope.Var('envoy_petition_open').IsSet)))"
        visible = f"And({visible}, Not(GetVariableSystem.Exists('envoy_consulting')))"
        # Native character links open a lower layer. Yield the chamber to
        # the sheet until it closes. A fresh letter takes precedence once.
        if self.c.reason in ("private", "meeting", "summoned", "ruled"):
            self.add(f"""widget = {{ state = {{
                name = "envoy_read_letter"
                trigger_when = "[And({visible},Not(GetVariableSystem.HasValue('envoy_opened_letter','{self.c.ticket}')))]"
                on_start = "[GetVariableSystem.Set('envoy_opened_letter','{self.c.ticket}')]"
                on_start = "[CloseGameView('character')]"
                on_start = "[CloseGameView('character_finder')]"
                duration = 0.05
                alpha = 1
            }} }}""")
            visible = f"And({visible},Or(Not(IsGameViewOpen('character')),Not(GetVariableSystem.HasValue('envoy_opened_letter','{self.c.ticket}'))))"
        else:
            visible = f"And({visible},Not(IsGameViewOpen('character')))"
        self.visible = visible
        self.follow_letter()
        if self.a.sent_cmd:
            # CK3 evaluates the effect after on_start. Keep the body until its
            # one-use key comes back, and never erase a newer draft.
            vs = "GetVariableSystem"
            cmd, owner = self.a.sent_cmd
            self.add(f"""widget = {{ state = {{
                name = "envoy_receipt"
                trigger_when = "[{vs}.HasValue('envoy_speech_cmd','{cmd}')]"
                on_start = "[AccessGameRules.OnPresetSaveNameChange(Select_CString(And({vs}.HasValue('envoy_writer','{owner}'),EqualTo_string(GetGameRules.GetPresetSaveName,{vs}.Get('envoy_body'))),'',GetGameRules.GetPresetSaveName))]"
                on_start = "[{vs}.Clear('{owner}')]"
                on_start = "[{vs}.Clear('envoy_speech_cmd')]"
                on_start = "[{vs}.Clear('envoy_body')]"
                duration = 0.05
                alpha = 1
            }} }}""")
        self.header()
        self.rooms()
        if self.a.reports == "missions":
            self.missions()
        elif self.a.reports in ("business", "orders"):
            self.business()
        elif self.a.reports:
            self.add(f"widget = {{ position = {{ {(self.w - 1220) // 2 + 14} -86 }} size = {{ 960 570 }}")
            if self.a.reports == "domain":
                self.accounts()
            else:
                self.intelligence()
            self.add("}")
        else:
            self.record()
        self.agenda()
        if self.a.reports not in ("business", "orders", "missions"):
            self.decisions()
        if opened.startswith("Or("):
            # Remember that an automatic audience was visible when its ticket changes.
            receipt = (
                f"""on_start = "[GetVariableSystem.Set('envoy_reopened','{self.a.reopen}')]" """
                if self.a.reopen
                else ""
            )
            self.add(f"""widget = {{
                state = {{
                    name = "envoy_remember_open"
                    trigger_when = "[{visible}]"
                    on_start = "[GetVariableSystem.Set('envoy_panel','yes')]"
                    {receipt}
                    duration = 1
                    alpha = 1
                }}
            }}""")
        other = "en" if self.a.ru else "ru"
        self.add(f"""widget = {{ state = {{
            name = "envoy_settings"
            trigger_when = "[And(GetPlayer.IsValid,EqualTo_string(Localize('envoy_locale'),'{other}'))]"
            on_start = "[GetScriptedGui('envoy_language').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )]"
            duration = 1
            alpha = 1
        }} }}""")
        if not (
            self.busy
            or self.a.ballot
            or self.a.motion
            or self.a.tabled
            or self.a.seal
            or self.a.offer
            or self.a.soliciting
            or (self.a.reports == "missions" and self.a.mission_review)
        ):
            self.add(f"""state = {{
            name = "envoy_watch"
            trigger_when = "[{visible}]"
            on_start = "[GetScriptedGui('envoy_auto_sync').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )]"
            duration = 4
            alpha = 0.999
            next = "envoy_wait"
        }}
        state = {{
            name = "envoy_wait"
            duration = 1
            alpha = 1
            next = "envoy_watch"
        }}""")
        return f"""window = {{
    name = "envoy_chamber"
    layer = top
    parentanchor = center
    position = {{ 0 0 }}
    size = {{ {self.w} {self.h} }}
    visible = "[{visible}]"
    using = Window_Background
    using = Window_Decoration
    {"".join(self.parts)}
}}
"""


def preference(a, vote):
    return a.tr("Abstains", "Воздерживается") if vote == "abstain" else a.tr("Reply ", "Ответ ") + vote


class AdvicePanel(Panel):
    def consequence(self, action):
        t = self.tr
        if action and action.startswith("pick_"):
            return t(*HINTS["pick"])
        if action == "persuade":
            return t(
                "Ask for support on grounds of goodwill and rights. Opinion may change by up to 2 for a year. Trust and respect may change.",
                "Воззвать к доброй воле и праву. Мнение может измениться на 1–2 на год. Возможны перемены в доверии и уважении.",
            )
        if action == "intimidate":
            return t(
                "Threaten dissenters. A cowed councillor loses 1 opinion for a year and gains fear and grievance. Defiance costs 2 opinion and respect.",
                "Пригрозить несогласным. Уступивший потеряет 1 к мнению на год, затаит обиду и станет бояться. Строптивый потеряет 2 к мнению и уважение к вам.",
            )
        return super().consequence(action)

    def build(self):
        d, t, c = self.a.advice, self.tr, self.c
        case = d.case or {"title": "", "replies": {}}
        self.busy |= bool(self.a.seal)
        self.add(ribbon(1, 0, 1158, 63))
        self.add(
            label(
                22,
                6,
                626,
                t("Counsel before answering", "Совет перед ответом"),
                "high",
                23,
                30,
                flavor=True,
            )
        )
        self.engine_label(666, 13, 226)
        self.add(label(23, 35, 875, case["title"], "high", 17, 23))
        self.button(
            916,
            12,
            224,
            t("Back to event", "К событию"),
            h=39,
            raw=["GetVariableSystem.Clear('envoy_consulting')"],
            hint="back",
        )
        self.add(plate(14, 74, 421, 511))
        self.add(plate(446, 74, 700, 511))
        self.add(label(28, 81, 293, t("Replies under discussion", "Возможные ответы"), "bold", 19, 27))
        self.add(label(336, 83, 82, t("Votes", "Голоса"), "weak", 15, 23, "right"))
        record = d.record if not d.job else None
        votes = (record or {}).get("advice", {})
        exposure = forecast(c, votes, d.choice) if votes and d.choice else {}
        for i, (n, reply) in enumerate(case["replies"].items()):
            y = 116 + 47 * i
            self.button(
                25,
                y,
                348,
                n + ". " + reply,
                "pick_" + n if record else None,
                42,
                d.choice == n,
                wrap=True,
                hint="pick",
            )
            self.add(
                label(
                    375,
                    y,
                    47,
                    str(list(votes.values()).count(n)) if votes else "—",
                    "P" if n in votes.values() else "weak",
                    19,
                    42,
                    "center",
                )
            )
        # Fill the space below short option lists with the actual event account.
        # Long descriptions stay available by hovering the final line.
        y = 120 + 47 * len(case["replies"])
        room = (492 - y) // 21
        account = case.get("description", "")
        if room > 1 and account:
            self.add(plate(29, y, 388, 2, "Light"))
            excerpt = lines(account, 385, 15)
            for i, row in enumerate(excerpt[:room]):
                more = i == room - 1 and len(excerpt) > room
                self.add(
                    label(
                        28,
                        y + 7 + i * 21,
                        390,
                        row + ("…" if more else ""),
                        "high",
                        15,
                        21,
                        tip=account[:1800] if more else None,
                        names=self.names,
                        resources=True,
                    )
                )
        if d.choice:
            for i, row in enumerate(lines(case["replies"][d.choice], 390, 15)[:3]):
                self.add(
                    label(28, 501 + i * 21, 390, row, "high", 15, 21, names=self.names, resources=True)
                )
            self.add(
                label(
                    28,
                    561,
                    390,
                    t("If chosen in CK3 · opinion / grievance", "При выборе в игре · мнение / обида"),
                    "bold",
                    14,
                    20,
                )
            )
        elif record:
            self.add(
                label(
                    28,
                    507,
                    390,
                    t("Select a reply to preview its cost.", "Выберите ответ, чтобы оценить последствия."),
                    "bold",
                    16,
                )
            )
            self.add(
                label(
                    28,
                    533,
                    390,
                    t("Selection alone has no effect.", "Сам выбор здесь ни к чему не обязывает."),
                )
            )
        self.add(label(462, 81, 425, t("Council deliberations", "Обсуждение в совете"), "bold", 19, 27))
        state = t("Speaking…", "Идёт обсуждение…") if d.job else t("Advisory vote", "Мнение совета")
        self.add(label(893, 82, 234, state, "P", 16, 25, "right"))
        rows = []
        speakers = [(v["role"], v["speech"]) for v in record["voices"]] if record else d.partial
        for r, speech in speakers:
            who = c.people[r]["name"] + "   ·   " + self.a.role(r)
            if r in votes:
                who += "    /    " + preference(self.a, votes[r])
            if r in d.receipts:
                who += t("   ·   opinion ", "   ·   мнение ") + f"{d.receipts[r]:+d}"
            if r in exposure:
                opinion, _, _, grudge, _ = exposure[r]
                prior = c.people[r].get("memory", {}).get("grievance", 0)
                grudge = min(20, max(0, prior + grudge)) - prior
                who += f"    →    {opinion:+d} / {grudge:+d}"
            turn = [note(who, "bold"), *(note(x) for x in lines(speech, 665, 16))]
            # Keep a whole short speech together, especially the last one.
            remaining = 19 - len(rows) % 19
            if not d.job and remaining < len(turn) <= 19:
                rows.extend([note("")] * remaining)
            rows.extend(turn)
        if d.job and not rows:
            rows.append(note(t("Waiting for the first speaker…", "Ждём первого выступления…"), "weak"))
        pages = paginate(rows, 19)
        d.page = min(d.page, len(pages) - 1)
        for i, (style, row) in enumerate(rows[-19:] if d.job else pages[d.page]):
            self.add(label(462, 116 + i * 22, 665, row, style, 16, 22, names=self.names, resources=True))
        if len(pages) > 1 and not d.job:
            self.button(461, 541, 115, t("Previous", "Назад"), "prev" if d.page else None)
            self.add(label(580, 545, 88, f"{d.page + 1} / {len(pages)}", "high", 16, 25, "center"))
            self.button(669, 541, 115, t("Next", "Далее"), "next" if d.page + 1 < len(pages) else None)
        if d.error:
            self.add(label(26, 604, 845, d.error, "N", 18, 30))
            if len(case["replies"]) > 1 and c.members("council") and not d.sequence:
                self.button(924, 601, 207, t("Try again", "Повторить"), "retry")
        elif d.sequence:
            done = len(d.receipts) == len(votes)
            msg = (
                t(
                    "Your words are remembered. Return to the event to give your answer.",
                    "Ваши слова запомнят. Вернитесь к событию, чтобы дать ответ.",
                )
                if done
                else (
                    t("Waiting for CK3 to record opinions…", "Ждём подтверждения мнений из CK3…")
                    if self.a.pending
                    else t("The change of opinion was not confirmed.", "Изменение мнений не подтверждено.")
                )
            )
            self.add(label(26, 603, 1106, msg, "P" if done else "weak", 18, 33))
        else:
            active = bool(record and d.choice)
            self.button(23, 603, 193, t("Persuade", "Убедить"), "persuade" if active else None, 40)
            self.button(224, 603, 201, t("Intimidate", "Запугать"), "intimidate" if active else None, 40)
            self.add(
                label(
                    459,
                    596,
                    669,
                    t(
                        "You may argue once. Opinion may change by up to 2 for a year.",
                        "Один спор. Мнение может измениться на 1–2 на год.",
                    ),
                    "bold",
                    16,
                    25,
                )
            )
            self.add(
                label(
                    459,
                    623,
                    669,
                    t(
                        "Your final reply affects trust and grievances. Repeated dissent can unite rivals.",
                        "Ответ влияет на доверие и обиды. Повторные отказы сближают недовольных.",
                    ),
                    "high",
                    16,
                    24,
                )
            )
        return f"""window = {{
    name = "envoy_deliberation"
    layer = confirmation
    parentanchor = center
    size = {{ 1160 666 }}
    visible = "[And(GetPlayer.IsValid, And(GetVariableSystem.Exists('envoy_consulting'), Not(GetVariableSystem.HasValue('envoy_consulting','after_{self.rev}'))))]"
    state = {{
        name = "envoy_hearing_ready"
        trigger_when = "[GetVariableSystem.Exists('envoy_consulting')]"
        on_start = "[GetVariableSystem.Set('envoy_last_case','{self.rev}')]"
        duration = 0.05
        alpha = 1
    }}
    using = Window_Background
    using = Window_Decoration
    {"".join(self.parts)}
}}
"""


class Text:
    """Minimal in-memory text buffer for the shared council controller."""

    def __init__(self):
        self.text = ""

    def configure(self, **properties):
        if "text" in properties:
            self.text = properties["text"]

    def get(self, *args):
        return self.text

    def insert(self, where, text):
        self.text = text

    def delete(self, *args):
        self.text = ""

    def focus_set(self):
        pass


EMPTY = 'widget = { name = "envoy_chamber" size = { 1 1 } visible = no }\n'
NO_HEARING = EMPTY.replace("envoy_chamber", "envoy_deliberation")


def target(profile):
    return profile / "mod/living/gui/envoy_chamber.gui"


def hearing_target(profile):
    return target(profile).with_name("envoy_deliberation.gui")


class NativeCouncil(Council):
    def setup(self, root, profile):
        self.post = Post(self)
        self.dimensions = chamber_size(profile)
        self.advice = Hearing()
        self.partial = []
        self.preview = None
        self.activity = ""
        self.input = Text()
        self.status = Text()
        self.actions = {}
        self.shown_deal = None
        self.mission_review = None
        self.reports = False
        self.page = self.turn = self.ledger_page = self.mail_page = 0
        self.browsing = False
        self.dirty = True
        self.last_status = ""
        self.sent_cmd = self.queued_cmd = None
        self.reopen = None
        self.mail_link = None
        self.sidebar = "profile"

    def writer(self):
        channel = "envoy_draft_" + "_".join(map(str, self.key()))
        if self.inquiry:
            channel += "_" + str(self.court.people[self.inquiry]["id"])
        return channel

    def finish(self):
        super().finish()
        # If a generation fails the player can edit and retry the same text.
        if self.queued_cmd and self.pending:
            self.sent_cmd = self.queued_cmd
        self.queued_cmd = None

    def add(self, *args):
        # Committed turns are rendered directly from the character's history.
        pass

    def say(self, en, ru):
        self.status.configure(text=self.tr(en, ru))

    def render(self):
        self.dirty = True

    def dispatch(self, action, message):
        if not action.startswith("mission_"):
            self.mission_review = None
        if action == "diplomacy":
            self.reports = False if self.reports == "missions" else "missions"
            return
        if action.startswith("mission_"):
            if (
                self.reports != "missions"
                or not self.court
                or self.task
                or self.order
                or self.seal
                or self.pending
                or self.confirming
                or self.released
            ):
                return
            c = self.court
            options = diplomacy.options(c)
            if action == "mission_back":
                if not self.mission_review:
                    self.reports = False
                self.mission_review = None
            elif action.startswith("mission_pick_") and action[13:].isdigit():
                i = int(action[13:])
                if i < len(options):
                    self.mission_review = (c.campaign, c.ticket, options[i])
            elif action == "mission_confirm" and self.mission_review:
                campaign, ticket, item = self.mission_review
                self.mission_review = None
                if (campaign, ticket) != (c.campaign, c.ticket) or item not in options:
                    self.say(
                        "The report changed. Check the terms again.",
                        "Донесение изменилось. Проверьте условия.",
                    )
                    return
                write_run(self.profile / "run/envoy_inbox.txt", diplomacy.instruction(c, item))
                self.order = ({"mission": True}, time.monotonic())
                self.say("Awaiting the seal…", "Ждём печати…")
            return
        if action == "scrollback":
            self.browsing = True
            return
        if action in ("prev", "next", "earlier", "later", "latest"):
            if action in ("prev", "next"):
                self.page += 1 if action == "next" else -1
            else:
                self.page = 0
                self.browsing = action != "latest"
                self.turn = (
                    0 if action == "latest" else max(0, self.turn + (12 if action == "earlier" else -12))
                )
            return
        if action.startswith("read_") and action[5:].isdecimal():
            self.post.read(self.court, int(action[5:]))
            return
        if action in ("mail_newer", "mail_older") and self.reports == "business":
            self.mail_page = max(0, self.mail_page + (1 if action == "mail_older" else -1))
            return
        if action.startswith("letter_") and action[7:].isdecimal():
            if self.reports != "business" or self.task or self.order or self.seal or self.pending:
                return
            c = self.court
            row = self.post.letter_position(c, int(action[7:]))
            if not row:
                return
            channel, seq, offset = row
            role = next(
                (r for r, p in c.people.items() if r in ALL_ROLES and str(p["id"]) == channel), None
            )
            if role:
                self.dispatch("room_" + role, "")
                if self.room == role:
                    self.turn = offset + len(self.post.pending(c, role))
                    if seq is not None:
                        self.post.read(c, seq)
            return
        if action == "hear_caller" and incoming.opening(
            self.court, self.room, self.db.history(self.court, self.room)
        ):
            self.send(True, opening=True)
            return
        if action == "hear_chair" and self.room == "sitting":
            self.send(True, opening=True)
            return
        if action.startswith("cast_") and self.room == "sitting":
            if not (self.order or self.task or self.pending):
                votes = sittings.positions(self)
                script = sittings.instruction(self.court, votes, action[5:])
                write_run(self.profile / "run/envoy_inbox.txt", script)
                self.order = ({"sitting": True}, time.monotonic())
                self.say("Awaiting the decree…", "Ждём решения сюзерена…")
            return
        if action == "offers":
            self.sidebar = "profile" if self.sidebar == "offers" else "offers"
            return
        if action in ("approve", "decline"):
            self.decide_deal(action == "approve")
            return
        if action == "detach":
            self.attached = None
            return
        if action.startswith("bid_") and action[4:].isdigit():
            items = list(self.proposals().values())
            index = int(action[4:])
            if index < len(items) and not (self.task or self.pending):
                self.attached = items[index]
                self.sidebar = "profile"
                self.say(
                    "Add a message or press Propose. Nothing is signed.",
                    "Добавьте слова или нажмите «Предложить». Обязательств пока нет.",
                )
            return
        if action == "orders":
            self.reports = False if self.reports == "orders" else "orders"
            return
        if action.startswith("order_"):
            if (
                self.reports != "orders"
                or self.pending
                or self.order
                or self.seal
                or self.task
                or self.confirming
            ):
                return
            c = self.court
            if action in ("order_delegate", "order_recall", "order_stop_work"):
                script = delegation.authority(c, action[6:])
                write_run(self.profile / "run/envoy_inbox.txt", script)
                self.order = ({"authority": True}, time.monotonic())
            elif action.startswith("order_drop_"):
                role = action[11:]
                self.clear_assignment(role)
            elif action.startswith("order_sign_") and not (self.ballot or self.motion or self.tabled):
                role, _, index = action[11:].partition("_")
                options = dict(delegation.drafts(self.db.db, c)).get(role, [])
                if index.isdecimal() and int(index) < len(options):
                    self.reports = False
                    self.choose(role)
                    self.decide_deal(True, listed=options[int(index)])
            return
        if action == "business":
            self.mail_page = 0
            self.reports = False if self.reports == "business" else "business"
            return
        if action.startswith("aside_"):
            role = action[6:]
            self.private_offers.pop(role, None)
            removed = self.deals.pop(role, None)
            if delegation.assignment(removed):
                self.clear_assignment(role, expected=removed)
            if self.offer and self.offer[0] == role:
                self.offer = None
            return
        if action.startswith("act_"):
            self.dispatch("room_" + action[4:], "")
            self.sidebar = "dealings"
            return
        if action in ("reports", "domain", "return", "county_next", "county_prev"):
            if action == "reports":
                self.reports = self.reports is not True
            elif action == "return":
                self.reports = False
            elif action == "domain":
                self.reports = "domain"
                self.ledger_page = 0
            else:
                self.ledger_page += 1 if action == "county_next" else -1
            self.say("Council records", "Записи совета")
            return
        if action == "auto":
            self.automatic.set(not self.automatic.get())
            if self.automatic.get():
                self.say(
                    "War and debt will prompt a hearing.",
                    "При начале войны или появлении долга совет соберётся сам.",
                )
            else:
                self.say("Automatic hearings off.", "Автоматические слушания отключены.")
            return
        self.page = self.turn = 0
        self.browsing = False
        self.reports = False
        if action in ("profile", "dealings", "confidants"):
            self.sidebar = action
        elif action.startswith("consult_"):
            who = action[8:]
            if not self.inquiry and who in confidants(self.court, self.room):
                subject = self.room
                self.choose(who)
                if self.room == who:
                    self.inquiry = subject
                    self.sidebar = "profile"
                    self.say(
                        "Only your adviser hears this. No letters are forwarded.",
                        "Ваши слова услышит только советник. Письма останутся у вас.",
                    )
        elif action == "disclose" and self.inquiry:
            self.disclose = not self.disclose
        elif action.startswith("ask_") and self.inquiry and action[4:] in QUESTIONS:
            words = self.tr(*QUESTIONS[action[4:]][2:]).format(name=self.court.people[self.inquiry]["name"])
            self.input.insert("1.0", words)
            self.send()
        elif action.startswith("room_"):
            self.sidebar = "profile"
            if action == "room_meeting" and not self.court.available_guests():
                return
            self.choose(action[5:])
            if self.room == "great":
                self.say("Great Council", "Большой совет")
                return
            if self.room == "sitting":
                self.say("Liege’s council", "Совет сюзерена")
                return
            if self.room == "meeting":
                self.say("In person", "Личная встреча")
                return
            if self.room == "council" and self.ballot:
                self.motion = self.ballot["sponsor"]
            self.say(
                "Small Council" if self.room == "council" else "Private correspondence",
                "Малый совет" if self.room == "council" else "Личная переписка",
            )
        elif action.startswith("propose_"):
            if self.room == "great" and self.court.major(action[8:]):
                self.choose("council")
            self.propose(action[8:])
        elif action.startswith("topic_"):
            self.input.delete()
            self.prompt_topic(action[6:])
            self.send()
        elif (
            action == "sound"
            and self.tabled
            and not self.ballot
            and self.room in self.court.members("council")
            and self.room not in self.leanings
        ):
            self.sounding = True
            self.input.insert(
                "1.0",
                self.tr(
                    "Between us, would you support this proposal? What weighs most with you?",
                    "Скажи мне наедине, поддержишь ли ты это предложение? Что для тебя важнее всего?",
                ),
            )
            self.send()
        elif action == "speak":
            requested = None
            if self.attached:
                item = self.attached
                if item not in self.options().values():
                    self.say("Check the current terms.", "Проверьте условия.")
                    return
                requested = next(k for k, v in self.options().items() if v == item)
                person = self.court.people[item.role]
                name = person.get("first", person["name"])
                message = name + ", " + item.question(self.ru) + " " + message
                self.attached = None
            if message.strip():
                self.input.insert("1.0", message.strip())
                if self.room == "council" and self.ballot:
                    self.motion = self.ballot["sponsor"]
                self.send(requested=requested)
            else:
                self.say("No message sent.", "Речь отменена.")
        elif action == "manner":
            self.change_manner()
        elif action == "floor":
            self.send(True)
        elif action == "withdraw":
            self.propose(None)
        elif action == "vote":
            self.input.delete()
            if self.ballot:
                self.motion = self.ballot["sponsor"]
            self.send()
        elif action == "submit":
            self.submit_offer()
        elif action == "solicit":
            self.solicit()
        elif action == "prepare":
            self.prepare()
            if self.seal:
                self.say(
                    "Sign for +2 opinion with supporters, −3 with dissenters for 1 year. Cancel at no cost.",
                    "После подписи мнение на год у сторонников +2, у противников −3. Отмена без последствий.",
                )
        elif action == "confirm":
            self.confirm()
        elif action == "cancel":
            self.cancel()
        elif action == "enact":
            self.enact()

    def open_notice(self, fields):
        c = self.court
        if not c or self.replaying or fields[:2] != [str(c.campaign), str(c.player_id)]:
            return
        if self.task or self.order or self.confirming or self.pending or self.seal or self.hearing:
            self.say("Finish the current exchange first.", "Сначала завершите текущий разговор.")
            return
        self.actions = {}
        self.mail_link = None
        self.reopen = secrets.token_hex(6)
        self.reports = "business"
        self.mail_page = 0
        self.render()
        link = self.post.notice(c, fields)
        if not link:
            self.say("Check your correspondence.", "Проверьте входящие письма.")
            return
        if link.turn:
            self.dispatch(f"letter_{link.turn}", "")
            if not self.reports:
                return
        # A new snapshot would cancel an existing vote. Keep the inbox
        # available until the vote ends, without accepting an invitation.
        if not (self.ballot or self.motion or self.tabled):
            self.mail_link = link

    def receive(self, kind, value):
        if kind == "MAILBOX":
            self.open_notice(value)
            return
        link = self.mail_link
        if kind in ("COURT", "RESET"):
            self.mail_link = None
        if kind in ("RESET", "COURT"):
            self.mission_review = None
            if self.order and self.order[0].get("mission"):
                write_run(self.profile / "run/envoy_inbox.txt", "save_scope_as = envoy_idle\n")
                self.order = None
        if kind == "COURT" and value.reason == "orders":
            write_run(self.profile / "run/envoy_inbox.txt", "save_scope_as = envoy_idle\n")
        if kind == "COURT" and value.reason == "seat_lapsed":
            write_run(self.profile / "run/envoy_inbox.txt", "save_scope_as = envoy_idle\n")
        elif kind == "COURT" and self.order and self.order[0].get("sitting"):
            if value.reason == "sync" and value.ticket == self.court.ticket:
                # A queued refresh predating the ballot cannot acknowledge it.
                return
            self.order = None
            write_run(self.profile / "run/envoy_inbox.txt", "save_scope_as = envoy_idle\n")
            if (
                value.reason == "ruled"
                and "ruling" in value.sitting
                and value.members("sitting")
                and self.key() == (value.campaign, value.player_id, self.db.channel(value, "sitting"))
            ):
                self.db.record(
                    value,
                    "sitting",
                    {
                        "sealed": "sitting",
                        "agreement": [sittings.receipt(value), sittings.receipt(value, True)],
                        "partner": value.people["liege"]["name"],
                    },
                )
        if kind in ("COMPOSE", "NOTIFIED", "ROUTE"):
            if not self.replaying:
                if kind == "COMPOSE":
                    self.post.compose(value)
                elif kind == "NOTIFIED":
                    self.post.notified(value)
                else:
                    self.post.route(value)
            return
        if kind == "MAIL":
            if not self.replaying:
                self.post.receive(value)
            return
        if kind in ("STAKE", "RULING"):
            self.advice.receipt(self, kind, value)
            return
        if kind == "CASE":
            self.advice.open(self, value)
            return
        if kind == "REACTION" and len(value) >= 3 and str(self.advice.sequence) == value[0]:
            self.advice.receipts[value[1]] = int(value[2])
            self.advice.dirty = True
        if kind == "RESET" or (kind == "COURT" and value.reason != "sync"):
            self.advice.reset()
        if kind in ("DEFER", "DISMISSED"):
            if self.court and len(value) == 2:
                if kind == "DEFER":
                    self.say(
                        "Petition deferred. No payment or opinion change.",
                        "Прошение отложено. Золото и мнение не изменились.",
                    )
                else:
                    self.say(
                        "Petition refused. The petitioner loses 5 opinion for 1 year.",
                        "Прошение отклонено. Мнение просителя −5 на год.",
                    )
                self.render()
            return
        if kind == "LOCALE":
            if self.court and value in (["en"], ["ru"]):
                self.court.locale = value[0]
                self.ru = value == ["ru"]
                self.advice.dirty = True
                self.say("Council records", "Записи совета")
                self.render()
            return
        if kind == "OPEN":
            if self.court and value == [str(self.court.ticket)]:
                if not (
                    self.task or self.order or self.confirming or self.pending or self.seal or self.hearing
                ):
                    self.actions = {}
                    self.reports = False
                    self.sidebar = "profile"
                    self.turn = 0
                    self.browsing = False
                    if self.room != "council":
                        self.dispatch("room_council", "")
                self.reopen = secrets.token_hex(6)
                self.render()
            return
        if kind == "NATIVE":
            ticket, cmd, message = value
            if self.court and str(self.court.ticket) == ticket and cmd in self.advice.actions:
                self.advice.act(self, cmd)
                return
            if self.court and str(self.court.ticket) == ticket and cmd in self.actions:
                action = self.actions[cmd]
                self.mail_link = None
                self.actions = {}
                self.dirty = True
                if action in ("approve", "decline") and self.shown_deal != (
                    self.key(),
                    self.room,
                    self.active_deal(),
                ):
                    self.say(
                        "The proposal changed. Review it again.",
                        "Предложение изменилось. Проверьте условия.",
                    )
                    return
                if action == "speak" and (message.strip() or self.attached):
                    self.queued_cmd = cmd, self.writer()
                self.dispatch(action, message)
            return
        if kind == "COURT" and value.reason == "sync" and self.court:
            c = self.court
            # A role is not an identity. A successor cannot inherit another
            # person's offer, vote or private indication, even on the same day.
            changed = (
                value.ticket != c.ticket
                or value.sites != c.sites
                or value.work != c.work
                or value.command != c.command
                or value.diplomacy != c.diplomacy
                or value.members("council") != c.members("council")
                or value.terms != c.terms
                or value.bids != c.bids
                or value.duties != c.duties
                or {r: p["id"] for r, p in value.people.items()}
                != {r: p["id"] for r, p in c.people.items()}
            )
            still_present = True
            if self.inquiry:
                still_present = (
                    self.inquiry in value.people
                    and value.people[self.inquiry]["id"] == c.people[self.inquiry]["id"]
                    and self.room in confidants(value, self.inquiry)
                )
            if (
                still_present
                and not (
                    changed
                    and (
                        self.ballot
                        or self.tabled
                        or self.motion
                        or self.seal
                        or self.offer
                        and self.offer[0] == "council"
                    )
                )
                and (value.campaign, value.player_id) == (c.campaign, c.player_id)
                and (
                    self.room in ("council", "great")
                    or (
                        self.room == "sitting"
                        and value.members("sitting")
                        and self.db.channel(value, "sitting") == self.db.channel(c, "sitting")
                    )
                    or (
                        self.room == "meeting"
                        and [value.people[r]["id"] for r in value.members("meeting")]
                        == [c.people[r]["id"] for r in c.members("meeting")]
                    )
                    or (
                        self.room in value.people
                        and value.people[self.room]["id"] == c.people[self.room]["id"]
                    )
                )
            ):
                if changed or value.leverage != c.leverage:
                    self.disclose = False
                if changed:
                    self.private_offers.clear()
                    self.attached = None
                    self.deals.clear()
                    if self.offer and self.offer[0] != "council":
                        self.offer = None
                self.court = value
                if value.locale:
                    self.ru = value.locale == "ru"
                self.actions = {}
                self.render()
                return
        # A refusal refreshes the CK3 ticket but leaves the original audience
        # intact. Keep their proposal only while its terms and sponsor match.
        retained = keep = None
        if (
            kind == "COURT"
            and value.invitee
            and value.invitee[0] in value.declined
            and self.room == "meeting"
            and self.offer
            and self.offer[0] == "meeting"
            and value.members("meeting")
        ):
            sponsor = self.offer[1]
            if (
                self.key() == (value.campaign, value.player_id, self.db.channel(value, "meeting"))
                and sponsor in value.members("meeting")
                and (
                    (self.active_deal() and self.active_deal() in choices(value, "meeting").values())
                    or (
                        "meeting" not in self.deals
                        and sponsor in value.terms
                        and self.court.terms.get(sponsor) == value.terms[sponsor]
                    )
                )
                and self.court.people[sponsor]["id"] == value.people[sponsor]["id"]
            ):
                retained = self.offer
                keep = self.active_deal()
        if kind in ("RESET", "COURT"):
            self.actions = {}
            self.reopen = None
            self.sidebar = "profile"
            self.queued_cmd = None
            if self.preview and self.task:
                self.preview.cancel()
            self.reports = False
            self.turn = self.page = 0
            self.browsing = False
        super().receive(kind, value)
        if kind == "COURT" and value.reason == "diplomacy":
            self.reports = "missions"
            self.say("Diplomatic instructions recorded.", "Дипломатические поручения записаны.")
            self.render()
        if (
            kind == "COURT"
            and link
            and link.turn
            and value.reason == "private"
            and value.people.get("guest", {}).get("id") == link.person
        ):
            self.reports = "business"
            self.dispatch(f"letter_{link.turn}", "")
        if kind == "COURT" and value.reason == "orders":
            self.reports = "orders"
            self.render()
        if kind == "COURT" and value.reason == "seat_lapsed":
            self.say(
                "The sitting changed. No new action was taken.",
                "Состав совета изменился или заседание окончено. Действие отменено.",
            )
        if kind == "COURT" and value.reason == "ruled":
            self.say("Your liege has ruled.", "Сюзерен принял решение.")
        if kind == "COURT" and value.invitee and self.room == "meeting":
            cid, name = value.invitee
            if cid in value.declined:
                self.offer = retained
                if keep:
                    self.deals["meeting"] = keep
                self.say(f"{name} declined the invitation.", f"Приглашение отклонено · {name}")
            elif cid in value.invited:
                self.say(f"{name} joined the meeting.", f"Приглашение принято · {name}")
            else:
                self.say(f"{name} left the meeting.", f"{name} больше не участвует во встрече.")

    def inference(self, c, room):
        self.partial = []
        self.preview = super().inference(c, room)
        if (
            self.engine == "codex"
            and c.reason == "war"
            and c.enemy
            and (
                self.motion == "war"
                or (self.sounding and self.tabled == "war")
                or self.soliciting
                and (self.ballot or {}).get("sponsor") == "war"
            )
        ):
            self.preview.tools = Enquiries(self.profile, c, room, self.preview, self.db, war_only=True)
        elif (
            self.engine == "codex"
            and c.routes
            and room != "sitting"
            and not (self.motion or self.inquiry or self.sounding or self.soliciting)
        ):
            self.preview.tools = Enquiries(self.profile, c, room, self.preview, self.db)
        return self.preview

    def poll(self):
        try:
            super().poll()
            self.post.poll()
            self.advice.poll(self)
            if self.advice.dirty:
                panel = (
                    AdvicePanel(self) if self.court and (self.advice.case or self.advice.error) else None
                )
                write_run(hearing_target(self.profile), panel.build() if panel else NO_HEARING)
                self.advice.actions = panel.actions if panel else {}
                self.advice.dirty = False
            if self.task and self.preview and self.court:
                current = self.preview.read(self.court, self.room)
                if self.activity != self.preview.activity:
                    self.activity = self.preview.activity
                    self.dirty = True
                if current != self.partial:
                    self.partial = current
                    self.dirty = True
            else:
                self.partial = []
                self.activity = ""
                self.preview = None
            if self.dirty or self.last_status != self.status.text:
                panel = Panel(self) if self.court else None
                text = panel.build() if panel else EMPTY
                write_run(target(self.profile), text)
                self.actions = panel.actions if panel else {}
                self.shown_deal = (self.key(), self.room, panel.deal) if panel and panel.deal else None
                self.dirty = False
                self.last_status = self.status.text
        except (OSError, KeyError, TypeError, ValueError, AttributeError, RuntimeError, IndexError):
            self.dirty = True
            (self.profile / "native-error.log").write_text(traceback.format_exc(), encoding="utf-8")

    def close(self):
        self.advice.reset()
        if self.preview:
            self.preview.cancel()
        self.post.close()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.db.db.close()
        write_run(target(self.profile), EMPTY)
        write_run(hearing_target(self.profile), NO_HEARING)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pid", type=int)
    parser.add_argument("--lab", action="store_true")
    parser.add_argument("--engine", choices=ENGINES, default="codex")
    args = parser.parse_args()
    profile = HOME / ("lab" if args.lab else "play")
    pid = args.pid or int((profile / "game.pid").read_text())
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateMutexW.restype = ctypes.c_void_p
    mutex = api.CreateMutexW(None, False, f"Local\\CK3EnvoyNative-{profile.name}-{pid}")
    if not mutex or ctypes.get_last_error() == 183:
        return
    api.OpenProcess.restype = ctypes.c_void_p
    handle = api.OpenProcess(0x100000, False, pid)
    if not handle:
        return
    root = tk.Tcl()
    app = NativeCouncil(root, profile, args.engine)
    try:
        while api.WaitForSingleObject(ctypes.c_void_p(handle), 80) == 258:
            root.eval("update")
    finally:
        app.close()
        api.CloseHandle(ctypes.c_void_p(handle))


if __name__ == "__main__":
    main()
