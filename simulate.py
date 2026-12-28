"""Fast offline political regression model. No game process, TK or model calls."""

import argparse
import itertools
import re
import sys
import time
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

from deploy import GAME, ROOT

sys.path.insert(0, str(ROOT / "companion"))
from bridge import Feed, resolution_script
from politics import MEMORY, majority

from lab.example_court import example


def reports(path):
    feed = Feed(ROOT)
    feed.path = path
    items = [v for k, v in feed.poll() if k == "COURT"]
    if feed.error or not items:
        raise ValueError(feed.error or f"No complete court in {path}")
    return items


def value(text, key):
    match = re.search(r"\b" + re.escape(key) + r"\s*=\s*(-?\d+(?:\.\d+)?)\b", text)
    if not match:
        raise ValueError(f"No numeric value for {key}")
    return float(match[1])


@dataclass(frozen=True)
class Effects:
    tyranny: float
    memory: dict
    opinion: dict

    @classmethod
    def read(cls):
        # Read our actual game-side data. Reject edits to syntax we don't model.
        root = ROOT / "living/common"
        text = (root / "scripted_effects/envoy_politics.txt").read_text()
        opinions = (root / "opinion_modifiers/envoy_opinion.txt").read_text()
        memory = {}
        for name, body in re.findall(
            r"add_opinion\s*=\s*\{[^}]*modifier\s*=\s*(envoy_\w+)[^}]*\}\s*envoy_shift\s*=\s*\{([^}]*)\}",
            text,
        ):
            memory[name] = tuple(int(value(body, k)) for k in ("TRUST", "RESPECT", "FEAR", "GRUDGE"))
        opinion = {
            name: int(value(body, "opinion"))
            for name, body in re.findall(r"(envoy_\w+)\s*=\s*\{([^}]*)\}", opinions)
            if name in memory
        }
        required = {"envoy_endorsed", "envoy_defied", "envoy_overruled", "envoy_perjury", "envoy_faithful"}
        if required - set(memory) or required - set(opinion):
            raise ValueError("Update the simulator for the new opinion or memory rules")
        return cls(value(text, "add_tyranny"), memory, opinion)


def forecast(effects, c, votes, *, oath=None, declare=True):
    """Effects directly attributable to this vote, excluding unrelated daily changes."""
    members = c.members("council")
    if not members or set(votes) != set(members) or set(votes.values()) - {"aye", "nay", "abstain"}:
        raise ValueError("Need one ballot per person")
    override = not majority(votes)
    broken = declare and ("oath" in c.states if oath is None else oath)
    results = {}
    for role in members:
        old = c.people[role].get("memory", {})
        memory = [old.get(k, 0) for k in MEMORY]
        opinion = 0
        modifiers = []
        if declare and votes[role] != "abstain":
            modifiers.append(
                "envoy_endorsed"
                if votes[role] == "aye"
                else "envoy_defied"
                if override
                else "envoy_overruled"
            )
        if broken:
            modifiers.append("envoy_perjury")
        for modifier in modifiers:
            opinion += effects.opinion[modifier]
            memory = [
                min(20, max(-20 if i < 2 else 0, old + delta))
                for i, (old, delta) in enumerate(zip(memory, effects.memory[modifier], strict=True))
            ]
        results[role] = (opinion, dict(zip(MEMORY, memory, strict=True)))
    return effects.tyranny if declare and override else 0, results


def replay(effects, name):
    courts = reports(ROOT / "validation" / (name + ".txt"))
    before = next(c for c in reversed(courts) if c.reason in ("war", "authorised"))
    after = next(c for c in courts if c.reason == "declared")
    import json

    turns = json.loads((ROOT / "validation" / (name + ".json")).read_text())
    ballot = next(e for e in reversed(turns) if e.get("measure") == "war")
    votes = ballot["votes"]
    tyranny, results = forecast(effects, before, votes)
    if after.identity["tyranny"] - before.identity["tyranny"] != tyranny:
        raise AssertionError("Tyranny differs from the real declaration")
    for role, (_, memory) in results.items():
        if after.people[role]["id"] != before.people[role]["id"] or memory != after.people[role]["memory"]:
            raise AssertionError(
                f"{role} differs from the real declaration: {memory} vs {after.people[role]['memory']}"
            )
    return len(results)


def installed_rules(game):
    """Read relevant numbers locally. No copies of game files are bundled."""
    defines = (game / "common/defines/00_defines.txt").read_text(encoding="utf-8-sig")
    mods = (game / "common/modifiers/00_basic_modifiers.txt").read_text(encoding="utf-8-sig")
    cutoffs = re.search(r"COUNTY_CONTROL_LEVEL_CUTOFFS\s*=\s*\{([^}]*)\}", defines)
    if not cutoffs:
        raise ValueError("Control cutoffs missing in this version")
    levels = list(map(float, cutoffs[1].split()))
    modifiers = {
        int(n): {
            k: float(v)
            for k, v in re.findall(
                r"\b(all_tax_mult|levy_size|monthly_barter_goods_mult)\s*=\s*(-?[\d.]+)", body
            )
        }
        for n, body in re.findall(r"\bcounty_control_level_(\d+)\s*=\s*\{([^}]*)\}", mods)
    }
    if set(modifiers) != set(range(len(levels))):
        raise ValueError("Control table changed. Recheck installed definitions.")
    return {
        "baseline": value(defines, "COUNTY_CONTROL_DEFAULT_BASELINE"),
        "speed": value(defines, "COUNTY_CONTROL_BASE_MONTHLY_CHANGE"),
        "tyranny_monthly": value(defines, "TYRANNY_MONTHLY_CHANGE"),
        "levels": levels,
        "modifiers": modifiers,
    }


def control(rules, initial, baseline, months, watch=False):
    """Isolated contribution of control. No council, building or realm bonuses."""
    if not 0 <= initial <= 100 or not 0 <= baseline <= 100 or not 0 <= months <= 1200:
        raise ValueError("Out of range")
    native = (ROOT / "living/common/modifiers/envoy_programs.txt").read_text()
    extra = value(native, "control_baseline_add")
    change = value(native, "monthly_control_change_when_below_baseline_add")
    current = initial
    for month in range(months):
        active = watch and month < 36
        target = min(100, baseline + (extra if active else 0))
        rate = rules["speed"]
        current = (
            min(target, current + rate + (change if active else 0))
            if target > current
            else max(target, current - rate)
        )
    current = round(current, 5)
    tier = bisect_right(rules["levels"], current) - 1
    return current, rules["modifiers"][tier]


def sweep(c, effects):
    members = c.members("council")
    if not members:
        raise ValueError("No seated councillors")
    n = 0
    for options in itertools.product(("aye", "nay", "abstain"), repeat=len(members)):
        votes = dict(zip(members, options, strict=True))
        if c.reason == "war":
            script = resolution_script(c, "war", votes)
            if any(x in script for x in ("start_war", "add_tyranny", "add_gold")):
                raise AssertionError("Mandate must not start a war, charge tyranny or change gold")
            code = 1 if options.count("aye") > len(members) // 2 else 2
            if f"name = envoy_motion value = {code} " not in script:
                raise AssertionError("Bridge and tally disagree")
        for oath, declare in itertools.product((False, True), repeat=2):
            tyranny, result = forecast(effects, c, votes, oath=oath, declare=declare)
            if bool(tyranny) != (declare and options.count("aye") <= len(members) // 2):
                raise AssertionError("Wrong price of overruling")
            if not declare and any(delta for delta, _ in result.values()):
                raise AssertionError("Cancellation has a cost")
            n += 1
    return n


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--log", type=Path, help="Use the last complete CK3 dispatch for the scenario sweep"
    )
    parser.add_argument("--game", type=Path, default=GAME)
    parser.add_argument("--control", type=float, default=35)
    parser.add_argument("--baseline", type=float)
    parser.add_argument("--months", type=int, default=36)
    args = parser.parse_args()
    start = time.perf_counter()
    effects = Effects.read()
    recorded = all((ROOT / "validation" / (name + ".txt")).exists() for name in ("defiance", "assent"))
    if recorded:
        checked = sum(replay(effects, name) for name in ("defiance", "assent"))
        print(f"{checked} character memories and both tyranny results match the recorded games.")
    if args.log:
        c = reports(args.log)[-1]
    elif recorded:
        c = next(c for c in reports(ROOT / "validation/defiance.txt") if c.reason == "war")
    else:
        c = example()
        c.reason = "war"
        c.enemy = {"id": 888, "name": "Count Robin"}
        c.cause = "Claim"
        print("Using the synthetic six-seat court.")
    n = sweep(c, effects)
    print(f"{n:,} ballot scenarios for {len(c.members('council'))} distinct voters.")
    if args.game.is_dir():
        rules = installed_rules(args.game)
        baseline = rules["baseline"] if args.baseline is None else args.baseline
        print(
            f"Installed baseline {rules['baseline']:g}. Base monthly tyranny {rules['tyranny_monthly']:+g}."
        )
        for watch in (False, True):
            amount, mods = control(rules, args.control, baseline, args.months, watch)
            print(
                f"{'Watch' if watch else 'Ordinary'} after {args.months} months, control {amount:g}, control contribution to holding tax {mods.get('all_tax_mult', 0):+.0%}"
            )
    else:
        print("CK3 data unavailable. Skipped installed control and tyranny rules.")
    print(f"Elapsed {time.perf_counter() - start:.3f}s")


if __name__ == "__main__":
    main()
