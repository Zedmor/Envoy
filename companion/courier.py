"""Letters carried on CK3's clock. No prose, model IDs or wall time enter game script."""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import asdict

from bridge import ALL_ROLES, Court, impression, token, write_run
from council import audience, exchange
from politics import response
from research import Enquiries
from stream import Preview

SLOTS = 4
ACTIVE = ("posting", "out", "reading", "back")
IDLE = "save_scope_as = envoy_idle\n"


def script(c, role, slot, seq, phase, change=None, outcome="open"):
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
        body = f"""
        if = {{ limit = {{ {match} exists = var:{peer} }}
            {log("out", person)}
        }}
        else_if = {{
            limit = {{ has_variable = envoy_ticket var:envoy_ticket = {token(str(c.ticket))} exists = var:envoy_{role}
                var:envoy_{role} = {{ is_alive = yes is_ai = yes }}
                trigger_if = {{ limit = {{ has_variable = {tag} }} var:{tag} < {seq} }}
            }}
            set_variable = {{ name = {tag} value = {seq} }}
            set_variable = {{ name = {peer} value = var:envoy_{role} }}
            set_variable = {{ name = {timer} days = {days} }}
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
            }}
            else_if = {{ limit = {{ NOT = {{ has_variable = {timer} }} }}
                set_variable = {{ name = {receipt} value = {seq} }}
                send_interface_toast = {{ type = event_toast_effect_good title = envoy_mail_arrival left_icon = var:{peer} }}
                {log("delivered", person)}
            }}
        }} {missing}"""
    # CK3 root is the human player. The campaign and current owner both have
    # to match, even on succession or when loading another branch of a save.
    return f"""if = {{ limit = {{ is_ai = no {key} has_variable = envoy_mail_owner var:envoy_mail_owner = this }}
    {body}
    }}\n"""


class Post:
    def __init__(self, controller):
        self.a = controller
        self.sql = controller.db.db
        self.path = controller.profile / "run/envoy_post.txt"
        self.jobs = {}
        # Long-distance replies must never queue ahead of an in-person debate.
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="courier")
        self.key = None
        self.sql.execute("""CREATE TABLE IF NOT EXISTS couriers(
          seq INTEGER PRIMARY KEY AUTOINCREMENT, campaign INTEGER, player INTEGER, person INTEGER,
          slot INTEGER, role TEXT, phase TEXT, days INTEGER, name TEXT, payload TEXT, answer TEXT, unread INTEGER DEFAULT 0)""")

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

    def read(self, c, role):
        if role in c.people:
            with self.sql:
                self.sql.execute(
                    "UPDATE couriers SET unread=0 WHERE campaign=? AND player=? AND person=? AND unread=1",
                    (c.campaign, c.player_id, c.people[role]["id"]),
                )

    def label(self, phase, days):
        t = self.a.tr
        return {
            "posting": t("Sealed", "Запечатано"),
            "out": t("On the road", "В пути"),
            "reading": t("Delivered · awaiting a reply", "Доставлено · ждём ответ"),
            "back": t("Reply on its way", "Ответ в пути"),
        }[phase] + t(f" · {days} day{'s' if days != 1 else ''} each way", f" · {days} дн. в одну сторону")

    def status(self, c, room):
        if room not in c.routes or room not in c.people:
            return None
        return next((p for p in self.active(c) if p[1] == c.people[room]["id"]), None)

    def pending(self, c, room):
        info = self.status(c, room)
        if not info:
            return []
        payload = self.load(info[0])[1]
        return [
            {
                "date": payload["court"]["date"],
                "ruler": payload["message"],
                "approach": payload["approach"],
                "voices": [],
            }
        ]

    def load(self, seq):
        data, answer = self.sql.execute(
            "SELECT payload,answer FROM couriers WHERE seq=?", (seq,)
        ).fetchone()
        payload = json.loads(data)
        c = Court(**payload["court"])
        for field in ("states", "conflicts", "here", "invited"):
            setattr(c, field, set(getattr(c, field)))
        return c, payload, json.loads(answer) if answer else None

    def send(self, c, role, message, *, requested=None):
        if role not in c.people or role not in c.routes or role not in ALL_ROLES:
            raise ValueError("No such correspondent.")
        current = self.active(c)
        if self.status(c, role) or len(current) >= SLOTS:
            self.a.say("Wait for the messenger to return.", "Дождитесь возвращения гонца.")
            return
        slot = next(i for i in range(SLOTS) if all(row[2] != i for row in current))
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
        c.leverage = {}
        c.contacts = {}
        c.sitting = {}
        c.incoming = {}
        c.terms = {role: c.terms[role]} if role in c.terms else {}
        c.bids = [row for row in c.bids if row[0] == role]
        c.duties = {role: c.duties[role]} if role in c.duties else {}
        c.states = set()
        data = {
            "court": asdict(c),
            "message": message,
            "requested": requested,
            "standing": self.a.standing_key(),
            "approach": self.a.approach,
            "language": self.a.tr("English", "Russian"),
        }
        with self.sql:
            self.sql.execute(
                """INSERT INTO couriers(campaign,player,person,slot,role,phase,days,name,payload)
              VALUES(?,?,?,?,?,'posting',?,?,?)""",
                (
                    c.campaign,
                    c.player_id,
                    p["id"],
                    slot,
                    role,
                    c.routes[role],
                    p["name"],
                    json.dumps(data, default=list, ensure_ascii=False),
                ),
            )
        self.a.private_offers.pop(role, None)
        self.a.deals.pop(role, None)
        if self.a.offer and self.a.offer[0] == role:
            self.a.offer = None
        self.a.approach = "speak"
        self.a.input.delete("1.0", "end")
        self.a.draft.pop(self.a.key(), None)
        if getattr(self.a, "queued_cmd", None):
            self.a.sent_cmd, self.a.queued_cmd = self.a.queued_cmd, None
        self.a.say(
            "Letter sealed. Advance time for delivery.", "Письмо запечатано. Для доставки снимите паузу."
        )
        self.refresh()
        self.a.render()

    def refresh(self):
        a = self.a
        c = a.court
        text = ""
        if c:
            for seq, _, slot, role, phase, *_ in self.active(c):
                snapshot, _, answer = self.load(seq)
                delta = answer["reactions"][role] if answer else None
                outcome = answer["outcomes"][role] if answer else "open"
                text += script(snapshot, role, slot, seq, phase, delta, outcome)
        if self.path.parent.exists():
            write_run(self.path, text or IDLE)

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
            record["sent"] = payload["court"]["date"]
            delta = (
                int(actual[0])
                if actual
                else response(answer["outcomes"][role], answer["reactions"][role])[0]
            )
            if delta:
                record["_receipts"] = {role: delta}
            # Transition and append in one transaction. Replayed log lines are harmless.
            self.sql.execute("UPDATE couriers SET phase='delivered',unread=1 WHERE seq=?", (seq,))
            a.db.record(posted, role, record)
            if role in c.people and c.people[role]["id"] == cid:
                a.remember_deal(posted, role, answer)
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
        for job, preview in self.jobs.values():
            preview.cancel()
            job.cancel()
        self.jobs.clear()

    def close(self):
        self.cancel()
        self.worker.shutdown(wait=False, cancel_futures=True)
