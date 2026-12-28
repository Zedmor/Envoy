# Three decisions that turned two advisers against their count

[Player guide](PLAY.md) · [Test instructions](DEVELOPMENT.md) · [How a ruling works](ARCHITECTURE.md)

This is a case study from an isolated English CK3 1.21.2 campaign with Envoy 0.9.3. It follows Count Victor on 15 September 1066. The lab provided 600 extra gold to make the contract event available. The conclusions concern how the council responds to decisions. The treasury is artificial.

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
