# Contributing to Envoy

## Start with an issue

[Search existing reports](https://github.com/Zedmor/Envoy/issues) first. Add a reproduction to a matching issue or [open a bug report or feature idea](https://github.com/Zedmor/Envoy/issues/new/choose). English and Russian are welcome. You can also [discuss an idea on Steam](https://steamcommunity.com/sharedfiles/filedetails/discussions/3865658952).

For Workshop reports, link the public comment or thread, summarize the problem in your own words and separate what you observed from guesses about the cause. Keep saves, private conversations, personal paths, account details, full logs and credentials out of public issues and images.

<details>
<summary>Preview the two report forms</summary>

![Bug report fields for symptoms, steps and setup](docs/images/bug-form.png)
![Feature proposal fields for the situation and its consequences](docs/images/idea-form.png)

These are local previews of the form definitions. GitHub controls the final layout.

</details>

## Prepare a change

1. Work from the latest `main` on a focused branch such as `fix/42-unread-count`. Fork the project if you need a place to push.
2. Reproduce a bug with a small, fictional example. Add a failing regression test, then fix the behavior. Preserve existing CK3 options, costs and checks. Update both English and Russian for game text.
3. Run the [offline checks](docs/DEVELOPMENT.md#run-the-offline-suite). Run game tests separately in a disposable profile when relevant. Describe what you verified and what you could only simulate.
4. Update the player guide and changelog for changes players will notice. Keep generated game files and private data out of commits.

## Open an illustrated pull request

Put `Closes #42` on its own line in the description. Use `Refs #42` for partial work. Include at least one relevant image with descriptive alt text in every PR. Use before and after screenshots for visible changes where possible. A labeled diagram, form preview or test result can explain a change without a game screen.

Drag a safe image into the PR editor and check the Markdown looks like `![What changed](https://…)`. Preview it before submitting. Label a simulation or mockup clearly. Confirm that reviewers can view the image without access to your machine.

The description check looks for the issue reference and image markup. Reviewers check that the issue exists, the images load and the change meets the acceptance criteria. Resolve CI failures and request review before merging. Workshop publication is a separate [release step](docs/PUBLISHING.md).
