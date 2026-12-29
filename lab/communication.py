"""Generate a trusted, isolated CK3 fixture from the same builders used in live play."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "companion"))
sys.path.insert(0, str(ROOT))
from bridge import COUNCIL, WAR_GUESTS, impression
from courier import script
from research import build, parse

from lab.example_court import example


def fixture():
    c = example()
    c.routes["steward"] = 3
    c.ticket = 155333
    c.campaign = 122111
    blocks = [
        "save_scope_value_as = { name = old_campaign value = var:envoy_campaign }",
        f"set_variable = {{ name = envoy_campaign value = {c.campaign} }}",
        f"set_variable = {{ name = envoy_ticket value = {c.ticket} }}",
    ]
    for i, topic in enumerate(["estates", "tutors", "neighbours", "matches", "family"]):
        blocks.append(build(c, "steward", "steward", topic, f"{i + 1:012x}"))
    blocks.append(build(c, "marshal", "marshal", "order", "000000000007"))

    blocks.append(build(c, "steward", "steward", "connections", "000000000008"))

    def post(phase):
        return script(c, "steward", 0, 246, phase, 1)

    blocks.extend(
        [
            post("posting"),
            post("posting"),
            post("out"),
            """if = { limit = { has_variable = envoy_post_0_wait }
            debug_log = "ENVOYTEST|FIRST_LEG" }""",
            "remove_variable = envoy_post_0_wait",
            post("out"),
            build(c, "steward", "steward", "estates", "000000000006", mail=(0, 246)),
            post("back"),
            post("back"),
            """if = { limit = { has_variable = envoy_post_0_wait NOT = { has_variable = envoy_post_0_receipt } }
           debug_log = "ENVOYTEST|SECOND_LEG" }""",
            "remove_variable = envoy_post_0_wait",
            post("back"),
            post("back"),
            """if = { limit = { var:envoy_post_0_receipt = 246 var:envoy_post_0_peer = var:envoy_steward
                var:envoy_steward = { var:envoy_trust = 1 var:envoy_respect = 1 }
            }
            debug_log = "ENVOYTEST|PASS|mail" }
            save_scope_as = envoy_writer
            var:envoy_steward = {""",
            impression("open", 2),
            """if = { limit = { var:envoy_reply_delta = 0 var:envoy_trust = 1 }
                debug_log = "ENVOYTEST|NO_REPEAT" }""",
            impression("open", -1),
            """if = { limit = { var:envoy_reply_delta = -1 var:envoy_trust = 0 }
                debug_log = "ENVOYTEST|OFFENCE" }
                remove_variable = envoy_reply_delta
                set_variable = { name = envoy_trust value = 0 }
                set_variable = { name = envoy_respect value = 0 }
                set_variable = { name = envoy_fear value = 0 }
                set_variable = { name = envoy_grudge value = 0 }
            }
            set_variable = { name = envoy_campaign value = scope:old_campaign }""",
        ]
    )
    return "\n".join(blocks)


def verify_invitations(text, courts):
    markers = re.findall(r"ENVOYTEST\|(ADMITTED|DECLINED|EXCUSED|NEW_MEETING)", text)
    if markers != ["ADMITTED", "DECLINED", "EXCUSED", "NEW_MEETING"]:
        raise ValueError(f"Incomplete CK3 invitation checks {markers}")
    visits = [c for c in courts if c.reason == "meeting" and not c.plot and not c.incoming.get("accepted")]
    if len(visits) != 5:
        raise ValueError("A duplicate, distant or original guest caused an extra meeting update")
    start, joined, declined, excused, fresh = visits
    guest = start.people["visitor"]["id"]
    friend = joined.invitee[0]
    rival = declined.invitee[0]
    if (
        len({guest, friend, rival}) != 3
        or start.invitee
        or fresh.invitee
        or excused.invitee[0] != friend
        or [set(c.declined) for c in visits] != [set(), set(), {rival}, {rival}, set()]
        or [{c.people[r]["id"] for r in c.members("meeting")} for c in visits]
        != [{guest}, {guest, friend}, {guest, friend}, {guest}, {guest}]
    ):
        raise ValueError("The guests in the chat differ from the accepted invitations")
    ended = [c for c in courts if c.reason == "adjourned"]
    if len(ended) != 1 or ended[0].members("meeting") or "ENVOYTEST|ADJOURNED" not in text:
        raise ValueError("Ending a meeting should release the guests exactly once")
    print("Verified local consent, refusal, removal, a fresh meeting and dismissal.")


def verify(text, stories):
    brief = text.partition("ENVOYTEST|WAR_BRIEF")[2].partition("ENVOYTEST|BRIEF_END")[0]
    if "ENVOY|CROWN|ruler" not in brief or "ENVOY|MAGNATE|" not in brief:
        raise ValueError("Missing crown law or French magnates in war brief")
    roster = dict(re.findall(r"ENVOY\|PERSON\|(\w+)\$?\s*\|(\d+)\|", brief))
    guests = [roster[r] for r in WAR_GUESTS if r in roster]
    seats = {roster[r] for r in COUNCIL if r in roster}
    if (
        not 1 <= len(set(guests)) <= 3
        or set(guests) & seats
        or len(guests) != len(set(guests))
        or guests != re.findall(r"ENVOY\|MAGNATE\|(\d+)\|", brief)
    ):
        raise ValueError("Missing or duplicate war guests, or a seated lord took a second place")
    print(f"Verified {len(guests)} war guests alongside {len(seats)} councillors.")
    if not stories and ("ENVOY|AGENDA|" in text or "ENVOY|PETITION|" in text):
        raise ValueError("Unexpected story event")
    deliveries = re.findall(r"ENVOY\|MAIL\|122111\|(\d+)\|246\|(\w+)\|(\d+)\|", text)
    if [d[1] for d in deliveries] != ["out", "out", "reading", "delivered", "delivered"]:
        raise ValueError("Unexpected courier acknowledgement sequence")
    player, _, steward = deliveries[0]
    if (
        len(
            re.findall(
                r"ENVOY\|MAIL\|122111\|\d+\|246\|delivered\|\d+\|[^|\r\n]+\|1\s*$", text, re.MULTILINE
            )
        )
        != 2
    ):
        raise ValueError("The letter did not preserve its original opinion receipt")
    if not all(f"ENVOYTEST|{key}" in text for key in ("NO_REPEAT", "OFFENCE")):
        raise ValueError("Unexpected repeated praise or ignored offence")
    if any((p, s) != (player, steward) for p, _, s in deliveries) or "ENVOY|HERE|visitor" not in text:
        raise ValueError("Misdirected letter or missing guest")
    for i, expected in enumerate(
        (
            {"gold", "income", "county", "assignment"},
            {"tutor"},
            {"ruler"},
            {"match"},
            set(),
            {"income", "county"},
        )
    ):
        rows = parse(text, f"{i + 1:012x}", player, steward)
        if rows is None or not expected.issubset({row[0] for row in rows}):
            raise ValueError(f"Missing data in enquiry {i + 1}")
        if any(
            "ERROR:" in str(row) or (row[0] == "tutor" and not all(k.isdigit() for k in row[2:4]))
            for row in rows
        ):
            raise ValueError("Unresolved data expression in enquiry")
    network = parse(text, "000000000008", player, steward)
    if not network or {r[0] for r in network} != {"court", "office", "courtier", "backing"}:
        raise ValueError("Missing public household or unrelated information in contacts")
    if {r[1] for r in network if r[0] == "backing"} != {"council", "household"}:
        raise ValueError("Active court support absent from the household roll")
    marshal = re.search(r"ENVOY\|PERSON\|marshal\$?\s*\|(\d+)\|", text)
    rows = marshal and parse(text, "000000000007", player, marshal[1])
    if not rows or not {"county", "assignment"} <= {r[0] for r in rows} <= {
        "county",
        "assignment",
        "corruption",
    }:
        raise ValueError("Marshal's report missing or contains private accounts")
    print("Verified eight enquiries, courier replay, same-day goodwill limit and fresh offence.")


if __name__ == "__main__":
    print(fixture())
