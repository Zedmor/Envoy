# Envoy in live campaigns

## Five gold for Beaumont in 0.20.0

In an isolated English 1066 campaign we asked what William’s sailing meant for France. At first, only the archbishop could attend. For a repeatable group test we brought three councillors to the king’s location by script and asked whether the treasury could pay for a watch. We also advanced the young king’s age for the adult audience test. No player save supplied the conversations.

[The four answers](images/watch-en.jpg) led to a concrete offer. The chancellor wanted five gold and a tenth of Beaumont’s levies for three years. The spymaster questioned whether the duke’s army would even pass there. The archbishop wanted reports from two independent roads. We left the project unapproved and [asked the chancellor in private](images/audience-en.png) what delay would cost. This run verified the proposal and conversation screens. It did not charge the treasury.

We exercised history, returned to the latest reply and switched away and back. All four names and the approval terms fit at 1440 × 810 with 90% UI scale. We also checked the [single speaker waiting message](images/answering-en.png), [local invitation](images/invitation-local-en.png) and [travel invitation](images/invitation-en.png) in CK3. The guest’s refusal score remained visible.

[Player guide](PLAY.md) · [Test instructions](DEVELOPMENT.md) · [How a ruling works](ARCHITECTURE.md)

## Two favours between brothers in 0.18.0

We ran a separate 1066 campaign as King Harold of England with live Astra replies, the Russian interface at 1440 × 810, and debug mode and optional stories off. We supplied two existing service records to simulate an older save, gave the duke enough prestige and triggered the reminder check. We shortened courier timers for the test. The game handled the incoming letter, both deliveries, approval and each return.

Duke Gyrth of East Anglia reminded Harold of ten gold he had sent for the war. He wanted the king to speak well of him before the council. Approval took Harold from 1,200 to 1,175 prestige. Gyrth’s opinion rose from +30 to +35. The watch that Harold had helped Gyrth establish was still listed.

Harold then reminded Gyrth of the watch and asked for support while England faced invasion. Gyrth offered to put his honour behind his brother. When Harold approved, the king’s prestige returned to 1,200. The marshal’s opinion went from −48 to −38. Gyrth, a signer, received no second opinion bonus. Both favours cleared. The treasury stayed at 79 gold.

![The two signed receipts and Gyrth’s response to Harold’s request for backing](images/favour-settled-ru.png)

We then tested a free-form request to the marshal, Duke Morcar of Northumbria. We scripted consent to [a watch in East Riding](PLAY.md#call-in-a-favour). CK3 charged five gold and his opinion reached −30. Harold mentioned paying for the watch and asked for a word of support without attaching terms.

Morcar offered to tell the councillors that the king stood by the north in its hour of need. We left the offer unsigned. The watch favour remained open. These two responses show individual decisions in this test campaign. They do not predict how often another character will agree.

![Harold’s free-form letter, Morcar’s reply and the public backing offered for the watch](images/favour-letter-ru.png)

## The price of a watch in 0.17.0

In a separate 1066 campaign as King Harold of England, we invoked the realm request selector and advanced delivery directly. CK3 chose the Countess of Devon. We exercised the bound **Read letter** action in CK3 and used the native controller for Offers and approval. The screenshots show the Russian interface at 1440 × 810 with debug mode and optional stories off.

The countess spoke first through live Astra dialogue. She wanted to protect the villagers of Devon. She offered one man in ten for three years if the king would pay five gold. The treasury still held 82 gold. [The king could also ask for those men in Oxfordshire](PLAY.md#share-the-work-of-ruling).

![The Countess of Devon proposes a watch in her own county. Her opinion is −33 and the king holds 82 gold.](images/realm-audience-ru.png)

After approval CK3 reported 77 gold, a watch in Devon and the levy commitment on the countess. Her opinion of Harold rose from −33 to −25.

![The signed receipt for Devon, the king’s remaining 77 gold and the countess’s new opinion of −25](images/realm-watch-ru.png)

We tested wartime aid separately with scripted consent. We submitted the same order twice. The Duke of East Anglia went from 47 to 37 gold and Harold from 77 to 87. The option disappeared. This checks settlement and repeat protection. It does not establish how often a duke would agree.

In the headless campaign we gave the Khan enough test funds to pay for a watch. The Khan approached his vassal with a request for men. We declined and checked that both treasuries stayed unchanged and that we could still offer men for either his county or ours. CK3 rejected a mismatched county and a substituted liege. The valid watch cost the Khan five gold and committed the count’s levies. A second watch was unavailable.

## An unexpected letter in 0.16.0

We tested the Russian interface at 1440 × 810 in a separate 1066 campaign with optional stories and debug mode off. We invoked the quarterly selection effect directly, exercised the Inbox and HUD buttons through their CK3 bindings, and used live Astra dialogue. We shortened the interval between cases in this lab. The automated engine test checks the normal cooldown.

The chancellor wanted an audience about weak authority in Tabla Buții. He asked for five gold to organise a watch, with a three-year levy reduction. The count asked who stood to gain. The chancellor explained his interest and kept the terms open. The treasury stayed at 19 gold.

![The chancellor opens with the price of improving county control and its cost in levies](images/incoming-meeting-ru.png)

We appointed the count to the Khan’s council in the test campaign. The count backed higher dues. The chaplain favoured relief. The vote tied 2–2 and the Khan broke the tie for relief. The chaplain’s courier had a seven-day route. We checked after three days and found no letter. By day nine it had arrived.

The chaplain remembered which side the count had taken. He asked whether the count would still press for higher dues if the poorest households paid less. The exchange opened in the chaplain’s own correspondence. A reply would take seven days to reach him.

![The chaplain follows up privately on the dispute about dues, with a seven-day courier route](images/incoming-letter-ru.png)

We declined the countess’s request to speak about the heir. CK3 cleared the request. Her opinion stayed at +50, the treasury stayed at 19, and there was no dialogue request. We also checked the [notification and Inbox layout](PLAY.md#when-someone-approaches-you) after moving the portrait away from the buttons.

## A steward at the Khan’s table in 0.15.0

In a separate 1066 test campaign we scripted Count Viktor’s appointment as the Khan’s steward. CK3 detected the seat and issued a summons. We used CK3’s GUI state to exercise the invitation button’s bound action, then the native controller to send arguments and ballots. The Russian session ran with debug mode and optional stories off, at 1440 × 810 with live Astra replies.

The Khan asked whether to raise dues. His spymaster wanted silver in reserve. His chaplain worried that people would sell their breeding sheep. The [treasury debate](PLAY.md#serving-on-your-lieges-council) ended **3–1 for relief**. After the vote CK3 reported the Khan’s opinion moving from −26 to −24, the chaplain’s from −16 to −14 and the spymaster’s from +14 to +12.

Next we started a claim war against Hungary in the test campaign and advanced the clock. The Khan called a war council. The earlier relief decree was still in force. He favoured more levies while his two advisers preferred to preserve the treasury.

![Before the steward speaks, the Khan favours levies and the two councillors favour reserves](images/liege-war-ru.png)

The steward asked who would pay to feed the army if the last coin was spent now. The Khan reconsidered. CK3 confirmed **4–0 for reserves**, including the player’s vote. The right panel now showed the new decree. This was one exchange with the model. The same wording may earn a different reply in another campaign.

![After the steward’s objection the Khan changes his mind and the signed result shows four votes for reserves](images/liege-vote-ru.png)

The [engine fixture](../lab/liege.py) separately verifies a split vote, opinion effects, the recipient of the decree, refusal, replay protection and dismissal with stories both enabled and disabled.

## From the scheme screen in 0.14.1

In a muted 1440 × 810 Russian test session, a scripted setup placed three agents in one of the player’s murder schemes. We exercised the buttons’ bound actions from CK3 GUI states with the live scheme and character scopes. We checked the [layout](PLAY.md#ask-an-accomplice-for-help), including two unfilled slots, the original contribution figures and the expanded member count.

Basarab and Countess Violeta attended. Baron Ioan was elsewhere. When asked what would make them withdraw, Basarab objected to implicating an innocent person and Violeta feared reprisals against their villages. The two agents spoke in the same Astra exchange.

![Two agents reply in the private discussion. The third is listed separately as unavailable.](images/scheme-meeting-ru.png)

The scroll opened Violeta’s existing private conversation. Requesting a visit with the distant baron brought up both travel directions and a negative acceptance score. We stopped before sending the invitation.

![CK3 shows a meeting request with a choice of who travels and the baron’s expected refusal.](images/scheme-visit-ru.png)

## A favour at court and a secret in 0.14.0

In a disposable 1066 campaign on CK3 1.21.2 we used real Astra replies, the Russian interface and a scripted setup. The test supplied the characters, relationships and occupied slots. It drove the chat controls through the native controller and shortened the courier waits in this test only. Ordinary letters still make the full journey.

The countess already had a role in the count’s scheme against Kegen. She declined an extra commission, fearing what it might cost her husband. The count kept his gold. Another agent agreed to protect the secret for five gold. Approval moved the treasury from 8 to 3 and CK3 confirmed the secrecy modifier. We left the scheme unresolved.

![CK3 records the agent’s five-gold commission with a secrecy bonus.](images/plot-confirmed-ru.png)

At the Khan’s court, a friend accepted ten gold for an introduction. The Khan’s opinion rose from −40 to −32. His chancellor wanted a favour for his own recommendation. Once approved, the Khan’s opinion reached −17 and the count’s prestige rose from 450 to 500. No appointment was made.

![The chancellor’s letter and receipt show the favour owed and prestige earned.](images/court-backing-ru.png)

## The council chamber in 0.13.0

In a disposable 1066 campaign, the count asked how to save 150 gold for a duchy without squeezing the villages. We watched Astra’s answer stream into CK3 in Russian. The steward recommended patience. Countess Elena suggested developing the county, even if collections fell at first. The steward could not promise that growth would cover the loss.

We checked his figures. The paused top bar still showed +1.4. CK3’s script reported 1.34007 income, 0.58337 expenses and a balance of 0.75670. The council displayed +0.76. The steward estimated about 177 months to go from 16 to 150. At full precision the treasury would cross the target on the 178th monthly payment. The chamber tooltip identifies the source and warns of a possible discrepancy.

We then put the five-gold survey to a vote. The steward himself opposed it and the marshal was the only supporter. No money changed hands.

![The survey falls short with one supporter. Four of the six votes were needed.](images/chamber-ballot-ru.png)

We reopened the ballot at the smaller size, selected the chancellor, chose **Seek vote** and returned to the council. The same six votes were still on screen. His ordinary letter showed a three-day journey each way. In the appeal, the sidebar showed the survey and his vote against it.

![The chancellor’s private appeal in the compact layout. His previous vote against the survey appears beside him.](images/private-appeal-ru.png)

We inspected the 1536 × 840 and 1220 × 710 logical layouts in a muted 1440 × 810 CK3 window with extra stories off. The controller supplied text and actions. English labels were replayed against the same Russian campaign. We did not test physical mouse or keyboard input in this pass.

Earlier screenshots show the [meeting](images/meeting-ru.png), [split vote](images/council-vote-ru.png) and [letters](images/council-letters-ru.png) before the redesign.

## Does a conversation earn its place in play? 0.12.0

### Russian council in the running game

We ran a fresh 1066 campaign with extra stories off, drove two questions through the native controller and watched Astra reply in CK3. No terms were attached. The first question asked whether six years of saving would be enough for a duchy and whether a five-gold survey justified angering the tenants.

The opening report listed 19 gold and a monthly surplus of 1.74. After CK3 finished its initial calculations, expenses rose from 0.03 to 0.61. The steward checked the accounts again and used **1.16 per month**. Starting with 19, the remaining 131 takes 113 months at that rate. He said nine years and five months. The countess asked how the survey would pay for itself. The steward reckoned that recovering the cost would take about one extra gold every seven months over its three years. He could not guarantee that and advised saving.

![The countess questions the steward’s fee. He explains the risk to the treasury and the villages.](images/savings-counsel-ru.png)

We then asked whether a patrol could help for free. The marshal read 47 of 47 and 36 of 36, with no reported corruption. He explained that the lower figure was normal there and advised keeping him on the muster. CK3 acknowledged all twelve listener reactions across the two exchanges as zero. Neither answer asked for a click to approve an action.

![The marshal explains that a patrol would displace the muster and leave rents unchanged.](images/marshal-counsel-ru.png)

We checked the opening prompt, streaming and completed exchanges at 1440 × 810 in the muted test window. The controller supplied the questions programmatically. This run did not test typing or mouse input.

### English comparisons and game effects

We replayed six English turns with Astra against reports from disposable 1066 courts. The account and control lookups in this comparison used recorded figures. We changed the available terms and tools as well as the instructions. These are examples of observed behaviour. Wording and willingness vary between runs.

| Situation | First run | Revised run |
| --- | --- | --- |
| Keep 15 of 19 gold and avoid angering tenants | The marshal offered to restore order. The countess warned about the muster. | The steward calculated four available gold. The marshal and countess disagreed over leaving the muster before a possible attack. |
| Why that county? | The offer disappeared. Both questions earned goodwill from all six listeners. | The marshal explained there was twice as much control to recover, with no guarantee of twice the rent. His offer stayed open. Both turns left opinion unchanged. |
| Order a patrol where control already matched the baseline | The marshal lacked the figures to explain the problem. | He checked the rolls, explained why another patrol would produce no extra rent and named a reason to reconsider. |
| Ask for peace, then object to the price | The stronger ruler insisted on 15 gold for a year. | He offered six months for 9 gold. The shorter promise freed his hands sooner and earned more per month. |
| Confide in a spouse about distrust | She answered personally. | She worried about shaming an honest servant. No bargain or request for a vote followed. |

In an additional savings question the steward estimated 76 months to reach 150 gold at a steady net 1.74 per month, starting with 19. A five-gold survey would push that to 79 months before any extra revenue. He recommended saving. In another exchange, a ruler rejected an attempt to count silence as consent and took offence when pressed to pay for peace.

For a deliberately ambiguous follow-up we supplied a **synthetic** six-month comparison. The treasury rose three gold and control rose eight points, but the monthly surplus fell. The marshal defended his assignment. The steward distinguished money on hand from current income and found no evidence to blame the marshal.

Separately, CK3 checked both prices, mutual truces and the loss of eligibility after signing. A disposable run raised the other ruler’s opinion to test a truce secured by a favour. He gained a hook and both sides gained a truce with no treasury charge. The [communication fixture](../lab/communication.py) also checked that repeat praise in one day earned nothing extra while an offence still counted.

## Direct agreements in 0.11.0

We ran a disposable 1066 court in CK3 1.21.2 with extra stories off and gave the player 100 test gold. We asked Astra for a council discussion about a market at Tabla Buții. The steward offered to organise the work. The marshal wanted room for wagons, and the priest wanted the market held on a weekday.

![Astra’s council conversation and the approved site and price in the native chat](images/market-offer-ru.png)

The test drove **Approve** through the chat controller and submitted its generated command to the running game. CK3 started the market, reduced the treasury from 117 to 87 and produced one [signed receipt](images/market-signed-ru.png). We also asked a fellow vassal to pay us for peace. He refused. In a fresh negotiation he agreed to take 15 gold for a year of mutual peace. Approval took the treasury to 72. The truce disappeared from his available proposals.

![The compact panel with English messages and Russian names from the lab campaign](images/negotiation-compact.png)

The screenshots replay the generated dialogue in the native interface. We tested both sizes and drove approvals programmatically. These checks did not measure courier travel time or automate physical mouse clicks. The test opened CK3’s marriage form without submitting it. The form could open with no candidate and logged a missing Russian label context. We added an initial marriage compatibility check. The game still decides final eligibility. We did not complete every interaction or building type.

The headless [agreement fixture](../lab/agreements.py) checks a market, the marshal’s control assignment, a gift and a second attempt at the occupied site. It repeats the inbox commands and requires exactly three successful receipts, one refusal and the correct remaining balance.

## Local invitations in 0.10.3

In an isolated Russian campaign, we opened a meeting with Countess Floarea. The steward accepted an invitation from the sidebar and the priest declined. We excused the steward, invited him back through the [portrait menu](images/meeting-invite-local-ru.png), and invited a local friend outside the suggested list. All of these actions occurred on 15 September 1066 with the game paused. The test created the additional friend and invoked the native GUI callbacks from a temporary test panel.

We asked everyone how to raise revenue without impoverishing the peasants. Astra produced five lines from three guests. The countess proposed selling surplus grain. The steward preferred a tax survey. The third guest asked how a farmer with only seed grain could pay. CK3 confirmed one +1 opinion change for each of the three listeners. Both characters who declined were absent from the exchange and its opinion changes.

![Astra’s exchange rendered in the game with three listeners and two refusals in the sidebar](images/meeting-exchange-ru.png)

## Visiting another court in 0.10.2

We ran a disposable Russian campaign in CK3 1.21.2 with debug mode and Envoy stories off. The test used temporary GUI controls to invoke CK3’s menu, option, send and departure actions. CK3 decided acceptance and handled travel. The controls are absent from the play profile.

1. Count Victor asked to meet the Count of Buzău. The score was [**+22** for inviting him](images/meeting-invite-ru.png) and [**+42** for offering to visit](images/meeting-visit-ru.png). Clearing both options in the test disabled Send.
2. The count agreed to receive Victor. CK3 opened the [travel planner](images/meeting-planner-ru.png), started a regency on departure and paused at the meeting on 26 October 1066. Only the two counts were present. The [homecoming event](images/meeting-home-ru.png) recorded 33 days and five baronies. The return produced no second meeting.
3. The same count accepted a return invitation and arrived on 27 December. Victor could [invite four more people](images/meeting-listeners-ru.png) at home. The screenshot shows the updated chat rendered in CK3 from that arrival record after the campaign had advanced.
4. Each visit applied one scripted +1 opinion change. The count’s opinion went from +30 to +31 to +32. A third dispatch after he left had no effect. The test used the actual chat controller and scripted reactions without generating dialogue.

The [observer test](../lab/journey.py) also ran both trips in reverse order, verified both travellers returned home and replayed an arrival after separation. Exactly two meetings opened. Both legs of the test letter took three game days.

## Powerful vassals in 0.10.1

In the 1066 French test, the three strongest powerful vassals already held council seats. Selecting guests after excluding seated members brought in the Duke of Aquitaine and the Count of Auvergne. Five councillors voted. The two guests spoke first.

Using that CK3 snapshot, Astra streamed two Russian exchanges. Aquitaine asked who would defend his lands. When the ruler offered tax relief, the chancellor pointed out that the question of defence was still unanswered. All five councillors opposed the proposed campaign. The test supplied a defender without a stated cause, so speakers asked what justified the war.

In a separate run with France as the player, CK3 applied seven scripted reactions once despite a repeated dispatch. It rejected a new dispatch after the defender changed to a guest and cleared guest references on the next ordinary snapshot. The [screenshot](images/war-guests-ru.png) shows the recorded exchange rendered in CK3 at 1440 × 810. These tests exercised the council directly and did not send a declaration through the war window.

## Meetings and correspondence in 0.10.0

The [meeting screenshots](PLAY.md#meet-in-person-or-write-a-letter) come from a disposable 1066 campaign with debug mode off. The controller used the signed-in Codex account and Astra. A scripted fixture admitted the guest and drove the controller actions. The test did not click through the right-click invitation dialog.

1. The countess requested the tutor list from CK3 and distinguished two courtiers with the same name. In a subsequent letter she recalled the two preferred tutors.
2. When the steward and priest joined the countess, they debated taxes. CK3 confirmed all three opinions separately. The steward offered the five-gold survey.
3. Reloading the HUD to correct the polling schedule interrupted the first ballot. The controller discarded that stale result. The repeated vote divided 2 for, 3 against, 1 abstention. An explicit override and signature reduced the treasury to 13 and raised tyranny from 0 to 4 after modifiers.
4. A letter remained hidden during transit and arrived in the native inbox. The graphical test advanced the two timers manually. A separate [one-year observer test](../lab/journey.py) verified the elapsed time with CK3's simulation running.

The observer dispatched a three-day letter on 29 September 1066. The first reading occurred on 2 October. The fixture issued a response on 4 October and received it on 7 October. A travelling guest appeared on 30 October with the same identity as at departure. The fixture starts after invitation acceptance. It does not estimate how often characters will agree.

A separate 1066 French briefing reported Crown Authority 1 and the dukes of Normandy, Champagne and Flanders. A test court verifies that a magnate with an office still casts just one vote and a lord outside the chamber casts none.

## Streaming with the local CLI

We asked how to raise revenue without ruining the peasants in a Russian CK3 1.21.2 test campaign. The following screenshots show Envoy 0.9.6 at 1440 × 810 with debug mode off. **The service response was simulated.** We tested the installed Claude Code 2.1.267 executable with a disposable configuration and a local test server. We tested the signed-out launcher separately. This exercise cannot establish live account access or response quality.

The test server paused partway through the steward’s sentence. The chamber showed the words already received, identified the speaker and left the six opinions untouched.

![The first part of the steward’s reply in the Russian council chamber](images/cli-streaming-ru.png)

The fixture gave each councillor a +1 reaction. After the final structured reply, CK3 confirmed exactly six changes under one transaction. The receipt under the steward’s advice and the opinion values on the left updated automatically.

![One confirmed change per councillor beneath the completed test reply](images/cli-reactions-ru.png)

## Fifteen gold for peace

In an isolated Russian CK3 1.21.2 campaign with Envoy 0.9.4, Count Victor had twenty gold. Kegen would accept fifteen for a year of mutual peace. Victor wanted three years. Kegen ruled out both an alliance and the longer term.

![Kegen sets out the price and duration of the truce in a private letter](images/private-terms-ru.png)

Victor took the offer to the council. Before calling the vote he sounded out his chancellor, Mayor Grigore. The mayor leaned against it. Five gold would be a poor reserve. The private answer appeared beside the pending motion.

![The chancellor gives a tentative private answer before the council votes](images/sound-out-ru.png)

Grigore voted **for** the truce in public. The panel flagged the change. The motion still lost 2–4. We stopped before signing. A private indication gives you a reason to ask a follow-up question, and a promise requires a separate conversation.

![Two votes for the truce, four against and a warning that the chancellor changed sides](images/truce-division-ru.png)

### Returning to an offer

In a second campaign, Victor had seventeen gold. We asked the spymaster about Kegen in confidence and returned to the offer. The game confirmed a +1 opinion change with the spymaster for the consultation. The inbox still had one pending offer.

![The inbox separates Kegen's proposed truce from the two recent private conversations](images/inbox-ru.png)

This time two supported the terms, three opposed them and one abstained. Victor needed two more supporters. The inbox linked all four people he could still approach, including the abstainer. We withdrew the motion. The accounts still showed seventeen gold. We asked Kegen again and forced a fresh court report in the lab. The pending terms disappeared and the earlier letters remained readable.

![Two votes short of a majority with direct links to each potential supporter](images/voting-inbox-ru.png)

### Testing intrigue

In an English campaign we opened [the game's Sway confirmation](PLAY.md#turn-a-letter-into-action) from Kegen's thread. CK3 assessed the scheme as hard with a twelve-month phase. We then gave the lab ruler a weak hook and an active Sway scheme by script. The panel showed both facts and CK3 disabled a second attempt. After the ruler explicitly shared the facts, the spymaster recommended saving the favour. Only the spymaster received a reaction for that conversation.

We inspected the chamber in English and Russian at 1440 × 810 and in Russian at 5120 × 1440 with 130% scaling. The wide screenshots show the chamber area. Temporary lab controls invoked game callbacks with debug mode off, leaving the desktop free. Those checks cover panel rendering, the send path, receipts and selected interactions. Physical typing, Enter, mouse-wheel scrolling, hover behaviour and all the remaining interaction dialogs still need hands-on testing.

## Three decisions that turned two advisers against their count

This earlier case study comes from an isolated English CK3 1.21.2 campaign with Envoy 0.9.3. It follows Count Victor on 15 September 1066. The lab provided 600 extra gold to make the contract event available. The conclusions concern how the council responds to decisions. The treasury is artificial.

## 1. Defying the majority

![The original Demands of a Liege event with Consult council above the window](images/stakes-event.png)

Victor faced a contract dispute with his liege in `vassal.2801`. The council split 3–2. The test chose the minority's recommendation to negotiate a lower obligation. The ordinary CK3 event handled the contract. The council recorded which advisers had been heard.

![Council history after the first ruling with the decision and individual reactions](images/stakes-record.png)

An earlier Russian 0.9.2 run tested the same type of dispute with a different vote. In that run the negotiated change had majority support, tax obligation fell from level 2 to 1 (Low), and the liege's opinion fell from −40 to −60. Those are observations from that campaign. Other rulers can get different outcomes.

![Russian hearing in the earlier campaign with three votes in favor of negotiation](images/advice-liege-vote-ru.png)

## 2. The steward and priest find common ground

For `diplomacy_foreign.3001`, Victor framed the letter from Doux Nikephoros of Cyprus. One adviser recommended that choice. The steward, Mayor Vintila, and the priest, Costin, had backed the same rejected answer and had now both been dismissed twice. Their opinion of each other rose from −8 to −3. The spymaster Aron fell outside the mutual −10 threshold.

![The court record shows the steward and priest making common cause after the second decision](images/stakes-solidarity.png)

## 3. The next letter

Duke Dragos of Vidin wrote next. The countess referred back to Cyprus. Four wanted to reply, and one wanted to display this letter too. Victor declined. No adviser had recommended that answer.

![The countess recalls Victor's earlier decision while the councillors argue about Duke Dragos](images/stakes-debate.png)

The pair had now been dismissed three times and each had six grievances. Across all three decisions the game produced 15 individual `STAKE` records and three final `RULING` records. Replaying the consumed answer and answering a fourth letter without consulting the council produced no extra ruling.

## When dissent turns into opposition

Two eligible councillors can begin organising when each has at least five grievances and a compatible colleague. Fear of eight or more generally holds them back, with exceptions for brave or vengeful characters. The warning gives the ruler time to seek public amends. Approval requires 50 prestige, the petitioner's support and a majority.

![A warning that councillors are organising and the option to consider public amends](images/stakes-plot.png)

The lab invoked the seasonal effect twice to accelerate the test. The first attempt exposed a bug. One councillor could lose a grievance before the game checked whether another still had an eligible partner. The fix checks the whole group before reducing grievances. We restored the pre-check values in the lab and repeated the checks.

The corrected run produced one `PLOT` followed by two `OPPOSITION` records. Prestige fell from 600 to 575. These councillors resist other measures and eligible vassals gain an incentive to join factions. A revolt is still a separate game decision.

![Two councillors shown in opposition with the ruler's political report open](images/stakes-opposition.png)

## What this establishes

- The checks used the installed game, isolated profiles and real callback paths. Temporary test controls invoked the primary selection handler. The test did not manually click every mouse, keyboard or debug-preview path.
- This accelerated the quarterly effects. It demonstrates the transition and its consequences. It cannot estimate how often opposition arises in normal campaigns.
- The local event inventory counted 10,853 definitions across 611 files. Of those, 4,402 standard character events and 248 letters looked suitable for consultation. Conditional replies, DLC and custom interfaces can change availability. The 4,650 candidates are a static estimate. We tested selected events in the game.
- The public repository includes these screenshots and the invented test court. Original saves, database contents, raw logs and the installed game stay local.

## Playing with debug mode off

A separate Russian campaign tested the 0.9.3 launcher change on CK3 1.21.2. Without either launch option, court reports and the inbox worked, but an edited panel stayed unchanged. With only `-filewatcher` for GUI updates, CK3 reported `InDebugMode` as false. Temporary lab controls invoked the same council actions as the buttons, with each action conditioned on debug mode being off.

![A steward answering a tax question while the council panel updates in normal play](images/live-normal-ru.png)

The steward's answer appeared in the panel while the model was still writing. All six councillors returned opinion changes. The proposed survey then lost 2–4. We overruled the council in the lab and signed. CK3 recorded one signature, activated the survey and deducted five gold, taking the treasury from 15 to 10. The test controls were removed after the run.
