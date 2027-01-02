# Developing Envoy

[Architecture](ARCHITECTURE.md) · [Playtest](PLAYTEST.md) · [Publishing](PUBLISHING.md) · [Ideas](../IDEAS.md)

Start with the automated suite. It runs on a clean checkout without Steam, a game installation, saves, an AI account or a display. Use a real game separately for CK3 script behaviour, visual inspection and the model connection.

## Run the offline suite

Use Python 3.11 or newer with SQLite and Tcl/Tk. Ubuntu users may need `python3-tk` and `python3-venv`. These commands run from the repository root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
export PYTHONUTF8=1 CK3_GAME=__no_game__
python -m ruff check .
python -m ruff format --line-length 108 --check .
python -m coverage run -m unittest discover -s tests -v
python -m coverage run --append simulate.py
python -m coverage report --show-missing --fail-under=60
python -m coverage report --include="*/annotations.py,*/app.py,*/bridge.py,*/claude_api.py,*/claude_code.py,*/confidences.py,*/council.py,*/hints.py,*/launch.py,*/native.py,*/stream.py" --fail-under=80
python -m coverage report --include="*/politics.py,*/rulings.py,*/deliberation.py" --fail-under=85
python -m coverage report --include="*/courier.py,*/diplomacy.py,*/research.py,*/bargains.py,*/intrigue.py,*/sittings.py,*/incoming.py,*/estates.py,*/obligations.py" --fail-under=80
```

On Windows use `py -3.12 -m venv .venv`, `.venv\Scripts\Activate.ps1` and set `$env:PYTHONUTF8 = '1'` and `$env:CK3_GAME = '__no_game__'` in PowerShell. The `python -m` commands are the same. A quick check with only the standard library is `python -m unittest discover -s tests -v`.

Remove the temporary game-path override before switching back to local game testing. In Ubuntu use `unset CK3_GAME`, or restore your custom path.

### What CI checks

[GitHub Actions](https://github.com/Zedmor/Envoy/actions/workflows/tests.yml) runs the [workflow](../.github/workflows/tests.yml) on pushes, pull requests, manual dispatch and a weekly Monday schedule at 08:17 UTC. Ubuntu runs Python 3.11, 3.12 and 3.13. Windows runs Python 3.12. Jobs have read-only repository access. The test suite uses no game or model credentials.

| Area | What a regression looks like | Where to start |
| --- | --- | --- |
| NPC approaches | Opening an Inbox sends a message, the wrong person speaks, or a refusal costs gold | [Initiative tests](../tests/test_incoming.py), [game fixture](../lab/incoming.txt) |
| Serving a liege | A councillor votes twice, sees private business or keeps authority after dismissal | [Ballot tests](../tests/test_sittings.py), [CK3 appointment](../lab/liege.py) |
| Political rules and war | A tie passes, a broken oath is free or the wrong councillor reacts | [Politics](../tests/test_politics.py), [engine](../tests/test_engine.py), [simulation](../simulate.py) |
| Events and relationships | A disabled option is recommended, an old ruling fires twice or dissenters ally after one disagreement | [Hearings](../tests/test_event_council.py), [rulings](../tests/test_rulings.py) |
| Diplomatic missions | A private assurance sways a vote, an expired demand spends gold or a recall fails | [Orders](../tests/test_diplomacy.py), [CK3 case](../lab/diplomacy.txt) |
| Public records | A speaker denies starting a war, counts potential allies or remembers a future event | [War and memory tests](../tests/test_realm.py) |
| Separate peace | The wrong war or ruler is targeted, a group agrees, or payment precedes a confirmed withdrawal | [Scope checks](../tests/test_separate_peace.py), [letter tests](../tests/test_correspondence.py) |
| Direct offers | A counteroffer signs the original request, a later official inherits a deal or construction charges twice | [Agreement tests](../tests/test_bargains.py), [CK3 fixture](../lab/agreements.py) |
| Council and private diplomacy | A confidential appeal leaks, an expired truce changes price or a payment retries | [Sessions](../tests/test_sessions.py), [voting](../tests/test_envoy.py), [petitions](../tests/test_petitions.py) |
| Meetings and couriers | A seated guest votes twice, a successor inherits a letter or a private draft reaches a group | [Correspondence](../tests/test_correspondence.py) |
| Streaming and native controls | An unfinished vote appears, an old button works, a long Russian name overflows | [Stream](../tests/test_stream.py), [native interface](../tests/test_native.py) |
| Distribution | An update overwrites settings, a template changes, a translation or screenshot disappears | [Installer](../tests/test_install.py), [repository checks](../tests/test_distribution.py) |

The four thresholds measure **combined line coverage** for each named group. The overall figure includes the Windows launcher, older Tk interface, local engine harness and lab helpers. CI also enumerates all 729 three-way ballots in a six-person court under four combinations of oath and declaration state. The 2,916 cases use deterministic inputs. They do not predict how a character will vote.

A few additional checks require locally installed data or private replays in `validation/`. They are explicitly skipped on public runners. Most tests use [an invented court](../lab/example_court.py). For a regression, reduce the failing state to a small invented example so the check can run publicly. Keep private campaigns out of commits and CI artifacts.

### Reproduce one failure

```sh
python -m unittest discover -s tests -p 'test_sessions.py' -v
python lab/visuals.py /tmp/envoy-layouts
```

The visual generator produces 48 inert panels in two languages. On a machine with a deployed profile, pass `--metrics PATH_TO_ADVANCES_JSON` to use the measured local font widths. Tests check dimensions, wrapping, command removal and the rendered text structure. Review the live interface at different UI scales as well. These files are layout fixtures and have no working buttons.

### Verify war conversations in a disposable campaign

Find a ruler leading one war and helping in another. Compare their explanation, each side’s total and the named regiments to the two war screens on the same game date. Test a declaration, a new ally and a resolution between visits. Reopen the letter after changing the recipient’s office. Repeat with a save predating the declaration.

For separate peace, save a copy before offering terms to a secondary opponent in a supported land war. Check refusal, an expired war, insufficient funds and a different leader before testing both prices. On approval, verify the participant disappears, both leaders remain, only the agreed price moves once, the truce lasts one year and the appropriate leader resents the departing ally. Retry the old letter and verify no further charge. Check for CK3 script errors and inspect the proposal and receipt in both languages.

## Run the real game

Use the [installed setup](INSTALL.md). Leave the normal play profile closed during deployments because the profiles share controller files. The real game checks run on a local Windows machine in separate directories.

| Command from WSL | Purpose |
| --- | --- |
| `python3 doctor.py` | Rebuild templates in a temporary folder and verify prerequisites. |
| `python3 lab/event_inventory.py --list /tmp/envoy-events.tsv` | Count candidate events and inspect which window types a game update changed. |
| `python3 simulate.py --control 35 --baseline 50 --months 12` | Read the installed rules and isolate control changes for a county. |
| `python3 engine.py --no-stories` | Check meetings, live enquiries, courier acknowledgements, voting, war vassals and oath settlement with a pending petition carried into the default launch mode. |
| `python3 engine.py --case control lab/control.txt` | Run the installed game with `-nographics`, a 1066 start, scripted checks and a temporary test hook. |
| `python3 engine.py --no-stories --case diplomacy lab/diplomacy.txt` | Check refusal, a counteroffer, changed authority, replay, a 15-gold truce, an assurance and a military report. |
| `python3 engine.py --journey` | Run one year on a separate observer profile. Verify the invited guest’s round trip, a reciprocal visit to the same character, both returns, a missed encounter, both courier timers and a diplomatic report on days 2, 4, 7 and 70. |
| `python3 engine.py --years 12 --timeout 600` | Audit quarterly reports in an isolated hands-off campaign. A stalled or incomplete run fails. |

The headless runner uses the original executable. It checks game effects, including all 729 ballots, and cannot show a GUI. Prefer grouping cases in one process. `--jobs 2` is available for separate test worlds if the memory checks allow it. A hands-off test substitutes the observed ruler for some player checks in its own profile. The ruler remains under game AI control.

Both short runs first run the [intrigue fixture](../lab/mandates.py). It assigns a real scheme slot, rejects a wrong serial and a second commission, checks the gold transfer, then verifies an introduction, endorsement, hook and prestige award at the same court. It also convenes two local agents, excludes a distant agent and tests that an invalid roster blocks the meeting. The runs then exercise [direct agreements](../lab/agreements.py) before the [meeting fixture](../lab/meeting.txt) and [communication checks](../lab/communication.py). The meeting fixture asks two friends at the same location to join. The original guest’s rival refuses. The test verifies the exact witnesses across admission, refusal, dismissal and a new meeting. The harness also verifies the data CK3 emits for eight requests, including a public household roll and a marshal report without accounts, opens a French war council, advances the outward and return timers separately and repeats courier operations to check idempotency. It checks that the war guests match the invited lords in order, with no duplicates or sitting councillors among them. The same-day check rejects repeated goodwill and accepts an offence. The default harness also tests optional stories and the 15-gold truce. The `--no-stories` fixture signs the 9-gold counteroffer instead. Both truces are available in either play mode. It does not change the launcher choice in the play profile.

The [service fixture](../lab/service.py) gives the direct liege enough gold to fund a watch. It checks an incoming request and free refusal, wrong county, changed counterparty, split costs and duplicate submissions. The [offline tests](../tests/test_estates.py) cover both sides of watch and wartime agreements, speaker interests, reserves, private audiences and approval.

The [obligation fixture](../lab/obligations.py) starts with an existing wartime favour and signs a watch in the opposite direction. It checks the reminder, unsupported and duplicate demands, the exact prestige transfer, the opinions of councillors, emergency relief and an obsolete messenger. [Offline checks](../tests/test_obligations.py) cover both ranks and both directions, including a character with no affordable return, a refusal, a late reply and a third listener.

For a graphical smoke test, check the startup log for Envoy diagnostics before opening the council. The engine runner loads extra scripted orders at startup. The normal game first reads those orders at signing. Check that the sidebar, attached terms and receipt name the same service, and that only the settled favour disappears.

To add a trusted CK3 case, copy the pattern in [lab/control.txt](../lab/control.txt). Emit `debug_log = "ENVOYTEST|PASS|my_check"` only when the desired assertion is true, then run `python3 engine.py --case my_check lab/my_check.txt`. Each extra effect runs in the same world before the main suite. Use separate runs for changes to titles or council membership.

### Diplomatic mission checks

[The short case](../lab/diplomacy.txt) exercises the outbound and return effects synchronously. It simulates expiry by removing the counteroffer and loss of authority by removing the named officer. The optional case uses the 15-gold mission in place of the final direct payment. It creates a friendly alliance in the disposable court. [The verifier](../lab/missions.py) compares the private report to the same ruler in CK3’s war roll. It also registers examples of generated inbox commands in a lab-only scripted GUI so the engine can check the syntax before play. The observer run checks actual delayed events and the 60-day lifetime.

CK3 owns the mission through character variables, an order number copied into both delayed events and a war reference for participation. [The controller](../companion/diplomacy.py) builds a limited set of orders from the current ticket. The language model can discuss a proposal and request disclosed evidence. A generated answer cannot sign, pay, reveal a letter or join a war. [Offline tests](../tests/test_diplomacy.py) use invented names and deterministic replies.

For a manual test, take an ally’s private assurance into a hearing, then disclose it and reopen the same case. Compare the marshal’s vote and check that CK3 has called nobody. After declaring, invite a different ally first, then the signatory. Only the signatory should earn credit. Join a later defence to settle it. Repeat with a transferred war or expired pledge and confirm that no new debt appears. Test rival diplomacy separately with the switch off and on.

### Visual and dialogue smoke test

The optional lab supervisor uses `pycaw` in Windows Python to mute the test session. From WSL run

```sh
python.exe -m pip install pycaw
ENVOY_LAB_COUNCIL=1 WSLENV="ENVOY_LAB_COUNCIL:$WSLENV" python3 deploy.py --lab --start
```

This lab uses a small window and a separate 1066 campaign. Set `ENVOY_TEST_ENGLISH=1` for English settings or `ENVOY_TEST_WIDE=1` for the wide layout. Dialogue in this lab uses the real subscription. Test a long name, a multiline message, a 2–8 option hearing, a cancelled signature, a private appeal and a change of court while busy. Verify actual opinion, prestige and treasury values after each confirmation. Check the profile's logs locally and keep raw data private.

### Dialogue engines

The default launcher selects Codex. Check Claude Code with `python3 doctor.py --engine claude-code` or the API path with `python3 doctor.py --engine claude`. A local setup check never calls the model. [Claude transport tests](../tests/test_claude.py) supply synthetic event streams at the HTTPS boundary, including partial Cyrillic dialogue, private letters, votes, hearing choices, refused requests and cancellation. The same tests check that a letter stays out of a later public prompt and an error never retries on Codex.

[Claude Code tests](../tests/test_claude_code.py) exercise the sign-in checks, the Windows to Ubuntu handoff, streamed Russian letters, ballots, hearings and cancellation. The fixtures cover missing authentication, an API key in place of a plan login, a mismatched session, unexpected tools and an unsuccessful child process. These tests simulate the command boundary and require no Claude installation.

For an authorised live Claude check, use a disposable campaign. Choose either your own signed-in Claude Code installation or the API launcher with your own API key. Check the applicable plan limits or API billing. Verify that a partial response shows only speech, that a completed letter changes the intended character's opinion once, and that a failed request leaves the draft available. Do not commit live prompts or server responses.

### Correspondence checks

Use the [fifteen-gold negotiation](PLAYTEST.md#fifteen-gold-for-peace) as a reference. Dialogue and votes will vary across runs.

| Exercise | What to verify |
| --- | --- |
| Write in council, switch to a private letter, then return | The drafts differ. Test Enter and Send separately. A successful submission clears only the original text. A failed generation leaves the draft recoverable. |
| Read a busy thread at compact and wide scales | Scroll the people list and the conversation independently. Follow a linked name and return. Check long labels, icon spacing, hover help and the thirteenth exchange. |
| Seek advice on a private offer | The adviser alone gets a reaction. Only explicitly selected facts appear in the question. The private offer remains in the inbox. Test the prompt with a mock in [test_sessions.py](../tests/test_sessions.py). |
| Sound out a councillor, call a vote and seek a pledge | Check the displayed majority and remaining contacts. The pledge requires another ballot. Change a seat before ratification and verify the old signature cannot be used. |
| Open Sway from a letter | Confirm that CK3 targets the correct character. Cancel and verify no scheme starts. An existing scheme should prevent another attempt where CK3 disallows it. |

For diagnosis, follow the court ticket through `BEGIN`, `NATIVE` or `WORDS` and the resulting `REACTION` records. A repeated callback must consume the command once. Keep raw logs local. They contain the letters themselves.

## Extending the mod

1. Define eligibility and effects in [CK3 scripts](../living/common). Recheck them at execution, especially the person, target, balance, cooldown and campaign.
2. Extend the [report parser and allowed commands](../companion/bridge.py). Choose a small, explicit schema. Keep free text out of CK3 commands.
3. Add political and dialogue rules. Decide who can know each fact, whether a promise binds the vote and what happens when someone changes office.
4. Add English and Russian labels, a forecast, an explicit confirmation for paid actions and a game receipt. Render long and short variants.
5. Add a failing test for the original problem and cover a successful use, stale state, repeated clicks and interrupted generation. Run the offline suite and then reproduce the outcome in the lab.

After a CK3 update, begin with the doctor and event inventory. Check declaration, event selection, faction, building and marriage anchors. Compare scripted effects against the installed game and inspect one event in each language before changing the supported version.
