"""Political judgements from CK3 data. No generated text is executable."""

from itertools import combinations

APPROACHES = ("speak", "persuade", "intimidate", "deceive")
SPECIAL = {"war", "oath", "succession", "redress"}
MEMORY = ("trust", "respect", "fear", "grievance")
POLICIES = {
    "defend": ("Fortifying", "Оборона"),
    "rebuild": ("Rebuilding", "Восстановление"),
    "challenge": ("Defying the liege", "Борьба с сюзереном"),
    "consolidate": ("Restoring order", "Наведение порядка"),
}


def majority(votes):
    return sum(v == "aye" for v in votes.values()) * 2 > len(votes)


def war_interests(c):
    """Separate the ruler's bargaining position from the liege's legal restrictions."""
    seats = {c.people[r]["id"]: r for r in c.members("council")}
    guests = {c.people[r]["id"]: r for r in c.great_guests()}
    advice = {
        1: "The crown is weak. Seek individual bargains and identify what local lords stand to lose.",
        2: "Consult the great lords about burdens beyond their accustomed obligations.",
        3: "Regular contributions are stronger. Weigh reluctance to support extra costs or exposed lands.",
        4: "The ruler can rely more on ordinary dues. Pressing for more can still breed resentment.",
    }
    return {
        "ruler_authority": advice.get(c.crown.get("ruler"), "Use local custom. Do not assume a crown law."),
        "liege_authority": {
            3: "Check restrictions on internal wars with your liege.",
            4: "Check your liege's restrictions on both internal and external wars.",
        }.get(c.crown.get("liege"), "No specific restriction reported."),
        "powerful_direct_vassals": [
            {"name": name, "council_seat": seats.get(cid), "guest": guests.get(cid)}
            for cid, name in c.war_lords().items()
        ],
        "instruction": (
            "Let a seated magnate argue from their own lands, obligations and interests. "
            "A lord without a seat or an invited guest role is absent. No absent voice, invented pledge or extra vote. "
            "Distinguish customary dues from voluntary assistance. No promise of extra coin or men. "
            "The council cannot establish legal permission for war. Never cite numbered authority levels."
        ),
    }


def disposition(c, role):
    p = c.people[role]
    traits = set(p["traits"])
    values = p.get("memory", {})
    opinion = p["opinion"]
    trust = opinion // 8 + 3 * (("trusting" in traits) - ("paranoid" in traits))
    respect = opinion // 12 + c.identity.get("skills", {}).get("diplomacy", 10) // 4 - 2
    fear = int(c.identity.get("dread", 0) / 7 - p["boldness"] / 10)
    hurt = int(c.identity.get("tyranny", 0) // 5)
    if "opposition" in p.get("ties_to_ruler", ()):
        hurt += 5
    return {
        key: min(30, max(-30 if key in MEMORY[:2] else 0, base + values.get(key, 0)))
        for key, base in zip(MEMORY, (trust, respect, fear, hurt))
    }


def interest(person):
    traits = set(person["traits"])
    if traits & {"just", "honest", "zealous"}:
        return "law"
    if traits & {"greedy", "diligent", "patient"}:
        return "estates"
    if traits & {"brave", "wrathful", "ambitious"}:
        return "glory"
    if traits & {"deceitful", "arbitrary", "vengeful"}:
        return "influence"
    return "peace"


def blocs(c):
    """Mutual affinities and common grievances. Leave isolated members independent."""
    groups = [{r} for r in c.members("council")]
    for left, right in combinations(c.members("council"), 2):
        a, b = c.people[left], c.people[right]
        mutual = min(
            a.get("opinions_of_colleagues", {}).get(right, -100),
            b.get("opinions_of_colleagues", {}).get(left, -100),
        )
        hurt = min(disposition(c, x)["grievance"] for x in (left, right))
        shared = right in a.get("common_cause", ()) and left in b.get("common_cause", ())
        if mutual < -10 or not (
            shared or hurt >= 5 or mutual >= 35 or (mutual >= 5 and interest(a) == interest(b))
        ):
            continue
        first, second = (next(g for g in groups if r in g) for r in (left, right))
        if first is not second:
            first.update(second)
            groups.remove(second)
    return [sorted(g) for g in groups if len(g) > 1]


def assess(c, role, approach):
    if approach not in APPROACHES:
        raise ValueError("Invalid approach")
    if approach == "speak":
        return "open"
    p = c.people[role]
    actor = set(c.identity["traits"])
    traits = set(p["traits"])
    you, they = c.identity.get("skills", {}), p.get("skills", {})
    d = disposition(c, role)
    if approach == "persuade":
        score = (
            you.get("diplomacy", 0)
            - they.get("learning", 0)
            + d["trust"]
            + d["respect"]
            - d["grievance"]
            + 4 * ("gregarious" in actor)
            - 6 * ("stubborn" in traits)
        )
        return "receptive" if score >= 3 else "sceptical"
    if approach == "intimidate":
        score = (
            you.get("martial", 0)
            - they.get("martial", 0)
            + d["fear"]
            - p["boldness"] / 5
            + 5 * ("wrathful" in actor)
            + 6 * ("craven" in traits)
            - 9 * ("brave" in traits)
        )
        return "cowed" if score >= 5 else "defiant"
    score = (
        you.get("intrigue", 0)
        - they.get("intrigue", 0)
        + d["trust"]
        - d["grievance"]
        + 5 * ("deceitful" in actor)
        - 5 * ("honest" in actor)
        - 7 * ("paranoid" in traits)
    )
    return "taken_in" if score >= 3 else "saw_through"


def response(outcome, delta):
    """Bounded native opinion and trust, respect, fear, grievance changes."""
    if type(delta) is not int or delta not in (-2, -1, 0, 1, 2):
        raise ValueError("Invalid response")
    if outcome == "cowed":
        return -1, (-2, 0, 4, 3)
    if outcome == "defiant":
        return -2, (-2, -3, 0, 4)
    if outcome == "saw_through":
        return -2, (-4, -2, 0, 5)
    if outcome == "taken_in":
        return delta, (0, 0, 0, 0)
    if outcome not in ("open", "sceptical", "receptive"):
        raise ValueError("Invalid hearing")
    if not delta:
        return 0, (0, 0, 0, 0)
    if outcome == "receptive" and delta > 0:
        delta = 2
    return delta, (delta, 1 if delta > 0 else -1, 0, -delta)


def dossier(c, role, plans):
    p = c.people[role]
    # A ruler's actual private plan is never supplied to foreign interlocutors.
    spy = c.people.get("spymaster")
    report = {
        "name": p["name"],
        "troops": p["troops"],
        "fighting": p["war"],
        "treaties": [b for b in p.get("ties_to_ruler", []) if b in ("truce", "ally")],
    }
    if spy and spy["id"] != p["id"] and disposition(c, "spymaster")["grievance"] < 5:
        advantage = spy.get("skills", {}).get("intrigue", 0) - p.get("skills", {}).get("intrigue", 0)
        if advantage >= 0 and plans.get(p["id"]) in POLICIES:
            report.update(suspected_priority=plans[p["id"]], source=spy["name"])
    return report


def proposition(c, motion):
    if motion == "redress" and c.business == "redress" and c.petitioner:
        return f"{c.people[c.petitioner]['name']} calls for a public apology. Those who accept can leave the opposition. The ruler loses face. Acceptance needs this petitioner and a majority."
    if motion == "war" and c.reason == "war" and c.enemy:
        return f"Declare an offensive war against {c.enemy['name']}. Use only the reported cause. Ask about missing grounds, allies or means. An oath of peace would be broken if active."
    if motion == "succession" and c.heir and c.successor and "recognised" not in c.states:
        return f"Recognise {c.heir} as the ruler's successor. Aye pledges personal support. Nay records opposition. This changes loyalties, never the succession law."
    if motion == "oath" and "oath" not in c.states:
        return "The ruler will swear before all present to begin no council-authorised offensive war for one year. Defensive wars are exempt."
    raise ValueError("The proposed measure is no longer available.")
