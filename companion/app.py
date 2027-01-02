"""Shared Living Characters controller for the native game panel and lab replays."""

import copy
import re
import sys
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import delegation
import incoming
import realm
from bargains import COUNTERS, FORMS, choices, instruction
from bridge import (
    COUNCIL,
    ROLES,
    Feed,
    guard,
    prepare_accord,
    preview_vote,
    resolve,
    send_reactions,
    write_run,
)
from chamber import Chamber
from claude_api import ClaudeError
from council import Chronicle, audience, exchange
from politics import APPROACHES, MEMORY, SPECIAL, majority
from stream import ENGINES, Preview

HOME = Path(__file__).resolve().parent


def russian_settings(profile):
    text = (profile / "pdx_settings.txt").read_text(encoding="utf-8-sig")
    return bool(re.search(r'"language"\s*=\s*\{[^}]*?\bvalue\s*=\s*"l_russian"', text))


class Council(Chamber):
    def __init__(self, root, profile, engine="codex"):
        if engine not in ENGINES:
            raise ValueError("Unknown dialogue engine.")
        self.engine = engine
        self.root, self.profile = root, profile
        self.db, self.feed = Chronicle(profile), Feed(profile)
        self.court, self.room, self.plans = None, "council", {}
        self.pending = self.offer = self.task = self.seal = None
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.ru = russian_settings(profile)
        self.automatic = tk.BooleanVar(master=root, value=False)
        self.approach = "speak"
        self.replaying = True
        self.hearing = self.negotiate = self.order = None
        self.released = False
        self.last_petition = 0
        self.draft = {}
        self.private_offers = {}
        self.deals = {}
        self.signing = None
        self.discussing = None
        self.attached = None
        self.reset_motion()
        self.setup(root, profile)
        self.poll()
        self.replaying = False

    def reset_motion(self):
        self.motion = self.ballot = None
        self.tabled = None
        self.leanings = {}
        self.sounding = False
        self.inquiry = None
        self.disclose = False
        self.confirming = False
        self.soliciting = False
        self.promises = {}
        self.canvassed = set()

    def solicit(self):
        if (
            self.task
            or self.pending
            or self.order
            or self.seal
            or not self.ballot
            or self.released
            or self.room in self.canvassed
            or self.room not in self.ballot["votes"]
        ):
            return
        self.soliciting = True
        self.render()
        self.input.focus_set()
        self.say(
            "Ask for their vote privately. Your manner matters.",
            "Попросите поддержки с глазу на глаз. Выберите тон беседы.",
        )

    def petition_room(self, c):
        if c.petitioner in COUNCIL:
            self.room = "council"
            self.motion = "redress" if c.business == "redress" else c.petitioner
        else:
            self.room = c.petitioner
            self.motion = None
        self.reports = False
        self.approach = "speak"

    def propose(self, role):
        if not self.court or self.task or self.seal or self.pending or self.order or self.room != "council":
            return
        previous = self.key()
        if self.ballot and role == self.ballot["sponsor"]:
            self.motion = role
            self.reports = False
            self.render()
            return
        self.offer = self.attached = None
        self.deals.pop("council", None)
        self.reset_motion()
        self.motion = role
        if self.key() != previous:
            self.draft[previous] = self.input.get("1.0", "end-1c")
            self.input.delete("1.0", "end")
            self.input.insert("1.0", self.draft.get(self.key(), ""))
        self.reports = False
        self.render()
        if role:
            self.say(
                "Add your argument below or call the vote without a speech.",
                "Приведите свои доводы или проведите голосование без речи.",
            )
        else:
            self.say("Motion withdrawn.", "Предложение отозвано.")

    def change_manner(self):
        if self.task or self.pending or self.order or self.seal:
            return
        self.approach = APPROACHES[(APPROACHES.index(self.approach) + 1) % len(APPROACHES)]
        self.render()
        self.say(
            *{
                "speak": ("Your listeners judge your words.", "Собеседники судят по вашим словам."),
                "persuade": (
                    "Diplomacy and trust help your argument.",
                    "Дипломатия и доверие усиливают ваши доводы.",
                ),
                "intimidate": (
                    "Threats can force support or provoke refusal. Both leave grievances.",
                    "Угрозы могут принести голос или вызвать отпор. Обида останется.",
                ),
                "deceive": (
                    "Intrigue against their suspicion. Exposure costs trust.",
                    "Интрига против подозрительности. Разоблачение подорвёт доверие.",
                ),
            }[self.approach]
        )

    def options(self):
        if (
            not self.court
            or self.ballot
            or self.motion
            or self.tabled
            or self.inquiry
            or self.soliciting
            or self.sounding
            or self.seal
            or self.order
            or self.reports
        ):
            return {}
        return choices(self.court, self.room)

    def proposals(self):
        return {key: item for key, item in self.options().items() if item.code not in COUNTERS}

    def active_deal(self):
        item = self.deals.get(self.room)
        options = self.options()
        if item and not delegation.assignment(item):
            return item if self.offer == (self.room, item.role) and item in options.values() else None
        if self.attached or (self.offer and self.offer[0] == self.room and not item):
            return None
        return delegation.chat_draft(self.db.db, self.court, self.room, options)

    def standing_key(self):
        item = self.active_deal()
        if item:
            return next((k for k, v in self.options().items() if v == item), None)

    def clear_assignment(self, role, *, expected=None):
        """Close the same proposal everywhere, including a meeting's private follow-up."""
        delegation.forget(self.db.db, self.court, role, expected=expected)
        self.clear_assignment_links(role, expected=expected)

    def clear_assignment_links(self, role, *, expected=None):
        for room, item in list(self.deals.items()):
            if not delegation.assignment(item) or item.role != role or (expected and expected != item):
                continue
            self.deals.pop(room)
            self.private_offers.pop(room, None)
            if self.offer == (room, role):
                self.offer = None

    def remember_deal(self, c, room, result, *, standing=None):
        # A delayed reply cannot bind a successor, another county or a different duty.
        maker = result["offer"]
        key = result.get("choice", maker)
        item = choices(c, room).get(key)
        self.deals.pop(room, None)
        self.private_offers.pop(room, None)
        if self.offer and self.offer[0] == room:
            self.offer = None
        if standing and maker == "none":
            # A reply withdrawing a specific proposal cannot withdraw its replacement.
            previous = choices(c, room).get(standing)
            if delegation.assignment(previous) and previous == delegation.chat_draft(
                self.db.db, self.court, room, choices(self.court, room)
            ):
                self.clear_assignment(previous.role, expected=previous)
        if not item or item.role != maker or item != choices(self.court, room).get(key):
            return
        if result.get("standing") and delegation.assignment(item):
            # A late "still agreed" letter cannot revive a signed or dismissed job.
            if item != delegation.chat_draft(self.db.db, self.court, room, choices(self.court, room)):
                return
        elif delegation.assignment(item):
            delegation.save(self.db.db, c, item, key, room)
            self.clear_assignment_links(maker)
        self.deals[room] = item
        if room not in ("council", "meeting"):
            self.private_offers[room] = item.code
        # A saved assignment can survive auto-sync. Only a live negotiation
        # needs to hold the court snapshot still.
        if self.room == room and not (
            delegation.assignment(item) or self.ballot or self.tabled or self.seal
        ):
            self.offer = room, maker

    def decide_deal(self, approve, *, listed=None):
        item = self.active_deal() if listed is None else listed
        if (
            not item
            or self.task
            or self.pending
            or self.attached
            or self.seal
            or self.order
            or self.confirming
        ):
            return
        if listed is not None and (
            not approve
            or self.room != item.role
            or item not in self.options().values()
            or item not in dict(delegation.drafts(self.db.db, self.court)).get(item.role, ())
        ):
            return
        if approve:
            if item.code in FORMS:
                return
            write_run(self.profile / "run/envoy_inbox.txt", instruction(self.court, self.room, item))
            self.seal = (self.room, item.role, self.court.ticket)
            self.signing = item
            self.confirming = time.monotonic()
            if delegation.assignment(item):
                self.say("CK3 is checking the order…", "Игра проверяет поручение…")
            else:
                self.say("Checking the agreement in CK3…", "Игра проверяет условия…")
        else:
            if delegation.assignment(item):
                self.clear_assignment(item.role, expected=item)
            self.say("Set aside. Nothing enacted.", "Предложение отложено. Ничего не изменилось.")
        self.offer = None
        self.deals.pop(self.room, None)
        self.private_offers.pop(self.room, None)
        self.render()

    def submit_offer(self):
        if (
            not self.offer
            or self.pending
            or self.task
            or self.seal
            or self.order
            or self.ballot
            or self.tabled
            or self.offer[0] != self.room
            or (self.offer[1] in COUNCIL and self.offer[1] not in self.court.members("council"))
            or self.offer[1] not in self.court.terms
            or (self.room in self.deals and self.deals[self.room].code != self.court.terms[self.offer[1]])
            or self.offer[1] not in self.court.members(self.room)
        ):
            return
        role = self.offer[1]
        self.private_offers.pop(role, None)
        self.deals.pop(self.room, None)
        if role not in COUNCIL:
            self.negotiate = (self.court.ticket, role)
        self.choose("council")
        self.propose(role)

    def enact(self):
        if self.order or self.pending or self.task or not self.ballot or self.room != "council":
            return
        c, b = self.court, self.ballot
        if b.get("ticket") != c.ticket or self.released or self.promises or self.seal:
            return
        if b["measure"] == "redress" and (
            "can_apologise" not in c.states
            or not majority(b["votes"])
            or b["votes"].get(c.petitioner) != "aye"
        ):
            self.say(
                "You need 50 prestige, the petitioner's assent and a majority.",
                "Нужны 50 престижа, согласие просителя и большинство.",
            )
            return
        resolve(self.profile, c, b["measure"], b["votes"])
        self.order = b, time.monotonic()
        self.render()
        self.say("Waiting for CK3…", "Ждём подтверждения от CK3…")

    def prompt_topic(self, code):
        if self.task or self.pending or self.seal or self.order or self.input.get("1.0", "end").strip():
            self.say("Finish the current message first.", "Сначала закончите текущее сообщение.")
            return
        self.propose(None)
        c = self.court
        if code == "review":
            msg = self.tr(
                "Read the accounts from the day we sealed our agreement. What has changed since then, what is still uncertain, and what would each side do next?",
                "Поднимите записи со дня договора. Что изменилось с тех пор, чего мы ещё не знаем и что теперь предлагают сторонники и противники?",
            )
        elif code == "safety":
            msg = self.tr(
                "Whose help can we count on if we march? Who would guard our homes, and what must we keep in reserve?",
                "На чью помощь мы можем рассчитывать в походе? Кто защитит наши дома и что нужно оставить в запасе?",
            )
        else:
            district = c.district or self.tr("our lands", "наши земли")
            msg = self.tr(
                f"Consider {district}. How do we increase our rents without driving the tenants away? Tell me what it costs us and who loses most.",
                f"Обсудим наши владения, особенно {district}. Как увеличить доход и не разорить крестьян? Какова цена и кто пострадает сильнее всех?",
            )
        self.input.insert("1.0", msg)
        self.input.focus_set()
        self.say("Edit the question or press Enter to speak.", "Измените вопрос или нажмите Enter.")

    def choose(self, room):
        if self.task or self.seal or self.order or not self.court or self.pending:
            return
        self.draft[self.key()] = self.input.get("1.0", "end-1c")
        if self.room == "council":
            self.tabled = self.motion
        self.motion = self.tabled if room == "council" else None
        self.sounding = False
        self.inquiry = None
        self.disclose = False
        self.soliciting = False
        if (
            room == "council"
            and self.ballot
            and not self.released
            and (self.ballot["measure"] in SPECIAL or self.promises)
        ):
            self.motion = self.ballot["sponsor"]
        if self.offer and self.offer[0] == "meeting" and room != "meeting":
            self.offer = None
        self.attached = None
        self.room = room
        if not (self.ballot or self.tabled):
            if room in self.deals:
                item = self.deals[room]
                self.offer = None if delegation.assignment(item) else (room, item.role)
            elif room in self.private_offers:
                self.offer = room, room
        self.input.delete("1.0", "end")
        self.input.insert("1.0", self.draft.get(self.key(), ""))
        self.render()

    def key(self):
        c = self.court
        if c and self.room == "council" and c.major(self.motion) and c.great_guests():
            return c.campaign, c.player_id, f"{self.motion}_{c.ticket}"
        return (c.campaign, c.player_id, self.db.channel(c, self.room)) if c else None

    def prepare(self):
        if (
            not self.offer
            or self.promises
            or self.room != "council"
            or self.task
            or self.pending
            or not self.ballot
            or self.offer != ("council", self.ballot["sponsor"])
        ):
            self.say("Wait for the court to hear you.", "Подождите ответа из игры.")
            return
        room, role = self.offer
        prepare_accord(self.profile, self.court, role, votes=self.ballot["votes"] if self.ballot else None)
        self.seal = (room, role, self.court.ticket)
        self.offer = None
        self.render()
        self.say(
            "Check the terms before signing.",
            "Проверьте условия перед подписанием.",
        )

    def confirm(self):
        if self.seal and not self.confirming:
            prepare_accord(
                self.profile,
                self.court,
                self.seal[1],
                confirm=True,
                votes=self.ballot["votes"] if self.ballot else None,
            )
            self.confirming = time.monotonic()
            self.render()
            self.say("Awaiting ratification in CK3…", "Ждём утверждения в CK3…")

    def cancel(self):
        if self.confirming:
            return
        self.seal = None
        self.reset_motion()
        write_run(self.profile / "run/envoy_reply.txt", 'debug_log = "ENVOY|IDLE"\n')
        self.render()
        self.say("Terms withdrawn.", "Договор отозван.")

    def enter(self, event):
        if event.state & 1:
            return None
        self.send()
        return "break"

    def inference(self, c, room):
        return Preview(c, room, self.engine)

    def waiting_for_reply(self, c, room):
        people = c.members(room)
        if room == "meeting" and len(people) > 1:
            return self.tr("Your guests are considering your words…", "Собеседники обдумывают ваши слова…")
        if room in ("council", "great", "sitting"):
            return self.tr("The council is considering your words…", "Совет обдумывает ваши слова…")
        if len(people) == 1:
            person = c.people[people[0]]
            name = person.get("first") or person["name"]
            return self.tr(f"{name} is considering your words…", f"{name} обдумывает ваши слова…")
        return self.tr("Awaiting a reply…", "Ждём ответа…")

    def send(self, petition=False, opening=False, *, requested=None):
        if self.task or not self.court or self.pending or self.order:
            self.say(
                "Waiting for CK3 or a reply. Keep the game paused.",
                "Ожидаем CK3 или ответа. Поставьте игру на паузу.",
            )
            return
        if self.seal:
            self.say(
                "Seal or cancel the terms in CK3 first.", "Сначала подпишите или отмените договор в CK3."
            )
            return
        c, room = copy.deepcopy(self.court), self.room
        if room in ("council", "great") and not c.members(room):
            self.say(
                "No councillor is present. Write privately or wait for their return.",
                "Никого нет. Напишите советнику или дождитесь его возвращения.",
            )
            return
        if room == "sitting" and "ruling" in c.sitting:
            return
        if petition and self.soliciting:
            self.say("Write your private appeal.", "Изложите просьбу о поддержке.")
            return
        motion = self.motion if opening or not petition else None
        if (
            motion
            and self.ballot
            and motion == self.ballot["sponsor"]
            and not self.promises
            and not self.input.get("1.0", "end").strip()
        ):
            self.say(
                "Make a new argument before another vote.", "Для нового голосования нужны новые доводы."
            )
            return
        if motion and not self.input.get("1.0", "end").strip():
            petition = True
        message = self.tr("English", "Russian") if petition else self.input.get("1.0", "end").strip()
        if not message or len(message) > 2000:
            self.say("Enter 1–2000 characters.", "Введите от 1 до 2000 знаков.")
            return
        if (
            getattr(self, "post", None)
            and room in c.routes
            and not petition
            and not (self.soliciting or self.sounding or self.inquiry or motion)
        ):
            self.post.send(c, room, message, requested=requested)
            return
        if petition and c.incoming.get("topic") == "9" and incoming.sender(c, room):
            for memory in self.db.recall(c, room):
                if memory.get("sealed") == "sitting":
                    c.incoming["decision"] = memory["agreement"][self.ru]
                    break
        history = self.db.history(c, room, True, motion=motion)
        self.motion = motion
        self.input.configure(state="disabled")
        self.render()
        if not petition:
            self.add(c.player, "you")
            self.add(message, "say")
        self.say("Keep CK3 paused while you wait.", "В ожидании ответа оставьте игру на паузе.")
        self.discussing = self.standing_key()
        job = self.executor.submit(
            audience,
            c,
            room,
            message,
            history,
            dict(self.plans),
            petition,
            invoke=self.inference(c, room),
            language=self.tr("English", "Russian"),
            motion=motion,
            approach=self.approach,
            negotiation=self.negotiate,
            lobby=copy.deepcopy(self.ballot) if self.soliciting else None,
            commitments=dict(self.promises) if motion else None,
            sounding=self.tabled if self.sounding else None,
            inquiry=self.inquiry,
            disclose=self.disclose,
            requested=requested,
            standing=self.discussing,
        )
        self.sounding = False
        self.disclose = False
        self.task = job, c, room, message, petition

    def finish(self):
        job, c, room, message, petition = self.task
        self.task = None
        self.input.configure(state="normal")
        if not self.court or (c.campaign, c.ticket, c.player_id) != (
            self.court.campaign,
            self.court.ticket,
            self.court.player_id,
        ):
            self.say(
                "The court changed. Ask again while paused.",
                "Состав двора изменился. Повторите вопрос на паузе.",
            )
            self.render()
            return
        try:
            result = job.result()
            entry = exchange(c, "" if petition else message, result)
            seq = self.db.record(c, room, entry)
            if room == "council":
                self.offer = None
            if "inclination" in result:
                self.leanings[room] = result["inclination"]
            elif "commitment" in result:
                self.promises[room] = result["commitment"]
                self.canvassed.add(room)
                self.soliciting = False
            elif "votes" in result:
                self.promises.clear()
                self.tabled = None
                self.motion = None
                self.ballot = entry
                if result["sponsor"] in SPECIAL or (
                    result["sponsor"] in COUNCIL and result["offer"] == "none"
                ):
                    self.motion = result["sponsor"]
                elif result["sponsor"] not in COUNCIL:
                    self.offer = ("council", result["sponsor"])
            elif room == "council":
                self.reset_motion()
            if not petition:
                send_reactions(
                    self.profile,
                    c,
                    seq,
                    result["reactions"],
                    result["outcomes"],
                    result.get("votes"),
                    meeting=room == "meeting",
                    sitting=room == "sitting",
                    great=room == "great" or (room == "council" and c.major(result.get("sponsor"))),
                    require_council=room == "council",
                )
                self.approach = "speak"
                self.input.delete("1.0", "end")
                self.pending = (seq, set(result["reactions"]), time.monotonic())
                self.say("Awaiting opinion changes in CK3…", "Ждём подтверждения мнений из CK3…")
            else:
                if "votes" in result:
                    preview_vote(self.profile, c, seq, result["votes"])
                if result.get("initiated"):
                    self.say("Awaiting your reply.", "Ждёт вашего ответа.")
                else:
                    self.say("The court awaits your reply.", "Совет ждёт ответа.")
            if "votes" in result:
                if result["offer"] != "none":
                    self.offer = room, result["offer"]
            elif not (self.inquiry or "commitment" in result or "inclination" in result):
                self.remember_deal(c, room, result, standing=self.discussing)
        except ClaudeError as exc:
            self.say(*exc.messages)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
            self.status.configure(text=str(exc)[:180])
        self.render()

    def receive(self, kind, value):
        if kind == "SIGNED" and (
            not self.seal
            or len(value) not in (3, 4)
            or [
                self.seal[1],
                self.signing.code if self.signing else self.court.terms.get(self.seal[1]),
                str(self.seal[2]),
            ]
            != value[:3]
        ):
            return
        if kind in ("RESET", "COURT", "SIGNED", "REFUSED", "STALE"):
            if (
                kind == "REFUSED"
                and delegation.assignment(self.signing)
                and value[:2]
                == [
                    self.signing.role,
                    self.signing.code,
                ]
            ):
                delegation.forget(self.db.db, self.court, self.signing.role, expected=self.signing)
            self.private_offers.clear()
            self.deals.clear()
            self.attached = None
            if kind != "SIGNED":
                self.signing = None
        if kind == "RESET":
            self.court = self.offer = self.pending = self.seal = None
            self.reset_motion()
            self.hearing = self.negotiate = self.order = None
            self.plans.clear()
            self.room = "council"
            self.render()
        elif kind == "PLAN" and value[0].isdigit():
            self.plans[int(value[0])] = value[2]
        elif kind == "COURT":
            old, c = self.court, value
            self.ru = c.locale == "ru" if c.locale else russian_settings(self.profile)
            if c.reason == "petition":
                c.reason = "hearing" if c.accepts_request() else "lapsed"
            same = old and (old.campaign, old.player_id) == (c.campaign, c.player_id)
            previous = self.key()
            was_meeting = self.room == "meeting"
            if previous:
                self.draft[previous] = self.input.get("1.0", "end-1c")
            self.court = c
            self.hearing = self.negotiate = self.order = None
            self.released = c.reason == "authorised"
            self.offer = self.pending = self.seal = None
            self.reset_motion()
            if (
                not same
                or c.reason == "audience"
                or self.room not in c.people
                or old.people[self.room]["id"] != c.people[self.room]["id"]
            ):
                self.room = "council"
            if (
                c.reason == "meeting" or (same and was_meeting and c.reason in ("sealed", "refused"))
            ) and c.available_guests():
                self.room = "meeting"
            if c.reason == "private" and "guest" in c.people:
                self.room = next(
                    r for r in ROLES if r in c.people and c.people[r]["id"] == c.people["guest"]["id"]
                )
            if (
                not self.replaying
                and incoming.sender(c, self.room)
                and incoming.opening(c, self.room, self.db.history(c, self.room))
            ):
                self.approach = "speak"
                if c.incoming.get("ink") and getattr(self, "post", None):
                    self.post.open_letter(c, self.room)
                else:
                    self.hearing = c.ticket
            if c.reason in ("summoned", "ruled") and c.members("sitting"):
                self.room = "sitting"
                self.approach = "speak"
                if c.reason == "summoned" and not self.replaying and not self.db.history(c, "sitting"):
                    self.hearing = c.ticket
            if c.reason == "orders":
                self.room = "council"
            if c.reason == "assembly":
                self.room = "great"
                self.reports = False
                self.approach = "speak"
                if c.agenda and c.members("great") and not self.replaying:
                    self.hearing = c.ticket
            if c.reason == "war" and c.enemy and c.members("council"):
                self.reports = False
                self.approach = "speak"
                self.room = "council"
                self.motion = "war"
                if not self.replaying:
                    self.hearing = c.ticket
            elif c.reason == "hearing" and c.petitioner:
                self.petition_room(c)
                if not self.replaying:
                    self.hearing = c.ticket
            if previous != self.key():
                self.input.configure(state="normal")
                self.input.delete("1.0", "end")
                self.input.insert("1.0", self.draft.get(self.key(), ""))
                if self.task:
                    self.input.configure(state="disabled")
            self.render()
            if c.reason == "lapsed":
                self.say(
                    "The petition has lapsed. No hearing was called.",
                    "Прошение утратило силу. Слушание отменено.",
                )
            elif c.reason == "authorised":
                self.say(
                    "Return to the open war window in CK3. You still decide.",
                    "Вернитесь в окно войны в CK3. Последнее слово за вами.",
                )
            elif c.reason == "refused":
                self.say("The terms have lapsed or were refused.", "Условия устарели или отклонены.")
            elif c.reason == "sealed":
                self.say("CK3 confirmed the decision.", "Игра подтвердила решение.")
            elif c.reason == "war" and not c.members("council"):
                self.say(
                    "A councillor must be present to discuss war.",
                    "Для обсуждения войны нужен хотя бы один советник на месте.",
                )
            else:
                self.say("Court updated from CK3.", "Сведения о дворе обновлены.")
            urgent = same and ((c.war and not old.war) or c.gold < 0 <= old.gold)
            if (
                urgent
                and not self.replaying
                and not self.hearing
                and not c.petitioner
                and self.automatic.get()
                and not self.task
                and time.monotonic() - self.last_petition > 300
            ):
                self.last_petition = time.monotonic()
                self.choose("council")
                self.send(True)
        elif kind == "VISIT" and self.court and len(value) == 2 and str(self.court.ticket) == value[0]:
            if value[1] in self.court.people:
                cid = self.court.people[value[1]]["id"]
                self.choose(
                    next(
                        (r for r in self.court.members("council") if self.court.people[r]["id"] == cid),
                        value[1],
                    )
                )
        elif kind == "REACTION" and self.court:
            seq, role, _change, now, *memory = value
            if role in self.court.people:
                cid = self.court.people[role]["id"]
                for person in self.court.people.values():
                    if person["id"] == cid:
                        person["opinion"] = int(now)
                        if memory:
                            person["memory"] = dict(zip(MEMORY, map(int, memory), strict=True))
            if self.pending and str(self.pending[0]) == seq:
                if role in self.pending[1] and role in self.court.people and int(_change):
                    self.db.reaction(self.court, int(seq), role, int(_change))
                self.pending[1].discard(role)
                if not self.pending[1]:
                    self.pending = None
                    write_run(self.profile / "run/envoy_inbox.txt", "save_scope_as = envoy_idle\n")
                    self.render()
                    self.say("CK3 recorded the responses.", "Игра учла реакцию собеседников.")
        elif kind in ("RESOLVED", "MANDATE") and self.court and str(self.court.ticket) == value[0]:
            if self.order:
                b = self.order[0]
                if kind == "RESOLVED":
                    self.db.record(
                        self.court,
                        "council",
                        {"sealed": b["measure"], "partner": b.get("subject"), "division": b["votes"]},
                    )
                write_run(self.profile / "run/envoy_inbox.txt", "save_scope_as = envoy_idle\n")
            self.order = None
            if kind == "MANDATE":
                self.released = True
                self.motion = None
                self.render()
                self.say(
                    "Return to the open war window in CK3. You still decide.",
                    "Вернитесь в окно войны в CK3. Последнее слово за вами.",
                )
        elif kind == "SIGNED" and self.seal and str(self.seal[2]) == value[2]:
            assignment = delegation.assignment(self.signing)
            if assignment:
                delegation.forget(self.db.db, self.court, self.signing.role, expected=self.signing)
            self.db.record(
                self.court,
                self.seal[0],
                {
                    "sealed": value[1],
                    **({"assignment": True} if assignment else {}),
                    **(
                        {"agreement": [self.signing.detail(), self.signing.detail(True)]}
                        if self.signing
                        else {}
                    ),
                    "partner": self.court.people[value[0]]["name"],
                    "district": self.court.district if value[1] == "reeves" else "",
                    "division": self.ballot["votes"] if self.ballot else {},
                    **({"before": self.court.accounts()} if self.seal[0] == "council" else {}),
                },
            )
            write_run(self.profile / "run/envoy_inbox.txt", "save_scope_as = envoy_idle\n")
            write_run(self.profile / "run/envoy_reply.txt", 'debug_log = "ENVOY|IDLE"\n')
            self.seal = self.signing = None
            self.confirming = False
            if assignment:
                self.say("CK3 confirmed the order.", "Игра подтвердила поручение.")
            else:
                self.say("The accord was sealed in CK3.", "Договор скреплён печатью в CK3.")
        elif kind in ("REFUSED", "STALE"):
            self.seal = None
            self.offer = None
            self.reset_motion()
            self.render()
            self.say("The terms have lapsed or were refused.", "Условия устарели или отклонены.")

    def close(self):
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.db.db.close()
        self.root.destroy()

    def poll(self):
        try:
            events = self.feed.resume() if self.replaying else self.feed.poll()
            for kind, value in events:
                if kind == "ANNAL":
                    realm.annal(self.db.db, value)
                    continue
                if kind in ("COURT", "COMPOSE"):
                    realm.observe(self.db.db, value)
                self.receive(kind, value)
            if self.feed.error:
                self.status.configure(text=self.feed.error)
            if self.task and self.task[0].done():
                self.finish()
            if self.hearing and not self.task and self.court and self.court.ticket == self.hearing:
                self.hearing = None
                self.send(True, opening=True)
            now = time.monotonic()
            if self.court and (
                (self.order and now - self.order[1] > 25)
                or (self.pending and now - self.pending[2] > 25)
                or (self.confirming and now - self.confirming > 25)
            ):
                # Replace an unconfirmed order with a read. Never retry a payment.
                write_run(
                    self.profile / "run/envoy_inbox.txt",
                    f"if = {{ limit = {{ {guard(self.court)} }} envoy_snapshot = {{ REASON = sync }} }}",
                )
                self.pending = self.order = self.offer = self.seal = self.negotiate = self.signing = None
                self.reset_motion()
                self.render()
                self.say(
                    "No confirmation from CK3. Checking the court again.",
                    "Нет подтверждения от CK3. Сведения о дворе обновляются.",
                )
        except (OSError, ValueError, KeyError, IndexError, RuntimeError) as exc:
            self.status.configure(text=str(exc)[:150])
        finally:
            self.root.after(500, self.poll)


if __name__ == "__main__":
    if "--smoke" in sys.argv:
        profile = HOME / ("lab" if "--lab" in sys.argv else "play")
        root = tk.Tk()
        root.withdraw()
        app = Council(root, profile)
        assert app.court and app.court.members("council"), app.feed.error
        app.choose("steward")
        app.choose("council")
        print(app.court.player, app.court.date, app.court.members("council"), app.status["text"])
        app.close()
    else:
        # Old launchers may still point here. Never open the retired desktop UI.
        from native import main

        main()
