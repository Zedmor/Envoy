# Envoy changelog

[Installation](docs/INSTALL.md) · [Player guide](docs/PLAY.md) · [Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3865658952)

## Unreleased

- [Ask who joined a war](docs/PLAY.md#ask-about-a-war) and why. Speakers have dated war objectives, both rosters, current troop and regiment counts, and public CK3 memories. Codex can check their council, alliances, holdings and buildings and refresh reports when a letter arrives.
- [Negotiate a separate peace](docs/PLAY.md#negotiate-a-separate-peace) with an eligible enemy ally in a land war. A private offer needs their consent and your approval. Their leader fights on.

- [Send an envoy](docs/PLAY.md#diplomatic-missions) with a spending limit. Couriers take game days to return. Recall them, decline a demand or accept a counteroffer before it expires.
- Keep military reports and promises private or share them at council. A credible pledge can change the marshal’s vote. An ally who joins the right war can ask for defensive help in return.
- Enable rival diplomacy to let neighbours secure a frontier when you attack. This option starts off and works independently of story events.

## 0.20.3 · 2026-12-29

- [Approve or dismiss a single assignment in chat](docs/PLAY.md#assignments) after a councillor replies. See the cost and site or the duty being replaced before you decide. The conversation shows a receipt when CK3 confirms the order.
- Reopen eligible proposals with the same officer privately or with the original group. A new listener cannot inherit a private proposal. Standing delegation remains a separate choice in Assignments.

## 0.20.2 · 2026-12-29

- Learn Envoy with [an optional CK3 advice lesson](docs/PLAY.md#learn-inside-ck3) in English and Russian. Follow the highlights or read at your own pace without sending a message, spending gold or making a decision.
- Hover over **Envoy** in F4 or search the Encyclopedia for **Envoy** to review assignments, letters, meetings and war votes.
- Give [one installation link](https://github.com/Zedmor/Envoy/blob/main/INSTALL_FOR_AGENTS.md) to an AI agent on your Windows PC. It can locate the Steam download, check your chosen provider and verify the Envoy Launcher shortcut. You handle private sign-ins.

## 0.20.1 · 2026-12-29

- Subscribe on Steam and open **Install Envoy.py** with Windows Python. The [Windows installer](docs/INSTALL.md#from-steam-workshop) finds CK3 in the same library, builds a separate profile and creates an Envoy Launcher shortcut. Existing saves, display preferences and conversation history stay in place.
- AI chat requires Codex or Claude. The Steam installer and the Claude API can run without WSL. Codex and Claude Code still use Ubuntu in WSL.
- [Watch Before Dawn](https://www.youtube.com/watch?v=LT9lss6ovSg) with English captions. The Workshop gallery now opens with the 72-second trailer and has a new cover and ten gameplay screenshots.
- The [Workshop builder](docs/PUBLISHING.md#trailer-and-screenshots) now records the trailer ID with the gallery metadata. Automated checks compare it with the README links before release.
- Open a requested private meeting directly from the visitor’s banner. Right-click to keep the request for later. Envoy checks that the same guest is still present and available.
- See personal forces alongside the estimates from CK3’s declaration screen. The [Great Council](docs/PLAY.md#reading-the-war-councils-figures) weighs both sides’ allies, military quality, levy strength, declaration costs and the risk of delayed support.
- Ask any seated councillor to check the muster or alliances. Codex can look up both reports during a war vote and private appeals. Allies who might answer remain separate from commitments.
- Councillors can support a claim while disputing a rushed attack. They consider the price of waiting and revise their advice as evidence changes. Pledged votes still bind.

## 0.20.0 · 2026-12-29

Tested with Windows Steam CK3 1.21.2. Update between sessions. Back up your separate Envoy saves before changing versions.

### Letters

- Send another letter while a courier is on the road. Envoy queues messages to the same person and delivers their replies in order.
- Click a delivered letter in the CK3 banner, message feed or message history to go to the conversation. Dismissing a notice leaves the letter unread.
- The Inbox separates unread letters from those you have already seen.

### Conversations and audiences

- Long conversations open at the latest words. Choose **Read history** for scrolling and **Latest** to return to the bottom.
- See who is present in the Small and Great Councils in the portrait column on the right.
- A private audience names the person considering your words. A group meeting refers to the guests.
- Meeting requests explain who travels, when the conversation opens and what happens on refusal. Removed an internal repetition count that appeared in CK3’s effect preview.

### Distribution

- First [Steam Workshop package](docs/PUBLISHING.md). The launcher playset offers a limited defensive strategy change. The included source builds the full AI companion using your own CK3 installation. Follow the [setup guide](docs/INSTALL.md) to enable conversations.

## 0.19.0

- Open Envoy from **F4**. Find private meetings, letters and conspirators on the corresponding CK3 screens.
- Convene a Great Council on matters of war and the realm. Check which councillors can attend in person.
- Approve individual assignments or delegate routine duties. Track proposals and progress from **Assignments**.

## 0.18.0

- Ask your liege or vassals to repay earlier assistance with political support or relief. They can remind you of a debt too.
