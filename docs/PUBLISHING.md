# Distributing Envoy

[Overview](../README.md) · [Installation](INSTALL.md) · [Development](DEVELOPMENT.md)

## Distribution

[GitHub](https://github.com/Zedmor/Envoy) hosts the source playtest, documentation, screenshots and checks. Each player builds local overrides from their own installed CK3 files. Steam setup needs CK3 and Windows Python. Codex, Claude Code and deployment from a Git checkout use WSL. AI dialogue requires a player’s own Codex or Claude Code installation and sign-in, or a personal Anthropic API key. Envoy is a free, unofficial fan project. The project has no separate source licence at this stage. Public visibility alone does not grant a general right to redistribute the code.

Review sections 5 and 6 of the [Paradox User Agreement](https://legal.paradoxplaza.com/eula?locale=en) before distributing new material. These cover user content, free non-commercial distribution and sharing game footage or screenshots. Keep ownership notices clear and review the rights to any third-party material. The model service has its own account and usage conditions. Envoy has no affiliation with Paradox, Valve, OpenAI or Anthropic.

The source contains adapters only. Never package a CLI, login, shared API key or proxy account with the mod. Read [Anthropic’s conditions for running Claude Code in a product](https://code.claude.com/docs/en/legal-and-compliance) before distributing a build with that option. Review the applicable commercial terms, user authentication, billing and branding requirements separately from personal use. Players complete sign-in through the official tools.

## Steam Workshop

[Envoy on Steam](https://steamcommunity.com/sharedfiles/filedetails/?id=3865658952) has one stable item ID. [Valve’s implementation guide](https://partner.steamgames.com/doc/features/workshop/implementation) describes the download and update process. The [setup guide](INSTALL.md#from-steam-workshop) gives the player steps.

| Part of the download | What it does |
| --- | --- |
| Root descriptor, common and localization | A small standalone defensive strategy change. Selected weaker AI defenders can prioritise the war goal and their capital. Works without an AI account. |
| Install Envoy.py | Windows setup from the Steam download. Builds a private profile on request. The player chooses when to launch. |
| source | Reviewed project scripts for the full mod. Installed CK3 files provide the templates. |
| START_HERE.txt, docs and changelog | Offline instructions and links to the illustrated guide. |

The [Workshop listing](../workshop/description.bbcode) describes the new controls, decisions and consequences. Keep the Codex or Claude requirement in the title and the setup link near the top. Preserve the language, provider, data use, cost and save compatibility notes.

## Trailer and screenshots

The [README](../README.md) links to the trailer from its opening line of links, the poster and the chapter shortcuts. The Workshop shows the same video in its gallery and description. The builder reads one `[url=https://www.youtube.com/watch?v=VIDEO_ID]` link from the listing and writes the 11-character ID to `youtube_preview` in `item.json`. The video stays on YouTube.

- **For a screenshot update**, keep the existing video preview. Compare its ID with `youtube_preview` before changing the gallery. A link in the description alone does not add a video to the gallery.
- **For a new trailer**, publish it with timed captions, check that embedding works and update the listing, README links, chapter times and [poster](images/envoy-trailer.jpg) together. Identify staged scenes and label features still in development. Check the links back to Steam and the installation guide in the YouTube description.
- **After publishing**, open the public Workshop page while signed out. Check that the video thumbnail loads, the description links to the same video and all screenshots are present. Verify the player’s HD and caption options on YouTube.

## Assemble an update

1. Update the version in deploy.py, the README and the [changelog](../CHANGELOG.md). Check the [source manifest](../workshop/manifest.txt). Only add reviewed, original files. Use captures of an isolated campaign with no private information.
2. Install FFmpeg on the publishing machine and run the checks below from a clean checkout. The builder encodes full-size JPEGs and verifies the 1 MB limit for **every** preview. Steam rejected a test submission with a small cover and one oversized gallery image. The output directory must be new. This command does not upload anything.
3. Compare the generated content with the manifest. Run the doctor from the packaged source. Check both the ordinary playset and a new full profile on the target CK3 build before claiming compatibility.
4. Update the **existing** item using `content` as the root. Apply the title, description and tags from `item.json`. Use the first image as the [square cover](images/workshop-cover.jpg) and the remaining images in order. Preserve the [trailer](#trailer-and-screenshots) or add it once if missing. Keep preview files outside the mod data.
5. Add release notes with the version and link to the matching GitHub revision. Check the Steam response, public page, preview count, setup links and moderation state. Verify a clean subscription separately from the publisher’s local folder. From the downloaded item run `python "Install Envoy.py" --check` on Windows. This uses a disposable profile without a shortcut, launch or AI request.

```sh
python3 -m unittest discover -s tests
python3 workshop.py ../envoy-upload
(cd ../envoy-upload/content/source && python3 doctor.py)
```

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
