"""Letters carried on CK3's clock. No prose, model IDs or wall time enter game script."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict, dataclass

from bargains import choices
from bridge import ALL_ROLES, ROLES, Court, impression, token, write_run
from council import audience, exchange
from deliberation import clean
from politics import response
from research import Enquiries
from stream import Preview

SLOTS = 4
ACTIVE = ("posting", "out", "reading", "back")
IDLE = "save_scope_as = envoy_idle\n"


def script(c, role, slot, seq, phase, change=None, outcome="open", *, relay=None):
    if role not in ALL_ROLES or type(slot) is not int or slot not in range(SLOTS) or phase not in ACTIVE:
        raise ValueError("Invalid courier")
    seq = token(str(seq))
    days = c.routes[role]
    if type(days) is not int or days not in (1, 3, 7, 18):
        raise ValueError("Invalid route")
    tag = f"envoy_post_{slot}"
    peer = tag + "_peer"
    timer = tag + "_wait"
    receipt = tag + "_receipt"
    campaign = token(str(c.campaign))

    key = f"has_variable = envoy_campaign var:envoy_campaign = {campaign}"

    def log(status, who="0"):
        header = (
            f"ENVOY|MAIL|{campaign}|[THIS.Char.GetID]|{seq}|{status}|{who}|[GetCurrentDate.GetStringShort]"
        )
        message = f'debug_log = "{header}"'
        # Replies that left before this version have no saved reaction.
        if status == "delivered":
            message = f"""if = {{ limit = {{ has_variable = {tag}_delta }}
                debug_log = "{header}|[THIS.Var('{tag}_delta').GetValue|0]"
            }} else = {{ {message} }}"""
        return message + " envoy_finish_dispatch = yes"

    def route(phase):
        return f"""debug_log = "ENVOY|ROUTE|{campaign}|[THIS.Char.GetID]|{seq}|{phase}|[GetCurrentDate.GetDateAsTotalDays]" """

    person = f"[THIS.Var('{peer}').Char.GetID]"
    match = f"has_variable = {tag} var:{tag} = {seq}"
    failed = tag + "_failed"
    missing = f"""else = {{
        if = {{ limit = {{ OR = {{ NOT = {{ has_variable = {failed} }} NOT = {{ var:{failed} = {seq} }} }} }}
            set_variable = {{ name = {failed} value = {seq} }}
            send_interface_toast = {{ type = event_toast_effect_bad title = envoy_mail_lost }}
        }}
        {log("lost")}
    }}"""
    if phase == "posting":
        if relay is None:
            binding = f"""has_variable = envoy_ticket var:envoy_ticket = {token(str(c.ticket))}
                exists = var:envoy_{role} var:envoy_{role} = {{ is_alive = yes is_ai = yes }}
                trigger_if = {{ limit = {{ has_variable = {tag} }} var:{tag} < {seq} }}"""
            address = f"set_variable = {{ name = {peer} value = var:envoy_{role} }}"
        else:
            # Only a completed round trip authorizes reuse of this saved character.
            # The player may already have selected a different guest in the meantime.
            previous = token(str(relay))
            if previous >= seq:
                raise ValueError("Invalid previous letter")
            binding = f"""var:{tag} ?= {previous} var:{receipt} ?= {previous}
                exists = var:{peer} var:{peer} = {{ is_alive = yes is_ai = yes }}"""
            address = ""
        body = f"""
        if = {{ limit = {{ {match} exists = var:{peer} }}
            {log("out", person)}
        }}
        else_if = {{
            limit = {{ {binding} }}
            set_variable = {{ name = {tag} value = {seq} }}
            {address}
            set_variable = {{ name = {timer} days = {days} }}
            {route("out")}
            if = {{ limit = {{ has_variable = {timer} }} {log("out", person)} }}
        }} {missing}"""
    elif phase == "out":
        body = f"""if = {{ limit = {{ {match} exists = var:{peer} var:{peer} = {{ is_alive = yes is_ai = yes }} }}
          if = {{ limit = {{ NOT = {{ has_variable = {timer} }} }} {log("reading", person)} }}
        }} {missing}"""
    elif phase == "reading":
        return ""
    else:
        body = f"""if = {{ limit = {{ {match} exists = var:{peer} var:{peer} = {{ is_alive = yes is_ai = yes }} }}
            if = {{ limit = {{ has_variable = {receipt} var:{receipt} = {seq} }}
                {log("delivered", person)}
            }}
            else_if = {{ limit = {{ OR = {{ NOT = {{ has_variable = {tag}_back }} NOT = {{ var:{tag}_back = {seq} }} }} }}
                save_scope_as = envoy_writer
                var:{peer} = {{
                    {impression(outcome, change)}
                    save_scope_as = envoy_correspondent
                    scope:envoy_writer = {{ set_variable = {{ name = {tag}_delta value = scope:envoy_correspondent.var:envoy_reply_delta }} }}
                    remove_variable = envoy_reply_delta
                }}
                set_variable = {{ name = {tag}_back value = {seq} }}
                set_variable = {{ name = {timer} days = {days} }}
                {route("back")}
            }}
            else_if = {{ limit = {{ NOT = {{ has_variable = {timer} }} }}
                set_variable = {{ name = {receipt} value = {seq} }}
                envoy_notify_mail = {{ WRITER = var:{peer} NUMBER = {seq} OPENING = 0 HEADING = envoy_mail_arrival }}
                {log("delivered", person)}
            }}
        }} {missing}"""
    # CK3 root is the human player. The campaign and current owner both have
    # to match, even on succession or when loading another branch of a save.
    return f"""if = {{ limit = {{ is_ai = no {key} has_variable = envoy_mail_owner var:envoy_mail_owner = this }}
    {body}
    }}\n"""


@dataclass(frozen=True)
class Letter:
    turn: int
    person: int
    name: str
    day: str
    text: str
    unread: bool
    courier: int | None
    kept: bool = False


@dataclass(frozen=True)
class Notice:
    person: int
    turn: int = 0
    serial: int = 0
    ink: int = 0


class Post:
    def __init__(self, controller):
        self.a = controller
        self.sql = controller.db.db
        self.path = controller.profile / "run/envoy_post.txt"
        self.jobs = {}
        # Long-distance replies must never queue ahead of an in-person debate.
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="courier")
        self.key = None
        self.reply_to = None
        self.sql.execute("""CREATE TABLE IF NOT EXISTS couriers(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, campaign INTEGER, player INTEGER, person INTEGER,
          slot INTEGER, role TEXT, phase TEXT, days INTEGER, name TEXT, payload TEXT, answer TEXT, unread INTEGER DEFAULT 0)""")
        self.sql.execute(
            "CREATE INDEX IF NOT EXISTS courier_queue ON couriers(campaign,player,phase,person,seq)"
        )

        self.sql.execute(
            "CREATE TABLE IF NOT EXISTS arrivals (id TEXT PRIMARY KEY, role TEXT, sender TEXT, answer TEXT)"
        )
        self.sql.execute(
            "CREATE TABLE IF NOT EXISTS journeys (seq INTEGER, phase TEXT, start INTEGER, PRIMARY KEY(seq,phase))"
        )
        self.letter = self.writing = None
        self.ready = False

    @staticmethod
    def isolate(c, role):
        c = deepcopy(c)
        p = c.people[role]
        # Keep the addressed person only. Never serialize unrelated letters or secrets.
        c.people = {role: p}
        p.pop("opinions_of_colleagues", None)
        c.here.clear()
        c.traveller = ""
        c.invited.clear()
        c.declined.clear()
        c.invitee = ()
        c.plot = ()
        c.absent.clear()
        c.routes = {role: c.routes[role]}
        c.business = ""
        c.request = ()
        c.petitioner_id = 0
        c.enemy = {}
        c.cause = ""
        c.crown = {}
        c.magnates = {}
        c.agenda = ""
        if role != "steward":
            c.sites = []
            c.work = {}
        if role != "marshal":
            c.command = 0
        c.leverage = {}
        c.contacts = {}
        c.sitting = {}
        c.incoming = {}
        c.terms = {role: c.terms[role]} if role in c.terms else {}
        c.bids = [row for row in c.bids if row[0] == role]
        c.duties = {role: c.duties[role]} if role in c.duties else {}
        c.states = set()
        c.conflicts.intersection_update({role})
        return c

    def route(self, fields):
        c = self.a.court
        if not c or len(fields) != 5 or fields[:2] != [str(c.campaign), str(c.player_id)]:
            return
        seq, phase, day = fields[2:]
        if not day.isdecimal() or len(day) > 8 or phase not in ("out", "back"):
            return
        for number, _, _, _, state, *_ in self.active(c):
            if str(number) == seq and (state == phase or (state == "posting" and phase == "out")):
                with self.sql:
                    self.sql.execute(
                        "INSERT OR IGNORE INTO journeys VALUES(?,?,?)", (number, phase, int(day))
                    )
                self.a.render()
                break

    def departure(self, seq, phase):
        stamp = self.sql.execute(
            "SELECT start FROM journeys WHERE seq=? AND phase=?", (seq, phase)
        ).fetchone()
        return stamp[0] if stamp else None

    @staticmethod
    def letter_key(c):
        note = c.incoming
        return tuple(
            str(token(str(n)))
            for n in (c.campaign, c.player_id, note["serial"], note["ink"], note["person"])
        )

    def compose(self, report):
        """Start one private opening on the mail worker, without changing the visible court."""
        a = self.a
        c = a.court
        note = report.incoming
        author = report.people.get("guest", {})
        if (
            not c
            or (report.campaign, report.player_id) != (c.campaign, c.player_id)
            or note.get("kind") != "letter"
            or note.get("ink") != report.ticket
            or author.get("id") != note["person"]
        ):
            return
        key = self.letter_key(report)
        if self.letter and self.letter[0] == key:
            return
        if self.writing:
            self.writing[1].cancel()
            self.writing[0].cancel()
            self.writing = None
        self.letter = key, dict(note)
        self.ready = bool(
            self.sql.execute("SELECT 1 FROM arrivals WHERE id=?", ("|".join(key),)).fetchone()
        )
        if not self.ready:
            role = next((r for r in ROLES if c.people.get(r, {}).get("id") == note["person"]), "guest")
            draft = deepcopy(c)
            if draft.people.get(role, {}).get("id") != note["person"]:
                draft.terms.pop(role, None)
            draft.people[role] = author
            draft.routes[role] = report.routes.get("guest", 1)
            draft.bids = [(role, *row[1:]) for row in report.bids if row[0] == "guest"]
            draft = self.isolate(draft, role)
            draft.reason = "composing"
            draft.date = report.date
            draft.gold = report.gold
            draft.incoming = dict(note, accepted=True)
            if note["topic"] == "9":
                for memory in a.db.recall(draft, role):
                    if memory.get("sealed") == "sitting":
                        draft.incoming["decision"] = memory["agreement"][a.ru]
                        break
            preview = Preview(draft, role, a.engine)
            if a.engine == "codex":
                preview.tools = Enquiries(a.profile, draft, role, preview, a.db)
            language = a.tr("English", "Russian")
            job = self.worker.submit(
                audience,
                draft,
                role,
                language,
                a.db.history(draft, role, True),
                {},
                True,
                invoke=preview,
                language=language,
            )
            self.writing = job, preview, draft, role
        self.refresh()

    def finish_letter(self):
        job, _, draft, role = self.writing
        self.writing = None
        try:
            answer = job.result()
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError):
            # A failed opening stays silent. Never retry it every poll.
            return
        with self.sql:
            self.sql.execute(
                "INSERT OR IGNORE INTO arrivals VALUES(?,?,?,?)",
                (
                    "|".join(self.letter_key(draft)),
                    role,
                    json.dumps(asdict(draft), default=list),
                    json.dumps(answer),
                ),
            )
        self.ready = True
        self.refresh()

    def watch(self, c):
        # The courier timer and the model run independently. CK3 gates the feed
        # notification on both. A fresh controller rediscovers any outstanding mail.
        check = "envoy_prepare_letter = yes"
        if self.letter and self.letter[0][:2] == (str(c.campaign), str(c.player_id)):
            (_, _, serial, ink, _), _ = self.letter
            check = f"""if = {{ limit = {{ var:envoy_ink = {ink} var:envoy_contact_number = {serial} }}
                {"envoy_announce_letter = yes" if self.ready else IDLE}
            }} else = {{ envoy_prepare_letter = yes }}"""
        # The HUD ticks even with the chamber closed. The date gate avoids
        # repeating a work check on a paused day, with a quarterly fallback.
        return f"""if = {{ limit = {{
            is_ai = no var:envoy_campaign ?= {token(str(c.campaign))}
            var:envoy_mail_owner ?= this
            OR = {{ has_variable = envoy_command var:envoy_work_state ?= 1 var:envoy_work_state ?= 2 }}
            NOT = {{ has_variable = envoy_work_checked }}
        }}
            set_variable = {{ name = envoy_work_checked days = 1 }}
            envoy_review_orders = yes
        }}
        if = {{ limit = {{
            is_ai = no var:envoy_campaign ?= {token(str(c.campaign))}
            var:envoy_mail_owner ?= this exists = var:envoy_caller
            NOR = {{ has_variable = envoy_contact_local has_variable = envoy_letter_ready }}
            envoy_contact_live = yes
        }}
            if = {{ limit = {{ NOT = {{ has_variable = envoy_ink }} }}
                set_variable = {{ name = envoy_ink value = {{ value = {{ 100000 999999 }} round = yes }} days = 50 }}
            }}
            {check}
        }}
"""

    def notified(self, fields):
        c = self.a.court
        if (
            c
            and self.letter
            and self.ready
            and self.letter[0] == tuple(fields)
            and fields[:2] == [str(c.campaign), str(c.player_id)]
        ):
            c.incoming = dict(self.letter[1])
            self.a.render()

    def open_letter(self, c, room):
        """Consume the cached speech. Only a still-valid proposal can be accepted."""
        row = self.sql.execute(
            "SELECT role,sender,answer FROM arrivals WHERE id=?", ("|".join(self.letter_key(c)),)
        ).fetchone()
        if not row:
            return
        role, source, body = row
        answer = json.loads(body)
        original = self.restore(json.loads(source))
        entry = exchange(original, "", answer)
        if role != room:
            entry.pop("offer", None)
            entry["voices"][0]["role"] = room
        self.a.db.record(c, room, entry)
        if role == room:
            self.a.remember_deal(original, room, answer)

    def active(self, c):
        return list(
            self.sql.execute(
                """SELECT seq,person,slot,role,phase,days,name FROM couriers
          WHERE campaign=? AND player=? AND phase IN ('posting','out','reading','back') ORDER BY seq""",
                (c.campaign, c.player_id),
            )
        )

    def unread(self, c):
        return list(
            self.sql.execute(
                """SELECT seq,person,name,answer FROM couriers WHERE campaign=? AND player=?
            AND phase='delivered' AND unread=1 ORDER BY seq DESC""",
                (c.campaign, c.player_id),
            )
        )

    def keep_letter(self, c, fields):
        """File a visible CK3 letter as a witnessed private turn, without a courier."""
        if len(fields) != 8 or not c:
            return False
        campaign, ruler, sender, day, name, greeting, message, signature = fields
        try:
            if (token(campaign), token(ruler)) != (c.campaign, c.player_id):
                return False
            person = token(sender)
        except (ValueError, OverflowError):
            return False
        if person == c.player_id or person >= 2**32 or len(message) > 16000:
            return False
        day, name, greeting, message, signature = map(clean, fields[3:])
        if not (day and name and message) or len(day) > 128 or len(name) > 512:
            return False
        if len(greeting) > 2000 or len(signature) > 2000:
            return False
        # The actual sender may never have occupied a council seat. Only their
        # numeric channel and witness ID grant access to this correspondence.
        speech = " ".join(filter(None, (greeting, message, signature)))
        entry = json.dumps(
            {
                "ck3_letter": True,
                "voices": [{"role": "guest", "name": name, "speech": speech}],
                "_roster": [[person, name, None]],
            },
            ensure_ascii=False,
        )
        key = (c.campaign, c.player_id, str(person), day)
        with self.sql:
            row = self.sql.execute(
                """INSERT INTO turns(campaign,player,channel,day,present,entry)
                   SELECT ?,?,?,?,?,? WHERE NOT EXISTS (
                       SELECT 1 FROM turns WHERE campaign=? AND player=? AND channel=? AND day=? AND entry=?
                   )""",
                (*key, json.dumps([person]), entry, *key, entry),
            )
            if not row.rowcount:
                return False
            self.sql.execute("INSERT INTO mailbox(turn) VALUES(?)", (row.lastrowid,))
        return True

    def letters(self, c, *, unread=False, offset=0, limit=6):
        """Opened originals, explicitly kept CK3 letters and delivered replies."""
        rows = self.sql.execute(
            """SELECT t.seq,t.channel,t.day,t.entry,m.courier
               FROM mailbox m JOIN turns t ON t.seq=m.turn
               LEFT JOIN couriers q ON q.seq=m.courier AND q.campaign=t.campaign AND q.player=t.player
                 AND CAST(q.person AS TEXT)=t.channel AND q.phase='delivered'
               WHERE t.campaign=? AND t.player=? AND (m.courier IS NULL OR q.seq IS NOT NULL)
                 AND COALESCE(q.unread,0)=?
               ORDER BY t.seq DESC LIMIT ? OFFSET ?""",
            (c.campaign, c.player_id, int(unread), limit, offset),
        )
        for turn, channel, day, entry, seq in rows:
            record = json.loads(entry)
            voices = record.get("voices", [])
            if channel.isdecimal() and voices:
                yield Letter(
                    turn,
                    int(channel),
                    voices[0]["name"],
                    day,
                    " ".join(v["speech"] for v in voices),
                    unread,
                    seq,
                    record.get("ck3_letter", False),
                )

    def original(self, c, role, turn):
        """Resolve an explicit reference again at delivery, even outside recent history."""
        if not turn or role not in c.people:
            return None
        writer = c.people[role]["id"]
        row = self.sql.execute(
            """SELECT t.day, t.present, t.entry FROM turns t JOIN mailbox m ON t.seq=m.turn
               WHERE t.campaign=? AND t.player=? AND t.channel=? AND t.seq=? AND m.courier IS NULL""",
            (c.campaign, c.player_id, str(writer), turn),
        ).fetchone()
        if row and json.loads(row[1]) == [writer]:
            entry = json.loads(row[2])
            if entry.get("ck3_letter"):
                return {"date": row[0], "text": entry["voices"][0]["speech"]}
        return None

    def letter_position(self, c, turn):
        """Distance from the newest private turn, independent of office changes."""
        return self.sql.execute(
            """SELECT t.channel, m.courier, (SELECT count(*) FROM turns later
                  WHERE later.campaign=t.campaign AND later.player=t.player
                    AND later.channel=t.channel AND later.seq>t.seq)
               FROM turns t JOIN mailbox m ON m.turn=t.seq
               WHERE t.campaign=? AND t.player=? AND t.seq=?""",
            (c.campaign, c.player_id, turn),
        ).fetchone()

    def notice(self, c, fields):
        """Resolve a CK3 feed item without trusting its title or a current office."""
        if len(fields) != 4 or fields[:2] != [str(c.campaign), str(c.player_id)]:
            return None
        sender, label = fields[2:]
        # CK3 formats numbers using the current locale, including grouping spaces.
        match = re.search(r"№\s*([0-9][0-9,.\s]{0,21})$", label)
        if not match or not re.fullmatch(r"[1-9][0-9]{0,9}", sender):
            return None
        ref, opening = divmod(int(re.sub(r"[^0-9]", "", match[1])), 2)
        if not 0 < ref < 2**53:
            return None
        person = int(sender)
        row = self.sql.execute(
            """SELECT t.seq FROM turns t JOIN mailbox m ON m.turn=t.seq
                WHERE t.campaign=? AND t.player=? AND t.channel=? AND
                  ((?=0 AND m.courier=?) OR
                   (?=1 AND m.courier IS NULL AND json_extract(t.entry,'$.initiated')=?))
                ORDER BY t.seq DESC LIMIT 1""",
            (c.campaign, c.player_id, sender, opening, ref, opening, ref),
        ).fetchone()
        if row:
            return Notice(person, turn=row[0])
        note = c.incoming
        if (
            opening
            and note.get("kind") == "letter"
            and note.get("serial") == ref
            and note.get("person") == person
            and note.get("ink")
            and not note.get("accepted")
            and self.sql.execute(
                "SELECT 1 FROM arrivals WHERE id=?", ("|".join(self.letter_key(c)),)
            ).fetchone()
        ):
            return Notice(person, serial=ref, ink=note["ink"])
        return None

    def latest_unread(self, c, person):
        row = self.sql.execute(
            """SELECT m.courier FROM mailbox m JOIN couriers q ON q.seq=m.courier
               WHERE q.unread=1 AND m.turn=(
                   SELECT MAX(seq) FROM turns WHERE campaign=? AND player=? AND channel=?)""",
            (c.campaign, c.player_id, str(person)),
        ).fetchone()
        return row[0] if row else None

    def read(self, c, seq):
        with self.sql:
            self.sql.execute(
                "UPDATE couriers SET unread=0 WHERE seq=? AND campaign=? AND player=? AND phase='delivered' AND unread=1",
                (seq, c.campaign, c.player_id),
            )

    def waiting(self, c, person):
        return self.sql.execute(
            "SELECT count(*) FROM couriers WHERE campaign=? AND player=? AND person=? AND phase='queued'",
            (c.campaign, c.player_id, person),
        ).fetchone()[0]

    def label(self, c, journey):
        _, person, _, _, phase, days, _ = journey
        t = self.a.tr
        state = {
            "posting": t("Sealed", "Запечатано"),
            "out": t("On the road", "В пути"),
            "reading": t("Delivered · awaiting a reply", "Доставлено · ждём ответ"),
            "back": t("Reply on its way", "Ответ в пути"),
        }[phase]
        count = self.waiting(c, person)
        if count:
            state += t(f" · {count} queued", f" · В очереди {count}")
        return state + t(
            f" · {days} day{'s' if days != 1 else ''} each way", f" · {days} дн. в одну сторону"
        )

    def status(self, c, room):
        if room not in c.routes or room not in c.people:
            return None
        return next((p for p in self.active(c) if p[1] == c.people[room]["id"]), None)

    def pending(self, c, room):
        info = self.status(c, room)
        if not info:
            return []
        rows = self.sql.execute(
            """SELECT payload FROM couriers WHERE campaign=? AND player=? AND person=?
               AND phase IN ('posting','out','reading','back','queued') ORDER BY seq""",
            (c.campaign, c.player_id, info[1]),
        )
        messages = []
        for position, (data,) in enumerate(rows):
            payload = json.loads(data)
            messages.append(
                {
                    "date": payload.get("sealed", payload["court"]["date"]),
                    "ruler": payload["message"],
                    "approach": payload["approach"],
                    "queued": position,
                    "voices": [],
                }
            )
        return messages

    def load(self, seq):
        data, answer = self.sql.execute(
            "SELECT payload,answer FROM couriers WHERE seq=?", (seq,)
        ).fetchone()
        payload = json.loads(data)
        return self.restore(payload["court"]), payload, json.loads(answer) if answer else None

    @staticmethod
    def restore(data):
        c = Court(**data)
        for field in ("states", "conflicts", "here", "invited"):
            setattr(c, field, set(getattr(c, field)))
        return c

    def send(self, c, role, message, *, requested=None):
        if role not in c.people or role not in c.routes or role not in ALL_ROLES:
            raise ValueError("No such correspondent.")
        current = self.active(c)
        prior = next((row for row in current if row[1] == c.people[role]["id"]), None)
        if not prior and len(current) >= SLOTS:
            self.a.say("All four messengers are away.", "Все четыре гонца в пути.")
            return
        slot = prior[2] if prior else next(i for i in range(SLOTS) if all(row[2] != i for row in current))
        c = self.isolate(c, role)
        p = c.people[role]
        data = {
            "court": asdict(c),
            "message": message,
            "requested": requested,
            "standing": self.a.standing_key(),
            "approach": self.a.approach,
            "language": self.a.tr("English", "Russian"),
        }
        if self.original(c, role, self.reply_to):
            data["reply_to"] = self.reply_to
        with self.sql:
            self.sql.execute(
                """INSERT INTO couriers(campaign,player,person,slot,role,phase,days,name,payload)
              VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    c.campaign,
                    c.player_id,
                    p["id"],
                    slot,
                    role,
                    "queued" if prior else "posting",
                    c.routes[role],
                    p["name"],
                    json.dumps(data, default=list, ensure_ascii=False),
                ),
            )
        self.reply_to = None
        self.a.private_offers.pop(role, None)
        self.a.deals.pop(role, None)
        if self.a.offer and self.a.offer[0] == role:
            self.a.offer = None
        self.a.approach = "speak"
        self.a.input.delete("1.0", "end")
        self.a.draft.pop(self.a.key(), None)
        if getattr(self.a, "queued_cmd", None):
            self.a.sent_cmd, self.a.queued_cmd = self.a.queued_cmd, None
        if prior:
            self.a.say(
                "Letter queued. The courier will take it on return.",
                "Письмо в очереди. Гонец заберёт его по возвращении.",
            )
        else:
            self.a.say(
                "Letter sealed. Advance time for delivery.",
                "Письмо запечатано. Для доставки снимите паузу.",
            )
        self.refresh()
        self.a.render()

    def advance(self, c):
        """Recover idle slots on restart as well as after delivery or failure."""
        heads = self.sql.execute(
            """SELECT MIN(seq),slot FROM couriers WHERE campaign=? AND player=? AND phase='queued'
               GROUP BY slot""",
            (c.campaign, c.player_id),
        ).fetchall()
        if not heads:
            return
        busy = {row[2] for row in self.active(c)}
        for seq, slot in heads:
            if slot in busy:
                continue
            original, data, _ = self.load(seq)
            role, person = next(iter(original.people.items()))
            cid = person["id"]
            previous = self.sql.execute(
                """SELECT seq,person,phase FROM couriers WHERE campaign=? AND player=? AND slot=? AND seq<?
                   ORDER BY seq DESC LIMIT 1""",
                (c.campaign, c.player_id, slot, seq),
            ).fetchone()
            if previous and previous[1:] == (cid, "delivered"):
                data["relay"] = previous[0]

            # Refresh office powers without transferring mail to an office holder.
            live = next(
                (r for r in (role, *ALL_ROLES) if r in c.routes and c.people.get(r, {}).get("id") == cid),
                None,
            )
            if live:
                draft = self.isolate(c, live)
            elif "relay" in data:
                # CK3 still knows this person. We no longer know their office.
                live = "guest"
                draft = deepcopy(c)
                draft.people[live] = person
                draft.routes[live] = original.routes[role]
                draft.bids, draft.terms, draft.duties = [], {}, {}
                draft.conflicts.clear()
                draft = self.isolate(draft, live)
            else:
                # No saved address and no fresh identity. Do not post the rest
                # to a different character who happens to be in the same role.
                with self.sql:
                    self.sql.execute(
                        """UPDATE couriers SET phase='lost' WHERE campaign=? AND player=? AND person=?
                           AND slot=? AND phase='queued'""",
                        (c.campaign, c.player_id, cid, slot),
                    )
                self.a.say(
                    "Could not deliver queued letters to " + person["name"],
                    "Не удалось доставить письма · " + person["name"],
                )
                continue

            data["sealed"] = original.date
            before, now = choices(original, role), choices(draft, live)
            for field in ("requested", "standing"):
                key = data.get(field)
                if key and (key not in now or before.get(key) != now[key]):
                    data[field] = None
            data["court"] = asdict(draft)
            with self.sql:
                self.sql.execute(
                    """UPDATE couriers SET phase='posting',role=?,days=?,payload=? WHERE seq=? AND phase='queued'""",
                    (live, draft.routes[live], json.dumps(data, default=list, ensure_ascii=False), seq),
                )

    def refresh(self):
        a = self.a
        c = a.court
        text = ""
        if c:
            self.advance(c)
            for seq, _, slot, role, phase, *_ in self.active(c):
                snapshot, payload, answer = self.load(seq)
                delta = answer["reactions"][role] if answer else None
                outcome = answer["outcomes"][role] if answer else "open"
                text += script(snapshot, role, slot, seq, phase, delta, outcome, relay=payload.get("relay"))
        if self.path.parent.exists():
            write_run(self.path, (text or IDLE) + (self.watch(c) if c else ""))

    def receive(self, fields):
        a = self.a
        c = a.court
        if not c or len(fields) not in (6, 7) or fields[:2] != [str(c.campaign), str(c.player_id)]:
            return
        _, _, num, phase, who, day, *actual = fields
        if actual and (phase != "delivered" or actual[0] not in ("-2", "-1", "0", "1", "2")):
            return
        item = next((row for row in self.active(c) if str(row[0]) == num), None)
        if not item:
            return
        seq, cid, _, role, old, _, name = item
        if phase != "lost" and (old, phase) not in (
            ("posting", "out"),
            ("out", "reading"),
            ("back", "delivered"),
        ):
            return
        if phase != "lost" and str(cid) != who:
            phase = "lost"
        if phase == "lost":
            a.say("The courier could not reach " + name, "Гонец не нашёл адресата · " + name)
        if phase == "delivered":
            posted, payload, answer = self.load(seq)
            posted.date = day
            record = exchange(posted, payload["message"], answer)
            record["sent"] = payload.get("sealed", payload["court"]["date"])
            delta = (
                int(actual[0])
                if actual
                else response(answer["outcomes"][role], answer["reactions"][role])[0]
            )
            if delta:
                record["_receipts"] = {role: delta}
            # Transition and append in one transaction. Replayed log lines are harmless.
            self.sql.execute("UPDATE couriers SET phase='delivered',unread=1 WHERE seq=?", (seq,))
            a.db.record(posted, role, record, courier=seq)
            if role in c.people and c.people[role]["id"] == cid:
                a.remember_deal(posted, role, answer, standing=payload.get("standing"))
            a.say("Reply from " + name, "Ответ · " + name)
        else:
            with self.sql:
                self.sql.execute("UPDATE couriers SET phase=? WHERE seq=?", (phase, seq))
        self.refresh()
        a.render()

    def poll(self):
        a = self.a
        key = (a.court.campaign, a.court.player_id) if a.court else None
        if self.key != key:
            self.cancel()
            self.key = key
            self.refresh()
        if not key:
            return
        if self.writing and self.writing[0].done():
            self.finish_letter()
        for seq, _, slot, role, phase, *_ in self.active(a.court):
            if phase != "reading":
                continue
            if seq not in self.jobs:
                c, payload, _ = self.load(seq)
                preview = Preview(c, role, a.engine)
                history = a.db.history(c, role, True)
                if a.engine == "codex":
                    preview.tools = Enquiries(a.profile, c, role, preview, a.db, mail=(slot, seq))
                job = self.worker.submit(
                    audience,
                    c,
                    role,
                    payload["message"],
                    history,
                    {},
                    invoke=preview,
                    language=payload["language"],
                    approach=payload["approach"],
                    letter=True,
                    original_letter=self.original(c, role, payload.get("reply_to")),
                    requested=payload.get("requested"),
                    standing=payload.get("standing"),
                )
                self.jobs[seq] = job, preview
            job, _ = self.jobs[seq]
            if job.done():
                del self.jobs[seq]
                try:
                    answer = job.result()
                    with self.sql:
                        self.sql.execute(
                            "UPDATE couriers SET phase='back',answer=? WHERE seq=?",
                            (json.dumps(answer, ensure_ascii=False), seq),
                        )
                except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError):
                    with self.sql:
                        self.sql.execute("UPDATE couriers SET phase='lost' WHERE seq=?", (seq,))
                    a.say(
                        "The reply failed. No opinion changed.",
                        "Не удалось получить ответ. Мнение не изменилось.",
                    )
                self.refresh()
                a.render()

    def cancel(self):
        if self.writing:
            self.writing[1].cancel()
            self.writing[0].cancel()
        self.letter = self.writing = None
        self.ready = False
        for job, preview in self.jobs.values():
            preview.cancel()
            job.cancel()
        self.jobs.clear()

    def close(self):
        self.cancel()
        self.worker.shutdown(wait=False, cancel_futures=True)
