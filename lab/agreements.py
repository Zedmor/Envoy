"""CK3 fixture for the native, vote-free agreement path in the disposable court."""

from bargains import choices, instruction

from lab.example_court import example


def fixture():
    c = example()
    c.gold = 119
    c.campaign = 162533
    c.duties["marshal"] = "organize_levies"
    c.bids = [
        ["steward", "market_fairs_1", "b_tabla_butii", "Market"],
        ["marshal", "increase_control", "c_campulung", "County"],
        ["peer", "silver"],
    ]
    blocks = [
        """
    save_scope_value_as = { name = envoy_earlier_campaign value = var:envoy_campaign }
    # Hold the meeting at court. Travelling officers cannot propose council business.
    save_scope_as = envoy_test_host
    cp:councillor_steward = { set_location = scope:envoy_test_host.location }
    cp:councillor_marshal = { set_location = scope:envoy_test_host.location }
    add_gold = 100
    set_variable = { name = envoy_campaign value = 162533 }
    envoy_snapshot = { REASON = orders }
    """
    ]
    for index, (room, key) in enumerate(
        (
            ("council", "steward:market_fairs_1:b_tabla_butii"),
            ("council", "marshal:increase_control:c_campulung"),
            ("peer", "peer:silver"),
            ("council", "steward:market_fairs_1:b_tabla_butii"),
        )
    ):
        c.ticket = 171300 + index
        submit = instruction(c, room, choices(c, room)[key])
        # Replay the identical inbox file, just like the game's recurring poll.
        blocks.extend(
            [
                "clear_saved_scope = envoy_ratified",
                f"set_variable = {{ name = envoy_ticket value = {c.ticket} }}",
                submit,
                submit,
            ]
        )
    blocks.append("""
    if = {
        limit = {
            gold = 84
            NOT = { exists = scope:envoy_ratified }
            title:b_tabla_butii.title_province = { has_ongoing_holding_construction = yes }
            cp:councillor_marshal = { is_performing_council_task = task_increase_control }
            title:c_campulung = { is_target_of_council_task = task_increase_control }
        }
        debug_log = "ENVOYTEST|PASS|bargains"
    }
    remove_short_term_gold = 65
    set_variable = { name = envoy_campaign value = scope:envoy_earlier_campaign }
    envoy_snapshot = { REASON = restored }
    """)
    return "\n".join(blocks)


def verify(courts):
    records = [c for c in courts if c.campaign == 162533]
    if [(c.reason, c.gold) for c in records] != [
        ("orders", 119),
        ("sealed", 89),
        ("sealed", 89),
        ("sealed", 84),
        ("refused", 84),
    ]:
        raise ValueError("A stale agreement was executed or a payment was missed")
    market = "steward:market_fairs_1:b_tabla_butii"
    if (
        market not in choices(records[0], "council")
        or market in choices(records[1], "council")
        or records[2].duties.get("marshal") != "increase_control"
        or "peer:silver" not in choices(records[2], "peer")
    ):
        raise ValueError("Available actions diverged from CK3")
    print(
        "Verified one construction charge, a marshal assignment, a foreign payment and stale order refusal."
    )
