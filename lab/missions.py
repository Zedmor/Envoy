"""Compile the actual inbox commands in a disposable profile and check their receipts."""

import bargains
import delegation
import diplomacy

from lab.example_court import example, war_court


def orders():
    c = example()
    c.people["peer"]["land"] = "Eastwatch"
    c.routes["peer"] = 7
    c.terms["peer"] = "tribute"
    c.diplomacy = {"ready": True}
    yield from (diplomacy.instruction(c, item) for item in diplomacy.options(c))
    for status in (
        {"balance": True, "counter": 3},
        {"intel": True, "pledge": True},
        {"pledge": True, "valid": True},
        {"stage": [1, 2, 7]},
    ):
        c.diplomacy = {"ready": True, **status}
        for item in diplomacy.options(c):
            if item.action != "send":
                yield diplomacy.instruction(c, item)
    c.duties["marshal"] = "organize_levies"
    yield delegation.authority(c, "delegate")
    c.bids = [["steward", "market_fairs_1", "b_tabla_butii", "Market"]]
    c.gold = 119
    yield bargains.instruction(
        c, "council", bargains.choices(c, "council")["steward:market_fairs_1:b_tabla_butii"]
    )
    c = war_court()
    c.diplomacy = {"ready": True, "candidate": [2020, "Robin"], "distance": 7}
    c.add("WAR_ROLL", ["attacker"])
    c.add("WAR_ALLY", ["attacker", "2020", "Robin", "310", "60"])
    yield diplomacy.instruction(c, diplomacy.Writ("send", "m_choice", 5, 7))


def compile_orders(mod):
    # CK3's startup validator cannot otherwise see the runtime inbox or the
    # banner's sender reference. No button or event invokes this lab-only GUI.
    path = mod / "common/scripted_guis/zz_envoy_order_syntax.txt"
    path.write_text(
        "envoy_order_syntax = { scope = character is_shown = { exists = var:envoy_notice_from } effect = {\n"
        + "\n".join(orders())
        + "\n} }\n",
        encoding="utf-8-sig",
    )


def verify(courts):
    states = {c.reason: c for c in courts if c.reason.startswith("mission")}
    counter = states["missioncounter"]
    pledge = states["missionpromise"]
    report = states["missionintel"]
    cid, _ = states["missionally"].diplomacy["candidate"]
    ally = pledge.war_allies["attacker"][str(cid)]
    if (
        counter.diplomacy.get("counter") != 3
        or counter.gold != 19
        or states["missionrefusal"].diplomacy.get("result") != 6
        or states["missionrefusal"].diplomacy.get("intel")
        or not pledge.diplomacy.get("valid")
        or pledge.diplomacy["pledge"][0] != cid
        or pledge.diplomacy["pledge"][2] != pledge.people["peer"]["id"]
        or report.diplomacy["intel"]["strength"] != ally["troops"]
        or report.diplomacy["intel"]["source"] != ally["name"]
        or diplomacy.evidence(report)
        or pledge.diplomacy.get("shown")
    ):
        raise ValueError("Counteroffer, ally, opponent, privacy or reported strength changed")
    print("Verified the counteroffer, assurance, opposing ruler and private military report.")
