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


def save(db, c, item, key):
    if item.code in DUTIES or item.code in WORKS:
        with db:
            db.execute(
                "INSERT OR REPLACE INTO assignments VALUES(?,?,?,?,?)",
                (c.campaign, c.player_id, item.person, item.role, json.dumps([key])),
            )


def forget(db, c, role):
    with db:
        db.execute(
            "DELETE FROM assignments WHERE campaign=? AND ruler=? AND role=?",
            (c.campaign, c.player_id, role),
        )


def drafts(db, c):
    for person, role, saved in db.execute(
        "SELECT person,role,proposal FROM assignments WHERE campaign=? AND ruler=? ORDER BY role",
        (c.campaign, c.player_id),
    ):
        if role not in COUNCIL or c.people.get(role, {}).get("id") != person:
            continue
        eligible = proposals(c, role, role)
        yield role, [eligible[k] for k in json.loads(saved) if k in eligible]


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
