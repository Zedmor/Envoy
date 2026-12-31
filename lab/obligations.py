"""Exercise both directions, an existing campaign's goodwill, and a repeated return."""

from bargains import choices, instruction

from lab.example_court import example


def fixture():
    c = example()
    c.campaign = 178042
    c.people["liege"].update(gold=37)
    blocks = [
        """
    save_scope_value_as = { name = envoy_before_returns value = var:envoy_campaign }
    set_variable = { name = envoy_campaign value = 178042 }
    save_scope_as = envoy_test_helper
    add_prestige = 75
    save_scope_value_as = { name = envoy_after_praise value = prestige }
    add_prestige = -25
    liege = {
        add_gold = 35 add_prestige = 25
        save_scope_value_as = { name = envoy_after_speech value = prestige }
        add_prestige = 25
        # A return for an earlier, expired watch cannot cancel fresh help.
        add_to_variable_list = { name = envoy_watch_returned target = scope:envoy_test_helper years = 1 }
    }
    add_opinion = { target = liege modifier = envoy_war_help years = 2 }
    """
    ]

    def act(key):
        c.ticket += 1
        order = instruction(c, "liege", choices(c, "liege")["liege:" + key])
        blocks.extend(
            [
                "clear_saved_scope = envoy_ratified",
                f"set_variable = {{ name = envoy_ticket value = {c.ticket} }}",
                order,
                order,
            ]
        )

    c.bids = [["liege", "guard_liege", "c_kherson", "County"]]
    act("guard_liege:c_kherson")
    blocks.append("""
    envoy_seek_conversation = yes
    if = { limit = { NOT = { has_variable = envoy_waiting } } envoy_deliver_contact = yes }
    # Simulate the completed draft before looking for a distant caller in the inbox.
    if = { limit = { has_variable = envoy_ink } envoy_announce_letter = yes }
    envoy_snapshot = { REASON = reminder }
    envoy_decline_contact = yes
    if = { limit = { has_variable = envoy_contact_rest } remove_variable = envoy_contact_rest }
    liege = { if = { limit = { has_variable = envoy_last_reader } remove_variable = envoy_last_reader } }
    # A second messenger is still on the road when the debt is settled.
    envoy_remind_of_service = yes
    """)
    c.bids = [
        ["liege", code, "liege", service]
        for code in ("call_watch", "repay_war", "call_war")
        for service in ("owed", "backing", "relief")
    ]
    c.war = True
    c.people["liege"]["war"] = True
    act("call_war:liege:backing")  # The player received the war aid.
    act("repay_war:liege:relief")  # Neither debt nor a war.
    act("call_watch:liege:backing")
    act("call_watch:liege:backing")
    blocks.append("""
    liege = { remove_short_term_gold = 36 }
    envoy_snapshot = { REASON = need }
    """)
    act("repay_war:liege:relief")
    act("repay_war:liege:backing")
    blocks.append("""
    envoy_deliver_contact = yes
    if = {
        limit = {
            var:envoy_caller ?= liege
            envoy_contact_live = no
            NOT = { has_variable = envoy_waiting }
            prestige = scope:envoy_after_praise
            liege = { prestige = scope:envoy_after_speech }
            has_opinion_modifier = { target = liege modifier = envoy_war_help }
            is_target_in_variable_list = { name = envoy_war_returned target = liege }
            has_opinion_modifier = { target = liege modifier = envoy_honoured_service }
            liege = {
                has_opinion_modifier = { target = scope:envoy_test_helper modifier = envoy_watch_help }
                is_target_in_variable_list = { name = envoy_watch_returned target = scope:envoy_test_helper }
                has_opinion_modifier = { target = scope:envoy_test_helper modifier = envoy_honoured_service }
                any_councillor = { has_opinion_modifier = { target = scope:envoy_test_helper modifier = envoy_public_support } }
            }
        }
        debug_log = "ENVOYTEST|PASS|returns"
    }
    remove_variable = envoy_caller
    remove_variable = envoy_contact_topic
    remove_variable = envoy_contact_rest
    liege = { remove_variable = envoy_last_reader }
    title:c_kherson = { remove_county_modifier = envoy_wardens }
    remove_character_modifier = envoy_watch_service
    add_gold = 5
    add_prestige = -75
    remove_opinion = { target = liege modifier = envoy_war_help }
    remove_list_variable = { name = envoy_war_returned target = liege }
    remove_opinion = { target = liege modifier = envoy_honoured_service }
    liege = {
        add_gold = 1
        remove_list_variable = { name = envoy_recent_helpers target = scope:envoy_test_helper }
        add_prestige = -25
        remove_opinion = { target = scope:envoy_test_helper modifier = envoy_watch_help }
        remove_list_variable = { name = envoy_watch_returned target = scope:envoy_test_helper }
        remove_opinion = { target = scope:envoy_test_helper modifier = envoy_honoured_service }
        every_councillor = { remove_opinion = { target = scope:envoy_test_helper modifier = envoy_public_support } }
    }
    set_variable = { name = envoy_campaign value = scope:envoy_before_returns }
    envoy_snapshot = { REASON = after_returns }
    """)
    return "\n".join(blocks)


def verify(courts):
    cases = [c for c in courts if c.campaign == 178042]
    if [c.reason for c in cases] != [
        "sealed",
        "reminder",
        "sync",
        "refused",
        "refused",
        "sealed",
        "refused",
        "need",
        "sealed",
        "refused",
    ]:
        raise ValueError("A reminder or return changed direction, was skipped or repeated.")
    if (
        cases[1].incoming.get("topic") != "13"
        or cases[1].incoming["person"] != cases[1].people["liege"]["id"]
        or cases[2].incoming
        or "liege:call_watch:liege:backing" not in choices(cases[2], "liege")
        or "liege:call_watch:liege:backing" in choices(cases[5], "liege")
        or "liege:repay_war:liege:relief" not in choices(cases[7], "liege")
        or any(item.code in ("repay_war", "call_watch") for item in choices(cases[-1], "liege").values())
        or [c.gold for c in cases] != [19] * 8 + [14, 14]
        or [c.people["liege"]["gold"] for c in cases] != [32] * 7 + [-4, 1, 1]
    ):
        raise ValueError("Wrong sender, available return or relief transfer.")
    print("Verified personal obligations, reminder, backing, emergency relief and replay checks.")
