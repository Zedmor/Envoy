"""Turn a verified recommendation table into bounded, one-use CK3 choices.

The player's native button runs one indexed file. Nothing here chooses an option.
"""

from itertools import combinations

from bridge import COUNCIL, guard, token, write_run


def stakes(person, vote, choice):
    """Opinion, trust, respect, grievance, consecutive dismissals."""
    if vote == "abstain":
        return None
    if vote == choice:
        return (1, 1, 1, -2, 0)
    traits = set(person["traits"])
    proud = int(bool(traits & {"arrogant", "vengeful", "stubborn", "ambitious"}))
    patient = int(bool(traits & {"forgiving", "humble", "patient"}))
    count = min(3, max(0, person.get("snubs", 0)) + 1)
    grudge = max(1, min(4, count + proud - patient))
    return (-2 if grudge >= 3 else -1, -1, -1 if count > 1 else 0, grudge, count)


def forecast(c, votes, choice):
    if set(votes) != set(c.members("council")):
        raise ValueError("Council changed")
    return {r: effect for r, v in votes.items() if (effect := stakes(c.people[r], v, choice))}


def allies(c, votes, outcomes):
    for left, right in combinations(outcomes, 2):
        if min(outcomes[left][-1], outcomes[right][-1]) < 2 or votes[left] != votes[right]:
            continue
        if (
            min(
                c.people[x].get("opinions_of_colleagues", {}).get(y, -100)
                for x, y in ((left, right), (right, left))
            )
            >= -10
        ):
            yield left, right


def consequence(c, serial, seq, votes, choice):
    serial, seq = token(str(serial)), token(str(seq))
    if (
        not set(votes).issubset(COUNCIL)
        or choice not in "12345678"
        or len(choice) != 1
        or not set(votes.values()) <= set("12345678") | {"abstain"}
    ):
        raise ValueError("Bad event choice")
    effects = forecast(c, votes, choice)
    prefix = f"{c.ticket}|{serial}|{seq}|{choice}"
    actions = ["remove_variable = envoy_case_id", "save_scope_as = envoy_principal"]
    for role, (opinion, trust, respect, grudge, count) in effects.items():
        modifier = "envoy_sidelined" if count else "envoy_heeded"
        actions.append(f"""
    var:envoy_{role} = {{
        add_opinion = {{ target = scope:envoy_principal modifier = {modifier} opinion = {opinion} months = 12 }}
        envoy_shift = {{ TRUST = {trust} RESPECT = {respect} FEAR = 0 GRUDGE = {grudge} }}
        set_variable = {{ name = envoy_snubs value = {count} months = 12 }}
        debug_log = "ENVOY|STAKE|{prefix}|{role}|[THIS.Char.GetOpinionOf(GetPlayer)|0]|[THIS.Var('envoy_trust').GetValue|0]|[THIS.Var('envoy_respect').GetValue|0]|[THIS.Var('envoy_fear').GetValue|0]|[THIS.Var('envoy_grudge').GetValue|0]|[THIS.Var('envoy_snubs').GetValue|0]"
    }}""")
    pairs = list(allies(c, votes, effects))
    for left, right in pairs:
        for a, b in ((left, right), (right, left)):
            actions.append(f"""
    var:envoy_{a} = {{
        add_opinion = {{ target = scope:envoy_principal.var:envoy_{b} modifier = envoy_common_cause months = 12 }}
    }}""")
    if pairs:
        actions.append(
            "send_interface_toast = { type = event_toast_effect_bad title = envoy_shared_protest }"
        )
    actions.append(f'debug_log = "ENVOY|RULING|{prefix}"')
    actions.append("envoy_finish_dispatch = yes")
    return f"""if = {{
    limit = {{
        {guard(c)}
        has_variable = envoy_case_id
        var:envoy_case_id = {serial}
        envoy_same_council = yes
    }}
    {" ".join(actions)}
}}
"""


def prepare(profile, c, serial, seq, case, votes):
    if not set(votes.values()) <= set(case["replies"]) | {"abstain"}:
        raise ValueError("Unavailable choice")
    for n in case["replies"]:
        code = consequence(c, serial, seq, votes, n)
        write_run(profile / "run" / f"envoy_answer_{int(n) - 1}.txt", code)
