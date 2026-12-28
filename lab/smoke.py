"""Replay 0.8 decisions in hidden Windows Tk windows. No CK3 or AI calls."""

import json
import sys
import tempfile
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "companion"))

from app import Council
from bridge import Feed


def replay(root, profile):
    feed = Feed(profile)
    feed.path = ROOT / "validation/petition.txt"
    turns = json.loads((ROOT / "validation/petition.json").read_text(encoding="utf-8"))
    courts = [value for kind, value in feed.poll() if kind == "COURT"]
    watch, appeal, revote, amends = turns[:4]
    truce = turns[-2]
    app = Council(root, profile)
    try:
        app.replaying = True
        for ru in (True, False):
            app.ru = ru
            app.receive("COURT", courts[3])
            app.db.record(app.court, "council", watch)
            app.ballot = watch
            app.offer = ("council", "chancellor")
            app.receive("VISIT", [str(app.court.ticket), "marshal"])
            assert app.room == "marshal" and app.ballot == watch
            app.solicit()
            assert app.soliciting
            app.db.record(app.court, "marshal", appeal)
            app.promises = {"marshal": appeal["commitment"]}
            app.canvassed.add("marshal")
            app.render()
            app.choose("council")
            app.propose("chancellor")
            assert app.promises and app.motion == "chancellor"
            app.prepare()
            assert not app.seal
            app.enact()
            assert not app.order
            app.db.record(app.court, "council", revote)
            app.receive("COURT", courts[-4])
            assert not app.promises and not app.ballot and app.motion == "redress"
            app.db.record(app.court, "council", amends)
            app.ballot = amends
            app.render()
            app.receive("COURT", courts[-2])
            assert app.room == "peer"
            app.choose("council")
            app.db.record(app.court, "council", truce)
            app.ballot = truce
            app.offer = ("council", "peer")
            app.prepare()
            assert app.seal
            app.confirm()
            assert "TERM = tribute" in (profile / "run/envoy_inbox.txt").read_text()
            app.receive("COURT", courts[-1])
            app.switch_reports()
            app.render()
            assert not (app.seal or app.confirming or app.promises or app.ballot or app.task)
        print("English and Russian hearing, private appeal, confirmation and reset passed.")
    finally:
        app.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        profile = Path(folder)
        (profile / "run").mkdir()
        (profile / "pdx_settings.txt").write_text("l_russian")
        root = tk.Tk()
        root.withdraw()
        replay(root, profile)
