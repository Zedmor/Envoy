"""Check that an actual vassal's appointment, ballot and dismissal bind to the right ruler."""

from pathlib import Path
from tempfile import TemporaryDirectory

import sittings
from bridge import send_reactions

from lab.example_court import example


def fixture():
    c = example()
    c.campaign = 197603
    c.ticket = 725338
    c.sitting = {"office": "steward", "serial": 1}
    c.people["bench_spymaster"] = c.people["spymaster"]
    c.people["bench_chaplain"] = c.people["chaplain"]
    division = {"liege": "customs", "bench_chaplain": "relief", "bench_spymaster": "relief"}
    vote = sittings.instruction(c, division, "relief")
    c.sitting["serial"] = 3
    c.ticket = 725339
    dismissed = sittings.instruction(c, division, "customs")
    with TemporaryDirectory() as root:
        profile = Path(root)
        (profile / "run").mkdir()
        send_reactions(profile, c, 990000, dict.fromkeys(division, 1), sitting=True)
        stale = (profile / "run/envoy_inbox.txt").read_text(encoding="utf-8-sig")
    return (
        """
    save_scope_value_as = { name = envoy_campaign_before_sitting value = var:envoy_campaign }
    set_variable = { name = envoy_campaign value = 197603 }
    save_scope_as = envoy_test_vassal
    liege = {
        if = { limit = { exists = cp:councillor_steward } fire_councillor = cp:councillor_steward }
        assign_councillor_type = { type = councillor_steward target = scope:envoy_test_vassal }
    }
    envoy_check_appointment = yes
    envoy_check_appointment = yes
    envoy_take_seat = yes
    set_variable = { name = envoy_ticket value = 725338 }
    """
        + vote
        + vote
        + """
    if = {
        limit = {
            var:envoy_closed_sitting = 2
            var:envoy_session_number = 1
            NOT = { has_variable = envoy_summons }
            liege = {
                has_character_modifier = envoy_relief
                has_opinion_modifier = { target = scope:envoy_test_vassal modifier = envoy_dissented }
                cp:councillor_spymaster = {
                    has_opinion_modifier = { target = scope:envoy_test_vassal modifier = envoy_seconded }
                }
            }
            NOT = { has_character_modifier = envoy_relief }
        }
        save_scope_as = envoy_valid_vote
    }
    envoy_issue_summons = yes
    envoy_decline_sitting = yes
    envoy_check_appointment = yes
    if = {
        limit = { NOT = { has_variable = envoy_summons } var:envoy_session_number = 2 }
        save_scope_as = envoy_declined
    }
    envoy_issue_summons = yes
    envoy_take_seat = yes
    liege = { fire_councillor = cp:councillor_steward }
    set_variable = { name = envoy_ticket value = 725339 }
    """
        + dismissed
        + """
    set_variable = { name = envoy_ticket value = 725339 }
    """
        + stale
        + """
    envoy_check_appointment = yes
    if = {
        limit = {
            exists = scope:envoy_valid_vote exists = scope:envoy_declined
            envoy_live_summons = no envoy_same_sitting = no
            NOT = { has_variable = envoy_chair }
            liege = { has_character_modifier = envoy_relief }
        }
        debug_log = "ENVOYTEST|PASS|seat"
    }
    set_variable = { name = envoy_campaign value = scope:envoy_campaign_before_sitting }
    envoy_snapshot = { REASON = returned_home }
    """
    )


def verify(courts):
    cases = [c for c in courts if c.campaign == 197603]
    if [c.reason for c in cases] != ["summoned", "ruled", "summoned", "seat_lapsed", "seat_lapsed"]:
        raise ValueError("Unexpected summons, repeated vote or missing decree.")
    first, decided, second, *lapsed = cases
    if (
        first.sitting != {"serial": 1, "office": "steward"}
        or set(first.members("sitting")) != {"liege", "bench_chaplain", "bench_spymaster"}
        or decided.sitting.get("ruling") != (2, 1, 3, 2)
        or second.sitting.get("serial") != 3
        or second.sitting.get("policy") != "relief"
        or "ruling" in second.sitting
        or any(c.sitting for c in lapsed)
    ):
        raise ValueError("The player's seat, delegates, office or receipt changed.")
    print(
        "Verified a vassal’s invitation, vote, opinions, decree, replay protection, decline and dismissal."
    )
