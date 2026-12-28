"""A vassal may advise their liege and cast one vote, never issue the decree."""

OFFICES = ("steward", "marshal", "chancellor", "spymaster", "chaplain")
BENCH = tuple("bench_" + k for k in OFFICES)
FINANCE = ("customs", "relief")
WAR = ("levies", "reserve")
POLICIES = {
    "customs": (
        "Raise dues",
        "Поднять подати",
        "+5% domain taxes, −5 popular opinion",
        "+5% к налогам домена, −5 к мнению народа",
    ),
    "relief": (
        "Ease dues",
        "Снизить подати",
        "−5% domain taxes, +5 popular opinion",
        "−5% к налогам домена, +5 к мнению народа",
    ),
    "levies": (
        "Raise levies",
        "Усилить ополчение",
        "+10% levies, −5% domain taxes",
        "+10% к ополчению, −5% к налогам домена",
    ),
    "reserve": (
        "Keep reserves",
        "Беречь казну",
        "−5% levies, +5% domain taxes",
        "−5% к ополчению, +5% к налогам домена",
    ),
}

GUIDANCE = """This sitting is chaired by the AI liege. The human is a vassal holding the specified seat, with one vote. Never speak for them. Each bench role serves the liege. The chair also votes and breaks ties. You cannot enact the decree. The two possible orders affect the liege's own domain for 180 days. The war, if any, has already begun. This is a formal sitting, so do not describe travel or physical proximity.
The first speech on opening must come from role liege. Have the chair state the choice in their own words and ask the player for counsel as the holder of their office. Where possible let a colleague challenge the chair or say what they fear losing. Each speaker pursues their house's interests. In later exchanges let a few relevant speakers argue and respond to the vassal. Give positions for all, including listeners, consistent with your speeches. Keep previous positions unless a specific argument, shared interest or political pressure warrants a change. Explain a change of heart in character. No one can buy unanimity by saying they have it. Never mention keys, scores or tools. Do not invent additional obligations."""


def options(c):
    return WAR if c.sitting.get("enemy") else FINANCE


def members(c):
    if not c.sitting.get("serial") or c.sitting.get("office") not in OFFICES or "liege" not in c.people:
        return []
    roles = [r for r in ("liege", *BENCH) if r in c.people]
    ids = {c.people[r]["id"] for r in roles}
    if len(ids) != len(roles) or c.player_id in ids or "bench_" + c.sitting["office"] in roles:
        return []
    return roles


def valid(c, votes):
    return bool(
        members(c)
        and isinstance(votes, dict)
        and set(votes) == set(members(c))
        and all(v in options(c) for v in votes.values())
    )


def positions(a):
    c = a.court
    if not members(c):
        return {}
    for item in reversed(a.db.history(c, "sitting")):
        if valid(c, item.get("positions")):
            return item["positions"]
    return {}


def resolve(c, votes, choice):
    if not valid(c, votes) or choice not in (*options(c), "abstain") or "ruling" in c.sitting:
        raise ValueError("The sitting has changed.")
    left, right = options(c)
    cast = [*votes.values(), choice]
    first, second = cast.count(left), cast.count(right)
    winner = votes["liege"] if first == second else left if first > second else right
    return winner, first, second


def check(c):
    from bridge import token

    present = members(c)
    if not present:
        raise ValueError("No council seat.")
    office = c.sitting["office"]
    post = "court_chaplain" if office == "chaplain" else office
    war = "has_variable = envoy_war_session"
    if options(c) != WAR:
        war = "NOT = { " + war + " }"
    seats = " ".join(
        f"exists = var:envoy_{r}" if r in present else f"NOT = {{ exists = var:envoy_{r} }}" for r in BENCH
    )
    return f"""envoy_same_sitting = yes
        {seats}
        var:envoy_session_number = {token(str(c.sitting["serial"]))}
        liege.cp:councillor_{post} = this
        {war}"""


def instruction(c, votes, choice):
    from bridge import guard

    winner, first, second = resolve(c, votes, choice)
    effects = []
    dissenters = []
    if choice != "abstain":
        for role in members(c):
            opinion = "envoy_seconded" if votes[role] == choice else "envoy_dissented"
            if votes[role] != choice:
                dissenters.append(role)
            effects.append(
                f"var:envoy_{role} = {{ add_opinion = {{ target = scope:envoy_voter modifier = {opinion} years = 1 }} }}"
            )
    # Give the other officeholders first chance to follow up privately.
    contacts = [
        f"envoy_offer_contact = {{ WHO = var:envoy_{role} TOPIC = 9 }}"
        for role in sorted(dissenters, key=lambda r: r == "liege")
    ]
    return f"""if = {{
    limit = {{ {guard(c)} }}
    if = {{
        limit = {{ {check(c)} }}
        save_scope_as = envoy_voter
        {" ".join(effects)}
        envoy_apply_sitting = {{
            DECREE = envoy_{winner} WINNER = {options(c).index(winner) + 1}
            LEFT = {first} RIGHT = {second} VOTE = {(*options(c), "abstain").index(choice) + 1}
        }}
        {" ".join(contacts)}
    }}
    else = {{ envoy_snapshot = {{ REASON = seat_lapsed }} }}
}}
"""


def receipt(c, ru=False):
    winner, left, right, vote = c.sitting["ruling"]
    codes = options(c)
    title = POLICIES[codes[winner - 1]][ru]
    mine = ("Abstained", "Воздержание")[ru] if vote == 3 else POLICIES[codes[vote - 1]][ru]
    tally = f"{max(left, right)} – {min(left, right)}"
    if left == right:
        tally += (" · chair broke tie", " · решил сюзерен")[ru]
    return f"{title} · {tally}" + (" · Your vote · ", " · Ваш голос · ")[ru] + mine
