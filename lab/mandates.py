"""Exercise real CK3 scheme slots and the two branches of a liege's court in an isolated campaign."""

from bargains import choices, instruction

from lab.example_court import example


def fixture():
    c = example()
    c.campaign = 191382
    c.add("PERSON", ["guest", "999", "Courtier", "10", "0", "0", "0", "0", "0"])
    blocks = [
        """
    save_scope_value_as = { name = envoy_old_court value = var:envoy_campaign }
    set_variable = { name = envoy_campaign value = 191382 }
    save_scope_as = envoy_test_owner
    var:envoy_peer = { save_scope_as = envoy_test_victim }
    var:envoy_marshal = { save_scope_as = envoy_test_contact }
    start_scheme = { type = murder target_character = scope:envoy_test_victim }
    random_scheme = {
        limit = { scheme_type = murder scheme_target_character = scope:envoy_test_victim }
        save_scope_as = envoy_test_plot
        random_scheme_agent_slot = {
            limit = { is_agent_slot_type = agent_assassin is_filled = no }
            save_scope_as = envoy_test_slot
        }
        scope:envoy_test_contact = { add_to_agent_slot = scope:envoy_test_slot }
    }
    envoy_snapshot = { REASON = plot_open }
    """
    ]

    def send(role, code, serial):
        c.ticket = 183000 + len(blocks)
        c.bids = [[role, code, serial, "Test"]]
        request = instruction(c, role, next(x for x in choices(c, role).values() if x.code == code))
        blocks.extend(
            [
                "clear_saved_scope = envoy_ratified",
                f"set_variable = {{ name = envoy_ticket value = {c.ticket} }}",
                request,
                request,
            ]
        )

    send("marshal", "murder_assassin", "2")
    send("marshal", "murder_assassin", "1")
    send("marshal", "murder_assassin", "1")
    blocks.append("""
    liege = {
        save_scope_as = envoy_test_patron
        create_character = {
            age = 31 gender_female_chance = 0 location = scope:envoy_test_patron.location
            culture = scope:envoy_test_patron.culture faith = scope:envoy_test_patron.faith
            save_scope_as = envoy_test_friend
        }
        create_character = {
            age = 41 gender_female_chance = 0 location = scope:envoy_test_patron.location
            culture = scope:envoy_test_patron.culture faith = scope:envoy_test_patron.faith
            save_scope_as = envoy_test_backer
        }
        add_courtier = scope:envoy_test_friend
        add_courtier = scope:envoy_test_backer
        if = { limit = { exists = cp:councillor_chancellor } fire_councillor = cp:councillor_chancellor }
        assign_councillor_type = { type = councillor_chancellor target = scope:envoy_test_backer }
    }
    scope:envoy_test_friend = { set_relation_friend = scope:envoy_test_owner }
    scope:envoy_test_backer = { set_relation_friend = scope:envoy_test_owner }
    set_variable = { name = envoy_invited value = scope:envoy_test_friend }
    envoy_snapshot = { REASON = household }
    """)
    send("guest", "introduce", "42")
    blocks.append("""
    set_variable = { name = envoy_invited value = scope:envoy_test_backer }
    envoy_snapshot = { REASON = council_backer }
    save_scope_value_as = { name = envoy_test_expected value = { value = prestige add = 50 } }
    """)
    send("guest", "endorse_second", "42")
    blocks.append("""
    save_scope_as = envoy_signer
    if = {
        limit = {
            gold = 4
            prestige = scope:envoy_test_expected
            scope:envoy_test_plot = { has_scheme_modifier = envoy_plot_decisive }
            scope:envoy_test_backer = { has_hook = scope:envoy_test_owner }
            envoy_introduced = yes
            envoy_endorsed_at_court = yes
        }
        save_scope_as = envoy_test_paid
    }
    var:envoy_spouse = { save_scope_as = envoy_test_second }
    create_character = {
        age = 31 gender_female_chance = 0 location = scope:envoy_test_owner.location
        culture = scope:envoy_test_owner.culture faith = scope:envoy_test_owner.faith
        save_scope_as = envoy_test_local
    }
    add_courtier = scope:envoy_test_local
    scope:envoy_test_local = {
        set_relation_friend = scope:envoy_test_owner
        set_relation_friend = scope:envoy_test_victim
    }
    scope:envoy_test_plot = {
        save_scope_as = envoy_plot
        random_scheme_agent_slot = {
            limit = { is_agent_slot_type = agent_assassin is_filled = no }
            save_scope_as = envoy_test_slot
        }
        scope:envoy_test_second = { add_to_agent_slot = scope:envoy_test_slot }
        random_scheme_agent_slot = {
            limit = { is_agent_slot_type = agent_alibi is_filled = no }
            save_scope_as = envoy_test_slot
        }
        scope:envoy_test_local = { add_to_agent_slot = scope:envoy_test_slot }
    }
    envoy_call_agents = yes
    var:envoy_steward = { save_scope_as = envoy_listener }
    envoy_ask_listener = yes
    if = {
        limit = { exists = scope:envoy_test_paid envoy_running_meeting = yes }
        # A stale attendance list with an outsider must invalidate the whole meeting.
        add_to_variable_list = { name = envoy_listeners target = var:envoy_steward days = 1 }
        if = {
            limit = { envoy_running_meeting = no }
            debug_log = "ENVOYTEST|PASS|intrigue"
        }
    }
    envoy_clear_meeting = yes
    remove_variable = envoy_invited
    add_gold = 15
    set_variable = { name = envoy_campaign value = scope:envoy_old_court }
    envoy_snapshot = { REASON = restored_court }
    """)
    return "\n".join(blocks)


def verify(courts):
    records = [c for c in courts if c.campaign == 191382]
    if [(c.reason, c.gold) for c in records] != [
        ("plot_open", 19),
        ("refused", 19),
        ("sealed", 14),
        ("refused", 14),
        ("household", 14),
        ("sealed", 4),
        ("council_backer", 4),
        ("sealed", 4),
        ("meeting", 4),
    ]:
        raise ValueError("A mandate changed price, executed twice, or applied to a different scheme")
    plot, _, commissioned, _, introduction, _, endorsement, done, group = records
    key = "marshal:murder_assassin:1"
    if (
        key not in choices(plot, "marshal")
        or key in choices(plot, "council")
        or key in choices(commissioned, "marshal")
        or plot.contacts["accomplice1"][0] != plot.people["marshal"]["id"]
    ):
        raise ValueError("The assigned agent did not match the current scheme")
    for c, slot, code in [
        (introduction, "household1", "introduce"),
        (endorsement, "senior_chancellor", "endorse_second"),
    ]:
        if c.contacts[slot][0] != c.people["guest"]["id"] or not any(
            i.code == code and int(i.title) == c.people["liege"]["id"] for i in choices(c, "guest").values()
        ):
            raise ValueError("Wrong court or missing sponsor")
    members = {group.people[r]["id"] for r in group.members("meeting")}
    if (
        group.plot != (1, plot.people["peer"]["name"])
        or len(members) != 2
        or group.people["spouse"]["id"] not in members
        or group.people["steward"]["id"] in members
        or set(group.absent) != {group.people["marshal"]["id"]}
        or choices(group, "meeting")
    ):
        raise ValueError("An absent agent, outside guest or spent commission entered the scheme meeting")
    if any(i.code == "endorse_second" for i in choices(done, "guest").values()):
        raise ValueError("Repeated endorsement")
    if not {"introduced_at_court", "recommended_by_councillor"}.issubset(
        done.people["liege"].get("ties_to_ruler", ())
    ):
        raise ValueError("Missing active support from the liege's profile")
    print(
        "Verified the private agent, one commission, stale refusal, household introduction and council backing."
    )
