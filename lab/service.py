"""A vassal offers their own men to a solvent liege, in a disposable 1066 campaign."""

from bargains import choices, instruction

from lab.example_court import example


def fixture():
    c = example()
    c.campaign = 178041
    c.people["liege"]["gold"] = 37
    blocks = [
        """
    save_scope_value_as = { name = envoy_before_watch value = var:envoy_campaign }
    set_variable = { name = envoy_campaign value = 178041 }
    liege = { add_gold = 35 }
    envoy_seek_conversation = yes
    if = { limit = { NOT = { has_variable = envoy_waiting } } envoy_deliver_contact = yes }
    # Simulate the completed draft before looking for a distant caller in the inbox.
    if = { limit = { has_variable = envoy_ink } envoy_announce_letter = yes }
    envoy_snapshot = { REASON = joint_watch }
    envoy_decline_contact = yes
    remove_variable = envoy_contact_rest
    liege = { remove_variable = envoy_last_reader }
    """
    ]
    # Check an obsolete holder, a substituted lord, a valid signature, then a repeat.
    for i, (code, title) in enumerate(
        (
            ("guard_home", "c_kherson"),
            ("guard_home", "c_tabla_butii"),
            ("guard_home", "c_tabla_butii"),
            ("guard_liege", "c_kherson"),
        )
    ):
        c.ticket = 551305 + i
        c.bids = [["liege", code, title, "County"]]
        submit = instruction(c, "liege", choices(c, "liege")[f"liege:{code}:{title}"])
        blocks.append("clear_saved_scope = envoy_ratified")
        if i == 1:
            blocks.append("""var:envoy_peer = { add_gold = 30 }
            set_variable = { name = envoy_liege value = var:envoy_peer }""")
        blocks.extend([f"set_variable = {{ name = envoy_ticket value = {c.ticket} }}", submit, submit])
        if i == 1:
            blocks.append("var:envoy_peer = { remove_short_term_gold = 30 }")
    blocks.append("""
    envoy_remind_of_service = yes
    if = {
        limit = {
            NOT = { has_variable = envoy_caller }
            is_target_in_variable_list = { name = envoy_recent_helpers target = liege }
            title:c_tabla_butii = { has_county_modifier = envoy_wardens }
            title:c_kherson = { NOT = { has_county_modifier = envoy_wardens } }
            has_character_modifier = envoy_watch_service
            has_opinion_modifier = { target = liege modifier = envoy_watch_help }
            liege = { NOT = { has_character_modifier = envoy_watch_service } }
        }
        debug_log = "ENVOYTEST|PASS|service"
    }
    title:c_tabla_butii = { remove_county_modifier = envoy_wardens }
    remove_character_modifier = envoy_watch_service
    remove_list_variable = { name = envoy_recent_helpers target = liege }
    remove_opinion = { target = liege modifier = envoy_watch_help }
    liege = { remove_short_term_gold = 30 }
    set_variable = { name = envoy_campaign value = scope:envoy_before_watch }
    envoy_snapshot = { REASON = watch_restored }
    """)
    return "\n".join(blocks)


def verify(courts):
    cases = [c for c in courts if c.campaign == 178041]
    if [c.reason for c in cases] != ["joint_watch", "sync", "refused", "refused", "sealed", "refused"]:
        raise ValueError("A county or relationship changed, or a signature repeated.")
    first, final = cases[0], cases[-1]
    if (
        first.incoming.get("topic") != "12"
        or first.incoming.get("person") != first.people["liege"]["id"]
        or any(c.incoming for c in cases[1:])
    ):
        raise ValueError("A request from the direct liege was missing or survived a refusal.")
    if (
        not {"liege:guard_home:c_tabla_butii", "liege:guard_liege:c_kherson"}.issubset(
            choices(first, "liege")
        )
        or [c.people["liege"]["gold"] for c in cases] != [37, 37, 37, 37, 32, 32]
        or any(c.gold != first.gold for c in cases)
        or any(item.code.startswith("guard_") for item in choices(final, "liege").values())
    ):
        raise ValueError("Watch availability, payment or deployment was incorrect.")
    print(
        "Verified the liege's request, refusal, split cost, exact holder, direct lord and replay protection."
    )
