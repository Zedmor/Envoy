"""Read complete CK3 dispatches. Only fixed, game-validated actions cross back."""

import os
import re
from dataclasses import dataclass, field

import diplomacy
import incoming
import realm
import sittings
from confidences import LEVERAGE
from intrigue import AGENT_LINKS, NETWORK
from politics import MEMORY, majority, proposition, response

COUNCIL = ("steward", "marshal", "chancellor", "spymaster", "chaplain", "spouse")
RULERS = ("liege", "vassal", "peer", "neighbor")
GUESTS = ("visitor", *(f"pin{i}" for i in range(1, 13)))
GREAT_MATTERS = frozenset({"war", "succession", "oath", "survey", "muster", "reeves"})
WAR_GUESTS = ("magnate1", "magnate2", "magnate3")
ROLES = COUNCIL + RULERS + ("guest",)
ALL_ROLES = ROLES + GUESTS
EVENTS = {
    ("steward", "survey"): 1,
    ("marshal", "muster"): 2,
    ("chancellor", "reeves"): 7,
    ("liege", "patronage"): 3,
    ("vassal", "pledge"): 4,
    ("peer", "pact"): 5,
    ("neighbor", "pact"): 6,
    ("guest", "pact"): 8,
    ("peer", "tribute"): 9,
    ("neighbor", "tribute"): 10,
    ("guest", "tribute"): 11,
}
TERMS = {
    "survey": "Pay steward 5 gold. +12% domain tax, −5 popular opinion for 3 years.",
    "muster": "Pay marshal 5 gold. +15% levies, −5% domain tax for 3 years.",
    "reeves": "Pay chancellor 5 gold. One county gains +10 baseline control and +0.2/month below baseline. −10% levies for 3 years.",
    "patronage": "Receive 15 gold from your liege in exchange for a favor hook.",
    "pledge": "Pay vassal 15 gold. +15 opinion and reduced faction interest for 3 years.",
    "pact": "Both rulers observe a 3-year truce.",
    "tribute": "Pay this ruler 15 gold for a one-year mutual truce. No alliance.",
}


def number(raw):
    # Russian localization sometimes inserts nonbreaking spaces and a decimal comma.
    return float(re.sub(r"[\s\u200b]", "", raw).replace("−", "-").replace(",", "."))


def token(raw):
    value = number(raw)
    if not value.is_integer() or not 0 < value < 2**53:
        raise ValueError("Missing or invalid identifier")
    return int(value)


@dataclass
class Court:
    reason: str
    campaign: int
    ticket: int
    player_id: int
    player: str
    date: str
    gold: float
    strength: int
    income: float
    expenses: float
    war: bool = False
    domain: str = ""
    heir: str = ""
    successor: int = 0
    heir_age: int = 0
    sibling: str = ""
    sibling_id: int = 0
    cause: str = ""
    enemy: dict = field(default_factory=dict)
    war_balance: dict = field(default_factory=dict)
    war_allies: dict = field(default_factory=dict)
    own_army: dict = field(default_factory=dict)
    prestige: float | None = None
    war_price: dict | None = None
    states: set = field(default_factory=set)
    counties: list = field(default_factory=list)
    people: dict = field(default_factory=dict)
    terms: dict = field(default_factory=dict)
    bids: list = field(default_factory=list)
    duties: dict = field(default_factory=dict)
    sites: list = field(default_factory=list)
    work: dict = field(default_factory=dict)
    command: int = 0
    conflicts: set = field(default_factory=set)
    identity: dict = field(default_factory=lambda: {"traits": [], "sex": "male"})
    business: str = ""
    petitioner_id: int = 0
    programme: str = ""
    district: str = ""
    locale: str = ""
    request: tuple = ()
    contacts: dict = field(default_factory=dict)
    leverage: dict = field(default_factory=dict)

    here: set = field(default_factory=set)
    traveller: str = ""
    invited: set = field(default_factory=set)
    declined: dict = field(default_factory=dict)
    invitee: tuple = ()
    plot: tuple = ()
    absent: dict = field(default_factory=dict)
    routes: dict = field(default_factory=dict)
    crown: dict = field(default_factory=dict)
    agenda: str = ""
    magnates: dict = field(default_factory=dict)
    sitting: dict = field(default_factory=dict)
    incoming: dict = field(default_factory=dict)
    diplomacy: dict = field(default_factory=dict)

    public: dict = field(default_factory=dict)

    def available_guests(self):
        # Always put the accepted guest first. Prefer the official title for
        # councillors who were pinned or invited directly.
        seen = {self.player_id}
        result = []
        if "visitor" not in self.here:
            return result
        for key in ("visitor", *COUNCIL, *GUESTS[1:]):
            if key not in self.here or key not in self.people:
                continue
            cid = self.people[key]["id"]
            if cid not in seen:
                seen.add(cid)
                result.append(
                    next(r for r in ALL_ROLES if r in self.people and self.people[r]["id"] == cid)
                )
        return result

    def accepts_request(self):
        codes = {"redress": 1, "muster": 2, "pact": 3, "tribute": 6, "reeves": 4, "survey": 5}
        return bool(self.petitioner and self.request == (self.petitioner_id, codes.get(self.business)))

    @property
    def petitioner(self):
        if self.business == "redress":
            roles = self.members("council")
        else:
            roles = [r for r in self.terms if self.terms[r] == self.business]
        return next(
            (
                r
                for r in roles
                if self.people[r]["id"] == self.petitioner_id and not self.people[r].get("away")
            ),
            None,
        )

    def accounts(self):
        return {
            "date": self.date,
            "gold": self.gold,
            "monthly": round(self.income - self.expenses, 2),
            "soldiers": self.strength,
            "counties": self.counties,
        }

    def seats(self):
        seen = set()
        for role in COUNCIL:
            if role in self.people and self.people[role]["id"] not in seen:
                seen.add(self.people[role]["id"])
                yield role

    def members(self, room):
        if room == "great":
            return self.great_guests() + self.members("council")
        if room == "sitting":
            return sittings.members(self)
        if room in WAR_GUESTS:
            return []  # A summons never opens a private channel.
        if room == "meeting":
            return [
                r
                for i, r in enumerate(self.available_guests())
                if i == 0
                or (self.people[r]["id"] in self.invited and self.people[r]["id"] not in self.declined)
            ][:8]
        if room != "council":
            return [room] if room in self.people else []
        return [r for r in self.seats() if not self.people[r].get("away")]

    def war_guests(self):
        """Only newly summoned, unseated vassals have an advisory voice."""
        if self.reason != "war" or not self.enemy:
            return []
        return self.great_guests()

    def major(self, motion):
        return self.terms.get(motion, motion) in GREAT_MATTERS

    def great_guests(self):
        seen = {self.player_id}
        if self.enemy:
            seen.add(self.enemy["id"])
        seen.update(self.people[r]["id"] for r in self.seats())
        guests = []
        for role in WAR_GUESTS:
            cid = self.people.get(role, {}).get("id")
            if cid in self.magnates and cid not in seen:
                seen.add(cid)
                guests.append(role)
        return guests

    def war_lords(self):
        lords = self.magnates.copy()
        for role in self.members("council"):
            person = self.people[role]
            if "powerful_vassal" in person.get("ties_to_ruler", ()):
                lords[person["id"]] = person["name"]
        return lords

    def witnesses(self, room, motion):
        guests = self.great_guests() if room == "council" and self.major(motion) else []
        return guests + self.members(room)

    def add(self, kind, values):
        if kind == "DIP" and values:
            diplomacy.read(self.diplomacy, values)
            return
        if (
            kind == "POST"
            and len(values) == 2
            and values[0] == "m_choice"
            and values[1] in ("1", "3", "7", "18")
        ):
            self.diplomacy["distance"] = int(values[1])
            return
        if (
            kind == "CROWN"
            and len(values) == 2
            and values[0] in ("ruler", "liege")
            and values[1] in ("1", "2", "3", "4")
        ):
            self.crown[values[0]] = int(values[1])
        elif kind == "CONTACTING" and len(values) == 5:
            serial, person, topic, medium, name = values
            if topic in incoming.TOPICS and medium in ("letter", "meeting"):
                self.incoming = {
                    "serial": token(serial),
                    "person": token(person),
                    "topic": topic,
                    "kind": medium,
                    "name": name,
                }
        elif kind == "INK" and len(values) == 1 and self.incoming.get("kind") == "letter":
            self.incoming["ink"] = token(values[0])
        elif kind == "INITIATED" and values == ["yes"] and self.incoming:
            self.incoming["accepted"] = True
        elif kind == "SITTING" and len(values) == 1:
            self.sitting = {"serial": token(values[0])}
        elif kind == "SEAT" and len(values) == 1 and values[0] in sittings.OFFICES:
            self.sitting["office"] = values[0]
        elif kind == "FRONT" and len(values) == 1 and self.sitting:
            self.sitting["enemy"] = values[0]
        elif kind == "POLICY" and len(values) == 1 and values[0] in sittings.POLICIES:
            self.sitting["policy"] = values[0]
        elif kind == "SITRESULT" and len(values) == 4 and self.sitting:
            if (
                values[0] in ("1", "2")
                and values[3] in ("1", "2", "3")
                and all(v in "0123456" and len(v) == 1 for v in values[1:3])
            ):
                self.sitting["ruling"] = tuple(map(int, values))
        elif kind == "AGENDA" and self.reason == "assembly" and len(values) == 1:
            self.agenda = values[0][:160]
        elif kind == "MAGNATE" and len(values) == 2 and len(self.magnates) < 3:
            self.magnates[token(values[0])] = values[1]
        elif kind == "TRAVELLER" and values in (["player"], ["visitor"]) and "visitor" in self.here:
            self.traveller = values[0]
        elif kind == "ATTENDS" and len(values) == 1:
            self.invited.add(token(values[0]))
        elif kind == "PLOT" and len(values) == 2 and "visitor" in self.here:
            self.plot = (token(values[0]), values[1])
        elif kind == "ABSENT" and len(values) == 2 and self.plot:
            self.absent[token(values[0])] = values[1]
        elif kind == "DECLINED" and len(values) == 2:
            self.declined[token(values[0])] = values[1]
        elif kind == "INVITEE" and len(values) == 2 and self.reason == "meeting":
            self.invitee = (token(values[0]), values[1])
        elif kind == "HERE" and len(values) == 1 and values[0] in self.people:
            self.here.add(values[0])
        elif (
            kind == "POST"
            and len(values) == 2
            and values[0] in self.people
            and values[1] in ("1", "3", "7", "18")
        ):
            self.routes[values[0]] = int(values[1])
        elif kind == "LEVER":
            role, fact = values
            if role in self.people and fact in LEVERAGE:
                self.leverage.setdefault(role, set()).add(fact)
        elif kind == "CONTACT":
            slot, cid, name = values
            # Older snapshots could report the independent ruler's own court.
            if slot in NETWORK and "liege" not in self.people:
                return
            if slot in ("previous", "older", *NETWORK, *AGENT_LINKS):
                self.contacts[slot] = (token(cid), name)
        elif kind == "PERSON":
            role, cid, name, opinion, gold, troops, greed, boldness, honor = values
            if role in ALL_ROLES or role in WAR_GUESTS or role in sittings.BENCH:
                self.people[role] = {
                    "id": token(cid),
                    "name": name,
                    "opinion": int(number(opinion)),
                    "gold": number(gold),
                    "troops": int(number(troops)),
                    "traits": [],
                    "greed": number(greed),
                    "boldness": number(boldness),
                    "honor": number(honor),
                    "war": role in self.conflicts,
                }
                self.people[role]["sex"] = "male"
        elif kind == "AWAY" and len(values) == 2 and values[0] in COUNCIL and values[0] in self.people:
            self.people[values[0]]["away"] = values[1] if values[1] in ("away", "travel") else "busy"
        elif kind == "TIE":
            source, target, opinion = values
            if source in COUNCIL and target in COUNCIL and target in self.people:
                self.people[source].setdefault("opinions_of_colleagues", {})[target] = int(number(opinion))
        elif kind == "SNUBS":
            self.people[values[0]]["snubs"] = int(number(values[1]))
        elif kind == "SOLIDARITY":
            self.people[values[0]].setdefault("common_cause", []).append(values[1])
        elif kind == "FEMALE":
            person = self.identity if values[0] == "player" else self.people[values[0]]
            person["sex"] = "female"
        elif kind == "BOND":
            self.people[values[0]].setdefault("ties_to_ruler", []).append(values[1])
        elif kind == "LANG" and values[0] in ("en", "ru"):
            self.locale = values[0]
        elif kind == "REQUEST" and len(values) == 2 and all(v.isdigit() for v in values):
            self.request = tuple(map(int, values))
        elif kind == "AGENDA" and values[0] in {*TERMS, "redress"}:
            self.business, self.petitioner_id = values[0], token(values[1])
        elif kind == "PROGRAM" and values[0] in TERMS:
            self.programme = values[0]
        elif kind == "EDICT" and values[1] in TERMS:
            self.people[values[0]]["public_programme"] = values[1]
        elif kind == "DISTRICT":
            self.district = values[0]
        elif kind == "CONFLICT":
            self.conflicts.add(values[0])
        elif kind == "IDENTITY":
            self.identity.update(culture=values[0], faith=values[1], age=values[2])
        elif kind == "BIO":
            role, culture, faith, age = values
            self.people[role].update(culture=culture, faith=faith, age=age)
        elif kind == "TITLE":
            self.people[values[0]]["land"] = values[1]
        elif kind == "TEMPER":
            self.people[values[0]]["memory"] = dict(
                zip(MEMORY, (int(number(n)) for n in values[1:]), strict=True)
            )
        elif kind == "REGARD":
            self.people[values[0]]["heir_opinion"] = int(number(values[1]))
        elif kind == "RULE":
            self.identity.update(dread=int(number(values[0])), tyranny=number(values[1]))
        elif kind == "STATE":
            self.states.add(values[0])
        elif kind == "CAUSE":
            # UI tooltips can include CK3 formatting tags, pipes and colours.
            text = re.sub(r"[\x15\x16](?:!|[^\x15\x16\s]+ ?)", "", "|".join(values))
            self.cause = re.sub(r"#[^ ]* ?|@[^!]+!|\[[^]]*\]", "", text).strip()[:180]
        elif kind == "ENEMY":
            self.enemy = {"id": token(values[0]), "name": values[1], "troops": int(number(values[2]))}
        elif kind == "WAR_PRICE" and self.reason == "war" and len(values) == 5:
            if all(re.fullmatch(r"[0-9]{1,9}", v) for v in values):
                currencies = ("gold", "prestige", "piety", "renown", "influence")
                self.war_price = {key: int(v) for key, v in zip(currencies, values, strict=True) if int(v)}
        elif kind == "PRESTIGE" and len(values) == 1:
            try:
                value = number(values[0])
            except ValueError:
                return
            if abs(value) < 10**9:
                self.prestige = value
        elif kind == "OWN_ARMY" and len(values) == 6:
            counts = [re.sub(r"[\s\u200b]", "", v) for v in values]
            if all(re.fullmatch(r"[0-9]{1,9}", v) for v in counts):
                total, levies, limit, unraised, professionals, knights = map(int, counts)
                if (
                    levies <= limit
                    and max(levies, unraised, professionals) <= total
                    and (total or not self.strength)
                ):
                    self.own_army = {
                        "soldiers": total,
                        "levies": levies,
                        "levy_capacity": limit,
                        "unraised_soldiers": unraised,
                        "men_at_arms": professionals,
                        "knights": knights,
                    }
        elif kind == "MUSTER" and self.reason == "war" and len(values) == 6:
            # These are the two armies displayed in the declaration window, including allies.
            side, *counts = values
            if side in ("attacker", "defender") and all(re.fullmatch(r"[0-9]{1,9}", v) for v in counts):
                total, levies, unraised, quality, allies = map(int, counts)
                if max(levies, unraised) <= total:
                    self.war_balance[side] = {
                        "total": total,
                        "levies": levies,
                        "unraised_soldiers": unraised,
                        "quality_level": quality,
                        "allies": allies,
                    }
        elif kind == "WAR_ROLL" and values in (["attacker"], ["defender"]):
            self.war_allies[values[0]] = {}
        elif kind == "WAR_ALLY" and len(values) == 5:
            side, cid, name, troops, regard = values
            if side in self.war_allies and name and re.fullmatch(r"[0-9]{1,14}", cid):
                try:
                    strength = int(number(troops))
                except (ValueError, OverflowError):
                    return
                if 0 <= strength < 10**9:
                    self.war_allies[side][cid] = {
                        "name": name,
                        "troops": strength,
                        "checks": [],
                        "opinion": int(regard) if re.fullmatch(r"-?[0-9]{1,3}", regard) else None,
                    }
        elif kind == "CALL_CHECK" and len(values) == 3:
            side, cid, check = values
            ally = self.war_allies.get(side, {}).get(cid)
            if (
                ally
                and check
                in {
                    "blocked",
                    "busy",
                    "hostile",
                    "shared_ally",
                    "spouse_of_opponent",
                    "friend_of_opponent",
                    "heir_is_opponent",
                    "liege_or_vassal",
                    "conqueror",
                }
                and check not in ally["checks"]
            ):
                ally["checks"].append(check)
        elif kind == "SUCCESSOR":
            self.successor, self.heir_age = token(values[0]), int(number(values[1]))
        elif kind == "SIBLING":
            self.sibling = values[0]
            self.sibling_id = token(values[1]) if len(values) > 1 else 0
        elif kind == "FIRST":
            person = self.identity if values[0] == "player" else self.people[values[0]]
            person["first"] = values[1]
        elif kind == "SKILLS":
            person = self.identity if values[0] == "player" else self.people[values[0]]
            person["skills"] = dict(
                zip(
                    ("diplomacy", "martial", "stewardship", "intrigue", "learning"),
                    [int(number(n)) for n in values[1:]],
                    strict=True,
                )
            )
        elif kind == "TRAIT":
            person = self.identity if values[0] == "player" else self.people[values[0]]
            person["traits"].append(values[1])
        elif kind == "COUNTY":
            self.counties.append(
                {"county": values[0], "control": number(values[1]), "baseline": number(values[2])}
            )
        elif kind == "DOMAIN":
            self.domain = "/".join(values)
        elif kind == "HEIR":
            self.heir = values[0]
        elif kind == "WAR":
            self.war = True
        elif kind == "BID" and len(values) in (2, 4) and values[0] in self.people:
            self.bids.append(values)
        elif kind == "SITE" and len(values) == 3 and "steward" in self.people:
            from bargains import WORKS

            if values[0] in WORKS and not values[0].startswith("pb_"):
                self.sites.append(["steward", *values])
        elif kind == "WORK" and len(values) == 5 and values[0] in ("1", "2", "3", "4"):
            self.work = {
                "state": int(values[0]),
                "person": token(values[1]),
                "name": values[2],
                "title": values[3],
                "place": values[4],
            }
        elif kind == "PROJECT" and len(values) == 1 and self.work:
            from bargains import WORKS

            if values[0] in WORKS:
                self.work["code"] = values[0]
        elif (
            kind == "COMMAND"
            and len(values) == 1
            and token(values[0]) == self.people.get("marshal", {}).get("id")
        ):
            self.command = int(values[0])
        elif kind == "DUTY" and len(values) == 2 and values[0] in COUNCIL:
            self.duties[values[0]] = values[1]
        elif kind == "TERM" and tuple(values) in EVENTS and values[0] in self.people:
            self.terms[values[0]] = values[1]


class Feed:
    def __init__(self, profile):
        self.path = profile / "logs/debug.log"
        self.offset = 0
        self.draft = None
        self.letter = None
        self.case = None
        self.annal = []
        self.roll = []
        self.error = ""

    def resume(self):
        """Restore current facts without replaying historical prompts or receipts."""
        current = []
        for kind, value in self.poll():
            if kind in ("PLAN", "ANNAL"):
                yield kind, value
            elif kind == "COURT":
                current = [(kind, value)]
            elif kind == "RESET":
                current.clear()
                yield kind, value
            elif current and kind in ("REACTION", "MANDATE"):
                current.append((kind, value))
        yield from current

    def poll(self):
        if not self.path.exists():
            return
        with self.path.open("rb") as source:
            if self.path.stat().st_size < self.offset:
                self.offset = 0
                self.draft = None
                self.letter = None
                self.case = None
                self.annal = []
                self.roll = []
                yield "RESET", []
            source.seek(self.offset)
            for line in iter(source.readline, b""):
                if not line.endswith(b"\n"):
                    break
                self.offset = source.tell()
                # Multiline event descriptions can themselves contain pipes and
                # apparent dispatches. Never parse text inside a frame as commands.
                if self.case is not None or (
                    self.letter is None
                    and b"ENVOY|CASE|" in line
                    and line.partition(b"ENVOY|")[2].startswith(b"CASE|")
                ):
                    if self.case is None:
                        self.case = line.split(b"ENVOY|CASE|", 1)[1]
                    elif b"[D][jomini_effect_impl.cpp:" in line and b"Envoy dispatch complete" in line:
                        self.case = None
                        self.error = "Event truncated by CK3."
                        continue
                    else:
                        self.case += line
                    if self.case.rstrip().endswith(b"|ENDCASE"):
                        fields = self.case.rstrip()[:-8].decode("utf-8", "replace").split("|~|")
                        self.case = None
                        yield "CASE", fields if len(fields) == 12 else []
                    elif len(self.case) > 65536:
                        self.case = None
                        self.error = "Event too large."
                    continue
                if self.letter is not None or b"ENVOY|WORDS|" in line:
                    # A multi-line letter is a single opaque payload. A pasted
                    # line that looks like a receipt cannot become one.
                    if self.letter is None:
                        self.letter = line.split(b"ENVOY|WORDS|", 1)[1]
                    elif b"[D][jomini_effect_impl.cpp:" in line and b"Envoy dispatch complete" in line:
                        self.letter = None
                        self.error = "Letter truncated by CK3. Try a shorter message."
                        continue
                    else:
                        self.letter += line
                    if self.letter.rstrip().endswith(b"|ENDWORDS"):
                        parts = self.letter.rstrip()[:-9].decode("utf-8", "replace").split("|", 2)
                        self.letter = None
                        if len(parts) == 3:
                            yield "NATIVE", parts
                    elif len(self.letter) > 8192:
                        self.letter = None
                    continue
                if b"ENVOY|" not in line or b"[E]" in line:
                    continue
                record = line.split(b"ENVOY|", 1)[1].decode("utf-8", "replace").strip()
                # Free text is the final field, and may contain pipes and dollar
                # signs. Never interpret it as an additional log event.
                if record.startswith("NATIVE|"):
                    fields = record.split("|", 3)
                    if len(fields) == 4:
                        yield "NATIVE", fields[1:]
                    continue
                # CK3 1.21 leaves a trailing '$' when expanding quoted parameters.
                kind, *v = (part.strip().removesuffix("$") for part in record.split("|"))
                try:
                    if kind == "ANNAL" and v:
                        if v[0] == "begin":
                            self.annal = [v]
                        elif self.annal and v == ["end"]:
                            yield "ANNAL", self.annal
                            self.annal = []
                        elif self.annal and len(self.annal) < 1024:
                            self.annal.append(v)
                    elif kind == "PUBLIC" and self.draft and len(v) >= 2:
                        role, *row = v
                        if role != "player" and role not in self.draft.people:
                            continue
                        if row[0] == "asof":
                            self.roll = [role]
                        if self.roll and role == self.roll[0] and len(self.roll) < 8192:
                            self.roll.append([realm.clean(x) for x in row])
                            if row == ["endroll"]:
                                if record := realm.parse(self.roll[1:]):
                                    self.draft.public[role] = record
                                self.roll = []
                    elif kind == "BEGIN":
                        self.roll = []
                        reason, cid, nonce, pid, player, date, gold, troops, gross, cost = v
                        self.draft = Court(
                            reason,
                            token(cid),
                            token(nonce),
                            token(pid),
                            player,
                            date,
                            number(gold),
                            int(number(troops)),
                            number(gross),
                            number(cost),
                        )
                    elif kind == "END" and self.draft:
                        yield "COMPOSE" if self.draft.reason == "composing" else "COURT", self.draft
                        self.draft = None
                        self.error = ""
                    elif kind in (
                        "MAIL",
                        "MAILBOX",
                        "NOTIFIED",
                        "ROUTE",
                        "STAKE",
                        "RULING",
                        "SIGNED",
                        "VISIT",
                        "OPEN",
                        "LOCALE",
                        "DEFER",
                        "DISMISSED",
                        "REFUSED",
                        "STALE",
                        "REACTION",
                        "PLAN",
                        "MANDATE",
                        "RESOLVED",
                        "WARSTART",
                        "OATH",
                        "OPPOSITION",
                        "DEFIED",
                    ):
                        yield kind, v
                    elif self.draft:
                        self.draft.add(kind, v)
                except (ValueError, KeyError, IndexError) as exc:
                    self.draft = None
                    self.error = f"Unreadable game dispatch ({kind}): {exc}"


def write_run(path, script):
    tmp = path.with_suffix(".new")
    tmp.write_text(script, encoding="utf-8-sig")
    os.replace(tmp, path)


def guard(court):
    return f"""is_ai = no
        has_variable = envoy_campaign
        var:envoy_campaign = {token(str(court.campaign))}
        has_variable = envoy_ticket
        var:envoy_ticket = {token(str(court.ticket))}"""


def check_vote(court, votes):
    if (
        not votes
        or set(votes) != set(court.members("council"))
        or not set(votes.values()) <= {"aye", "nay", "abstain"}
    ):
        raise ValueError("Invalid vote or missing sponsor")


def vote_effects(court, role, votes):
    check_vote(court, votes)
    if role in COUNCIL and votes.get(role) != "aye":
        raise ValueError("The sponsor refused")
    effects = []
    if not majority(votes):
        effects.append("add_tyranny = 5")

    for member in court.members("council"):
        position = votes[member]
        if position == "abstain":
            continue
        modifier = "envoy_endorsed" if position == "aye" else "envoy_overruled"
        effects.append(f"""
        var:envoy_{member} ?= {{
            if = {{
                limit = {{ is_alive = yes is_ai = yes }}
                add_opinion = {{ target = scope:envoy_ratified modifier = {modifier} months = 12 }}
                envoy_shift = {{ TRUST = {1 if position == "aye" else -2} RESPECT = 0 FEAR = 0 GRUDGE = {-1 if position == "aye" else 3} }}
                debug_log = "ENVOY|DIVISION|{member}|{position}|[THIS.Char.GetOpinionOf(GetPlayer)|0]"
            }}
        }}""")
    return f"""if = {{
        limit = {{ exists = scope:envoy_ratified }}
        {"".join(effects)}
    }}"""


def prepare_accord(profile, court, role, confirm=False, votes=None):
    term = court.terms[role]
    if (role, term) not in EVENTS:
        raise ValueError("Invalid accord")
    script = f"""if = {{
    limit = {{ {guard(court)} envoy_same_council = yes }}
    envoy_sign = {{ ROLE = {role} TERM = {term} }}
    {vote_effects(court, role, votes)}
    if = {{ limit = {{ exists = scope:envoy_ratified }} envoy_snapshot = {{ REASON = sealed }} }}
    else = {{ envoy_snapshot = {{ REASON = refused }} }}
}}
"""
    if confirm:
        write_run(profile / "run/envoy_inbox.txt", script)
    else:
        write_run(profile / "run/envoy_reply.txt", script + 'else = { debug_log = "ENVOY|STALE|seal" }\n')


def seat_numbers(court, votes):
    check_vote(court, votes)
    codes = {"aye": 1, "nay": 2, "abstain": 3}
    return "\n".join(
        f"set_variable = {{ name = envoy_ballot_{r} value = {codes[votes[r]]} }}"
        for r in court.members("council")
    )


def preview_vote(profile, court, sequence, votes):
    # The gallery is informational. The ballot itself can never apply a decision.
    seq = token(str(sequence))
    script = f"""if = {{
        limit = {{
            {guard(court)}
            envoy_same_council = yes
            trigger_if = {{ limit = {{ has_variable = envoy_last_preview }} var:envoy_last_preview < {seq} }}
        }}
        set_variable = {{ name = envoy_last_preview value = {seq} }}
        {seat_numbers(court, votes)}
    }}
    """
    write_run(profile / "run/envoy_inbox.txt", script)


def attendance(court):
    present = court.members("meeting")
    if not present:
        raise ValueError("No meeting")
    meeting = (
        f"var:envoy_meeting_plot ?= {token(str(court.plot[0]))}"
        if court.plot
        else "NOT = { has_variable = envoy_meeting_plot }"
    )
    return f"""envoy_running_meeting = yes {meeting}
            var:envoy_meeting_guest = var:envoy_{present[0]} """ + " ".join(
        f"""exists = var:envoy_{r}
            is_target_in_variable_list = {{ name = envoy_listeners target = var:envoy_{r} }}
            var:envoy_{r} = {{ envoy_nearby_listener = {{ HOST = scope:envoy_host }} }}"""
        for r in present[1:]
    )


def impression(outcome, delta):
    """Record the applied response on the listener, including a genuine zero."""
    delta, (trust, respect, fear, grudge) = response(outcome, delta)
    write = "set_variable = { name = envoy_reply_delta value = 0 }"
    if delta == 0:
        return write
    opinion = "envoy_regard" if delta > 0 else "envoy_offence"
    apply = f"""
        set_variable = {{ name = envoy_reply_delta value = {delta} }}
        add_opinion = {{ target = scope:envoy_writer modifier = {opinion} opinion = {delta} months = 12 }}
        envoy_shift = {{ TRUST = {trust} RESPECT = {respect} FEAR = {fear} GRUDGE = {grudge} }}
    """
    if delta < 0:
        return apply
    return f"""{write}
        if = {{
            limit = {{ NOT = {{ var:envoy_impressed_by ?= scope:envoy_writer }} }}
            set_variable = {{ name = envoy_impressed_by value = scope:envoy_writer days = 1 }}
            {apply}
        }}"""


def send_reactions(
    profile,
    court,
    sequence,
    changes,
    outcomes=None,
    votes=None,
    require_council=False,
    meeting=False,
    sitting=False,
    great=False,
):
    # Only enum literals and bounded numbers enter script. A repeat poll or
    # double click cannot apply a signed letter twice, even before log flush.
    seq = token(str(sequence))
    updates = []
    guests = set(changes).intersection(WAR_GUESTS)
    if great or guests:
        if meeting or sitting or not (votes or great) or set(changes) != set(court.members("great")):
            raise ValueError("The Great Council changed.")
        if votes and set(votes) != set(court.members("council")):
            raise ValueError("Only seated councillors may vote.")
    for role, delta in changes.items():
        if (
            role not in court.people
            or (role not in ALL_ROLES and role not in guests and not (sitting and role in sittings.BENCH))
            or type(delta) is not int
            or delta not in (-2, -1, 0, 1, 2)
        ):
            raise ValueError("Invalid character response")
        updates.append(f"""
        var:envoy_{role} ?= {{
            if = {{
                limit = {{ is_alive = yes is_ai = yes }}
                {impression((outcomes or {}).get(role, "open"), delta)}
                save_scope_as = envoy_reader
                debug_log = "ENVOY|REACTION|{seq}|{role}|[THIS.Var('envoy_reply_delta').GetValue|0]|[THIS.Char.GetOpinionOf(GetPlayer)|0]|[THIS.Var('envoy_trust').GetValue|0]|[THIS.Var('envoy_respect').GetValue|0]|[THIS.Var('envoy_fear').GetValue|0]|[THIS.Var('envoy_grudge').GetValue|0]"
                remove_variable = envoy_reply_delta
            }}
        }}""")
    if not updates:
        raise ValueError("Empty letter")
    attendance_check = ""
    if sitting:
        if votes or meeting or set(changes) != set(sittings.members(court)) or "ruling" in court.sitting:
            raise ValueError("The liege's council changed.")
        attendance_check = sittings.check(court)
    if meeting:
        present = court.members("meeting")
        if set(changes) != set(present):
            raise ValueError("The meeting changed.")
        attendance_check = attendance(court)
    if guests:
        attendance_check = " ".join(
            f"exists = var:envoy_{r} var:envoy_{r} = {{ envoy_can_attend_war_council = {{ HOST = scope:envoy_host }} }}"
            for r in sorted(guests)
        )
    script = f"""{"save_scope_as = envoy_host" if meeting or guests else ""}
if = {{
    limit = {{
        {guard(court)}
        {attendance_check}
        {"envoy_same_council = yes" if votes or great or require_council else ""}
        trigger_if = {{ limit = {{ has_variable = envoy_last_letter }} var:envoy_last_letter < {seq} }}
    }}
    save_scope_as = envoy_writer
    set_variable = {{ name = envoy_last_letter value = {seq} }}
    {"".join(updates)}
    {seat_numbers(court, votes) if votes else ""}
    envoy_finish_dispatch = yes
}}
"""
    if sitting:
        # A councillor can leave office while the model is still speaking.
        # Request a new roster without replaying a delivered response.
        script += f"""else_if = {{
    limit = {{
        {guard(court)}
        NOT = {{ envoy_same_sitting = yes }}
        trigger_if = {{ limit = {{ has_variable = envoy_last_letter }} var:envoy_last_letter < {seq} }}
    }}
    envoy_snapshot = {{ REASON = seat_lapsed }}
}}
"""
    write_run(profile / "run/envoy_inbox.txt", script)


def resolve(profile, c, motion, votes):
    write_run(profile / "run/envoy_inbox.txt", resolution_script(c, motion, votes))


def resolution_script(c, motion, votes):
    """Authorise one CK3 declaration, or witness an oath. Never send the war."""
    check_vote(c, votes)
    proposition(c, motion)
    passed = majority(votes)
    conditions = [guard(c), "envoy_same_council = yes"]
    actions = ["save_scope_as = envoy_ratified"]
    code = {"war": 1 if passed else 2, "oath": 3, "succession": 4, "redress": 5}[motion]
    actions.append(f"set_variable = {{ name = envoy_motion value = {code} }}")
    actions.append(seat_numbers(c, votes))
    if motion == "war":
        conditions += ["has_variable = envoy_opponent", "NOT = { has_variable = envoy_mandate }"]
        if diplomacy.marshal_support(c) and votes.get("marshal") == "aye":
            conditions.extend(
                [
                    "has_variable = envoy_support_shown",
                    "var:envoy_support_enemy ?= var:envoy_opponent",
                    "exists = var:envoy_support_ally",
                    "is_allied_to = var:envoy_support_ally",
                    "has_variable = envoy_fresh",
                ]
            )
        actions += [
            f'debug_log = "ENVOY|MANDATE|{token(str(c.ticket))}|{"approved" if passed else "override"}"',
            "envoy_snapshot = { REASON = authorised }",
        ]
    else:
        if motion == "redress":
            if "can_apologise" not in c.states or not passed or votes.get(c.petitioner) != "aye":
                raise ValueError("Public amends require the petitioner and a majority.")
            conditions += [
                "prestige >= 50",
                "NOT = { has_variable = envoy_amends_cooldown }",
                "has_variable = envoy_petitioner",
                f"var:envoy_petitioner = var:envoy_{c.petitioner}",
            ]
        elif motion == "oath":
            if not passed:
                raise ValueError("A pledge needs a majority.")
            conditions += ["NOT = { has_variable = envoy_peace_due }"]
        else:
            conditions += [
                "exists = player_heir",
                "has_variable = envoy_candidate",
                "var:envoy_candidate = player_heir",
                "NOT = { AND = { has_variable = envoy_recognised var:envoy_recognised = player_heir } }",
            ]
            actions += [
                "player_heir = { save_scope_as = envoy_named_heir }",
            ]
            for role, vote in votes.items():
                if vote == "abstain":
                    continue
                modifier = "envoy_recognition" if vote == "aye" else "envoy_contested"
                actions.append(f"""var:envoy_{role} = {{
                    if = {{
                        limit = {{ NOT = {{ this = scope:envoy_named_heir }} }}
                        add_opinion = {{ target = scope:envoy_named_heir modifier = {modifier} years = 3 }}
                    }}
                }}""")
        actions += [
            vote_effects(c, None, votes) if motion != "redress" else "",
            f'debug_log = "ENVOY|RESOLVED|{token(str(c.ticket))}|{motion}"',
            "envoy_snapshot = { REASON = sealed }",
        ]
    script = (
        "if = {\n    limit = { "
        + "\n        ".join(conditions)
        + " }\n    "
        + "\n    ".join(actions)
        + "\n}\n"
    )
    return script
