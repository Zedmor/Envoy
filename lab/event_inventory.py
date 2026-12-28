"""Count stock CK3 event definitions, not firings or the player's DLC access."""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from event_windows import MAX_CHOICES, WINDOWS

# Skip comments and quoted text. Only top-level fields of an event count.
_TOKEN = re.compile(r'#[^\n]*|"(?:\\.|[^"\\])*"|[{}=]|[^\s{}=#"]+')


def scan(source):
    depth = 0
    prior = current = ""
    name = None
    fields = {}
    for m in _TOKEN.finditer(source):
        tok = m[0]
        if tok.startswith("#"):
            continue
        if tok == "{":
            if depth == 0 and current == "=" and re.fullmatch(r"[\w.]+\.\d+", prior):
                name, fields = prior, {"choices": 0}
            elif depth == 1 and name and current == "=" and prior == "option":
                fields["choices"] += 1
            depth += 1
        elif tok == "}":
            depth -= 1
            if depth == 0 and name:
                yield name, fields
                name = None
        elif depth == 1 and name and current == "=" and prior in ("type", "hidden", "window", "scope"):
            fields[prior] = tok.strip('"')
        prior, current = current, tok


def inventory(game):
    windows = Counter()
    folders = Counter()
    files = sorted((game / "events").rglob("*.txt"))
    examples = []
    count = 0
    for f in files:
        for name, data in scan(f.read_text(encoding="utf-8-sig")):
            count += 1
            typ = data.get("type", "character_event")
            window = data.get("window", typ)
            if data.get("hidden") == "yes":
                windows["hidden"] += 1
                continue
            windows[window] += 1
            if typ in WINDOWS and window in WINDOWS and 2 <= data["choices"] <= MAX_CHOICES:
                loc = f.relative_to(game / "events").as_posix()
                folders[loc] += 1
                examples.append((name, loc, window, data["choices"]))
    return files, count, windows, folders, examples


if __name__ == "__main__":
    from deploy import GAME

    parser = argparse.ArgumentParser()
    parser.add_argument("--game", type=Path, default=GAME)
    parser.add_argument("--list", type=Path)
    args = parser.parse_args()
    files, total, windows, folders, examples = inventory(args.game)
    print(
        f"{len(files)} files, {total} definitions. {len(examples)} candidate events in {len(folders)} files."
    )
    print(windows)
    print(Counter(r[2] for r in examples))
    print("By file, for selected diplomacy and political topics")
    for k, v in folders.most_common():
        if re.search(
            "faction|diploma|interaction_events/|war_events/|relations_events/|hostage|truce|tribut|petition|councillor_task_events/chancellor",
            k,
        ):
            print(k, v)
    if args.list:
        args.list.write_text(
            "event\tpath\twindow\toptions\n" + "".join("{}\t{}\t{}\t{}\n".format(*r) for r in examples)
        )
