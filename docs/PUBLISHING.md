# Distributing Envoy

[Overview](../README.md) · [Installation](INSTALL.md) · [Development](DEVELOPMENT.md)

## Current channel

[GitHub](https://github.com/Zedmor/Envoy) hosts the source playtest, documentation, screenshots and checks. Each player builds local overrides from their own installed CK3 files. The installer needs CK3, Windows Python and WSL. AI dialogue requires a player’s own Codex or Claude Code installation and sign-in, or a personal Anthropic API key. Envoy is a free, unofficial fan project. The project has no separate source licence at this stage. Public visibility alone does not grant a general right to redistribute the code.

Review sections 5 and 6 of the [Paradox User Agreement](https://legal.paradoxplaza.com/eula?locale=en) before distributing new material. These cover user content, free non-commercial distribution and sharing game footage or screenshots. Keep ownership notices clear and review the rights to any third-party material. The model service has its own account and usage conditions. These notes are a release plan, without any claim of approval from Paradox, Valve, OpenAI or Anthropic.

The source contains adapters only. Never package a CLI, login, shared API key or proxy account with the mod. Read [Anthropic’s conditions for running Claude Code in a product](https://code.claude.com/docs/en/legal-and-compliance) before distributing a build with that option. Review the applicable commercial terms, user authentication, billing and branding requirements separately from personal use. Players complete sign-in through the official tools.

## Why GitHub first

The [CK3 Steam Workshop](https://steamcommunity.com/app/1158310/workshop/) lets players subscribe to game content. [Valve's Workshop implementation guide](https://partner.steamgames.com/doc/features/workshop/implementation) explains item downloads and installation. A subscription alone cannot set up the Windows controller, resolve WSL paths, configure the player's AI provider or create the required per-installation overrides.

A future Workshop edition could offer a self-contained gameplay module with a tested standalone path. It would need working defaults without the bridge, clear dependency and compatibility notes, and tests that a player never gets stuck at a required hearing. The current source package has no Workshop release.

## Before publishing a build

- Review the tracked tree and history. Keep saves, full game templates, binaries, fonts, generated panels, authenticators, profile data, private conversations and raw playtest logs out of it. Inspect every screenshot for identifying or unrelated information.
- Check the version in both generated descriptors and the README. Document the exact CK3 version tested. Rebuild from an empty checkout and test both fresh installation and update.
- Run the [offline and game checks](DEVELOPMENT.md). Verify the four jobs on the commit you intend to publish. Push and pull request checks catch source changes. The [scheduled check](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows) also catches changes in runner images and dependencies. It cannot detect a new CK3 patch on its own.
- Keep the tested commit identifiable. For a versioned build, use a [GitHub prerelease](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository), describe known limitations and provide the installation and rollback instructions. Package only reviewed Git files. Avoid copying a deployed profile into an archive.
- Track feedback with the version, language, UI scale, event type, exact steps, expected result and actual result. Ask for a cropped screenshot if helpful. Never ask a player to publish a complete debug log, save or login file.

A reproducible source archive for local inspection can be made from a reviewed commit.

```sh
git diff --check
git ls-tree -r --name-only HEAD
git archive --format=zip --prefix=Envoy/ -o ../Envoy-source.zip HEAD
```
