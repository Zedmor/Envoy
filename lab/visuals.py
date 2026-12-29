"""Build inert bilingual CK3 layout fixtures from public examples or local replays."""

import argparse
import json
import re
import sys
import tempfile
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import native
from native import NativeCouncil, Panel

from simulate import reports


def load(name):
    return reports(ROOT / f"validation/{name}.txt"), json.loads(
        (ROOT / f"validation/{name}.json").read_text(encoding="utf-8")
    )


def invented_sessions():
    """Small public examples for the same panels exercised by the private replays."""
    from council import exchange

    from lab.example_court import example, war_assembly

    def vote(court, role):
        seats = court.members("council")
        votes = dict.fromkeys(seats, "aye")
        votes.update(spouse="nay", spymaster="abstain")
        return exchange(
            court,
            "",
            {
                "lines": [
                    {"role": r, "speech": "We must keep enough coin in reserve."}
                    for r in court.witnesses("council", role)
                ],
                "votes": votes,
                "sponsor": role,
            },
        )

    c = example()
    sealed = example()
    sealed.ticket += 1
    sealed.reason = "sealed"
    sealed.programme = "reeves"
    sealed.gold -= 5
    sealed.terms.clear()
    sealed.district = ""
    first = vote(c, "chancellor")
    appeal = exchange(
        c,
        "I ask for your support.",
        {
            "lines": [{"role": "spouse", "speech": "You have my word."}],
            "commitment": "aye",
            "appeal": "reeves",
        },
    )
    second = vote(c, "chancellor")
    second["votes"]["spouse"] = "aye"
    signed = {
        "sealed": "reeves",
        "partner": c.people["chancellor"]["name"],
        "before": c.accounts(),
        "district": c.district,
        "division": second["votes"],
    }
    review = exchange(
        sealed, "What has changed?", {"lines": [{"role": "chancellor", "speech": "Give the watch time."}]}
    )
    war = war_assembly()
    war.heir = "Maria"
    war.successor = 111
    grievance = example()
    grievance.business = "redress"
    grievance.petitioner_id = grievance.people["marshal"]["id"]
    grievance.states.add("can_apologise")
    peace = example()
    peace.terms["peer"] = "tribute"
    offer = exchange(
        peace, "What price for peace?", {"lines": [{"role": "peer", "speech": "Fifteen in silver."}]}
    )
    return (
        ([c, c, sealed], [first, appeal, second, signed, review]),
        ([war], [vote(war, "war"), None, vote(war, "oath"), vote(war, "succession")]),
        (
            [grievance, peace],
            [None, None, None, vote(grievance, "redress"), None, None, offer, vote(peace, "peer")],
        ),
    )


def samples(profile):
    (profile / "mod/living/gui").mkdir(parents=True)
    (profile / "run").mkdir()
    (profile / "pdx_settings.txt").write_text("l_russian")
    app = NativeCouncil(tk.Tcl(), profile)
    app.replaying = True
    if (ROOT / "validation/native-council.json").exists():
        courts, turns = load("native-council")
        a, b = load("defiance")
        d, e = load("petition")
    else:
        (courts, turns), (a, b), (d, e) = invented_sessions()

    def show(case):
        for ru in [True, False]:
            app.ru = ru
            app.say("Council records", "Записи совета")
            text = Panel(app).build()
            text = re.sub(r'    visible = "\[And\(.*', '    visible = "[GetPlayer.IsValid]"', text, count=1)
            text = re.sub(
                r"^\s*(?:onclick|on_start|on_finish|ontextedited|onreturnpressed) = .*$",
                "",
                text,
                flags=re.MULTILINE,
            )
            yield ("ru" if ru else "en") + "-" + case, text

    try:
        app.receive("COURT", courts[1])
        yield from show("start")
        app.propose("chancellor")
        yield from show("motion")
        app.db.record(app.court, "council", turns[0])
        app.ballot = turns[0]
        app.offer = ("council", "chancellor")
        yield from show("vote")
        app.page = 1
        yield from show("next")
        app.page = 0
        app.choose("spouse")
        app.solicit()
        yield from show("solicit")
        app.soliciting = False
        app.db.record(app.court, "spouse", turns[1])
        app.promises["spouse"] = turns[1]["commitment"]
        app.canvassed.add("spouse")
        yield from show("appeal")
        app.promises["spouse"] = "unbound"
        yield from show("unbound")
        app.promises["spouse"] = turns[1]["commitment"]
        app.choose("council")
        yield from show("revote")
        app.promises.clear()
        app.ballot = turns[2]
        app.db.record(app.court, "council", turns[2])
        app.prepare()
        yield from show("seal")
        app.receive("COURT", courts[-1])
        app.db.record(app.court, "council", turns[3])
        yield from show("signed")
        app.db.record(app.court, "council", turns[4])
        yield from show("history")
        app.reports = True
        yield from show("reports")
        app.reports = "domain"
        yield from show("domain")
        app.receive("COURT", next(c for c in a if c.reason == "war"))
        for i in [0, 2, 3]:
            app.ballot = b[i]
            app.motion = b[i]["sponsor"]
            app.db.record(app.court, "council", b[i])
            yield from show(app.motion)
        app.receive("COURT", next(c for c in d if c.business == "redress"))
        app.ballot = e[3]
        app.motion = "redress"
        app.db.record(app.court, "council", e[3])
        yield from show("redress")
        app.receive("COURT", next(c for c in d if c.terms.get("peer") == "tribute"))
        app.choose("peer")
        app.db.record(app.court, "peer", e[6])
        app.offer = ("peer", "peer")
        yield from show("diplomacy")
        app.submit_offer()
        app.ballot = e[7]
        app.db.record(app.court, "council", e[7])
        app.offer = ("council", "peer")
        yield from show("tribute")
        app.prepare()
        yield from show("payment")
        app.cancel()
        c = app.court
        c.player = "Великий князь " + "Владислав-Мстислав " * 10
        c.people["marshal"]["name"] = "Князь Константин Александрович Великий " * 6
        app.db.record(
            c,
            "council",
            {
                "voices": [
                    {
                        "role": "marshal",
                        "name": c.people["marshal"]["name"],
                        "speech": "Щ" * 700 + " War and peace " * 50,
                    }
                ]
            },
        )
        yield from show("long")
        from lab.example_court import war_assembly

        assembly = war_assembly()
        assembly.reason = "assembly"
        assembly.enemy = {}
        assembly.agenda = "Succession of the eldest child"
        assembly.add("AWAY", ["chaplain", "travel"])
        app.receive("COURT", assembly)
        yield from show("great")
        assembly.add("DUTY", ["marshal", "train_commanders"])
        assembly.add("COMMAND", ["1001"])
        assembly.add("WORK", ["1", "1000", "Ada", "b_south", "South"])
        assembly.add("PROJECT", ["market_fairs_1"])
        app.reports = "orders"
        yield from show("orders")
        for role, unread, speech in [
            ("marshal", 0, "The levy is assembled."),
            ("steward", 1, "Our tenants are asking for time until the harvest."),
        ]:
            who = assembly.people[role]
            courier = app.db.db.execute(
                """INSERT INTO couriers(campaign,player,person,slot,role,phase,days,name,payload,answer,unread)
                   VALUES(?,?,?,0,?,'delivered',3,?,'{}','{}',?)""",
                (assembly.campaign, assembly.player_id, who["id"], role, who["name"], unread),
            ).lastrowid
            app.db.record(
                assembly,
                role,
                {"sent": assembly.date, "voices": [{"role": role, "name": who["name"], "speech": speech}]},
                courier=courier,
            )
        app.reports = "business"
        yield from show("mailbox")
    finally:
        app.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--metrics", type=Path)
    args = parser.parse_args()
    if args.metrics:
        native.ADVANCES.update(json.loads(args.metrics.read_text()))
    args.folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        for name, panel in samples(Path(directory)):
            (args.folder / (name + ".gui")).write_text(panel, encoding="utf-8-sig")
