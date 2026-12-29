# Install Envoy for Crusader Kings III

**Player** — Copy this request to an agent that can run commands on your Windows gaming PC.

> Install Envoy for Crusader Kings III on this PC following https://raw.githubusercontent.com/Zedmor/Envoy/main/INSTALL_FOR_AGENTS.md and verify the setup. Let me handle private sign-ins. Leave the game closed.

**Agent** — When the player asks you to install Envoy, carry out the steps below on their PC. The goal is a working **Envoy Launcher** desktop shortcut, a separate game profile and one configured dialogue provider. If you only have a remote sandbox, say so and give the player the [Windows guide](https://github.com/Zedmor/Envoy/blob/main/docs/INSTALL.md).

## 1. Check the PC and protect the player's game

- Use the player's normal Windows account. Envoy targets Steam CK3 1.21.x, tested on 1.21.2. Verify ownership and installation in Steam. If missing, install the owned game through Steam. Never purchase anything or roll back the game without the player's instruction.
- Keep Steam running. If CK3 has never run, let the player set language, display and sound once in unmodified CK3. Wait for CK3 and Envoy to close before installing. Never kill a session.
- Preserve the ordinary playset, game files, saves and settings. Check `%LOCALAPPDATA%\CK3Envoy` first. If the requested version already works, verify it and reuse it. Back up an existing profile privately before an update. If `next-launch` exists, resolve the pending update through the existing launcher with the player first. Never delete an incomplete profile or overwrite a newer or locally modified build.
- Use official downloads only. Leave sign-in, administrator prompts and restarts to the player. Never request, read or copy credentials, cookies, keys or login files. Do not send a test prompt or enable billing without permission. Playing sends relevant game data, dialogue and memories to the chosen provider.

## 2. Get the mod and Windows Python

Open [Envoy on Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3865658952) for CK3 (app **1158310**). Subscribe if needed and wait for Steam Downloads to finish. If you cannot click Subscribe, give the player that one link or use the fresh-install terminal alternative below. The regular Paradox playset alone lacks chat and war votes. Leave that playset alone.

Use [Windows Python](https://www.python.org/downloads/windows/) 3.11+ with Tcl/Tk, SQLite, `python.exe` and `pythonw.exe` on PATH. Python 3.12 is tested. If missing, install it for the current user and reopen the shell. No Python packages are required for the Steam installer.

Run the following blocks in the same **Windows PowerShell** session. Resolve Steam libraries separately because the game and Workshop item can be on different drives. For an unusual layout, use Steam's **Manage → Browse local files** and set the paths manually.

```powershell
$ErrorActionPreference = 'Stop'
$EnvoyHome = Join-Path $env:LOCALAPPDATA 'CK3Envoy'
$Steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam').SteamPath
$Vdf = Get-Content -Raw -LiteralPath (Join-Path $Steam 'steamapps\libraryfolders.vdf')
$Libraries = [regex]::Matches($Vdf, '"path"\s+"([^"]+)"') |
    ForEach-Object { $_.Groups[1].Value.Replace('\\','\') }
$Apps = @(@($Steam) + @($Libraries) | ForEach-Object {
    Join-Path ([IO.Path]::GetFullPath($_)) 'steamapps'
} | Sort-Object -Unique)
$Games = @($Apps | ForEach-Object { Join-Path $_ 'common\Crusader Kings III' } |
    Where-Object { Test-Path -LiteralPath (Join-Path $_ 'binaries\ck3.exe') })
$Items = @($Apps | ForEach-Object { Join-Path $_ 'workshop\content\1158310\3865658952' } |
    Where-Object { Test-Path -LiteralPath (Join-Path $_ 'Install Envoy.py') })
if ($Games.Count -ne 1) { throw 'Locate the active CK3 installation in Steam.' }
$env:CK3_GAME = Join-Path $Games[0] 'game'
if ($Items.Count -ne 1) { throw 'Check the Envoy subscription and Steam Downloads.' }
$Item = $Items[0]
$Source = Join-Path $Item 'source'
$Installer = Join-Path $Item 'Install Envoy.py'
$Python = (Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
if (!(Test-Path -LiteralPath "$Source\deploy.py")) { throw 'Incomplete Workshop download.' }
if ((Get-Content -Raw -LiteralPath "$Item\descriptor.mod") -notmatch 'remote_file_id="3865658952"') {
    throw 'Check Workshop item identity.'
}
& $Python -B $Installer --check
if ($LASTEXITCODE) { throw 'Resolve the Windows installer error before continuing.' }
```

This builds and removes a temporary profile against the installed game. If CK3 templates fail, check the game version and directory before retrying. Never patch the game's own files to pass this check.

## 3. Configure one provider

Use the player's choice. Otherwise reuse an existing compatible sign-in, preferring Codex if both work. If neither is set up, ask which account they have. Avoid installing every provider.

**Codex or Claude Code** needs [Ubuntu in WSL](https://learn.microsoft.com/en-us/windows/wsl/install). Check `wsl.exe --list --verbose` for the exact name `Ubuntu`. If absent, use `wsl.exe --install -d Ubuntu` and let the player complete first-run setup. Preserve other distributions. Verify `/usr/bin/python3` is 3.11+ and Windows executables work from Ubuntu. Run the chosen CLI as the player's normal Ubuntu user.

- **Codex** — Install the [official Codex CLI](https://developers.openai.com/codex/cli/) in Ubuntu if missing. Envoy calls `/usr/bin/codex` directly. If installed elsewhere, make the verified executable available at that exact path without replacing an existing file. Check `wsl.exe -d Ubuntu --exec /usr/bin/codex --version` from Windows. Have the player use [codex login](https://developers.openai.com/codex/cli/reference/#codex-login) in Ubuntu and choose **ChatGPT**. Check the authentication method privately with `/usr/bin/codex login status`. An API key session cannot run this integration. Envoy requests `gpt-6.3-astra`.
- **Claude Code** (experimental) — Install [Claude Code](https://code.claude.com/docs/en/setup) in Ubuntu if needed. Envoy checks `~/.local/bin/claude`, then standard system locations. Let the player run `claude auth login` with their Claude account. Set `$Engine` below to `'claude-code'`.
- **Claude API** (experimental, separately billed) — Only use on explicit request. Skip WSL and the CLI checks. Verify Windows HTTPS with `python.exe -I -c "import ssl; ssl.create_default_context()"`. The player enters their key privately in the masked launcher prompt at play time. Model access to `claude-sonnet-5-6` and billing remain untested.

For either CLI, check the actual bridge, provider login and game templates without sending a model request.

```powershell
$Engine = 'codex'  # or 'claude-code'
$LinuxGame = wsl.exe -d Ubuntu --cd $env:CK3_GAME --exec /bin/pwd
if ($LASTEXITCODE) { throw 'Check Ubuntu and its access to the Steam drive.' }
wsl.exe -d Ubuntu --cd $Source --exec /usr/bin/env "CK3_GAME=$LinuxGame" /usr/bin/python3 -B doctor.py --engine $Engine
if ($LASTEXITCODE) { throw 'Resolve the failed checks and rerun doctor.py.' }
```

## 4. Install once

**Steam installer** — With CK3 closed, run the following and confirm the displayed destination. If you have no desktop control, let the player click the dialog. Decline launching the game. Cancelling setup also returns normally, so always verify the files in step 5.

```powershell
if (Get-Process ck3 -ErrorAction SilentlyContinue) { throw 'Wait for CK3 to close.' }
& $Python -B $Installer
if ($LASTEXITCODE) { throw 'Envoy setup failed.' }
```

**Terminal alternative for a fresh install with WSL** — Use this instead of the dialog only when the profile is absent and `%LOCALAPPDATA%` is the standard `%USERPROFILE%\AppData\Local`. Use the downloaded `source` directory. If Steam subscription is unavailable, clone `https://github.com/Zedmor/Envoy.git` into a new directory with Git and set `$Source` to that checkout. In this case skip the Workshop item and installer checks in step 2, keep `$env:CK3_GAME` set, and run step 3's CLI checks from the checkout. Report which source you used. A checkout does not subscribe the player to updates.

```powershell
if ((Test-Path -LiteralPath $EnvoyHome) -or (Get-Process ck3 -ErrorAction SilentlyContinue)) {
    throw 'Terminal deployment requires a fresh profile and a closed game.'
}
if ($env:LOCALAPPDATA -ne "$env:USERPROFILE\AppData\Local") { throw 'Use the Steam installer.' }
wsl.exe -d Ubuntu --cd $Source --exec /usr/bin/env "CK3_GAME=$LinuxGame" /usr/bin/python3 -B deploy.py
if ($LASTEXITCODE) { throw 'Inspect the deployment error. Preserve any partial profile.' }
```

## 5. Verify and hand back

Check the generated profile and create a missing shortcut. Never overwrite a player's existing shortcut.

```powershell
$Launcher = Join-Path $EnvoyHome 'Envoy Launcher.cmd'
foreach ($File in 'Envoy Launcher.cmd','background.py','play\mod\living\gui\window_council.gui',
                  'play\mod\living.mod','play\mod\smarter.mod','play\dlc_load.json') {
    if (!(Test-Path -LiteralPath (Join-Path $EnvoyHome $File) -PathType Leaf)) { throw "Missing $File" }
}
$Mods = (Get-Content -Raw -LiteralPath "$EnvoyHome\play\dlc_load.json" | ConvertFrom-Json).enabled_mods
if ('mod/living.mod' -notin $Mods -or 'mod/smarter.mod' -notin $Mods) { throw 'Incomplete playset.' }
$Shell = New-Object -ComObject WScript.Shell
$Link = Join-Path ($Shell.SpecialFolders.Item('Desktop')) 'Envoy Launcher.lnk'
$Shortcut = $Shell.CreateShortcut($Link)
if (!(Test-Path -LiteralPath $Link)) {
    $Shortcut.TargetPath = $Launcher
    $Shortcut.WorkingDirectory = $EnvoyHome
    $Shortcut.Save()
}
if ($Shell.CreateShortcut($Link).TargetPath -ne $Launcher) { throw 'Check the existing shortcut target.' }
Select-String -LiteralPath "$EnvoyHome\play\mod\living.mod" -Pattern '^version='
```

Confirm the installed version matches the selected source. Report the version, profile location, shortcut, provider, checks passed and any remaining blocker. Distinguish **installed**, **signed in** and **live reply verified**. A successful login alone cannot prove model access. Leave CK3 closed unless the player asked for a playtest.

For the player's first test, keep Steam open, start **Envoy Launcher**, choose the configured provider and begin a fresh single-player, non-Ironman campaign as a landed ruler. Pause, open **F4 → Envoy** and ask “What should I build first, and why?” A streamed answer confirms the full path. See the [player guide](https://github.com/Zedmor/Envoy/blob/main/docs/PLAY.md) and [update and removal instructions](https://github.com/Zedmor/Envoy/blob/main/docs/INSTALL.md#update-roll-back-or-remove).
