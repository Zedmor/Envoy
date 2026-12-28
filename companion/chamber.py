"""The council chamber. All ornaments are drawn in Tk, without asset files."""

import tkinter as tk

from bargains import FORMS
from bridge import COUNCIL, ROLES, RULERS, TERMS, WAR_GUESTS
from politics import POLICIES, SPECIAL, blocs, disposition, dossier, majority
from stream import ENGINE_LABELS

INK, PANEL, PAPER = "#10191e", "#19262c", "#24343a"
WHITE, DIM, GOLD, SEA = "#f4ead5", "#acbcbf", "#e6c184", "#86ccb3"
WINE, RUST, BRASS, LINE = "#773c39", "#f59c89", "#907654", "#384347"
PARCHMENT, TEXT, BROWN, TEAL = "#f1e7d0", "#342d26", "#7b412c", "#205550"
RU = dict(
    zip(
        ROLES,
        (
            "Управляющий",
            "Маршал",
            "Канцлер",
            "Тайный советник",
            "Духовник",
            "Супруги",
            "Сюзерен",
            "Вассал",
            "Собрат-вассал",
            "Сосед",
            "Собеседник",
        ),
        strict=True,
    )
)
RUTERMS = {
    "survey": "Управляющему 5 золотых. На 3 года налог с домена +12%, народное мнение −5.",
    "muster": "Маршалу 5 золотых. На 3 года ополчение +15%, налог с домена −5%.",
    "reeves": "Канцлеру 5 золотых. На 3 года базовый контроль +10 и прирост +0,2/мес. до базового уровня, ополчение −10%.",
    "patronage": "Сюзерен платит вам 15 золотых и получает право требовать услугу.",
    "pledge": "Вассалу 15 золотых. На 3 года мнение +15 и меньше интереса к фракциям.",
    "pact": "Взаимное перемирие на 3 года.",
    "tribute": "Выплатить правителю 15 золотых за обоюдное перемирие на год. Без союза.",
}
TRAITS = dict(
    zip(
        [
            "lustful",
            "chaste",
            "gluttonous",
            "temperate",
            "greedy",
            "generous",
            "lazy",
            "diligent",
            "wrathful",
            "calm",
            "patient",
            "impatient",
            "arrogant",
            "humble",
            "deceitful",
            "honest",
            "craven",
            "brave",
            "shy",
            "gregarious",
            "ambitious",
            "content",
            "arbitrary",
            "just",
            "cynical",
            "zealous",
            "paranoid",
            "trusting",
            "compassionate",
            "callous",
            "sadistic",
            "stubborn",
            "fickle",
            "eccentric",
            "vengeful",
            "forgiving",
        ],
        [
            "Похотливость",
            "Целомудрие",
            "Чревоугодие",
            "Умеренность",
            "Алчность",
            "Щедрость",
            "Лень",
            "Трудолюбие",
            "Гневливость",
            "Спокойствие",
            "Терпение",
            "Нетерпеливость",
            "Высокомерие",
            "Скромность",
            "Лживость",
            "Честность",
            "Трусость",
            "Храбрость",
            "Застенчивость",
            "Общительность",
            "Честолюбие",
            "Довольство",
            "Самодурство",
            "Справедливость",
            "Цинизм",
            "Ревностность",
            "Подозрительность",
            "Доверчивость",
            "Сострадание",
            "Черствость",
            "Садизм",
            "Упрямство",
            "Непостоянство",
            "Чудаковатость",
            "Мстительность",
            "Незлопамятность",
        ],
        strict=True,
    )
)
MANNERS = {
    "speak": ("Speak plainly", "Прямая речь"),
    "persuade": ("Persuade", "Убедить"),
    "intimidate": ("Intimidate", "Запугать"),
    "deceive": ("Deceive", "Обмануть"),
}
MEASURES = {
    "redress": ("Public amends", "Публичное извинение"),
    "tribute": ("Peace for silver", "Мир за серебро"),
    "war": ("War council", "Военный совет"),
    "oath": ("Swear a year of peace", "Клятва мира на год"),
    "succession": ("Recognise the heir", "Признать наследника"),
    "survey": ("Survey the demesne", "Перепись владений"),
    "muster": ("Call a muster", "Военные сборы"),
    "reeves": ("Local watch", "Местная стража"),
    "pledge": ("Loyalty", "Верность"),
    "pact": ("Truce", "Перемирие"),
    "patronage": ("Patronage", "Покровительство"),
}
BALLOT = {
    "unbound": ("No pledge", "Без обещания", DIM),
    "aye": ("For", "За", SEA),
    "nay": ("Against", "Против", RUST),
    "abstain": ("Abstain", "Воздерж.", DIM),
}
COLORS = dict(
    zip(
        ROLES,
        (
            "#347354",
            "#873e39",
            "#465d91",
            "#704970",
            "#98693c",
            "#377378",
            "#965037",
            "#34606c",
            "#5c7142",
            "#514c74",
            "#586675",
        ),
        strict=True,
    )
)
SKILLS = (
    ("diplomacy", "Дипломатия"),
    ("martial", "Военное дело"),
    ("stewardship", "Управление"),
    ("intrigue", "Интриги"),
    ("learning", "Учёность"),
)


def shield(parent, role, size=34):
    """Office badges with a common cut and individual charges."""
    bg = parent["bg"]
    cv = tk.Canvas(parent, width=size, height=size + 3, bg=bg, highlightthickness=0)

    def pts(*a):
        return [round(n * size / 36) for n in a]

    def line(*a, w=2):
        cv.create_line(*pts(*a), fill="#ffe1a1", width=w, capstyle="round", joinstyle="round")

    def disk(x, y, r):
        cv.create_oval(*pts(x - r, y - r, x + r, y + r), fill="#ffe1a1", outline="")

    cv.create_polygon(
        *pts(3, 3, 33, 3, 33, 17, 31, 24, 26, 30, 18, 36, 10, 30, 5, 24, 3, 17),
        fill=COLORS.get(role, WINE),
        outline=GOLD,
        width=1,
    )
    if role == "steward":
        for x, y in ((12, 13), (23, 13), (18, 23)):
            disk(x, y, 4)
    elif role == "marshal":
        for i in (-1, 1):
            line(18 + 8 * i, 10, 18 - 8 * i, 26)
            line(18 - 8 * i, 19, 18 - i, 26)
    elif role == "chancellor":
        line(18, 8, 18, 26, 12, 26, 24, 26)
        line(8, 13, 28, 13)
        for x in (11, 25):
            line(x, 14, x - 4, 21, x + 4, 21, x, 14, w=1)
    elif role == "chaplain":
        line(18, 9, 18, 27, w=3)
        line(11, 15, 25, 15, w=3)
    elif role == "spymaster":
        line(8, 16, 18, 10, 28, 16, 18, 22, 8, 16)
        disk(18, 16, 3)
    elif role in ("council", "liege"):
        line(10, 23, 8, 12, 14, 18, 18, 9, 22, 18, 28, 12, 26, 23, 10, 23)
        line(12, 26, 24, 26)
    elif role == "spouse":
        for x in (14, 22):
            cv.create_oval(*pts(x - 6, 11, x + 6, 23), outline="#ffe1a1", width=2)
    else:
        line(8, 18, 18, 10, 28, 18)
        line(10, 24, 18, 17, 26, 24)
    return cv


class Chamber:
    @staticmethod
    def frame(parent, bg, side="top", fill="x", expand=False, **kwargs):
        f = tk.Frame(parent, bg=bg, **kwargs)
        f.pack(side=side, fill=fill, expand=expand)
        return f

    @staticmethod
    def label(parent, text, color=DIM, size=13, style="normal", serif=False, **kwargs):
        return tk.Label(
            parent,
            text=text,
            fg=color,
            bg=parent["bg"],
            bd=0,
            padx=0,
            pady=0,
            anchor="w",
            justify="left",
            font=("Georgia" if serif else "Segoe UI", -size, style),
            **kwargs,
        )

    @staticmethod
    def button(parent, text, fn, bright=False):
        base = GOLD if bright else PAPER
        b = tk.Button(
            parent,
            text=text,
            command=fn,
            bg=base,
            fg=INK if bright else WHITE,
            bd=0,
            relief="flat",
            activebackground=SEA,
            activeforeground=INK,
            padx=11,
            pady=6,
            highlightthickness=0,
            cursor="hand2",
            font=("Segoe UI", -13, "bold" if bright else "normal"),
        )
        b.bind("<Enter>", lambda e: b.configure(bg="#f1d59c" if bright else "#344950"))
        b.bind("<Leave>", lambda e: b.configure(bg=base))
        return b

    def tr(self, en, ru):
        return ru if self.ru else en

    def role(self, role):
        role = role.removeprefix("bench_")
        if role in WAR_GUESTS:
            return self.tr("Invited vassal · no vote", "Гость совета · без голоса")
        if role == "visitor" or role.startswith("pin"):
            return self.tr("Guest", "Гость")
        if role == "spouse" and self.ru and self.court and role in self.court.people:
            return "Супруга" if self.court.people[role].get("sex") == "female" else "Супруг"
        return self.tr(role.title(), RU.get(role, role))

    def describe(self, term):
        detail = self.tr(TERMS[term], RUTERMS[term])
        if term == "reeves" and self.court.district:
            detail = self.court.district + "   ·   " + detail
        return detail

    def setup(self, root, profile):
        root.title("Envoy 0.8   /   Living Characters" + ("    ·    LAB" if profile.name == "lab" else ""))
        root.geometry("1160x740")
        root.minsize(1000, 660)
        root.configure(bg=INK)
        top = self.frame(root, INK, padx=17, pady=10)
        shield(top, "council", 40).pack(side="left", padx=(0, 10))
        name = self.frame(top, INK, "left", "y")
        self.label(name, "E N V O Y     /     L I V I N G   C H A R A C T E R S", GOLD, 10, "bold").pack(
            anchor="w"
        )
        self.identity = self.label(name, "", WHITE, 20, "bold", True)
        self.identity.pack(anchor="w")
        self.stats = []
        for _ in range(4):
            frame = self.frame(top, INK, "right", "y", padx=12)
            k = self.label(frame, "", DIM, 11, "bold")
            k.pack(anchor="w")
            v = self.label(frame, "", GOLD, 17, "bold", True)
            v.pack(anchor="w")
            self.stats.append((k, v))
        self.frame(root, BRASS, height=1)
        bottom = self.frame(root, INK, "bottom", padx=17, pady=6)
        self.label(bottom, ENGINE_LABELS[self.engine], DIM, 11, "bold").pack(side="right")
        self.status = self.label(bottom, "", SEA, 12, wraplength=780)
        self.status.pack(side="left")
        side = self.frame(root, PANEL, "left", "y", width=223)
        side.pack_propagate(False)
        self.navigation = tk.Canvas(side, bg=PANEL, highlightthickness=0)
        self.navigation.pack(fill="both", expand=True)
        self.people = tk.Frame(self.navigation, bg=PANEL, width=223)
        self.navigation.create_window(0, 0, window=self.people, anchor="nw", width=223)
        self.people.bind(
            "<Configure>", lambda _: self.navigation.configure(scrollregion=self.navigation.bbox("all"))
        )
        aside = self.frame(root, PANEL, "right", "y", width=255)
        aside.pack_propagate(False)
        self.ledger_scroll = tk.Canvas(aside, bg=PANEL, highlightthickness=0)
        self.ledger_scroll.pack(fill="both", expand=True)
        self.ledger = tk.Frame(self.ledger_scroll, bg=PANEL, padx=15, pady=6)
        self.ledger_scroll.create_window(0, 0, window=self.ledger, anchor="nw", width=255)
        self.ledger.bind(
            "<Configure>",
            lambda _: self.ledger_scroll.configure(scrollregion=self.ledger_scroll.bbox("all")),
        )

        def scroll_lists(event):
            for view in (self.ledger_scroll, self.navigation):
                if str(event.widget).startswith(str(view)):
                    view.yview_scroll(-1 if event.delta > 0 else 1, "units")

        root.bind_all("<MouseWheel>", scroll_lists, add="+")
        self.reports = False
        body = self.frame(root, INK, "left", "both", True, padx=15, pady=10)
        self.title = self.label(body, "", WHITE, 24, "bold", True)
        self.title.pack(fill="x")
        self.caption = self.label(body, "", DIM, 13, wraplength=480)
        self.caption.pack(fill="x", pady=(2, 9))
        controls = self.frame(body, INK, "bottom", pady=3)
        self.send_btn = self.button(controls, "", self.send, True)
        self.send_btn.pack(side="right")
        self.manner = self.button(controls, "", self.change_manner)
        self.manner.pack(side="right", padx=5)
        self.listen = self.button(controls, "", lambda: self.send(True))
        self.listen.pack(side="left")
        self.auto = tk.Checkbutton(
            controls,
            bg=INK,
            fg=DIM,
            activebackground=INK,
            activeforeground=WHITE,
            variable=self.automatic,
            selectcolor=INK,
            font=("Segoe UI", -12),
            bd=0,
        )
        self.auto.pack(side="left", padx=4)
        self.input = tk.Text(
            body,
            bg=PAPER,
            fg=WHITE,
            insertbackground=GOLD,
            bd=0,
            wrap="word",
            height=3,
            padx=12,
            pady=9,
            font=("Segoe UI", -15),
            undo=True,
            highlightcolor=BRASS,
            highlightbackground=LINE,
            highlightthickness=1,
        )
        self.input.pack(side="bottom", fill="x", pady=(8, 4))
        self.input.bind("<Return>", self.enter)
        self.terms = self.frame(body, INK, "bottom")
        folio = self.frame(body, PARCHMENT, "top", "both", True, padx=5, pady=4)
        self.scroll = tk.Text(
            folio,
            wrap="word",
            bg=PARCHMENT,
            fg=TEXT,
            padx=16,
            pady=8,
            bd=0,
            state="disabled",
            cursor="arrow",
            font=("Georgia", -16),
            height=4,
            highlightbackground="#c5af83",
            highlightthickness=1,
        )
        self.rail = tk.Canvas(folio, width=8, bg=PARCHMENT, highlightthickness=0, cursor="hand2")
        self.rail.pack(side="right", fill="y", padx=(3, 0))
        self.scroll.pack(fill="both", expand=True)

        def thumb(lo, hi):
            h = self.rail.winfo_height()
            self.rail.delete("all")
            if float(hi) - float(lo) < 0.999:
                self.rail.create_rectangle(1, h * float(lo), 6, h * float(hi), fill="#b59b70", outline="")

        def pan(e):
            lo, hi = self.scroll.yview()
            self.scroll.yview_moveto(e.y / max(1, self.rail.winfo_height()) - (hi - lo) / 2)

        self.scroll.configure(yscrollcommand=thumb)
        self.rail.bind("<Button-1>", pan)
        self.rail.bind("<B1-Motion>", pan)
        for tag, color in (
            ("you", TEAL),
            ("voice", BROWN),
            ("date", "#775e39"),
            ("note", TEAL),
            ("nay", "#9b352b"),
            ("aye", "#166644"),
            ("abstain", "#65584a"),
        ):
            self.scroll.tag_configure(
                tag,
                foreground=color,
                font=("Segoe UI", -14, "bold"),
                spacing1=9,
                spacing3=3,
                justify="center" if tag == "date" else "left",
            )
        self.scroll.tag_configure("say", spacing3=8, spacing2=4)
        self.listen.configure(text=self.tr("Give the floor", "Дать слово"))
        self.auto.configure(text=self.tr("On war or debt", "При войне или долгах"))
        self.render()

    def say(self, en, ru):
        self.status.configure(text=self.tr(en, ru))

    def add(self, content, tag):
        self.scroll.configure(state="normal")
        self.scroll.insert("end", content + "\n", tag)
        self.scroll.configure(state="disabled")
        self.scroll.see("end")

    def seat(self, role, person=None):
        selected = role == self.room
        bg = "#304146" if selected else PANEL
        row = self.frame(self.people, bg)
        self.frame(row, GOLD if selected else bg, "left", "y", width=3)
        shield(row, role, 30).pack(side="left", padx=8, pady=5)
        if person:
            self.label(
                row, f"{person['opinion']:+d}", SEA if person["opinion"] >= 0 else RUST, 13, "bold"
            ).pack(side="right", padx=(1, 8))
        names = self.frame(row, bg, "left", "both", True, pady=3)
        if person:
            short = person["name"].split(" (")[0]
            self.label(names, self.role(role), GOLD if selected else DIM, 11).pack(anchor="w")
            self.label(names, short if len(short) < 19 else short[:16] + "…", WHITE, 13, "bold").pack(
                anchor="w"
            )
        else:
            self.label(names, self.tr("Full council", "Общий совет"), GOLD, 16, "bold", True).pack(
                side="left"
            )

        def bind(node):
            node.configure(cursor="hand2")
            node.bind("<Button-1>", lambda _: self.choose(role))
            node.bind(
                "<MouseWheel>",
                lambda e: (
                    self.navigation.yview_scroll(-1 if e.delta > 0 else 1, "units")
                    if self.people.winfo_height() > self.navigation.winfo_height()
                    else None
                ),
            )
            for child in node.winfo_children():
                bind(child)

        bind(row)

    def section(self, text):
        self.label(self.ledger, text.upper(), GOLD, 12, "bold").pack(fill="x", pady=(10, 4))
        self.frame(self.ledger, LINE, height=1)

    def bar(self, caption, value, maximum=100):
        slot = self.frame(self.ledger, PANEL, pady=4)
        self.label(slot, f"{value:g}", WHITE, 13, "bold").pack(side="right")
        self.label(slot, caption, DIM, 13).pack(side="left")
        cv = tk.Canvas(self.ledger, width=218, height=4, bg=LINE, highlightthickness=0)
        cv.pack(anchor="w")
        cv.create_rectangle(
            0,
            0,
            min(218, max(1, int(218 * value / maximum))),
            4,
            fill=SEA if value / maximum >= 0.5 else GOLD,
            outline="",
        )

    def vote_name(self, v):
        return self.tr(*BALLOT[v][:2])

    def switch_reports(self):
        self.reports = not self.reports
        self.render()

    def politics_view(self, c):
        def line(text, color=WHITE):
            self.label(self.ledger, text, color, 13, wraplength=220).pack(anchor="w", pady=3)

        self.section(self.tr("Your reign", "Правление"))
        line(
            self.tr("Tyranny", "Тирания")
            + f"  {c.identity.get('tyranny', 0):g}    "
            + self.tr("Dread", "Ужас")
            + f"  {c.identity.get('dread', 0)}"
        )
        self.section(self.tr("Common interests", "Союзы на совете"))
        groups = blocs(c)
        if not groups:
            line(self.tr("No clear alignment yet.", "Явных союзов пока нет."), DIM)
        for group in groups:
            line("  ·  ".join(self.role(r) for r in group), GOLD)
        for r in c.members("council"):
            if "opposition" in c.people[r].get("ties_to_ruler", []):
                line(self.role(r) + self.tr(" joined the opposition", " в оппозиции"), RUST)
        self.section(self.tr("Succession", "Наследование"))
        line(c.heir or self.tr("No known heir", "Наследник неизвестен"))
        if c.sibling:
            line(self.tr("Another child", "Другой ребёнок") + "  ·  " + c.sibling, DIM)
        self.section(self.tr("Intelligence", "Донесения"))
        seen = set()
        for r in (*RULERS, "guest"):
            if r not in c.people or "land" not in c.people[r] or c.people[r]["id"] in seen:
                continue
            seen.add(c.people[r]["id"])
            d = dossier(c, r, self.plans)
            line(d["name"], GOLD)
            line(
                str(d["troops"])
                + self.tr(" soldiers", " воинов")
                + (self.tr("  ·  At war", "  ·  Война") if d["fighting"] else "")
            )
            if d["treaties"]:
                line(
                    "  ·  ".join(
                        self.tr("Truce", "Перемирие") if x == "truce" else self.tr("Ally", "Союз")
                        for x in d["treaties"]
                    ),
                    SEA,
                )
            if "suspected_priority" in d:
                line(self.tr("Rumour", "Слух") + "  ·  " + self.tr(*POLICIES[d["suspected_priority"]]), DIM)
            else:
                line(self.tr("Intentions unknown", "Планы неизвестны"), DIM)
        line(self.tr("Scroll for further reports", "Прокрутите список для обзора"), DIM)

    def ledger_view(self, c):
        if self.room != "council":
            person = c.people[self.room]
            traits = [
                self.tr(t.title(), TRAITS.get(t, t))
                for t in person["traits"]
                if not t.startswith("education")
            ]
            if traits:
                self.section(self.tr("Character", "Характер"))
                self.label(
                    self.ledger, "   ·   ".join(traits), WHITE, 14, "normal", True, wraplength=218
                ).pack(anchor="w", pady=6)
            self.section(self.tr("Abilities", "Способности"))
            for skill, ru in SKILLS:
                self.bar(self.tr(skill.title(), ru), person.get("skills", {}).get(skill, 0), 25)
            self.section(self.tr("Disposition", "Отношение"))
            self.label(
                self.ledger,
                f"{person['opinion']:+d}   " + self.tr("towards you", "к вам"),
                WHITE,
                16,
                "bold",
                True,
            ).pack(anchor="w", pady=6)
            for (key, value), ru in zip(
                disposition(c, self.room).items(), ("Доверие", "Уважение", "Страх", "Обида")
            ):
                row = self.frame(self.ledger, PANEL)
                self.label(row, self.tr(key.title(), ru), DIM, 13).pack(side="left")
                self.label(
                    row,
                    str(value),
                    RUST if value < 0 or key == "grievance" and value > 0 else GOLD,
                    14,
                    "bold",
                ).pack(side="right")
            if person.get("public_programme"):
                self.section(self.tr("Public decree", "Указ правителя"))
                self.label(
                    self.ledger, self.tr(*MEASURES[person["public_programme"]]), WHITE, 16, "bold", True
                ).pack(anchor="w", pady=6)
            if self.ballot and self.room in self.ballot["votes"]:
                self.section(self.tr("Motion under debate", "Предмет спора"))
                measure = self.ballot["measure"]
                title = self.tr(*MEASURES[measure])
                self.label(self.ledger, title, GOLD, 14, "bold", True, wraplength=218).pack(
                    anchor="w", pady=4
                )
                brief = self.describe(measure) if measure in TERMS else self.ballot.get("subject", "")
                if brief:
                    self.label(self.ledger, brief, WHITE, 13, wraplength=218).pack(anchor="w")
                if self.room in self.promises:
                    value = self.promises[self.room]
                    self.label(
                        self.ledger,
                        self.tr("Private answer", "Личный ответ") + "  ·  " + self.vote_name(value),
                        BALLOT[value][2],
                        13,
                        "bold",
                        wraplength=218,
                    ).pack(anchor="w", pady=5)
            elif self.room in c.terms:
                self.section(self.tr("Open for negotiation", "Для переговоров"))
                self.label(self.ledger, self.describe(c.terms[self.room]), WHITE, 13, wraplength=218).pack(
                    anchor="w", pady=5
                )
        else:
            self.button(
                self.ledger,
                self.tr("Back to motions", "К голосованиям")
                if self.reports
                else self.tr("Politics & intelligence", "Политика и разведка"),
                self.switch_reports,
            ).pack(fill="x", pady=4)
            for state, en, ru in (
                (
                    "conspiracy",
                    "Councillors are plotting. Address their grievances before next season.",
                    "Советники плетут заговор. Разберите их обиды до следующего сезона.",
                ),
                ("oath", "Peace oath in force", "Действует клятва мира"),
                ("broken", "Peace oath broken", "Клятва нарушена"),
                ("honoured", "Peace oath honoured", "Клятва сдержана"),
                ("recognised", "Heir recognised", "Наследник признан"),
                ("amends", "Public amends made", "Принесены извинения"),
            ):
                if state in c.states:
                    self.label(
                        self.ledger,
                        self.tr(en, ru),
                        RUST if state in {"conspiracy", "broken"} else SEA,
                        13,
                        "bold",
                        wraplength=218,
                    ).pack(anchor="w", pady=2)
            if self.reports:
                self.politics_view(c)
                return
            self.section(self.tr("Before the council", "На совете"))
            if c.reason == "war" and c.enemy and not self.released and self.motion != "war":
                self.button(self.ledger, self.tr(*MEASURES["war"]), lambda: self.propose("war"), True).pack(
                    fill="x", pady=4
                )
            if self.ballot:
                self.label(
                    self.ledger, self.tr(*MEASURES[self.ballot["measure"]]), WHITE, 16, "bold", True
                ).pack(anchor="w", pady=(7, 3))
                votes = self.ballot["votes"]
                for role, vote in votes.items():
                    row = self.frame(self.ledger, PANEL, pady=1)
                    self.label(row, self.vote_name(vote), BALLOT[vote][2], 13, "bold").pack(side="right")
                    self.label(row, self.role(role), DIM, 13).pack(side="left")
                    for el in [row, *row.winfo_children()]:
                        el.configure(cursor="hand2")
                        el.bind("<Button-1>", lambda e, r=role: self.scroll.yview("voice_" + r))
                self.label(self.ledger, self.tally(votes), GOLD, 13, "bold", wraplength=220).pack(
                    anchor="w", pady=5
                )
                if not self.released and not self.seal:
                    self.label(
                        self.ledger,
                        self.tr(
                            "Select a councillor on the left to seek their vote in private.",
                            "Выберите советника слева, чтобы попросить его голос наедине.",
                        ),
                        DIM,
                        13,
                        wraplength=218,
                    ).pack(anchor="w", pady=3)
                    for role, pledge in self.promises.items():
                        self.label(
                            self.ledger,
                            self.role(role) + "  ·  " + self.vote_name(pledge),
                            BALLOT[pledge][2],
                            13,
                        ).pack(anchor="w")
            if not self.ballot and not self.seal:
                if c.successor and "recognised" not in c.states:
                    self.button(
                        self.ledger, self.tr(*MEASURES["succession"]), lambda: self.propose("succession")
                    ).pack(fill="x", pady=2)
                if "oath" not in c.states:
                    self.button(self.ledger, self.tr(*MEASURES["oath"]), lambda: self.propose("oath")).pack(
                        fill="x", pady=2
                    )
            if c.programme:
                self.label(self.ledger, self.tr("In force", "В силе"), SEA, 12, "bold").pack(
                    anchor="w", pady=(7, 2)
                )
                self.label(self.ledger, self.tr(*MEASURES[c.programme]), WHITE, 17, "bold", True).pack(
                    anchor="w"
                )
                signed = next(
                    (
                        e
                        for e in reversed(self.db.history(c, "council", True))
                        if e.get("sealed") == c.programme and e.get("before")
                    ),
                    None,
                )
                if signed:
                    before = signed["before"]
                    now = c.accounts()
                    for name, label in (
                        ("gold", self.tr("Gold", "Казна")),
                        ("monthly", self.tr("Monthly", "В месяц")),
                        ("soldiers", self.tr("Troops", "Войско")),
                    ):
                        self.label(
                            self.ledger, f"{label}    {before[name]:g}   →   {now[name]:g}", DIM, 13
                        ).pack(anchor="w", pady=1)
                    self.button(
                        self.ledger,
                        self.tr("Review the outcome", "Обсудить итоги"),
                        lambda: self.prompt_topic("review"),
                    ).pack(fill="x", pady=4)
            elif not self.seal:
                options = [r for r in c.members("council") if r in c.terms]
                for r in options:
                    b = self.button(
                        self.ledger,
                        self.tr(*MEASURES[c.terms[r]]) + "   ·   5",
                        lambda role=r: self.propose(role),
                        self.motion == r,
                    )
                    b.configure(anchor="w")
                    b.pack(fill="x", pady=(5, 0))
                if not options:
                    self.label(
                        self.ledger,
                        self.tr("Motions require a sponsor and five gold.", "Нужен советник и 5 золотых."),
                        DIM,
                        13,
                        wraplength=214,
                    ).pack(anchor="w", pady=7)
                elif not self.ballot:
                    self.label(
                        self.ledger,
                        self.tr(
                            "Choose a motion to see its cost and call for a vote.",
                            "Выберите предложение, чтобы узнать условия и провести голосование.",
                        ),
                        DIM,
                        13,
                        wraplength=218,
                    ).pack(anchor="w", pady=6)
            if not self.ballot:
                self.section(self.tr("County control", "Контроль"))
                for county in sorted(c.counties, key=lambda x: x["baseline"])[:3]:
                    self.bar(county["county"][:22], county["control"])
                    old = None
                    if c.programme and signed:
                        old = next(
                            (
                                v["baseline"]
                                for v in signed["before"]["counties"]
                                if v["county"] == county["county"]
                            ),
                            None,
                        )
                    text = (
                        f"{old:g}  →  " if old is not None and old != county["baseline"] else ""
                    ) + f"{county['baseline']:g}"
                    self.label(
                        self.ledger,
                        self.tr("Baseline  ", "Базовый  ") + text,
                        SEA if "→" in text else DIM,
                        11,
                    ).pack(anchor="w")
                self.section(self.tr("Ask for counsel", "Спросить совет"))
                for code, names in (
                    ("economy", ("Increase revenue", "Как увеличить доход?")),
                    ("safety", ("Weigh the risks of war", "Стоит ли воевать?")),
                ):
                    self.button(self.ledger, self.tr(*names), lambda k=code: self.prompt_topic(k)).pack(
                        fill="x", pady=(4, 0)
                    )

    def tally(self, votes):
        count = list(votes.values())
        return "    ·    ".join(f"{self.vote_name(k)}  {count.count(k)}" for k in BALLOT if k in count)

    def decision(self, c):
        if self.order:
            self.label(self.terms, self.tr("Awaiting CK3…", "Ждём ответа CK3…"), GOLD).pack()
            return
        if self.ballot and self.room in self.ballot["votes"] and not self.released:
            title = self.tr(*MEASURES[self.ballot["measure"]])
            if self.soliciting:
                text = self.tr(
                    "Argue your case below. A promise lasts for one vote.",
                    "Изложите доводы ниже. Обещание дано на одно голосование.",
                )
            elif self.room in self.canvassed:
                text = self.tr(
                    "This councillor has heard your appeal.", "Советник уже выслушал вашу просьбу."
                )
            else:
                text = self.vote_name(self.ballot["votes"][self.room])
                self.button(
                    self.terms, self.tr("Seek their vote", "Просить голос"), self.solicit, True
                ).pack(side="right", padx=3)
            self.button(self.terms, self.tr("Council", "К совету"), lambda: self.choose("council")).pack(
                side="right"
            )
            self.label(self.terms, title + "   ·   " + text, GOLD, 13, wraplength=330).pack(
                side="left", pady=6
            )
            return
        if self.room == "council" and self.promises:
            self.label(
                self.terms,
                self.tr(
                    "Call a fresh vote to count private promises. Leave the speech blank to listen.",
                    "Проведите новое голосование с учётом обещаний. Можно обойтись без речи.",
                ),
                GOLD,
                13,
                wraplength=400,
            ).pack(side="left", pady=4)
            self.button(self.terms, self.tr("Withdraw", "Отозвать"), lambda: self.propose(None)).pack(
                side="right"
            )
            return
        if self.room == "council" and self.motion in SPECIAL:
            motion = self.motion
            detail = {
                "redress": self.tr(
                    "Spend 50 prestige. Supporters end resistance and gain +5 opinion for a year. Requires the petitioner and a majority.",
                    "Цена — 50 престижа. Согласные выйдут из оппозиции и получат +5 к мнению на год. Нужны голоса просителя и большинства.",
                ),
                "war": self.tr("Offensive war", "Наступательная война")
                + "  ·  "
                + c.enemy.get("name", "")
                + f"  ·  {c.enemy.get('troops', 0)}",
                "oath": self.tr(
                    "One year without declaring war. Keeping your word gives +8 opinion, breaking it gives −20.",
                    "Год без объявления войны. Сдержите слово и получите +8 к мнению, нарушите — −20.",
                ),
                "succession": c.heir
                + "  ·  "
                + self.tr(
                    "For three years, supporters gain +15 opinion of the heir, opponents −10. The law is unchanged.",
                    "На три года сторонникам +15 к мнению о наследнике, противникам −10. Закон не меняется.",
                ),
            }[motion]
            if motion == "war" and c.cause:
                detail += "  ·  " + c.cause
            if motion == "war" and "oath" in c.states:
                detail += self.tr("   Break oath −20", "   Нарушение клятвы −20")
            self.label(self.terms, detail, GOLD, 13, wraplength=470).pack(anchor="w", pady=4)
            self.button(self.terms, self.tr("Withdraw", "Отозвать"), lambda: self.propose(None)).pack(
                side="left"
            )
            if self.ballot and self.ballot["measure"] == motion:
                passed = majority(self.ballot["votes"])
                if motion == "redress":
                    if "can_apologise" not in c.states:
                        self.label(self.terms, self.tr("Need 50 prestige", "Нужно 50 престижа"), RUST).pack(
                            side="right"
                        )
                    elif not passed or self.ballot["votes"].get(c.petitioner) != "aye":
                        self.label(self.terms, self.tr("Consent withheld", "Нет согласия"), RUST).pack(
                            side="right"
                        )
                    else:
                        self.button(
                            self.terms, self.tr("Make amends", "Извиниться"), self.enact, True
                        ).pack(side="right")
                    return
                label = (
                    self.tr("Authorise in CK3", "Разрешить в CK3")
                    if motion == "war"
                    else self.tr("Swear publicly", "Принести клятву")
                    if motion == "oath"
                    else self.tr("Recognise", "Признать")
                )
                if not passed:
                    if motion == "oath":
                        self.label(
                            self.terms,
                            self.tr("No majority. Argue your case.", "Нет большинства. Приведите доводы."),
                            RUST,
                        ).pack(side="right")
                        return
                    label = (
                        self.tr("Overrule", "Вопреки совету")
                        + ("  +10" if motion == "war" else "  +5")
                        + self.tr(" tyranny", " тирании")
                    )
                self.button(self.terms, label, self.enact, passed).pack(side="right")
            return
        override = self.ballot and not majority(self.ballot["votes"])
        if self.seal:
            if self.confirming:
                self.label(self.terms, self.tr("Waiting for the seal…", "Ждём печати…"), GOLD).pack(pady=7)
                return
            role = self.seal[1]
            buttons = [
                (
                    self.tr("Overrule  ·  +5 tyranny", "Вопреки совету  ·  +5 тирании")
                    if override
                    else self.tr("Sign now", "Подписать"),
                    self.confirm,
                ),
                (self.tr("Cancel", "Отменить"), self.cancel),
            ]
        elif self.motion:
            role = self.motion
            buttons = [(self.tr("Withdraw", "Отозвать"), lambda: self.propose(None))]
        elif self.offer and self.offer[0] == self.room:
            role = self.offer[1]
            if self.ballot:
                buttons = [(self.tr("Prepare accord", "К печати"), self.prepare)]
            elif self.room in self.deals:
                buttons = [(self.tr("Set aside", "Отложить"), lambda: self.decide_deal(False))]
                if self.deals[self.room].code not in FORMS:
                    buttons.insert(0, (self.tr("Approve", "Одобрить"), lambda: self.decide_deal(True)))
            else:
                buttons = [(self.tr("Take to council", "На голосование"), self.submit_offer)]
        elif (
            self.ballot
            and self.room == "council"
            and self.ballot["sponsor"] in COUNCIL
            and self.ballot["votes"][self.ballot["sponsor"]] != "aye"
        ):
            self.label(
                self.terms,
                self.tr(
                    "The sponsor withheld consent. Revise your case and call another vote.",
                    "Советник не согласен. Приведите новые доводы и повторите голосование.",
                ),
                RUST,
                13,
                wraplength=450,
            ).pack(pady=6)
            return
        else:
            return
        direct = self.deals.get(self.room) if not (self.ballot or self.motion) else None
        detail = direct.detail(self.ru) if direct else self.describe(c.terms[role])
        if self.ballot or self.motion:
            detail += "  " + self.tr(
                "On signing, supporters +2, dissenters −3.",
                "При подписании сторонникам +2, противникам −3.",
            )
        if (direct.code if direct else c.terms.get(role)) == "tribute":
            detail += self.tr(" Gold remaining ", " Останется золота ") + f"{c.gold - 15:g}."
        if override:
            detail += self.tr(" Overruling adds 5 base tyranny.", " Без большинства +5 тирании.")
        self.label(
            self.terms,
            detail,
            RUST if override else GOLD,
            13,
            wraplength=max(420, self.terms.winfo_width() - 6),
        ).pack(anchor="w", pady=5)
        for i, (label, fn) in enumerate(buttons):
            self.button(self.terms, label, fn, i == 0 and not self.motion).pack(side="right", padx=2)

    def render(self):
        for panel in (self.people, self.terms, self.ledger):
            for item in panel.winfo_children():
                item.destroy()
        self.scroll.configure(state="normal")
        self.scroll.delete("1.0", "end")
        self.scroll.configure(state="disabled")
        c = self.court
        self.ledger_scroll.yview_moveto(0)
        self.manner.configure(text=self.tr(*MANNERS[self.approach]) + "  ↻")
        self.send_btn.configure(
            text=self.tr("Appeal", "Убедить")
            if self.soliciting
            else self.tr("Call a vote", "Голосовать")
            if self.motion
            else self.tr("Speak   ↵", "Сказать   ↵")
        )
        self.title.configure(text=self.tr("The council chamber", "Малый совет"))
        if not c:
            self.caption.configure(
                text=self.tr("Waiting for a landed ruler", "Ожидание правителя с владениями")
            )
            self.identity.configure(text=self.tr("No audience", "Совет не созван"))
            for k, v in self.stats:
                k.configure(text="")
                v.configure(text="")
            self.add(
                self.tr(
                    "Start or load your campaign. Click Call council in CK3 when you are ready.",
                    "Начните или загрузите игру. Когда будете готовы, нажмите «Малый совет» в CK3.",
                ),
                "say",
            )
            return
        self.identity.configure(text=c.player if len(c.player) <= 35 else c.player[:32] + "…")
        for (k, v), (label, content) in zip(
            self.stats,
            [
                (self.tr("DATE", "ДАТА"), c.date),
                (self.tr("SOLDIERS", "ВОИНОВ"), str(c.strength)),
                (self.tr("MONTHLY", "В МЕСЯЦ"), f"{c.income - c.expenses:+.2f}"),
                (self.tr("GOLD", "ЗОЛОТО"), f"{c.gold:g}"),
            ],
            strict=True,
        ):
            k.configure(text=label)
            v.configure(text=content, fg=RUST if content.startswith("-") else GOLD)
        self.seat("council")
        for group, roles in (
            (self.tr("Inner circle", "Ближний круг"), COUNCIL),
            (self.tr("Other audiences", "Аудиенции"), ROLES[len(COUNCIL) :]),
        ):
            self.label(self.people, group.upper(), GOLD, 11, "bold").pack(anchor="w", padx=14, pady=(9, 3))
            for role in roles:
                if (
                    role == "guest"
                    and role in c.people
                    and any(v["id"] == c.people[role]["id"] for r, v in c.people.items() if r != role)
                ):
                    continue
                if role in c.people:
                    self.seat(role, c.people[role])
        if self.room == "council":
            count = len(c.members("council"))
            if self.released:
                self.title.configure(text=self.tr("Ready for your decision", "Решение за вами"))
            if self.motion == "war":
                self.title.configure(text=self.tr(*MEASURES["war"]))

            self.caption.configure(
                text=self.tr(
                    f"{count} present    /    Everyone here can hear your words.",
                    f"Присутствуют {count}    /    Вас слышат все члены совета.",
                )
            )
        else:
            p = c.people[self.room]
            self.title.configure(text=p["name"])
            self.caption.configure(
                text=self.tr("Private", "Наедине")
                + "    /    "
                + self.role(self.room)
                + f"    ·    {p.get('age', '')}    ·    {p.get('culture', '')}"
            )
        history = self.db.history(c, self.room)
        if not history:
            self.add("◆    " + c.date + "    ◆", "date")
            self.add(self.tr("The floor is yours", "Совет ждёт вашего слова"), "voice")
            self.add(
                self.tr(
                    "Speak freely, or hear what they have come to ask of you.",
                    "Задайте вопрос или выслушайте просьбы собеседников.",
                ),
                "say",
            )
        day = None
        for entry in history:
            if entry is history[-1]:
                self.scroll.mark_set("latest", "end-1c")
                self.scroll.mark_gravity("latest", "left")
            if day != entry["date"]:
                day = entry["date"]
                self.add("◆    " + day + "    ◆", "date")
            if "votes" in entry:
                self.add(
                    self.tr(*MEASURES[entry["measure"]])
                    + ("  ·  " + entry["subject"] if entry.get("subject") else "")
                    + "    /    "
                    + self.tally(entry["votes"]),
                    "note",
                )
            if entry.get("ruler"):
                self.add(c.player + "   ·   " + self.tr(*MANNERS[entry.get("approach", "speak")]), "you")
                self.add(entry["ruler"], "say")
            for line in entry.get("voices", []):
                role = line["role"]
                v = entry.get("votes", {}).get(role)
                if v:
                    self.scroll.mark_set("voice_" + role, "end-1c")
                    self.scroll.mark_gravity("voice_" + role, "left")
                self.add(
                    line["name"]
                    + "    ·    "
                    + self.role(role)
                    + ("    /    " + self.vote_name(v) if v else ""),
                    v or "voice",
                )
                self.add(line["speech"], "say")
            if "commitment" in entry:
                self.add(
                    self.tr(*MEASURES[entry["appeal"]]) + "  ·  " + self.vote_name(entry["commitment"]),
                    "note",
                )
            if "sealed" in entry:
                self.add(
                    "   ·   ".join(
                        filter(
                            None,
                            [
                                self.tr("Sealed", "Скреплено печатью"),
                                self.tr(*entry["agreement"])
                                if "agreement" in entry
                                else self.tr(*MEASURES[entry["sealed"]]),
                                entry.get("district"),
                                entry.get("partner"),
                            ],
                        )
                    ),
                    "note",
                )
        self.ledger_view(c)
        self.decision(c)
        if history:
            self.scroll.after_idle(self.show_latest)

    def show_latest(self):
        if not self.task and "latest" in self.scroll.mark_names():
            self.scroll.yview("latest")
