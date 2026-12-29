# Install Envoy on Windows

[Overview](../README.md) · [Player guide](PLAY.md) · [How data travels](ARCHITECTURE.md#privacy-and-boundaries)

The tested setup uses the Steam edition of **Crusader Kings III 1.21.2** on Windows, Windows Python 3.12 and Ubuntu in WSL. The launcher uses `-filewatcher` for live GUI updates with debug mode off. Use a fresh, single-player, non-Ironman campaign. Keep a backup of anything you care about before installing an update. The checksum changes.

## Check the two Python installations

| Where | What you need | How Envoy uses it |
| --- | --- | --- |
| Windows | Steam and a working CK3 installation. Start the unmodified game once, apply your preferred display, audio and language settings, then close it. | Supplies the game, current GUI templates and initial settings. |
| Windows | Python 3.11+ with Tcl/Tk, SQLite, `python.exe` and `pythonw.exe` on PATH. | Runs the hidden controller. A separate conversation window is unnecessary. |
| WSL | A distribution named `Ubuntu` with `/usr/bin/python3` version 3.11+, Git and Windows interop. | Generates local overrides and runs the Codex bridge. Other distro names need code changes. |
| WSL, default engine | Codex CLI at `/usr/bin/codex`, signed in with your own ChatGPT account. | Generates dialogue using `gpt-6.3-astra`. Your account must have access to that exact model. |
| WSL, optional engine | The unmodified Claude Code CLI with your own Claude account. | Runs the Sonnet model selected by the CLI’s `sonnet` alias. |
| Windows, optional engine | A personal Anthropic API key with access to `claude-sonnet-5-6`. | Generates dialogue through Anthropic's separately billed Messages API. |

From Windows PowerShell, check `wsl.exe --list --verbose`. If you need Ubuntu, use `wsl.exe --install -d Ubuntu`, finish the prompts, and restart Windows if requested. In Ubuntu, install the local helpers.

```sh
sudo apt update
sudo apt install git python3 python3-tk python3-pil
/usr/bin/python3 --version
python.exe -c "import tkinter, sqlite3; print(tkinter.Tcl().eval('info patchlevel'))"
```

Pillow lets the installer measure CK3's installed typeface. The panel uses estimated character widths when Pillow is absent. Tcl/Tk in Ubuntu is useful for the [offline tests](DEVELOPMENT.md).

## Choose your engine

Deployment installs a launcher menu and direct shortcuts for all three providers. The choice lasts until you quit CK3. Look under the chamber title or at the top of a hearing to confirm which engine is active. Switching launchers keeps the same local saves and history. **The next request can share relevant earlier exchanges with the newly chosen provider.** Use a separate campaign if you want to keep histories apart.

### Codex in Ubuntu (default)

Follow the [Codex CLI installation guide](https://developers.openai.com/codex/cli/) and choose **Sign in with ChatGPT**. Check the exact executable used by the bridge.

```sh
command -v codex
/usr/bin/codex login
/usr/bin/codex login status
```

If the CLI is installed elsewhere, make it available at the expected path and check that it works when launched from Windows. The launcher uses a noninteractive shell environment. A shell alias alone will have no effect. Keep login files in your own WSL account. The Codex launcher has no field for an OAuth token or an API key.

**Check model access before starting a long campaign.** A successful login does not establish Astra access. Access and usage limits can vary. A failed request with any engine can prevent a war council from completing. No automatic provider switch occurs.

### Use your own Claude Code installation (experimental)

1. In Ubuntu, [install Claude Code](https://code.claude.com/docs/en/setup) if necessary. Envoy checks `~/.local/bin/claude` first, then the usual system binary directories. We exercised the CLI protocol with version 2.1.267.
2. Run `claude auth login` in Ubuntu and choose your Claude account. Finish sign-in with Anthropic. Never paste login codes or tokens into Envoy. Review [plan usage and extra charges](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan) before playing. The executable runs locally and sends the conversation to Anthropic.
3. From the checkout, run `python3 doctor.py --engine claude-code`, then `python3 deploy.py`. Open **Play Envoy - Claude Code.cmd** under `%LOCALAPPDATA%\CK3Envoy`. Alternatively run `python3 deploy.py --start --engine claude-code`.
4. Look for **Claude Code · Sonnet** in the chamber. If sign-in fails, CK3 stays closed. Check `claude auth status` privately in Ubuntu. A conflicting key or custom provider can stop the plan launcher. The API option below remains separate.

The setup check confirms the CLI sign-in method. It cannot verify entitlement, usage limits or the next model response. We [tested streaming in CK3](PLAYTEST.md#streaming-with-the-local-cli) with the installed CLI and a simulated service. A real account response remains unverified.

### Use the Claude Sonnet 5.6 API (experimental)

Use your own [Anthropic API key](https://platform.claude.com/docs/en/manage-claude/api-keys). [Anthropic bills API usage](https://platform.claude.com/docs/en/about-claude/pricing) separately. Envoy does not access Claude Code login credentials. The API launcher needs no Codex installation. The profile installer still uses Ubuntu in WSL.

1. In the build steps below use `python3 doctor.py --engine claude` and `python3 deploy.py`. The doctor checks Windows HTTPS support offline. It cannot verify a key, credit balance or model access.
2. In Windows Explorer open `%LOCALAPPDATA%\CK3Envoy` and double-click **Play Envoy - Claude.cmd**. Alternatively run `python3 deploy.py --start --engine claude` from the checkout. The ordinary **Play Envoy** shortcut continues to use Astra.
3. Enter the API key in the masked API launch prompt. Envoy keeps it in memory for this session. Cancel to exit before the game starts. If the Windows launcher environment already has `ANTHROPIC_API_KEY`, the prompt is skipped. Keep credentials out of command lines, in-game letters, screenshots, mod files and issue reports.
4. Pause a test campaign and send one private question. Requests including votes and hearings can incur charges. If access fails, check the key, model availability and billing in the Anthropic Console. Quit the game before changing credentials or switching engines.

We verified the Claude path using simulated API streams with a real CK3 campaign. A live Anthropic response still needs verification.

## Build the profile

Open Ubuntu in WSL. Keep CK3 closed and Steam running. Choose **one** source below.

### From Steam Workshop

Subscribe to [Envoy on Steam](https://steamcommunity.com/sharedfiles/filedetails/?id=3865658952) and wait for the download to finish. Leave it out of your regular playset for the full experience. Enabling the playset item alone changes defensive strategy for selected nearby rulers. The separate profile includes that change and adds the council.

In Ubuntu, open the downloaded source. Replace the library path if you keep CK3 on another drive.

```sh
cd "/mnt/c/Program Files (x86)/Steam/steamapps/workshop/content/1158310/3865658952/source"
python3 doctor.py
```

If Steam omits a file or the directory is missing, use the GitHub steps below. Both sources build the same profile. Workshop updates replace the download. Repeat the check and deployment between sessions to update your installed profile.

### From GitHub

```sh
git clone https://github.com/Zedmor/Envoy.git
cd Envoy
python3 doctor.py
```

### Check the game and start

The default Steam library is on C under Program Files (x86). For a different library, set `CK3_GAME` to its **game** subdirectory before running the checks and deployment. For example, a library on D might use

```sh
export CK3_GAME='/mnt/d/SteamLibrary/steamapps/common/Crusader Kings III/game'
python3 doctor.py
```

The doctor checks both Python environments, your selected engine's prerequisites, CK3 files and template compatibility. It generates a disposable profile and spends no model allowance. Resolve any `FAIL` before proceeding. To build and launch with Codex, run

```sh
python3 deploy.py --start
```

Omit `--start` to install without launching. Envoy creates two local mods and loads them in the isolated profile. It reads the installed game and writes its overrides to the profile. No Steam launcher playset is required.

## Choose the events you want

After running the installer, open `%LOCALAPPDATA%\CK3Envoy` in Explorer. **Envoy Launcher.cmd** opens a small English or Russian setup window before CK3 starts. Choose an engine and optionally check **Add Envoy story events**. The default is Codex with stories off. Closing the launcher cancels startup.

| Shortcut | What starts |
| --- | --- |
| **Play Envoy.cmd** | Codex with Envoy story events off |
| **Play Envoy - Stories.cmd** | Codex with petitions, seasonal opposition and neighbouring court commissions enabled |
| **Play Envoy - Claude Code.cmd** or **Play Envoy - Claude.cmd** | The selected Claude engine with story events off |

The launcher applies this choice to the isolated profile before each start. A direct shortcut restores its own settings. Turning off stories leaves existing opinion changes, agreements and previous campaign effects in place. The council, war vote, character interactions, courier notifications and advice on CK3 events stay available. The Smarter Kingdoms strategy scripts remain loaded.

## Start your first audience

1. Start a new game with a landed ruler who has at least one councillor. Pause after the map loads.
2. Press **F4**, select your own council and click **Envoy** / **Посланник**. Open the reports to check your realm. Viewing reports is free.
3. In **Small Council**, try **Rents and taxes**. This makes a real request to the selected provider and your question can affect opinion. Look for the first lines to appear, followed by a completed transcript. Allow a few seconds for the game to record reactions.
4. For subsequent launches, open `%LOCALAPPDATA%\CK3Envoy` in Explorer and double-click **Play Envoy.cmd** for Astra, **Play Envoy - Claude Code.cmd** for your local CLI, or **Play Envoy - Claude.cmd** for the Anthropic API. To create a desktop shortcut, right-click the file and choose **Show more options → Send to → Desktop (create shortcut)**.

The play launcher keeps your profile's own resolution and volume. The shortcut launches CK3 directly. You can leave Steam’s launch options unchanged. If the default Documents folder is redirected and the initial settings were unavailable, select them in CK3 once. Use CK3 settings to change language. English and Russian are supported.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Your F4 council lacks **Envoy** | Launch **Play Envoy.cmd**. Under `play`, check that `dlc_load.json` includes both `smarter.mod` and `living.mod`. |
| Scheme buttons missing | In a single-player campaign as a landed ruler, open your own scheme and expand the agent list. Only occupied slots have private controls. Another mod replacing `gui/window_intrigue.gui` may conflict. |
| Button visible but the panel stays empty | Wait for the campaign map and pause. Check `play\logs\debug.log` for a new `ENVOY` court snapshot. CK3 writes the court log with debug mode off. Check `play\native-error.log` if present. Check that the launcher includes `-filewatcher` and that the controller can read the log. Close duplicate processes for the same profile. |
| Text never arrives or a login error appears | Run `python3 doctor.py` for Codex. Add `--engine claude-code` for Claude Code or `--engine claude` for the API. Check sign-in, model access and usage limits. After an interruption, reopen the hearing or use retry. Never paste credentials into the conversation. |
| Missing action or grey button | The right panel asks CK3 which interactions are available. Hover over the button for requirements. Finish any pending discussion or signature. |
| Writing a private message | Use **Find a character**, inspect a living AI character and select **Send a private message** on the sheet. A landed player is required. |
| An agreement seems stuck | Keep the game paused and give CK3 time to acknowledge the action. After 25 seconds the controller requests an update instead of sending payment again. Check the treasury and record before trying a new agreement. |
| No **Consult council** | Check that the event uses a standard character or letter window with 2–8 options. An open chamber, petition, special window or multiplayer game can suppress it. |
| The doctor reports an unsupported template | A game update may have changed a required marker. Stop, check the installed version and report the failed marker. Avoid combining mods that replace the same character sheet, declaration, event, building, marriage or faction files. |

## Update, roll back or remove

With CK3 and its controller closed, back up the **whole** `%LOCALAPPDATA%\CK3Envoy` folder. This keeps the matching code, profile, saves and local dialogue history together. For Claude Code use `python3 doctor.py --engine claude-code` in the check below. For API access use `python3 doctor.py --engine claude`. From a Git checkout in WSL, run

```sh
git pull --ff-only
python3 doctor.py && python3 deploy.py
```

If you installed an earlier launcher with debug mode enabled, this update replaces it. An existing desktop shortcut pointing to **Play Envoy.cmd** will pick up the new launch options the next time you start CK3. There is no need to start a new campaign for the launcher change.

Deployment preserves existing play settings and saves, replaces generated overrides, and clears pending orders. Run it between sessions. For rollback, move the current Envoy directory aside and restore the complete backup. To remove the mod, keep the backup, remove the Envoy shortcut and move the isolated folder out of use. Launch ordinary CK3 from Steam. Avoid loading a modded campaign without its matching mods.

For a separate muted lab profile, see [local game tests](DEVELOPMENT.md#run-the-real-game). See [privacy and boundaries](ARCHITECTURE.md#privacy-and-boundaries) before sharing any diagnostic information.

## Letter notifications

Envoy generates local copies of `gui/hud_notification_templates.gui` and `gui/window_message_settings.gui` from your installed game. Another mod that replaces either template can remove the click targets. Test with the dedicated Envoy profile first. Letters delivered before this update keep the original CK3 message type. Use the inbox to read them.

## Update on the next launch

For an existing installation run `python3 deploy.py --stage` in WSL. This builds a temporary profile and places the changed files under `next-launch`. Continue playing. After quitting normally, use your usual **Play Envoy** shortcut. The launcher checks the profile lock, checks the installed file hashes, applies the pending files and starts the game. Save files, live chat, story settings and audio preferences stay outside the update. If the launcher detects a file conflict, close CK3 and review the local changes before reinstalling.
