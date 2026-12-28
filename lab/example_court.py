"""Small invented court for repeatable offline tests. No saves or game data."""

from bridge import Court


def example():
    c = Court("settled", 1234, 9876, 101, "Count Alex", "1 Feb 1100", 18, 460, 2, 1, locale="en")
    for i, (office, name) in enumerate(
        [
            ("steward", "Ada"),
            ("marshal", "Robert"),
            ("chancellor", "Henry"),
            ("spymaster", "Anna"),
            ("chaplain", "Leo"),
            ("spouse", "Matilda"),
            ("liege", "Duchess Vera"),
            ("peer", "Baron Josias"),
        ]
    ):
        c.add("PERSON", [office, str(1000 + i), name, "5", "1", "0", "1", "2", "3"])
        c.add("TEMPER", [office, "0", "0", "0", "0"])
    for role in c.people:
        c.people[role]["opinions_of_colleagues"] = {other: 0 for other in c.people if role != other}
    c.identity["skills"] = dict.fromkeys(
        ("martial", "learning", "intrigue", "diplomacy", "stewardship"), 10
    )
    for person in c.people.values():
        person["skills"] = c.identity["skills"].copy()
    c.terms.update(chancellor="reeves", steward="survey", marshal="muster")
    c.district = "Brook"
    return c


def war_court():
    c = example()
    c.reason = "war"
    c.enemy = {"id": 889, "name": "Baron Rowan", "troops": 350}
    c.cause = "Claim"
    return c


def war_assembly():
    c = war_court()
    c.add("CROWN", ["ruler", "2"])
    c.add("CROWN", ["liege", "3"])
    for r in ("marshal", "steward"):
        c.add("BOND", [r, "powerful_vassal"])
    for i, name in enumerate(("Lady Anne", "Count Paul", "Duke Hugh"), 1):
        cid = str(2000 + i)
        c.add("MAGNATE", [cid, name])
        c.add("PERSON", [f"magnate{i}", cid, name, "-20", "1", "400", "5", "2", "3"])
    return c
