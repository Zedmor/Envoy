"""Time a real trip and both letter legs in the disposable observer campaign."""

import re

from courier import script

from lab.example_court import example
from simulate import reports

HOLDER = "this = title:c_campulung.holder"


def install_journey(mod):
    # Only the observer copy treats the county holder as a human.
    arrival = mod / "events/envoy_post.txt"
    arrival.write_text(
        arrival.read_text(encoding="utf-8-sig").replace("is_ai = no", HOLDER), encoding="utf-8-sig"
    )
    trial = example()
    trial.campaign = 126884
    trial.ticket = 392129
    trial.routes["steward"] = 3

    def post(phase):
        return script(trial, "steward", 0, 227, phase, 1).replace("is_ai = no", HOLDER)

    events = ["namespace = envoy_clock"]
    plan = []
    # The fixture writes a reply on day five. Neither leg may complete early.
    for day in range(1, 10):
        phase = "out" if day < 5 else "back"
        events.append(f"""envoy_clock.{day} = {{
            type = character_event hidden = yes
            immediate = {{
                debug_log = "ENVOYJOURNEY|probe|{day}"
                {post(phase)}
            }}
        }}""")
        plan.append(f"trigger_event = {{ id = envoy_clock.{day} days = {day} }}")
    (mod / "events/zz_envoy_clock.txt").write_text("\n".join(events), encoding="utf-8-sig")
    invitations = []
    for county in ("buzau", "bucuresti", "giurgiu", "szekelyfold", "galati", "barlad", "iasi"):
        guest = f"title:c_{county}.holder"
        invitations.append(f"""if = {{
            limit = {{
                NOT = {{ has_variable = envoy_journey_done }}
                exists = {guest}
                {guest} = {{
                    is_available_adult = yes
                    NOT = {{ is_at_same_location = scope:envoy_host }}
                    NOT = {{ is_at_war_with = scope:envoy_host }}
                }}
            }}
            set_variable = {{ name = envoy_journey_done }}
            {guest} = {{
                save_scope_as = envoy_visitor
                debug_log = "ENVOYJOURNEY|departure|[THIS.Char.GetID]"
                envoy_travel_to_meeting = yes
            }}
        }}""")
    source = f"""quarterly_playable_pulse = {{ on_actions = {{ envoy_test_journey }} }}
envoy_test_journey = {{
    trigger = {{ {HOLDER} is_available_adult = yes NOT = {{ has_variable = envoy_clock_started }} }}
    effect = {{
        set_variable = {{ name = envoy_clock_started }}
        save_scope_as = envoy_host
        envoy_snapshot = {{ REASON = depart }}
        set_variable = {{ name = envoy_campaign value = {trial.campaign} }}
        set_variable = {{ name = envoy_ticket value = {trial.ticket} }}
        {post("posting")}
        {" ".join(plan)}
        {" ".join(invitations)}
    }}
}}"""
    (mod / "common/on_action/zz_envoy_journey.txt").write_text(source, encoding="utf-8-sig")


def verify_journey(log):
    day = 0
    visitor = None
    receipts = []
    with log.open(encoding="utf-8", errors="replace") as source:
        for line in source:
            if m := re.search(r"ENVOYJOURNEY\|(departure|probe)\|(\d+)", line):
                if m[1] == "departure":
                    visitor = int(m[2])
                else:
                    day = int(m[2])
            if m := re.search(r"ENVOY\|MAIL\|126884\|\d+\|227\|(\w+)\|(\d+)", line):
                receipts.append((day, m[1], m[2]))
    meetings = [c for c in reports(log) if c.reason == "meeting"]
    if not visitor or len(meetings) != 1 or meetings[0].people.get("visitor", {}).get("id") != visitor:
        raise ValueError("Expected the same visitor on departure and arrival")
    if len({who for _, _, who in receipts}) != 1 or [(d, status) for d, status, _ in receipts] != [
        (0, "out"),
        (3, "reading"),
        (4, "reading"),
        (8, "delivered"),
        (9, "delivered"),
    ]:
        raise ValueError(f"Unexpected courier timings {receipts}")
    print("Verified visitor arrival and three game days on each courier leg.")
