"""CK3 owns every visible widget. The hidden process relays authenticated game actions."""

import argparse
import ctypes
import json
import re
import secrets
import tkinter as tk
import traceback
from pathlib import Path

from app import Council
from bridge import COUNCIL, RULERS, TERMS, write_run
from chamber import MANNERS, MEASURES, TRAITS
from deliberation import Hearing
from politics import POLICIES, SPECIAL, blocs, disposition, dossier, majority
from rulings import forecast
from stream import Preview

HOME = Path(__file__).resolve().parent


# The only executable strings in the panel are authored here. Character names,
# messages and replies may only appear in sanitised raw_text properties.
def literal(value):
    s = " ".join(str(value).split())
    return re.sub(r"[^\w .,!?:;…—–−+/%()«»’\'‑·→↔“”№&=‹›-]", " ", s).strip()


metrics = HOME / "advances.json"
ADVANCES = json.loads(metrics.read_text(encoding="utf-8")) if metrics.exists() else {}


def measure(s, size):
    return size * sum(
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


def label(x, y, w, s, style="high", size=16, height=23, align="left", tip=None):
    shown, size = fitted(s, w - 3, size, 12)
    full = literal(tip or s)
    helptext = f'raw_tooltip = "{full}"' if full != shown else "alwaystransparent = yes"
    return f"""text_single = {{
        position = {{ {x} {y} }} size = {{ {w} {height} }}
        autoresize = no align = {align} fontsize = {size} fontsize_min = 11
        {helptext} raw_text = "#{style} {shown}#!"
    }}\n"""


def plate(x, y, w, h, skin="Dark"):
    return f"""widget = {{
        position = {{ {x} {y} }} size = {{ {w} {h} }}
        alwaystransparent = yes background = {{ using = Background_Area_{skin} }}
    }}\n"""


def lines(s, width=674, size=16):
    # Split even unbroken names. Preserve every character across transcript pages.
    rest = literal(s)
    rows = []
    while rest:
        taken = 0
        used = 0
        for ch in rest:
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
        rest = rest[n:].lstrip()
    return rows or [""]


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


def transcript(a):
    c = a.court
    rows = []
    for e in a.db.history(c, a.room):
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
                        note(x, style) for x in lines((heading + "   ·   " if heading else "") + value)
                    )
        if "matter" in e:
            turn.extend(note(x, "bold") for x in lines(e["matter"]["title"]))
            for k, reply in e["matter"]["replies"].items():
                turn.extend(note(x) for x in lines(k + ". " + reply))
        if e.get("ruler"):
            turn.append(note(c.player + "    ·    " + a.tr(*MANNERS[e.get("approach", "speak")]), "bold"))
            turn += [note(x) for x in lines(e["ruler"])]
        if "measure" in e:
            turn.append(note(a.tr(*MEASURES[e["measure"]]) + "     " + a.tally(e["votes"]), "bold"))
        for speaker in e.get("voices", []):
            r = speaker["role"]
            vote = e.get("votes", {}).get(r)
            heading = speaker["name"] + "   ·   " + a.role(r)
            if vote:
                heading += "    /    " + a.vote_name(vote)
            if r in e.get("advice", {}):
                heading += "    /    " + preference(a, e["advice"][r])
            turn.extend(note(x, colour(vote) if vote else "bold") for x in lines(heading))
            turn.extend(note(x) for x in lines(speaker["speech"]))
        if "commitment" in e:
            turn.append(
                note(
                    a.tr("Private answer", "Личный ответ") + "    ·    " + a.vote_name(e["commitment"]),
                    colour(e["commitment"]),
                )
            )
        if "sealed" in e:
            turn.append(
                note(
                    "   ·   ".join(
                        filter(
                            None,
                            (
                                a.tr("Sealed", "Скреплено печатью"),
                                a.tr(*MEASURES[e["sealed"]]),
                                e.get("district"),
                                e.get("partner"),
                            ),
                        )
                    ),
                    "P",
                )
            )
        if turn:
            rows.append((e["date"], turn))
    return rows


class Panel:
    def __init__(self, a):
        self.a = a
        self.c = a.court
        self.tr = a.tr
        self.rev = secrets.token_hex(6)
        self.parts = []
        self.actions = {}
        self.busy = bool(a.task or a.order or a.pending or a.confirming)
        if getattr(a, "advice", None) and a.advice.job:
            self.busy = True
        self.add = self.parts.append

    def button(self, x, y, w, title, action=None, h=34, selected=False, raw=None, wrap=False):
        if action and not self.busy:
            key = f"e{self.rev}_{action}"
            self.actions[key] = action
            if action == "speak":
                calls = [
                    f"GetVariableSystem.Set('envoy_speech_cmd','{key}')",
                    f"GetVariableSystem.Set('envoy_writing','{self.rev}')",
                    "GetScriptedGui('envoy_speak').Execute( GuiScope.SetRoot( GetPlayer.MakeScope ).End )",
                ]
            else:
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
        detail = self.consequence(action)
        tip = f'raw_tooltip = "{literal(detail or full)}"' if detail or shown != full else ""
        self.add(f'''button_standard = {{
            position = {{ {x} {y} }} size = {{ {w} {h} }}
            raw_text = "{shown}" {tip}
            enabled = {"yes" if calls else "no"} down = {"yes" if selected else "no"}
            {fn}
        }}\n''')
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
                    )
                )

    def consequence(self, action):
        t = self.tr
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
        return ""

    def header(self):
        a, c, t = self.a, self.c, self.tr
        self.add(plate(0, 0, 1220, 54, "Light"))
        self.add(label(24, 10, 650, c.player + "     ·     " + c.date, "bold", 20, 34))
        self.add(
            label(
                690,
                14,
                380,
                f"{c.gold:g} "
                + t("gold", "золота")
                + f"   ({c.income - c.expenses:+.2f})    ·    {c.strength} "
                + t("troops", "воинов"),
                "high",
                16,
                27,
            )
        )
        self.button(
            1086,
            10,
            122,
            t("Close", "Закрыть"),
            raw=[
                "GetVariableSystem.Clear('envoy_panel')",
                f"GetVariableSystem.Set('envoy_dismiss','{c.ticket}')",
            ],
        )
        for i, r in enumerate(COUNCIL):
            x = 12 + 200 * i
            self.add(plate(x, 60, 195, 126, "Light" if a.room == r else "Dark"))
            if r not in c.people:
                self.add(label(x + 7, 95, 178, a.role(r), "weak", 15, 24, "center"))
                self.add(label(x + 7, 121, 178, t("Vacant", "Вакансия"), "weak", 15, 24, "center"))
                continue
            p = c.people[r]
            self.add(f"""widget = {{
                position = {{ {x + 4} 62 }} size = {{ 84 85 }}
                datacontext = "[GetPlayer.MakeScope.Var('envoy_{r}').Char]"
                visible = "[Character.IsValid]"
                portrait_head_small = {{ parentanchor = top|hcenter }}
            }}\n""")
            if r == "spymaster" and a.ru:
                self.add(label(x + 91, 62, 99, "Тайный", "bold", 14, 16))
                self.add(label(x + 91, 78, 99, "советник", "bold", 14, 16))
            else:
                self.add(label(x + 91, 68, 99, a.role(r), "bold", 15))
            self.add(
                label(
                    x + 91, 94, 99, t("Trust ", "Доверие ") + f"{disposition(c, r)['trust']:+d}", "high", 14
                )
            )
            role = next((v for v in c.members("council") if c.people[v]["id"] == p["id"]), r)
            vote = (a.ballot or {}).get("votes", {}).get(role)
            if role in a.promises:
                v = a.promises[role]
                self.add(
                    label(
                        x + 88,
                        114,
                        105,
                        (a.vote_name(v) if v == "unbound" else t("Word · ", "Слово · ") + a.vote_name(v)),
                        colour(v),
                        14,
                    )
                )
            elif vote:
                self.add(label(x + 90, 114, 102, a.vote_name(vote), colour(vote), 16))
            elif "opposition" in p.get("ties_to_ruler", ()):
                self.add(label(x + 90, 114, 102, t("Opposition", "Оппозиция"), "N", 14))
            elif p.get("snubs", 0):
                self.add(label(x + 90, 114, 102, t("Ignored ", "Отказы ") + str(p["snubs"]), "N", 14))
            self.button(x + 5, 149, 185, p["name"], "room_" + role, 32, a.room == role)

    def live_record(self):
        a, c, t = self.a, self.c, self.tr
        self.add(plate(244, 193, 707, 370))
        heading = t("Full council", "Общий совет") if a.room == "council" else c.people[a.room]["name"]
        self.add(label(259, 201, 420, heading, "bold", 19, 28))
        self.add(label(687, 202, 247, t("In session", "Идёт беседа"), "P", 16, 26, "right"))
        rows = []
        if (
            not a.task[4]
            and a.preview
            and a.preview.identity == (c.campaign, c.ticket, c.player_id, a.room)
        ):
            rows.append(note(c.player, "bold"))
            rows.extend(note(x) for x in lines(a.task[3]))
        for role, speech in a.partial:
            rows.append(note(c.people[role]["name"] + " · " + a.role(role), "bold"))
            rows.extend(note(x) for x in lines(speech))
        if not a.partial:
            rows.append(note(t("Waiting for the first speaker…", "Ждём первого выступления…"), "weak"))
        for i, (style, row) in enumerate(rows[-14:]):
            self.add(label(260, 236 + i * 22, 674, row, style, 16, 22))
        self.add(plate(260, 549, 675, 3, "Light"))

    def record(self):
        a, t, c = self.a, self.tr, self.c
        self.add(plate(244, 193, 707, 370))
        entries = transcript(a)
        a.turn = min(max(0, a.turn), max(0, len(entries) - 1))
        when, rows = entries[-1 - a.turn] if entries else (c.date, [])
        if not rows:
            rows = [
                note(
                    t("The council awaits your word.", "Совет ждёт вашего слова.")
                    if a.room == "council"
                    else t("A private audience.", "Личная аудиенция."),
                    "bold",
                ),
                note(
                    t(
                        "Choose Speak to write a message. Only the people present will hear it.",
                        "Нажмите «Говорить», чтобы обратиться к собеседникам.",
                    )
                ),
                note(
                    t(
                        "Pause the game while waiting for an answer.",
                        "Оставьте игру на паузе до получения ответа.",
                    ),
                    "weak",
                ),
            ]
        pieces = paginate(rows)
        pages = len(pieces)
        a.page = max(0, min(a.page, pages - 1))
        heading = t("Full council", "Общий совет") if a.room == "council" else c.people[a.room]["name"]
        self.add(label(259, 201, 402, heading, "bold", 19, 28))
        self.add(
            label(
                668,
                204,
                262,
                when + f"    ·    {len(entries) - a.turn if entries else 0} / {len(entries)}",
                "weak",
                15,
                22,
                "right",
            )
        )
        for i, (style, s) in enumerate(pieces[a.page]):
            self.add(label(260, 235 + i * 22, 674, s, style, 16, 22))
        self.button(
            255, 526, 127, t("Earlier", "Ранее"), "earlier" if a.turn + 1 < len(entries) else None, 30
        )
        self.button(386, 526, 127, t("Later", "Позже"), "later" if a.turn else None, 30)
        self.button(529, 526, 140, t("Latest", "Последнее"), "latest" if a.turn or a.page else None, 30)
        self.button(690, 526, 68, "‹", "prev" if a.page else None, 30)
        self.add(label(762, 529, 96, f"{a.page + 1} / {pages}", "high", 16, 22, "center"))
        self.button(868, 526, 69, "›", "next" if a.page + 1 < pages else None, 30)

    def rooms(self):
        a, t, c = self.a, self.tr, self.c
        self.add(plate(12, 193, 225, 470))
        self.button(20, 201, 209, t("Full council", "Общий совет"), "room_council", 35, a.room == "council")
        self.add(label(25, 244, 203, t("Private audiences", "Личные встречи"), "bold"))
        y = 273
        seen = set()
        for r in (*RULERS, "guest"):
            if r not in c.people:
                continue
            p = c.people[r]
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            self.add(label(26, y, 200, a.role(r) + f"    {p['opinion']:+d}", "weak", 14, 18))
            key = next((k for k in c.members("council") if c.people[k]["id"] == p["id"]), r)
            self.button(20, y + 21, 209, p["name"], "room_" + key, 31, a.room == key)
            y += 56
        self.button(20, 562, 209, t("Reports & accounts", "Отчёты и казна"), "reports", 37, a.reports)
        self.button(
            20,
            606,
            209,
            t("War & debt hearings", "Война и долги") + (" +" if a.automatic.get() else " −"),
            "auto",
            36,
            a.automatic.get(),
        )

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
            )
        )
        self.add(
            label(
                261, 239, 670, t("Heir   ", "Наследник   ") + (c.heir or "—") + "      " + (c.sibling or "")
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
            self.add(label(260, y, 670, "   ·   ".join([p["name"], str(d["troops"]), *ties])))
            y += 31
        self.button(260, 517, 250, t("Return to the debate", "Вернуться к беседе"), "reports")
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
            self.add(label(260 + 223 * i, 260, 215, text, "high", 16))
        for x, width, en, ru in (
            (260, 310, "County", "Графство"),
            (583, 133, "Control", "Контроль"),
            (731, 195, "Baseline", "Базовый контроль"),
        ):
            self.add(label(x, 294, width, t(en, ru), "bold", 16))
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
        self.button(703, 517, 65, "‹", "county_prev" if a.ledger_page else None)
        self.add(label(772, 521, 84, f"{a.ledger_page + 1} / {pages}", "high", 16, 23, "center"))
        self.button(859, 517, 65, "›", "county_next" if a.ledger_page + 1 < pages else None)

    def agenda(self):
        a, c, t = self.a, self.c, self.tr
        self.add(plate(958, 193, 250, 470))
        y = 201

        def row(s, style="high"):
            nonlocal y
            self.add(label(972, y, 222, s, style, 15, 22))
            y += 23

        def btn(title, key):
            nonlocal y
            self.button(966, y, 234, title, key, 32, a.motion is not None and key == "propose_" + a.motion)
            y += 36

        if a.room != "council":
            r = a.room
            p = c.people[r]
            row(a.role(r) + f"    {p['opinion']:+}", "bold")
            row(p.get("land") or p.get("culture", ""))
            row(p.get("faith", ""))
            for part in lines(
                ", ".join(
                    TRAITS.get(x, x) if a.ru else x for x in p["traits"] if not x.startswith("education_")
                ).replace("_", " "),
                221,
                15,
            )[:3]:
                row(part)
            y += 7
            for (en, ru), value in zip(
                [("Trust", "Доверие"), ("Respect", "Уважение"), ("Fear", "Страх"), ("Grievance", "Обида")],
                disposition(c, r).values(),
            ):
                row(t(en, ru) + f"    {value:+d}")
            row(t("Dipl. · Mar. · Stew. · Intr. · Learn.", "Дип. · Война · Упр. · Инт. · Уч."), "weak")
            row("     ·     ".join(str(x) for x in p.get("skills", {}).values()))
            if p.get("public_programme") and y < 492:
                row(t("Decree · ", "Указ · ") + t(*MEASURES[p["public_programme"]]), "P")
            if r in c.terms:
                row(t(*MEASURES[c.terms[r]]), "bold")
                description = a.describe(c.terms[r])
                parts = lines(description, 220, 15)
                for j, msg in enumerate(parts[:5]):
                    row(" ".join(parts[4:]) if j == 4 else msg)
            return
        row(t("Motions", "Предложения"), "bold")
        available = bool(c.members("council")) and not a.seal and not a.ballot
        motions = [r for r in COUNCIL if r in c.terms]
        if c.reason == "war" and c.enemy and not a.released:
            motions.insert(0, "war")
        if c.successor and "recognised" not in c.states:
            motions.append("succession")
        if "oath" not in c.states:
            motions.append("oath")
        if c.business == "redress" and c.petitioner:
            motions.insert(0, "redress")
        for r in motions:
            btn(t(*MEASURES[c.terms.get(r, r)]), "propose_" + r if available else None)
        if a.ballot:
            row(t(*MEASURES[a.ballot["measure"]]), "bold")
            row(a.tally(a.ballot["votes"]))
            row(
                t("Majority", "Большинство")
                if majority(a.ballot["votes"])
                else t("No majority", "Нет большинства"),
                "P" if majority(a.ballot["votes"]) else "N",
            )
            if a.promises:
                row(t("Call a new vote", "Голосуйте снова"), "bold")
        if not (a.seal or a.motion or a.ballot):
            row(t("Ask the council", "Спросить совет"), "bold")
            for code, en, ru in [
                ("rents", "Rents and taxes", "Доходы и налоги"),
                ("safety", "Readiness for war", "Готовность к войне"),
                ("review", "Review our accord", "Итоги договора"),
            ]:
                if y < 625:
                    btn(t(en, ru), "topic_" + code)
        for key, en, ru in [
            ("conspiracy", "A plot is afoot", "Зреет заговор"),
            ("oath", "Peace oath in force", "Действует клятва мира"),
            ("broken", "Oath broken", "Клятва нарушена"),
            ("honoured", "Oath kept", "Клятва сдержана"),
            ("recognised", "Heir recognised", "Наследник признан"),
            ("amends", "Amends made", "Принесены извинения"),
        ]:
            if key in c.states and y < 640:
                row(t(en, ru), "N" if key in ("conspiracy", "broken") else "P")

    def decisions(self):
        a, c, t = self.a, self.c, self.tr
        b = a.ballot
        votes = b["votes"] if b else {}
        passed = majority(votes) if votes else False
        self.add(plate(244, 569, 707, 94, "Light"))
        public = a.room == "council"
        sponsor = b["sponsor"] if b else a.motion
        if a.offer and a.offer[0] == a.room:
            sponsor = a.offer[1]
        if a.seal:
            sponsor = a.seal[1]
        term = c.terms.get(sponsor, sponsor)
        message = t(
            "Write to those present, or ask them to speak first.",
            "Обратитесь к присутствующим или дайте им слово.",
        )
        if term in TERMS:
            message = a.describe(term)
            if sponsor not in COUNCIL:
                message = c.people[sponsor]["name"] + "   ·   " + message
        elif term == "war":
            message = " · ".join(
                filter(None, (c.enemy["name"], f"{c.enemy['troops']} " + t("troops", "воинов"), c.cause))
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
        buttons = [(t("Speak", "Говорить"), "speak"), (t(*MANNERS[a.approach]), "manner")]
        if a.seal:
            buttons = [
                (
                    t("Sign", "Подписать")
                    if passed
                    else t("Overrule  +5 tyranny", "Вопреки совету  +5 тирании"),
                    "confirm",
                ),
                (t("Cancel", "Отменить"), "cancel"),
            ]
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
                                f"Defy the vote (+{cost} tyranny)",
                                "Вопреки совету (+" + str(cost) + " тирании)",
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
        elif a.offer and a.offer[0] == a.room:
            buttons.append((t("To council", "На совет"), "submit"))
        elif not public and a.room in votes:
            if a.soliciting:
                message = t(
                    "Make a private appeal for their vote on ", "Попросите о поддержке лично. "
                ) + t(*MEASURES[term])
            elif a.room not in a.canvassed:
                buttons.append((t("Seek vote", "Просить голос"), "solicit"))
            buttons.append((t("Council", "На совет"), "room_council"))
        elif not b:
            buttons.append((t("Give the floor", "Дать слово"), "floor"))
        if a.task:
            message = (
                (t("Speaking… ", "Слово держит ") + c.people[a.partial[-1][0]]["name"])
                if a.partial
                else t("The court is considering your words…", "Совет обдумывает ваши слова…")
            )
        parts = lines(message, 680, 15)
        if len(parts) > 2:
            parts = lines(message, 680, 13)
        for i, part in enumerate(parts[:2]):
            self.add(
                label(
                    256,
                    574 + i * 21,
                    683,
                    part if not i else " ".join(parts[1:]),
                    "high",
                    15,
                    21,
                    tip=message if len(parts) > 2 else None,
                )
            )
        width = 688 // len(buttons)
        for i, (title, action) in enumerate(buttons):
            self.button(255 + width * i, 621, width - 5, title, action, 35)
        self.add(label(23, 671, 1170, a.status.text, "bold", 16, 28, "center"))

    def build(self):
        self.header()
        self.rooms()
        if self.a.task:
            self.live_record()
        elif self.a.reports == "domain":
            self.accounts()
        elif self.a.reports:
            self.intelligence()
        else:
            self.record()
        self.agenda()
        self.decisions()
        opened = "GetVariableSystem.Exists('envoy_panel')"
        if self.c.reason in (
            "audience",
            "war",
            "private",
            "hearing",
            "authorised",
            "sealed",
            "refused",
            "lapsed",
        ):
            opened = f"Or({opened},Not(GetVariableSystem.HasValue('envoy_dismiss','{self.c.ticket}')))"
        visible = f"And(GetPlayer.IsValid,And({opened},And(Not(GetPlayer.MakeScope.Var('envoy_petition_open').IsSet),Not(GetVariableSystem.HasValue('envoy_writing','{self.rev}')))))"
        visible = f"And({visible}, Not(GetVariableSystem.Exists('envoy_consulting')))"
        if opened.startswith("Or("):
            # Remember that an automatic audience was visible when its ticket changes.
            self.add(f"""widget = {{
                state = {{
                    name = "envoy_remember_open"
                    trigger_when = "[{visible}]"
                    on_start = "[GetVariableSystem.Set('envoy_panel','yes')]"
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
            self.busy or self.a.ballot or self.a.motion or self.a.seal or self.a.offer or self.a.soliciting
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
    position = {{ 0 29 }}
    size = {{ 1220 710 }}
    visible = "[{visible}]"
    background = {{ using = Background_Area_Solid }}
    {"".join(self.parts)}
}}
"""


def preference(a, vote):
    return a.tr("Abstains", "Воздерживается") if vote == "abstain" else a.tr("Reply ", "Ответ ") + vote


class AdvicePanel(Panel):
    def consequence(self, action):
        t = self.tr
        if action == "persuade":
            return t(
                "Ask for support on grounds of goodwill and rights. Each councillor gains or loses 1–2 opinion for a year. Trust and respect may change.",
                "Воззвать к доброй воле и праву. Мнение каждого советника изменится на 1–2 на год. Возможны перемены в доверии и уважении.",
            )
        if action == "intimidate":
            return t(
                "Threaten dissenters. A cowed councillor loses 1 opinion for a year and gains fear and grievance. Defiance costs 2 opinion and respect.",
                "Пригрозить несогласным. Уступивший потеряет 1 к мнению на год, затаит обиду и станет бояться. Строптивый потеряет 2 к мнению и уважение к вам.",
            )
        return ""

    def build(self):
        d, t, c = self.a.advice, self.tr, self.c
        case = d.case or {"title": "", "replies": {}}
        self.busy |= bool(self.a.seal)
        self.add(plate(0, 0, 1160, 63, "Light"))
        self.add(label(22, 6, 860, t("Counsel before answering", "Совет перед ответом"), "bold", 23, 30))
        self.add(label(23, 35, 875, case["title"], "high", 17, 23))
        self.button(
            916,
            12,
            224,
            t("Back to event", "К событию"),
            h=39,
            raw=["GetVariableSystem.Clear('envoy_consulting')"],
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
                    )
                )
        if d.choice:
            for i, row in enumerate(lines(case["replies"][d.choice], 390, 15)[:3]):
                self.add(label(28, 501 + i * 21, 390, row, "high", 15, 21))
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
            self.add(label(462, 116 + i * 22, 665, row, style, 16, 22))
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
                        "You may argue once. Each listener gains or loses 1–2 opinion for a year.",
                        "Один спор. Мнение каждого изменится на 1–2 на год.",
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
    background = {{ using = Background_Area_Solid }}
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
        self.advice = Hearing()
        self.partial = []
        self.preview = None
        self.input = Text()
        self.status = Text()
        self.actions = {}
        self.reports = False
        self.page = self.turn = self.ledger_page = 0
        self.dirty = True
        self.last_status = ""

    def add(self, *args):
        # Committed turns are rendered directly from the character's history.
        pass

    def say(self, en, ru):
        self.status.configure(text=self.tr(en, ru))

    def render(self):
        self.dirty = True

    def dispatch(self, action, message):
        if action in ("prev", "next", "earlier", "later", "latest"):
            if action in ("prev", "next"):
                self.page += 1 if action == "next" else -1
            else:
                self.page = 0
                self.turn = 0 if action == "latest" else self.turn + (1 if action == "earlier" else -1)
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
        self.reports = False
        if action.startswith("room_"):
            self.choose(action[5:])
            if self.room == "council" and self.ballot:
                self.motion = self.ballot["sponsor"]
            self.say(
                "Full council" if self.room == "council" else "Private audience",
                "Общий совет" if self.room == "council" else "Личная встреча",
            )
        elif action.startswith("propose_"):
            self.propose(action[8:])
        elif action.startswith("topic_"):
            self.input.delete()
            self.prompt_topic(action[6:])
            self.send()
        elif action == "speak":
            if message.strip():
                self.input.insert("1.0", message.strip())
                if self.room == "council" and self.ballot:
                    self.motion = self.ballot["sponsor"]
                self.send()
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

    def receive(self, kind, value):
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
                self.render()
            return
        if kind == "NATIVE":
            ticket, cmd, message = value
            if self.court and str(self.court.ticket) == ticket and cmd in self.advice.actions:
                self.advice.act(self, cmd)
                return
            if self.court and str(self.court.ticket) == ticket and cmd in self.actions:
                action = self.actions[cmd]
                self.actions = {}
                self.dirty = True
                self.dispatch(action, message)
            return
        if kind == "COURT" and value.reason == "sync" and self.court:
            c = self.court
            if (value.campaign, value.player_id) == (c.campaign, c.player_id) and (
                self.room == "council"
                or (
                    self.room in value.people and value.people[self.room]["id"] == c.people[self.room]["id"]
                )
            ):
                self.court = value
                if value.locale:
                    self.ru = value.locale == "ru"
                self.actions = {}
                self.render()
                return
        if kind in ("RESET", "COURT"):
            self.actions = {}
            if self.preview and self.task:
                self.preview.cancel()
            self.reports = False
            self.turn = self.page = 0
        super().receive(kind, value)

    def inference(self, c, room):
        self.partial = []
        self.preview = Preview(c, room)
        return self.preview

    def poll(self):
        try:
            super().poll()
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
                if current != self.partial:
                    self.partial = current
                    self.dirty = True
            else:
                self.partial = []
                self.preview = None
            if self.dirty or self.last_status != self.status.text:
                panel = Panel(self) if self.court else None
                text = panel.build() if panel else EMPTY
                write_run(target(self.profile), text)
                self.actions = panel.actions if panel else {}
                self.dirty = False
                self.last_status = self.status.text
        except (OSError, KeyError, TypeError, ValueError, AttributeError, RuntimeError, IndexError):
            self.dirty = True
            (self.profile / "native-error.log").write_text(traceback.format_exc(), encoding="utf-8")

    def close(self):
        self.advice.reset()
        if self.preview:
            self.preview.cancel()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.db.db.close()
        write_run(target(self.profile), EMPTY)
        write_run(hearing_target(self.profile), NO_HEARING)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pid", type=int)
    parser.add_argument("--lab", action="store_true")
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
    app = NativeCouncil(root, profile)
    try:
        while api.WaitForSingleObject(ctypes.c_void_p(handle), 80) == 258:
            root.eval("update")
    finally:
        app.close()
        api.CloseHandle(ctypes.c_void_p(handle))


if __name__ == "__main__":
    main()
