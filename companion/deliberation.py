"""An advisory hearing about a pending CK3 event. Never executes an event option."""

import copy
import re
import time

from bridge import number, send_reactions, token
from claude_api import ClaudeError
from council import audience, exchange
from politics import MEMORY
from rulings import allies, forecast, prepare
from stream import Preview


def clean(value):
    # CK3 expands character links into nested formatting with control byte 0x15.
    # Strip the link, tooltip metadata and colour, preserving the rendered name.
    value = re.sub(r"\x15(?:!|[^\s\x15]+\s?)", "", value)
    value = re.sub(r"#!|#[\w.:-]+\s*|@[\w.]+!", " ", value)
    return " ".join(value.split())


def read_case(fields):
    ticket, count, title, description, *labels = fields
    if len(labels) != 8 or not count.isascii() or not count.isdigit() or not 2 <= int(count) <= 8:
        raise ValueError("Invalid option count")
    options = [clean(x) for x in labels[: int(count)]]
    if not all(options) or any(len(x) > 1000 for x in options) or len(description) > 16000:
        raise ValueError("Incomplete event")
    return token(ticket.partition("/")[0]), {
        "title": clean(title),
        "description": clean(description),
        "replies": {str(i): x for i, x in enumerate(options, 1) if x != "-"},
    }


def identity(c):
    if c:
        return (
            c.campaign,
            c.player_id,
            c.ticket,
            tuple((r, c.people[r]["id"]) for r in c.members("council")),
        )


class Hearing:
    """Keep recommendations separate from formal votes, contracts and the ordinary chat."""

    def __init__(self):
        self.key = self.case = self.job = self.preview = None
        self.actions = {}
        self.partial = []
        self.record = None
        self.choice = self.method = self.error = ""
        self.page = 0
        self.dirty = False
        self.busy = None
        self.sequence = None
        self.receipts = {}
        self.serial = self.turn = None
        self.results = {}

    def reset(self):
        if self.preview:
            self.preview.cancel()
        if self.job:
            self.job.cancel()
        self.__init__()
        self.dirty = True

    def open(self, a, fields):
        if not a.court:
            return
        try:
            ticket, case = read_case(fields)
            serial = token(fields[0].partition("/")[2]) if "/" in fields[0] else None
        except ValueError:
            self.reset()
            self.error = a.tr(
                "The clerk could not read this event.", "Писец не смог прочитать это событие."
            )
            return
        if ticket != a.court.ticket:
            return
        if self.key == identity(a.court) and case == self.case:
            self.serial = serial
            self.arm(a)
            self.dirty = True
            return
        self.reset()
        self.case, self.key = case, identity(a.court)
        self.serial = serial
        if len(case["replies"]) < 2:
            self.error = a.tr("Fewer than two replies are available.", "Доступно менее двух ответов.")
        elif not a.court.members("council"):
            self.error = a.tr("There are no councillors to hear.", "В совете нет советников.")
        else:
            self.start(a)

    def arm(self, a):
        if self.serial and self.turn and self.record:
            prepare(a.profile, a.court, self.serial, self.turn, self.case, self.record["advice"])

    def receipt(self, a, kind, values):
        if not self.turn or self.key != identity(a.court) or len(values) < 4:
            return
        ticket, serial, turn, choice, *detail = values
        if [ticket, serial, turn] != list(
            map(str, (a.court.ticket, self.serial, self.turn))
        ) or choice not in self.case["replies"]:
            return
        votes = self.record["advice"]
        if kind == "STAKE":
            if len(detail) == 7 and detail[0] in votes:
                self.results[choice, detail[0]] = tuple(int(number(x)) for x in detail[1:])
            return
        changes = forecast(a.court, votes, choice)
        pairs = list(allies(a.court, votes, changes))
        for role in changes:
            if (choice, role) not in self.results:
                continue
            opinion, *values, count = self.results[choice, role]
            uid = a.court.people[role]["id"]
            for p in a.court.people.values():
                if p["id"] == uid:
                    p.update(opinion=opinion, memory=dict(zip(MEMORY, values, strict=True)), snubs=count)
        for left, right in pairs:
            for r, other in ((left, right), (right, left)):
                support = a.court.people[r].setdefault("common_cause", [])
                if other not in support:
                    support.append(other)
        entry = {
            "ruling": self.case["replies"][choice],
            "subject": self.case["title"],
            "heeded": [a.court.people[r]["name"] for r in changes if votes[r] == choice],
            "overruled": [a.court.people[r]["name"] for r in changes if votes[r] != choice],
            "alliances": [[a.court.people[r]["name"] for r in pair] for pair in pairs],
        }
        a.db.record(a.court, "council", entry)
        a.turn = a.page = 0
        a.say("The council remembers your answer.", "Совет запомнил ваш ответ.")
        self.reset()
        a.render()

    def start(self, a, method=""):
        if self.job or self.key != identity(a.court):
            return
        if a.task or a.pending or a.order or a.confirming or a.seal:
            self.error = a.tr(
                "Finish the current council business first.", "Сначала завершите текущее дело совета."
            )
            self.dirty = True
            return
        c = copy.deepcopy(a.court)
        self.message = ""
        if method:
            reply = self.case["replies"][self.choice]
            if method == "persuade":
                self.message = a.tr(
                    f"I favour this course — «{reply}». Will it win us goodwill without surrendering our rights? Weigh it against your earlier advice.",
                    f"Я за такой ответ — «{reply}». Снискаем ли мы расположение, не поступившись своими правами? Обдумайте свой прежний совет.",
                )
            elif method == "intimidate":
                self.message = a.tr(
                    f"I expect you to support this course — «{reply}». I shall remember who stands against me.",
                    f"Жду от вас поддержки такого ответа — «{reply}». Я запомню, кто пойдёт против меня.",
                )
            else:
                raise ValueError("Unknown approach")
        self.method = method
        self.error = ""
        self.page = 0
        self.preview = Preview(c, "council", a.engine)
        self.job = a.executor.submit(
            audience,
            c,
            "council",
            self.message,
            a.db.history(c, "council", prompt=True),
            dict(a.plans),
            petition=not method,
            invoke=self.preview,
            approach=method or "speak",
            language=a.tr("English", "Russian"),
            case=self.case,
        )
        self.dirty = a.dirty = True

    def act(self, a, key):
        action = self.actions.pop(key)
        self.actions.clear()
        self.dirty = True
        if self.key != identity(a.court) or self.job:
            return
        if action in ("next", "prev"):
            self.page = max(0, self.page + (1 if action == "next" else -1))
        elif action == "retry" and self.error and not self.sequence:
            self.start(a, self.method)
        elif self.record:
            if action.startswith("pick_") and action[5:] in self.case["replies"]:
                self.choice = action[5:]
            elif action in ("persuade", "intimidate") and self.choice and not self.sequence:
                self.start(a, action)

    def poll(self, a):
        if not self.case:
            return
        if identity(a.court) != self.key:
            self.reset()
            return
        busy = bool(a.task or a.pending or a.order or a.confirming or a.seal)
        if busy != self.busy:
            self.busy = busy
            self.dirty = True
        if not self.job:
            return
        if not self.job.done():
            current = self.preview.read(a.court, "council")
            if current != self.partial:
                self.partial = current
                self.dirty = True
            return
        self.dirty = a.dirty = True
        job, self.job = self.job, None
        self.preview = None
        self.partial = []
        try:
            answer = job.result()
            if busy and self.method:
                raise ValueError("A new order is pending")
            self.record = exchange(a.court, self.message, answer)
            seq = a.db.record(a.court, "council", self.record)
            self.turn = seq
            self.arm(a)
            if self.method:
                self.sequence = seq
                send_reactions(
                    a.profile, a.court, seq, answer["reactions"], answer["outcomes"], require_council=True
                )
                a.pending = (seq, set(answer["reactions"]), time.monotonic())
        except ClaudeError as exc:
            self.error = a.tr(*exc.messages)
        except (RuntimeError, ValueError, TypeError, KeyError, OSError, IndexError):
            self.error = a.tr(
                "The council could not complete this hearing.", "Совет не смог завершить обсуждение."
            )
