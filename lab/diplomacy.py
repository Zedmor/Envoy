"""Offline design exercise. Run python -m lab.diplomacy [path.html] from the repository root."""

import json
import sys
from collections import Counter
from itertools import product
from pathlib import Path

from companion.politics import majority

BALLOTS = ("aye", "nay", "abstain")
LETTERS = ("none", "private", "shown", "lapsed")
AID = ("none", "pledged", "withdrawn")
SEATS = ("Chaplain", "Spymaster", "Marshal", "Steward", "Consort")


def compare(guests, choices=BALLOTS):
    """Every labelled roll call counted once. No assumption about how people vote."""
    counts = Counter()
    for roll in product(choices, repeat=5 + guests):
        before = majority(dict(enumerate(roll[:5])))
        after = majority(dict(enumerate(roll)))
        counts[before, after] += 1
    return counts


def hearing(letter, aid):
    """Fictional preferences. Neither a reconstructed campaign nor an AI prediction."""
    if letter not in LETTERS or aid not in AID:
        raise ValueError("Unknown evidence")
    votes = dict(
        zip(
            SEATS,
            (
                "aye",
                "aye",
                "aye" if letter == "shown" else "nay",
                "aye" if aid == "pledged" else "nay",
                "nay",
            ),
            strict=True,
        )
    )
    return {"votes": votes, "approved": majority(votes)}


def outcome(letter, aid, decision, *, joined=False, paid=False):
    """Compare branches given observed events. No attempt to decide CK3 eligibility."""
    approved = hearing(letter, aid)["approved"]
    if decision not in ("war", "truce", "wait"):
        raise ValueError("Unknown decision")
    war = decision == "war"
    if joined and (not war or letter not in ("shown", "private")):
        raise ValueError("No live assurance to settle")
    if paid and (not war or not approved or aid != "pledged"):
        raise ValueError("No qualifying subsidy")
    return {
        "tyranny": 10 if war and not approved else 0,
        "gold": -15 if decision == "truce" else 10 if paid else 0,
        "months": 12 if decision == "truce" else 0,
        "ally_return": joined,
        "vassal_return": paid,
    }


def render():
    scenarios = {}
    for letter, aid in product(LETTERS, AID):
        case = hearing(letter, aid)
        for decision in ("war", "truce", "wait"):
            case[decision] = outcome(letter, aid, decision)
        case["fulfilled"] = outcome(
            letter, aid, "war", joined=letter in ("shown", "private"), paid=aid == "pledged"
        )
        scenarios[letter + "-" + aid] = case
    template = Path(__file__).with_name("diplomacy.html").read_text(encoding="utf-8")
    return template.replace("/*DATA*/{}", json.dumps(scenarios))


if __name__ == "__main__":
    print("Voting guests | rolls | majority lost | majority gained")
    for n in (1, 2, 3):
        table = compare(n)
        print(n, table.total(), table[True, False], table[False, True], sep=" | ")
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text(render(), encoding="utf-8")
