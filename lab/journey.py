"""Check both directions of travel and both letter legs in the observer campaign."""

import re

from courier import script

from lab.example_court import example
from simulate import reports

HOLDER = "this = title:c_campulung.holder"


def install_journey(mod):
    # Only the observer copy treats the county holder as a human.
    for path in (mod / "events/envoy_post.txt", mod / "common/scripted_effects/envoy_meetings.txt"):
        path.write_text(
            path.read_text(encoding="utf-8-sig").replace("is_ai = no", HOLDER), encoding="utf-8-sig"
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
        check = {
            2: "var:envoy_m_stage = 1 NOT = { has_variable = envoy_intel_value }",
            4: "var:envoy_m_stage = 2 NOT = { has_variable = envoy_intel_value }",
            7: "var:envoy_m_result = 4 has_variable = envoy_intel_value NOT = { has_variable = envoy_m_serial }",
        }.get(day, "always = no")
        events.append(f"""envoy_clock.{day} = {{
            type = character_event hidden = yes
            immediate = {{
                debug_log = "ENVOYJOURNEY|probe|{day}"
                if = {{ limit = {{ {check} }} debug_log = "ENVOYMISSIONS|day|{day}" }}
                {post(phase)}
            }}
        }}""")
        plan.append(f"trigger_event = {{ id = envoy_clock.{day} days = {day} }}")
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
            set_variable = {{ name = envoy_journey_done value = {guest} }}
            {guest} = {{
                save_scope_as = envoy_visitor
                debug_log = "ENVOYJOURNEY|departure|[THIS.Char.GetID]"
            }}
            save_scope_value_as = {{ name = envoy_invite_here value = yes }}
            save_scope_value_as = {{ name = envoy_visit_them value = no }}
            envoy_accept_meeting = yes
            if = {{
                limit = {{ scope:envoy_visitor = {{ exists = current_travel_plan }} }}
                debug_log = "ENVOYJOURNEY|guest_left"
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
        save_scope_as = envoy_signer
        var:envoy_liege = {{
            save_scope_as = envoy_partner
            set_relation_friend = scope:envoy_signer
        }}
        envoy_m_launch = {{ KIND = 4 LEG = 3 ROUND = 6 }}
        {post("posting")}
        {" ".join(plan)}
        {" ".join(invitations)}
        trigger_event = {{ id = envoy_clock.10 days = 70 }}
    }}
}}"""
    events.append("""
envoy_clock.10 = {
    type = character_event hidden = yes
    immediate = {
        save_scope_as = envoy_host
        if = {
            limit = { NOR = { has_variable = envoy_intel_value has_variable = envoy_intel_source } }
            debug_log = "ENVOYMISSIONS|day|70"
        }
        var:envoy_journey_done = { save_scope_as = envoy_visitor }
        if = {
            limit = {
                is_available_adult = yes
                NOT = { is_at_same_location = scope:envoy_visitor }
                scope:envoy_visitor = { is_available_adult = yes location = default_location }
            }
            debug_log = "ENVOYJOURNEY|guest_returned"
            save_scope_value_as = { name = envoy_invite_here value = no }
            save_scope_value_as = { name = envoy_visit_them value = yes }
            envoy_accept_meeting = yes
            if = {
                limit = { exists = current_travel_plan }
                debug_log = "ENVOYJOURNEY|player_left"
            }
            trigger_event = { id = envoy_clock.11 days = 70 }
        }
    }
}
envoy_clock.11 = {
    type = character_event hidden = yes
    immediate = {
        if = {
            limit = {
                is_available_adult = yes location = default_location
                NOT = { is_at_same_location = var:envoy_journey_done }
                NOR = { has_variable = envoy_visiting has_variable = envoy_meeting_guest }
            }
            debug_log = "ENVOYJOURNEY|player_returned"
            # Replay the arrival callback from home. With the two people
            # apart it must not create a third meeting.
            save_scope_as = envoy_host
            var:envoy_journey_done = { save_scope_as = envoy_visitor }
            trigger_event = { id = envoy_post.2 }
        }
    }
}
""")
    (mod / "events/zz_envoy_clock.txt").write_text("\n".join(events), encoding="utf-8-sig")
    (mod / "common/on_action/zz_envoy_journey.txt").write_text(source, encoding="utf-8-sig")


def verify_journey(log):
    day = 0
    visitor = None
    receipts = []
    missions = []
    sequence = []
    with log.open(encoding="utf-8", errors="replace") as source:
        for line in source:
            if m := re.search(r"ENVOYMISSIONS\|day\|(\d+)", line):
                missions.append(int(m[1]))
            if "ENVOY|BEGIN|meeting" in line:
                sequence.append("meeting")
            if m := re.search(r"ENVOYJOURNEY\|((?:guest|player)_(?:left|returned))", line):
                sequence.append(m[1])
            if m := re.search(r"ENVOYJOURNEY\|(departure|probe)\|(\d+)", line):
                if m[1] == "departure":
                    visitor = int(m[2])
                else:
                    day = int(m[2])
            if m := re.search(r"ENVOY\|MAIL\|126884\|\d+\|227\|(\w+)\|(\d+)", line):
                receipts.append((day, m[1], m[2]))
    meetings = [c for c in reports(log) if c.reason == "meeting"]
    if (
        not visitor
        or sequence
        != ["guest_left", "meeting", "guest_returned", "player_left", "meeting", "player_returned"]
        or len(meetings) != 2
        or [c.traveller for c in meetings] != ["visitor", "player"]
        or any(
            c.people.get("visitor", {}).get("id") != visitor or not c.members("meeting") for c in meetings
        )
        or meetings[0].date == meetings[1].date
    ):
        raise ValueError(f"Expected two visits to the same person and both returns. Got {sequence}")
    if len({who for _, _, who in receipts}) != 1 or [(d, status) for d, status, _ in receipts] != [
        (0, "out"),
        (3, "reading"),
        (4, "reading"),
        (8, "delivered"),
        (9, "delivered"),
    ]:
        raise ValueError(f"Unexpected courier timings {receipts}")
    if missions != [2, 4, 7, 70]:
        raise ValueError(f"Missing mission clock checks. Got {missions}")
    print(
        "Verified the private report was still outbound on day two, returning on four and delivered by seven."
    )
    print("Verified both visits, both returns and three game days on each courier leg.")
