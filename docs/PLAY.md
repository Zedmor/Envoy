# Playing Envoy

[Install](INSTALL.md) · [Playtest story](PLAYTEST.md) · [Privacy](ARCHITECTURE.md#privacy-and-boundaries)

**First time here?** Start with a question about rents. Try a vote for the watch if one county is difficult to govern. When a ruler sends you a letter, see whether your councillors agree about the reply.

[Speaking](#speak-to-your-court) · [Letters and events](#consult-the-council-before-replying) · [Petitions](#petitions-and-votes) · [Wars](#declaring-war) · [Prices and effects](#what-can-change)

## Speak to your court

1. Start Steam and use your **Play Envoy** shortcut or the [launcher](INSTALL.md). The isolated play profile retains your display and sound settings. The launcher opens CK3 and runs a hidden process for Codex. Leave your normal Steam campaigns in their original profile.
2. Play a landed ruler and pause the game. Use **Call council** / **Малый совет** at the top of the screen to open or resume the chamber. An idle, open chamber checks for changes every five seconds. A change of date, treasury, war status or council membership updates the report. The check waits while a reply, negotiation, vote or signature is in progress.
3. Choose **Full council** / **Общий совет** or click a name under a portrait to speak in private. The left column also lists rulers you can approach. Right-click an eligible character on the map and choose **Seek a private audience** to invite them.
4. Click the manner button to cycle through plain speech, persuasion, intimidation and deception. Choose **Speak** / **Говорить** to open the writing event. Write up to 420 characters or choose a preset question, then confirm with **Speak** / **Сказать**. **Remain silent** cancels. **Give the floor** asks the other side to start. The tax, war readiness and review buttons send a question immediately.
5. Watch the debate unfold. The latest lines follow the current speaker in batches roughly half a second apart. In the finished transcript, use the arrows for pages and **Earlier** / **Later** for other conversations with the same audience. Full names that need shortening have hover text.
6. **Reports & accounts** / **Отчёты и казна** opens the political and foreign reports. **Domain and accounts** / **Владения и казна** shows gold, income, troop counts and actual and baseline county control, with comparisons from your last active agreement where available.

![Russian writing event with a text field, presets and a cancel option](images/native-write.png)

*Write your own question, for example “If I spend five gold on the watch, which county benefits and how long until our rents recover?”*

Choose **English** or **Russian** in CK3 settings. The chamber, petitions and new replies follow the language CK3 applies, even if you write in the other language. Follow any restart prompt from CK3. Past conversations stay in their original language.

## Consult the council before replying

1. Pause when a letter or character event arrives. Click **Consult council** / **Спросить совет** above the upper-right corner of the event. Ignoring the button uses no Codex allowance.
2. The council sees the event description, the signature on a letter and the available replies. Each seated member can recommend a reply or abstain. Watch the discussion as it streams. The tally appears after the complete round passes validation. This reading uses one Codex request and carries no opinion cost.
3. Optionally select a reply in the hearing. Selecting it just highlights your position. Choose **Persuade** / **Убедить** to appeal to goodwill and rights, or **Intimidate** / **Запугать** to warn dissenters. This starts one more round. Expect a change of 1–2 opinion per councillor for a year and lasting effects on political memory. Threats can win support while increasing fear and grievances. The council records the argument separately from the ruling.
4. Use **Back to event** / **К событию** and check CK3's own effect tooltips before giving your answer there. You can choose a minority reply. Read the relationship forecast first. The hearing cannot sign an agreement or click the reply for you. Opening the same hearing again in the same session restores it while the event and court stay unchanged.

![The available replies to a duke’s letter with the personal consequences of refusing highlighted](images/stakes-refuse.png)

*Highlighting a reply previews the effect on each adviser. You still give your answer in the original event.*

### Who will remember the ruling?

Wait until the tally is complete. When you select a valid reply in the original event, the game checks that the current council and case still match. A confirmed ruling costs no additional model request. Open **Call council** to find the record. If you leave the event early or the council changes, the ruling may go unrecorded.

| What a councillor recommended | Opinion for 12 months | Political memory |
| --- | --- | --- |
| The reply you picked | +1, stacks up to +4 | +1 trust and +1 respect. Remove up to 2 grievance and clear the streak of dismissals. |
| A different reply | −1, or −2 if the new grievance is 3 or more. Stacks down to −8. | −1 trust. From the second consecutive dismissal, also −1 respect. Add 1–4 grievance. |
| Abstained | No change | No effect from the ruling. |

The first dismissal starts at 1 grievance, the second at 2, and subsequent ones at 3. Arrogant, vengeful, stubborn or ambitious characters add one. Forgiving, humble or patient characters subtract one. Each group applies once, with the result limited to 1–4. The streak expires after a year without renewal.

Two councillors who backed the same rejected answer and have both been dismissed at least twice can make common cause. Each must think at least −10 of the other. They gain +5 opinion of one another for a year. Repeated grievances can lead to [organised opposition](PLAYTEST.md#when-dissent-turns-into-opposition). Supporting a future recommendation or making public amends can ease the dispute.

### Which events qualify?

This covers the standard character and letter windows with two to eight listed options in landed single-player games. Unavailable replies keep their original place in CK3 and are excluded from recommendations. If fewer than two replies are possible, the hearing skips generation. Separate activity, court, scheme and custom windows have their own interfaces. Envoy petitions and the writing event use their existing controls. The council sees the displayed text and public reports. It cannot read hidden outcomes or the full effects behind a tooltip.

## Petitions and votes

When a petition is ready, CK3 displays a character event. It names the petitioner and shows the costs, benefits, duration and any affected county. Green and red figures describe the outcome if you approve the proposal.

| Response | Immediate result |
| --- | --- |
| Hear the case | Opens a discussion and a council vote or a private audience with a foreign ruler. Nothing is signed. Hearing alone costs no gold, prestige or opinion. |
| Defer | No payment or opinion change. A case that still matters can return at a later check, at least 60 days from now. |
| Refuse | No agreement or payment. The petitioner loses 5 opinion of you for one year. |

![A petition for a local watch with the county, cost and response choices shown in the event](images/native-petition-en.png)

*You can hear a petitioner before deciding whether to spend anything.*

After any response, further petitions wait at least 60 days. After a hearing or refusal, the same person waits a year before repeating that request. A proposal can lapse if the applicant, terms or target county change. An independently proposed motion remains available when eligible.

1. To raise a proposal yourself, select a motion in the right column. **Vote** / **Голосовать** asks for a vote without a speech. **Speak** lets you argue your case. Only completed, validated answers count.
2. Review each vote. Select a dissenter's name, choose **Seek vote** / **Просить голос**, select your tone and speak. The appeal is private. Each voter can be approached once per open ballot. A yes or no pledge binds the next vote. A voter can also decline to commit.
3. Return to the full council and call another vote. A further vote without a new appeal requires a new argument. For a private offer, choose **To council** / **На совет** to put only its terms before the voters.
4. The sponsoring officer must agree. Choose **Review terms** / **К печати** and then **Sign** or **Cancel**. Signing an ordinary accord gives supporters +2 opinion and dissenters −3 for one year. Overruling costs 5 base tyranny. **Cancel** or **Withdraw** adds no cost and leaves earlier reactions to your speeches intact. Special votes display their own consequences. A new season or a change of audience can invalidate outstanding terms.

![Survey vote with three councillors in favor, two opposed and one abstaining](images/native-survey-vote.png)

*Three ayes out of six fall short of a majority. A private appeal could change the next ballot.*

The chamber also refreshes on entry, quarterly, after signing and in a new audience. Pausing keeps its facts stable while Astra responds. Closing the panel leaves CK3 running. You can reopen the same debate from the top bar.

### What reaches your table

- A councillor with a serious grievance or a place in the opposition can request **public amends**. The petitioner must accept and the council must give a majority. You cannot compel forgiveness by overruling them. Supporters lose up to eight grievance and two fear, gain three trust and one respect, and leave the opposition. Dissenters keep their position. The six-month cooldown begins when you apologise.
- An organised challenge requires at least two participants to carry their grievances into the following season. Grievances normally fade by one each quarter. Vengeful councillors cool more slowly. Opponents can accept amends even when they routinely resist other measures.
- After grievances, the agenda prioritises a wartime muster, a free truce, paid peace, a watch in a weak county and a survey for a poor court, subject to eligibility. Paid peace can be negotiated directly at 15 gold. A foreign petition for payment needs at least 30 gold in your treasury. Hearing the delegation through CK3 gives six months free of new foreign petitions. Ordinary private diplomacy stays available.
- CK3 checks the agenda after loading, each quarter, when your realm is attacked, after a council-authorised declaration and on an automatic chamber update. No Codex call is made for showing, deferring or refusing a petition. Text generation begins when you hear a case, speak, give the floor, request a vote or call a war council. Optional war and debt hearings are separate. CK3 displays the conversation, votes and the consequences you authorise.

## Council politics

### Declaring war

1. Pause. As a landed ruler in the Envoy profile, open the usual **Declare War** interaction and select the cause and target. The final button now says **Call war council** / **Созвать военный совет**. Leave the window open.
2. The council starts one text debate automatically. Each eligible councillor and spouse gets a voice, with duplicate people counted once. The council sees the defender, current forces, the cause shown by CK3, existing peace oath, current finances and known political ties. It may ask about uncertain allied support or the precise titles at stake.
3. Read the reasons in the chamber. To persuade someone, choose a manner and make a new argument with **Speak**. Every spoken argument changes relationships. The opening request with no speech has no opinion cost.
4. More than half of those present must support the war. Ties and abstentions can prevent a majority. Choose **Authorise** or explicitly **Overrule**. Return to the same window and confirm the war yourself. The model has no action that can send a declaration.
5. Changing the defender, cause, selected title, hook or council can require a new hearing. Keep the game paused. A fresh court dispatch clears the mandate, which otherwise lasts up to 30 days. Reopening the window requires another request. Closing it without declaring incurs no war penalty. CK3 may process the war consequences on the next day.

The war gate covers the ordinary landed player's declaration window, including its confirmation shortcut. Defensive wars, AI declarations, faction ultimatums, script-generated wars, unlanded play and unrelated vanilla decisions remain outside it. CK3 still checks legal causes, costs and eligibility. This requires the hidden process, your Codex sign-in and at least one eligible voter. The launcher attempts to restore a stopped process. Reopen a hearing if needed. Older requests in the log never start paid interactions on their own.

### Political choices

| Feature | What to try |
| --- | --- |
| Memory | Open a name to see trust, respect, fear and grievance. The display combines personal memories with opinion, personality and the ruler's reputation. CK3 saves individual memories by character, so a change of office does not transfer them to a successor. |
| Persuasion | Cycle through plain speech, persuasion, intimidation or deception. Ruler skills and traits face the listener's abilities, boldness and political history. A threat can force an aye at the cost of resentment. Someone who sees through a deception votes against it. |
| Opposition | Open **Reports & accounts** / **Отчёты и казна**. Shared priorities, mutual opinions and grievances connect councillors. Two willing, aggrieved colleagues can start organising on a quarterly check. Address their complaints before the next check. If opposition becomes public, the ruler loses 25 prestige, the organisers give −10 opinion and eligible vassals gain faction interest for a year. The opposition resists proposals. This is a court challenge, without automatic assassinations or civil war. |
| Promises and succession | Vote to recognise the current heir. Supporters gain +15 opinion of the heir and opponents −10 for three years. CK3's inheritance law still decides who inherits. A majority can witness a binding one-year peace vow. The next quarterly review after expiry rewards the original living witnesses with +8 opinion. Declaring an offensive war through the council before expiry costs −20 with those witnesses. Only explicit oaths, vote commitments and listed contracts are binding. |
| Diplomacy | Invite a foreign ruler through **Seek a private audience**. A willing eligible peer or independent counterpart can negotiate a three-year truce. Take the terms to a public vote. The private transcript stays between you. The reports panel shows soldiers, wars and treaties. A sufficiently skilled spymaster with few grievances can report a suspected strategy tracked by Smarter Kingdoms. |

Authorising a war without a majority costs 10 base tyranny when the war starts. Dissenters get −12 opinion for two years in that case, or −3 for one year when the majority supported war. Supporters get +2 for a year. A broken oath adds a separate penalty. Forcing an ordinary accord or recognition vote without a majority costs 5 base tyranny. A sponsor's refusal still blocks their programme.

## What can change

| Decision | Game effect |
| --- | --- |
| Conversation | Each distinct audience member gains or loses 1–2 opinion of you for 12 months, including silent listeners. Each sign caps at 10. Hearing a petition alone has no effect. |
| Steward’s survey | Pay 5 gold to the steward for +12% domain tax and −5 popular opinion for three years. |
| Marshal’s muster | Pay 5 gold to the marshal for +15% levies and −5% domain tax for three years. |
| Chancellor's local watch | Pay 5 gold and commit 10% of levies for three years. Your eligible county with the lowest baseline gains +10 baseline control and +0.2 monthly control below baseline. Actual control recovers gradually. Only one of the three programmes can run at a time. |
| Liege’s patronage | A willing, solvent liege pays 15 gold and gains a favor hook on you. |
| Vassal’s pledge | Pay 15 gold for +15 opinion and less interest in the three affected faction types for three years. |
| Eligible guest, peer or neighboring ruler’s pact | Both sides agree to a three-year truce. |
| Peace for silver | Pay the eligible ruler 15 gold once for one year of mutual truce. Both must be independent or share a liege, be in range, at peace with each other, without a truce or alliance and ineligible for free peace. Their opinion must be at least −50. |
| Public amends | Spend 50 prestige. Supporters gain +5 opinion for one year alongside the changes above. |

The court checks eligibility before discussion and again when you sign. A signed ordinary accord creates a ten-year CK3 memory for each signer. Conversation alone cannot start a war, change taxes or spend money. Suggestions outside this table require normal player decisions. The prose can contain mistakes. Treat the mechanical terms and CK3 receipts as authoritative.

### What do nearby rulers do?

Smarter Kingdoms reviews the liege, strongest eligible direct vassal, fellow vassal and neighboring sovereign of the top realm. War or debt prompts defense. Low funds or income prompt rebuilding. A bold or ambitious lord who dislikes a liege can challenge them. Others consolidate. These plans adjust building priorities, independence, claimant and liberty faction scores, defensive marriage interest and defensive war objectives. CK3 makes the final decisions. Distant rulers continue using ordinary AI. The selected ruler's plan also informs their own conversation.

Nearby AI rulers review public works every quarter. They need at least 30 gold, a relevant councillor with opinion of at least −10, and no current programme. War favors musters. Rebuilding favors a survey. Consolidation favors a watch where baseline control is below 45. They pay the same five gold and accept the same costs. Their decrees inform subsequent audiences. These background choices use CK3 rules and consume no Codex requests. One model call simulates the different voices in each conversation or vote.
