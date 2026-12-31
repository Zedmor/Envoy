"""Exercise the installed game in a disposable, muted CK3 user profile."""

import argparse
import re
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from deploy import GAME, ROOT, configure, local_path, windows_path

sys.path.insert(0, str(ROOT / "companion"))
from bridge import COUNCIL

from simulate import Effects, forecast, reports

EXPECTED = {
    "matrix",
    "approved",
    "cancel",
    "sworn",
    "deferred",
    "defied",
    "honoured",
    "succession",
    "resistance",
    "redress",
    "tribute",
    "sovereign",
}


def matrix():
    source = (ROOT / "lab/matrix.txt").read_text()
    loops = "envoy_matrix_case = yes"
    voters, checks = [], []
    for role in COUNCIL:
        counter = f"envoy_counter_{role}"
        loops = f"""
        set_variable = {{ name = {counter} value = 0 }}
        while = {{
            count = 3
            change_variable = {{ name = {counter} add = 1 }}
            {loops}
        }}"""
        voters.append(f"""
        set_variable = {{ name = envoy_ballot_{role} value = var:{counter} }}
        if = {{ limit = {{ var:{counter} = 1 }} change_variable = {{ name = envoy_test_ayes add = 1 }} }}""")
        checks.append(f"has_variable = envoy_{role}")
        for index, side in enumerate(("hawks", "doves"), 1):
            test = f"is_target_in_variable_list = {{ name = envoy_{side} target = var:envoy_{role} }}"
            checks.append(f"""
            trigger_if = {{ limit = {{ var:{counter} = {index} }} {test} }}
            trigger_else = {{ NOT = {{ {test} }} }}""")
    return (
        source.replace("# ENVOY_MATRIX", loops)
        .replace("# ENVOY_VOTERS", "".join(voters))
        .replace("# ENVOY_CHECKS", "\n".join(checks))
    )


def compare(log):
    snapshots = {c.reason: c for c in reports(log)}
    before, after = snapshots["compare_before"], snapshots["compare_after"]
    votes = dict.fromkeys(before.members("council"), "nay")
    extra, people = forecast(Effects.read(), before, votes)
    if before.identity["tyranny"] + extra != after.identity["tyranny"]:
        raise AssertionError("The real engine and model disagree on tyranny")
    for role, (_, memory) in people.items():
        if before.people[role]["id"] != after.people[role]["id"] or memory != after.people[role]["memory"]:
            raise AssertionError(f"{role}: expected {memory}, got {after.people[role]['memory']}")
    print(f"Matched {len(people)} people across four memory values and +{extra:g} tyranny.", flush=True)


def available():
    code = """import ctypes as c
v=(c.c_uint64*8)()
v[0]=64
assert c.windll.kernel32.GlobalMemoryStatusEx(c.byref(v))
print(v[2]/2**30,v[4]/2**30)"""
    return tuple(map(float, subprocess.check_output(["python.exe", "-c", code], text=True).split()))


def batch(cases):
    source = (ROOT / "lab/engine.txt").read_text().replace("# ENVOY_EXTRA", "\n".join(cases.values()))
    for marker, position in (("WITNESSES", 1), ("DISSENT", 2)):
        commands = "\n".join(
            f"set_variable = {{ name = envoy_ballot_{r} value = {position} }}" for r in COUNCIL
        )
        source = source.replace("# ENVOY_" + marker, commands)
    return source


def verify_contacts(courts):
    from incoming import sender

    cases = [c for c in courts if c.campaign == 197604]
    if [c.reason for c in cases] != ["considering", "meeting", "considering_again", "sync"]:
        raise ValueError("An incoming message repeated or was not delivered.")
    first, visit, second, declined = cases
    if (
        first.incoming.get("topic") != "4"
        or first.incoming.get("accepted")
        or sender(visit, "meeting") != "chancellor"
        or second.incoming.get("topic") != "8"
        or second.incoming["person"] != second.people["spouse"]["id"]
        or declined.incoming
        or first.gold != declined.gold
        or first.people["spouse"]["opinion"] != declined.people["spouse"]["opinion"]
    ):
        raise ValueError("A private request changed speaker, gold or opinion.")
    print("Verified an unsolicited audience, replay, cooldown, a different speaker and a free refusal.")


def check_report(c):
    """Reject an invalid quarterly dispatch even if the game keeps running."""
    if not c.player_id or (c.business and not c.petitioner):
        raise ValueError(f"{c.date}: missing ruler or stale petition")
    if any(p["id"] == c.player_id for p in c.people.values()):
        raise ValueError(f"{c.date}: the ruler cannot be a member of their own audience")
    if c.business == "tribute" and c.gold < 30:
        raise ValueError(f"{c.date}: tribute would deplete reserves")
    for r in c.members("council"):
        for key, n in c.people[r]["memory"].items():
            if not (-20 if key in ("trust", "respect") else 0) <= n <= 20:
                raise ValueError(f"{c.date}: {r} out of bounds for {key}")


def audit_history(log, years):
    """Check the complete recorded run independent of the live polling interval."""
    from decimal import Decimal

    courts = reports(log)
    for c in courts:
        check_report(c)
    pending = {}
    purchases = begun = ended = 0
    done = False
    with log.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if "ENVOYTEST|END" in line:
                done = True
            if "ENVOY|" not in line or "[E]" in line:
                continue
            event, *values = line.split("ENVOY|", 1)[1].strip().split("|")
            begun += event == "BEGIN"
            ended += event == "END"
            if event == "TREASURY":
                pending[values[0]] = Decimal(values[-1].replace(",", "."))
            if event == "COMMISSION":
                if pending.pop(values[0]) - Decimal(values[-1].replace(",", ".")) != 5:
                    raise ValueError("NPC programme cost does not match the treasury")
                purchases += 1
    if (
        not done
        or pending
        or begun != ended
        or ended != len(courts)
        or len({(c.campaign, c.date) for c in courts}) < years * 4
    ):
        raise ValueError(
            f"Incomplete campaign. {begun} starts, {ended} ends, {len(courts)} complete reports."
        )
    return len(courts), purchases


def run(timeout=240, graphics=False, cases=(), lane=0, years=0, stories=True, journey=False):

    import fcntl

    home = local_path(
        subprocess.check_output(
            ["cmd.exe", "/d", "/c", "echo %USERPROFILE%"], cwd="/mnt/c", text=True
        ).strip()
    )
    name = "engine" if lane == 0 else f"engine-{lane}"
    if years:
        name = "engine-journey" if journey else "engine-history"
    profile = home / "AppData/Local/CK3Envoy" / name
    profile.mkdir(parents=True, exist_ok=True)
    lock = (profile / "engine.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    cases = {name: Path(path).read_text(encoding="utf-8-sig") for name, path in cases}
    if any(
        not re.fullmatch(r"[a-z0-9_]+", name)
        or name
        in EXPECTED
        | {"quiet", "mail", "meeting", "bargains", "intrigue", "seat", "incoming", "service", "returns"}
        for name in cases
    ):
        raise ValueError("Use a unique lowercase test name.")
    configure(profile, home / "Documents/Paradox Interactive/Crusader Kings III", True)
    # The legacy matrix exercises petitions and seasonal politics explicitly.
    from features import configure_stories

    configure_stories(profile, stories)
    from lab import missions

    missions.compile_orders(profile / "mod/living")
    if not graphics:
        # ArmyComposition is a GUI data model. CK3 cannot evaluate it without graphics.
        # Omit only this optional lookup in the disposable copy. Keep every script error fatal.
        politics = profile / "mod/living/common/scripted_effects/envoy_politics.txt"
        lines = politics.read_text(encoding="utf-8-sig").splitlines(keepends=True)
        politics.write_text(
            "".join(line for line in lines if "ENVOY|OWN_ARMY|" not in line), encoding="utf-8-sig"
        )
    expected = EXPECTED if stories else (EXPECTED - {"redress", "resistance"}) | {"quiet"}
    if years:
        if journey:
            from lab.journey import install_journey, verify_journey

            install_journey(profile / "mod/living")
        common = profile / "mod/living/common"
        # Treat the current holder as the player in the isolated observer profile only.
        strategy = profile / "mod/smarter/common"
        for path in [
            common / "on_action/envoy_court.txt",
            common / "scripted_triggers/envoy_terms.txt",
            common / "scripted_triggers/envoy_diplomacy.txt",
            strategy / "on_action/envoy_strategy.txt",
        ]:
            path.write_text(
                path.read_text(encoding="utf-8-sig").replace(
                    "is_ai = no", "this = title:c_campulung.holder"
                ),
                encoding="utf-8-sig",
            )
        snapshot = common / "scripted_effects/envoy_snapshot.txt"
        for path in (snapshot, strategy / "scripted_effects/envoy_strategy.txt"):
            path.write_text(
                path.read_text(encoding="utf-8-sig").replace(
                    "is_ai = yes is_adult = yes highest_held_title_tier",
                    "is_ai = yes NOT = { this = title:c_campulung.holder } is_adult = yes highest_held_title_tier",
                ),
                encoding="utf-8-sig",
            )
        snapshot.write_text(
            snapshot.read_text(encoding="utf-8-sig")
            .replace(
                "set_variable = { name = envoy_tmp_troops value = current_military_strength }",
                "set_variable = { name = envoy_observed_lord value = scope:envoy_player }\n        set_variable = { name = envoy_tmp_troops value = current_military_strength }",
            )
            .replace("GetOpinionOf(GetPlayer)", "GetOpinionOf(THIS.Var('envoy_observed_lord').Char)")
            .replace(
                "remove_variable = envoy_tmp_troops",
                "remove_variable = envoy_tmp_troops\n        remove_variable = envoy_observed_lord",
            ),
            encoding="utf-8-sig",
        )
        (common / "defines").mkdir(exist_ok=True)
        (common / "defines/zz_envoy_calendar.txt").write_text(
            "NGame = { GAME_SPEED_TICKS = { 2 1 0.5 0.0 0.0 } }\n", encoding="utf-8-sig"
        )
        (common / "on_action/zz_envoy_history.txt").write_text(
            (ROOT / "lab/history.txt").read_text().replace("END_YEAR", str(1066 + years)),
            encoding="utf-8-sig",
        )
    else:
        from lab import agreements, liege, mandates, obligations, service
        from lab.communication import fixture, verify, verify_invitations

        cases.update(
            incoming=(ROOT / "lab/incoming.txt").read_text(),
            service=service.fixture(),
            returns=obligations.fixture(),
            seat=liege.fixture(),
            intrigue=mandates.fixture(),
            bargains=agreements.fixture(),
            meeting=(ROOT / "lab/meeting.txt").read_text(),
            mail=fixture(),
        )
        (profile / "mod/living/common/scripted_effects/zz_envoy_matrix.txt").write_text(
            matrix(), encoding="utf-8-sig"
        )
        (profile / "mod/living/common/on_action/zz_envoy_engine.txt").write_text(
            batch(cases),
            encoding="utf-8-sig",
        )
    log = profile / "logs/debug.log"
    log.unlink(missing_ok=True)
    runner = profile.parent / f"{name}_runner.py"
    shutil.copyfile(ROOT / "companion/background.py", runner)
    cmd = [
        windows_path(GAME.parent / "binaries/ck3.exe"),
        f"-userdir={windows_path(profile)}/",
        "-debug_mode",
        "-nosound",
        "-skip",
        "-play=c_campulung",
        "-bookmark=bm_1066_hastings",
        "-skip_checksum",
        "-suppress_error_log",
        "-disable_encyclopedia",
        "-random_seed=1066",
        "-windowed",
    ]
    if not graphics:
        cmd.append("-nographics")
    if years:
        cmd.remove("-play=c_campulung")
        cmd.append("-handsoff")
    start = time.monotonic()
    last_change = start
    print("Starting CK3", "windowed" if graphics else "without graphics", profile, flush=True)
    proc = subprocess.Popen(["python.exe", windows_path(runner), *cmd], stdout=subprocess.PIPE, text=True)
    line = proc.stdout.readline().strip()
    print(line, flush=True)
    if not line.startswith("Lab PID "):
        raise SystemExit("No CK3 process")
    pid = int(line.split()[-1])
    try:
        min_free = float("inf")
        offset = 0
        if years:
            from bridge import Feed

            history = Feed(profile)
            courts = []
            faults = []

        while time.monotonic() - start < timeout:
            if lane == 2:
                free, commit = available()
                min_free = min(min_free, free)
                if free < 1 or commit < 1.5:
                    raise SystemExit("Low memory. Stopped only the second worker.")
            if log.exists():
                with log.open("rb") as fh:
                    fh.seek(offset)
                    txt = fh.read().decode("utf-8", "replace")
                    if years:
                        if fh.tell() > offset + 512:
                            last_change = time.monotonic()
                        offset = max(0, fh.tell() - 512)
                        if time.monotonic() - last_change > 145:
                            raise SystemExit("No new engine records in 145 seconds. Campaign incomplete.")
                if years:
                    for kind, data in history.poll():
                        if kind == "COURT":
                            check_report(data)
                            courts.append(data)
                            if len(courts) % 4 == 1:
                                print(
                                    data.date,
                                    len(courts),
                                    data.player,
                                    data.gold,
                                    sorted(data.states),
                                    flush=True,
                                )
                    if history.error and history.error not in faults:
                        faults.append(history.error)

                if "ENVOYTEST|END" in txt:
                    records = [
                        s.split("ENVOYTEST|", 1)[1]
                        for s in txt.splitlines()
                        if "[D]" in s and "ENVOYTEST|" in s
                    ]
                    checks = {s[5:] for s in records if s.startswith("PASS|")}
                    print(name, f"{time.monotonic() - start:.1f}s", *records, flush=True)
                    errors = (profile / "logs/error.log").read_text(encoding="utf-8", errors="replace")
                    relevant = [
                        s
                        for s in errors.splitlines()
                        if "envoy" in s.lower() or "interaction_declare_war.gui" in s
                    ]
                    if years:
                        if (
                            relevant
                            or faults
                            or len(courts) < 4 * years
                            or len({(c.campaign, c.date) for c in courts}) < 4 * years
                        ):
                            raise SystemExit(
                                f"Campaign check failed {len(courts)} reports, {faults}, {relevant[:8]}"
                            )
                        count, purchases = audit_history(log, years)
                        if journey:
                            verify_journey(log)
                        print(
                            f"Reached {courts[-1].date} with {count} reports, {purchases} NPC commissions",
                            flush=True,
                        )
                        return
                    if relevant or (expected | set(cases)) - checks or "END" not in records:
                        raise SystemExit(
                            f"Missing {(expected | set(cases)) - checks}. Errors {relevant[:6]}"
                        )
                    if "diplomacy" in cases:
                        if "EXPIRED" not in records:
                            raise ValueError("An expired counteroffer took effect.")
                        missions.verify(reports(log))
                    verify(txt, stories)
                    verify_invitations(txt, reports(log))
                    agreements.verify(reports(log))
                    mandates.verify(reports(log))
                    liege.verify(reports(log))
                    service.verify(reports(log))
                    obligations.verify(reports(log))
                    verify_contacts(reports(log))
                    compare(log)
                    if lane == 2:
                        print(f"Minimum sampled free RAM {min_free:.1f} GiB")
                    return
            if proc.poll() is not None:
                raise SystemExit("CK3 exited before the native suite completed")
            time.sleep(1)
        raise SystemExit("No result in time. Check the engine log.")
    finally:
        ps = f"""$game = Get-CimInstance Win32_Process -Filter 'ProcessId={pid}'
if ($game.Name -eq 'ck3.exe' -and $game.CommandLine -like '*CK3Envoy/{name}/*') {{ Stop-Process -Id $game.ProcessId }}"""
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], check=True)
        proc.wait(timeout=15)


if __name__ == "__main__":

    def terminate(signum, _frame):
        # Let run() stop its own CK3 instance on a supervisor cancellation.
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, terminate)
    parser = argparse.ArgumentParser()
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument(
        "--journey",
        action="store_true",
        help="Watch one guest and one courier travel on CK3's clock in a separate year-long test",
    )
    parser.add_argument(
        "--no-stories",
        action="store_true",
        help="Check the default play profile without Envoy petitions or seasonal stories",
    )
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument(
        "--case",
        nargs=2,
        action="append",
        metavar=("NAME", "SCRIPT"),
        default=[],
        help="Append a trusted CK3 player-scope assertion script before the default checks",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        choices=(1, 2),
        default=1,
        help="Headless profiles, one per worker. Extra cases are divided across them.",
    )
    parser.add_argument(
        "--years", type=int, default=0, help="Run a separate long campaign for this many game years"
    )
    args = parser.parse_args()
    if args.journey:
        if args.years:
            parser.error("--journey runs its own one-year campaign")
        args.years, args.no_stories = 1, True
    if args.years and (not 1 <= args.years <= 300 or args.jobs != 1 or args.windowed or args.case):
        parser.error("--years needs one headless campaign without synthetic cases")
    if len({k for k, v in args.case}) != len(args.case):
        parser.error("Duplicate case name")
    if args.jobs == 1:
        run(
            args.timeout,
            args.windowed,
            args.case,
            years=args.years,
            stories=not args.no_stories,
            journey=args.journey,
        )
    else:
        if args.windowed:
            parser.error("Parallel runs use headless mode")
        free, commit = available()
        if free < 8 or commit < 9:
            parser.error(f"Only {free:.1f} GiB RAM and {commit:.1f} GiB commit available. Use one worker.")
        print(f"Starting with {free:.1f} GiB free.")
        start = time.monotonic()
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [
                pool.submit(run, args.timeout, False, args.case[i::2], i + 1, stories=not args.no_stories)
                for i in range(2)
            ]
            for job in jobs:
                job.result()
        print(f"Both workers finished in {time.monotonic() - start:.1f}s including cleanup.")
