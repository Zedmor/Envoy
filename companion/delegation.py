"""A proposal is local. Authority, the assignee and execution live in the CK3 save."""

import json
import re

from bargains import DUTIES, WORKS, choices, price
from bridge import COUNCIL, guard

STAGES = {
    1: ("Waiting for funds and a legal site", "Ждёт средств и проверки места"),
    2: ("Under construction", "Строится"),
    3: ("Completed", "Готово"),
    4: ("Stopped · review required", "Остановлено · нужна проверка"),
}


def status(c, role):
    current = {"duty": c.duties.get(role, "unreported"), "authority": "ruler"}
    person = c.people[role]["id"]
    if role == "marshal" and person == c.command:
        current["authority"] = (
            "Marshal may manage routine military council tasks. No spending or war powers."
        )
    if role == "steward" and c.work.get("person") == person and c.work.get("code") in WORKS:
        work = c.work
        current["building"] = [WORKS[work["code"]][1], work["place"], STAGES[work["state"]][0]]
        current["approved_cost"] = price(work["code"])
    return current


def proposals(c, room, role):
    if role not in COUNCIL or role not in c.members(room) or room in ("great", "sitting"):
        return {}
    return {
        key: item
        for key, item in choices(c, room).items()
        if item.role == role and (item.code in DUTIES or item.code in WORKS)
    }


def initialise(db, profile):
    db.execute("""CREATE TABLE IF NOT EXISTS assignments (
        campaign INTEGER, ruler INTEGER, person INTEGER, role TEXT, proposal TEXT,
        PRIMARY KEY (campaign,ruler,role))""")
    # A player may pin a previous instruction for review. Importing a draft
    # cannot grant authority, start construction or write a game command.
    path = profile.parent / "assignment-draft.json"
    if not path.is_file():
        return
    try:
        row = json.loads(path.read_text(encoding="utf-8"))
        identity = [row[k] for k in ("campaign", "ruler", "person")]
        keys = row["choices"]
        if (
            not all(type(n) is int and 0 < n < 2**63 for n in identity)
            or not isinstance(keys, list)
            or not 1 <= len(keys) <= 6
            or not all(
                isinstance(k, str)
                and re.fullmatch(r"steward:[a-z0-9_]+:b_[a-zA-Z0-9_]{1,84}", k)
                and k.split(":")[1] in WORKS
                for k in keys
            )
        ):
            return
        if not db.execute(
            "SELECT 1 FROM turns WHERE campaign=? AND player=? AND channel=? AND seq=?",
            (*identity[:2], str(identity[2]), int(row["turn"])),
        ).fetchone():
            return
        with db:
            db.execute(
                "INSERT OR IGNORE INTO assignments VALUES(?,?,?,'steward',?)", (*identity, json.dumps(keys))
            )
        path.unlink(missing_ok=True)
    except (ValueError, TypeError, KeyError, OSError, OverflowError):
        return


def assignment(item):
    return item is not None and (item.code in DUTIES or item.code in WORKS)


def audience(c, room):
    return sorted(c.people[r]["id"] for r in c.members(room))


def save(db, c, item, key, room=None):
    if assignment(item):
        # Keep the original audience and terms through refresh, save and restart.
        # Older rows are bare lists of keys with no evidence of a group audience.
        proposal = {
            "choices": [key],
            "room": room,
            "heard": audience(c, room) if room else [],
            "previous": item.previous,
            "deferred": item.deferred,
            "cost": price(item.code) if item.code in WORKS else 0,
        }
        with db:
            db.execute(
                "INSERT OR REPLACE INTO assignments VALUES(?,?,?,?,?)",
                (c.campaign, c.player_id, item.person, item.role, json.dumps(proposal)),
            )


def forget(db, c, role, *, expected=None):
    if expected is not None and expected not in dict(drafts(db, c)).get(role, ()):
        return
    with db:
        db.execute(
            "DELETE FROM assignments WHERE campaign=? AND ruler=? AND role=?",
            (c.campaign, c.player_id, role),
        )


def saved_orders(db, c):
    for person, role, saved in db.execute(
        "SELECT person,role,proposal FROM assignments WHERE campaign=? AND ruler=? ORDER BY rowid DESC",
        (c.campaign, c.player_id),
    ):
        if role not in COUNCIL or c.people.get(role, {}).get("id") != person:
            continue
        data = json.loads(saved)
        yield role, {"choices": data} if isinstance(data, list) else data


def matching(data, role, eligible):
    for key in data["choices"]:
        item = eligible.get(key)
        if not assignment(item) or item.role != role:
            continue
        if "previous" in data and (
            item.previous != data["previous"]
            or item.deferred != data["deferred"]
            or (price(item.code) if item.code in WORKS else 0) != data["cost"]
        ):
            continue
        yield item


def drafts(db, c):
    for role, data in sorted(saved_orders(db, c)):
        yield role, list(matching(data, role, proposals(c, role, role)))


def chat_draft(db, c, room, eligible):
    """Only the officer in private or the original group can revisit a draft."""
    if not eligible or room in ("great", "sitting") or (room == "meeting" and c.plot):
        return None
    listeners = audience(c, room)
    for role, data in saved_orders(db, c):
        if len(data["choices"]) != 1:
            continue  # Multiple imported alternatives need the full Assignments list.
        private = room == role or (room == "meeting" and listeners == [c.people[role]["id"]])
        if not private and (room != data.get("room") or data.get("heard") != listeners):
            continue
        if item := next(matching(data, role, eligible), None):
            return item
    return None


def authority(c, action):
    """Only named actions can reach CK3. Every use is fenced to one snapshot."""
    if (
        action == "delegate"
        and not c.command
        and "marshal" in c.people
        and c.duties.get("marshal") in DUTIES
    ):
        condition = """exists = var:envoy_marshal exists = cp:councillor_marshal
            var:envoy_marshal = cp:councillor_marshal
            cp:councillor_marshal = { is_alive = yes is_ai = yes is_adult = yes is_imprisoned = no }
            is_imprisoned = no tgp_has_access_to_ministry_trigger = no NOT = { has_variable = envoy_command }"""
        effect = """set_variable = { name = envoy_command value = cp:councillor_marshal }
            if = { limit = { has_variable = envoy_next_review } remove_variable = envoy_next_review }
            if = { limit = { has_variable = envoy_expected } remove_variable = envoy_expected }"""
    elif action == "recall" and c.command:
        condition = "var:envoy_command ?= var:envoy_marshal"
        effect = "remove_variable = envoy_command"
    elif action == "stop_work" and c.work.get("state") == 1:
        condition = "var:envoy_work_state ?= 1"
        effect = "remove_variable = envoy_work_state"
    else:
        raise ValueError("Authority has changed")
    return f"""if = {{
        limit = {{ {guard(c)} }}
        if = {{ limit = {{ {condition} }} {effect} }}
        envoy_snapshot = {{ REASON = orders }}
    }}"""
