# The price of support

**Design study for [issue #5](https://github.com/Zedmor/Envoy/issues/5) · No gameplay changes.** See [the player guide](PLAY.md#declaring-war) for shipped behaviour.

Can bargaining drive a campaign? Yes, if a ruler who needs something can find another ruler who controls it. The most interesting decision might be whether to ask in the first place. Every ally who makes a war possible becomes someone who can ask for help at the worst possible moment.

**Recommendation.** Keep the current electorate. Give a pivotal councillor one specific reason to change sides, give another ruler something costly to offer, and let the player walk away. Start with an ally’s letter about a single offensive war. Test the more expensive idea of letting a vassal finance the war separately.

## Try one decision

A duke holds a crossing you can claim. Your chaplain thinks it is rightfully yours. Your spymaster wants to impoverish a rival. The marshal fears fighting alone, the steward fears bankruptcy and your consort is the duke’s sister. You have two of the three votes you need.

![Offline illustration. Two councillors support war. Declaring now costs ten base tyranny.](images/diplomacy-council.png)

The example uses invented people and preferences. To change the evidence yourself, run the following from the repository root with Python 3.11 or newer and open the resulting HTML file locally.

```sh
python -m lab.diplomacy preview.html
```

1. Keep Ysabel’s answer private. Her willingness can inform your own decision. The marshal has heard nothing.
2. Disclose the assurance. Three councillors now back the expedition. If you declare, there is still a real call to make. The duke could also be Ysabel’s ally.
3. Instead, keep the letter private and accept Odo’s conditional offer. His silver wins the steward. You may owe a powerful vassal a public endorsement. Is that preferable to letting your entire court know whom you depend on?
4. Compare the war before help arrives with the same war after both parties deliver. A fourth vote saves no additional tyranny. Taking both offers can leave you owing two people when you needed one.
5. Try a lapsed alliance or a penniless Odo. Walk away or buy a year of peace. Neither course activates a war promise.

![Offline illustration. Four support war, both patrons deliver, and two rulers acquire a reason to ask for help in return.](images/diplomacy-terms.png)

The inputs describe possible replies and changed circumstances. Players in CK3 would control what they ask, disclose and sign. Other rulers would choose their own answers. The preview assumes a valid claim, a matching conflict, a willing duke, eligible parties and no separate peace oath. It uses [Envoy’s majority function](../companion/politics.py). Only the existing override cost and an existing truce price carry over as numbers from gameplay. The conditional votes, promises and new obligations are proposals.

## What the current game can already do

Checked against the installed CK3 1.21.2 scripts and Envoy’s main branch at `3e81f2e`. File names below refer to a local CK3 installation. Content, government and patch can change the available interactions.

| Relationship | What actually matters | Consequence for Envoy |
|---|---|---|
| Allies | A call needs a war. Defensive calls get a substantial bonus. Shared allies, opinions, honour, language and ties to the opponent matter. A spouse or heir can make a call profoundly unattractive. | Show the ruler alone, possible support on each side and who has actually joined separately. Never add ordinary vassal levies or a second copy of allies to CK3’s displayed comparison. |
| Friends, family and foes | A friend can still have a competing obligation. A marriage can link both parties to a third house. CK3 already tracks significant relationships and memories. | A councillor can love their ruler and oppose attacking a sibling. A rival can support a shared enemy’s defeat. Give those motives staying power. |
| Lieges and vassals | Contracts and realm law constrain wars. Under ordinary High Crown Authority internal wars are restricted. Absolute extends restrictions to external wars. War rights, hooks and government exceptions matter. | Show whose permission or concession matters. A majority never grants war rights. Distinguish ordinary dues from an offer of extra help. |
| Factions | Common join checks consider truces, an alliance with the target, a strong hook held by the target and, for AI, friendship or love. Faction types and governments have additional rules. | A real marriage alliance can change a coalition. A hostile conversation cannot enrol an ineligible vassal. Recheck membership before crediting a defection. |
| Regency and succession | Authority may already be shared. Envoy can recognise an heir and change opinions. CK3 controls inheritance. | Bargain for visible recognition or a lawful appointment. A dead ruler’s personal undertaking should expire unless the successor explicitly renews it. |
| Foreign settlement | Envoy already supports bilateral truces, including a year for 15 gold. CK3 has separate interactions for marriage, alliances, tribute relationships and joining wars. | Use a confirmed truce to end a crisis before battle. Never equate one payment with becoming someone’s tributary. |

Key checks are in `common/character_interactions/00_alliance.txt` (particularly `call_ally_interaction`), `00_marriage_interactions.txt`, `00_tributary_interactions.txt`, `common/scripted_triggers/00_faction_triggers.txt`, `00_war_and_peace_triggers.txt` and `common/laws/00_realm_laws.txt`. Paradox describes [relationships and memories](https://www.paradoxinteractive.com/games/crusader-kings-iii/add-ons/crusader-kings-iii-friends-and-foes) and [regencies](https://store.steampowered.com/news/app/1158310/view/6168283205194071249). An illustrative historical precedent is [war finance under Edward I](https://www.parliament.uk/about/living-heritage/evolutionofparliament/originsofparliament/birthofparliament/overview/edward/). Extraordinary taxes gave those asked to consent leverage to seek concessions. The example comes from one period in England. A uniform parliamentary veto across CK3 would be hard to justify.

### Why a vote can feel shallow

- [Envoy’s council](../companion/council.py) already warns against imaginary costs, extra levies and requiring a completed call before war. It passes all seated ballots through one model request. A shared assessment of risk can dominate several voices. That is a hypothesis to test. A unanimous result by itself proves little.
- [Political rules](../companion/politics.py) combine opinion, skills, personality and remembered trust, respect, fear and grievance. They can make a speaker receptive. A [private appeal](../companion/app.py) can secure a vote. Neither turns a condition in ordinary speech into a verifiable promise from a foreign ruler.
- [Existing consequences](../living/common/scripted_effects/envoy_politics.txt) already bite when war starts. Defying a majority costs 10 base tyranny. Dissenters receive −12 opinion for two years in that case, compared with −3 for one year under a majority. Supporters receive +2 for a year. Abstainers stay outside those two groups. An oath can impose a separate cost. Raising the penalty would make it more painful to ignore advice while leaving the player with the same ways to address it.
- The declaration hearing expects an open window and a short-lived mandate. A courier takes game time. Waiting for a letter inside the current paused hearing would trap the player. Start negotiations **before** opening Declare War, or adjourn and return for a fresh check. A dispatch can clear the current mandate. A letter must survive independently.

## Would giving every guest a vote help?

Five seats need three ayes. Add one guest and six seats need four. Every existing loss remains a loss, even with a supportive guest. A 3–2 win becomes a tie if the guest votes nay or abstains. With three voting guests an initially unanimous opposition still cannot be overcome even by three enthusiastic visitors.

The [offline comparison](../lab/diplomacy.py) counts every labelled combination of aye, nay and abstain once. It holds the five incumbents’ answers fixed and compares the same room with advisory and voting guests. Abstention stays in the denominator.

| Additional voting guests | Rolls checked | Win becomes loss | Loss becomes win |
|---:|---:|---:|---:|
| 1 | 729 | 80 | 0 |
| 2 | 2,187 | 160 | 80 |
| 3 | 6,561 | 880 | 80 |

These counts describe voting arithmetic. They give no estimate of the frequency of a result in a campaign. Even removing abstentions, one guest still only takes wins away (10 of 64 possible rolls). With four original seats the parity changes, and a fifth voter can break a tie in favour of the motion. A rule whose effect depends so much on who happens to be travelling is a poor substitute for political leverage.

**Keep powerful guests advisory.** Ask the person who controls an extraordinary resource to consent to that contribution. Keep a council seat worth exactly one vote. At low authority a ruler may need voluntary support more often. At high authority lawful dues may suffice. First let the real contract, treasury and levy situation produce that difference. Test any added change to override penalties separately.

## A bargain that changes the next decision

### 1. Give each person a stake

For the particular dispute, pick an objective, a risk they will not take and at most one acceptable concession from the facts that person can know. Rank declining and waiting alongside the valid deals. A ruler with more to gain from delay can stall or demand a price. A lord who has reason to want war may volunteer before being asked. Let the language model express those motives, negotiate available terms and react to the conversation. Validate the choice against the game.

A marshal might promise support if a particular eligible ally gives a current assurance. The steward might support an affordable war as it stands. The consort can oppose it on principle. A ruler with a strong army should need no patron. If zero of five agree and only one objection can be answered, say plainly that a majority is out of reach under this plan. Offer a different target, settlement, delay or explicit override.

Keep affection, credibility and fear distinct. An honest enemy’s assurance can carry weight. A cowed ally might comply once but avoid future exposure. Track evidence per pair, subject and witness. A kept defensive promise helps the next military negotiation. It says little about entrusting that person with a child. Give old grievances a way to fade. Avoid charging the same offence through CK3 opinion, a second global reputation score and a new tyranny penalty.

### 2. Make the bargain legible

Keep the familiar conversation. Show one actionable line under the relevant speaker, for example **Marshal · Against · Will support if Ysabel seals her promise**. Offer **Write**, **Show terms**, **Postpone** and the existing declaration route as appropriate. Share only the specific signed clause. The council should never see the private transcript, a hidden motive or someone else’s secrets. A player’s uncorroborated report can be disputed.

When the facts change, show the changed vote and reason once. Preserve other members’ positions on the same proposal unless a material fact changes. Repeatedly opening a window cannot reroll the same promise. Recheck eligibility, existing commitments, explicit refusals and attendance. A replacement marshal inherits no personal undertaking. An unchanged ballot should be available immediately, even while roleplay text streams.

### 3. Give the majority something to deliver

An ally’s assurance can move the marshal. The council cannot bind a foreign army. A second experiment would let a powerful direct vassal **volunteer** a subsidy conditional on collective backing of that specific war. The vassal can refuse. The player must approve the displayed price and future request. A qualifying majority unlocks that offer. A royal override gets no subsidy. A pledge contributes zero spendable gold.

Envoy already supports [voluntary wartime aid and reciprocal requests](PLAY.md) and [tracks the return](../companion/obligations.py). Test by reusing one existing 10-gold transfer after war starts. Recheck the actual donor, resources, relationship, cooldown and war. Debit and credit once. An existing payment or debt cannot be reused. Allow a request for support after delivery. An unanswered or declined request may change future cooperation. It grants no free hook, vote, army or office. The same rules apply when the player is the vassal and the liege asks.

This creates an opportunity cost. You can win the vote with the help of a vassal whose rise you fear, keep an agreement secret at political cost, or accept a rival’s peace. Peace should close the matter, not trigger another chamber vote.

## Can a campaign run this way?

### What can be observed

1. **Before the declaration.** Keep a dated record of the two rulers, intended side, defender, scope of war, requested return, deadline, permitted disclosure and witnesses. The game must establish that these people and the alliance still exist. Treat the [preliminary call check](../companion/politics.py) as a forecast. Allow an honest “I will try” to remain uncommitted.
2. **At the hearing.** Check the exact proposal again. A new defender, title, cause, authority or alliance can invalidate an old condition. The current [declaration interface](../deploy.py) has safeguards against selection changes. The [saved mandate](../living/common/scripted_effects/envoy_politics.txt) points at a defender for up to 30 days. Matching a name or a translated cause label is insufficient proof of a title-specific pledge. If the prototype cannot reliably match the conflict, keep the letter advisory and withhold automatic settlement.
3. **When war begins.** CK3’s `common/on_action/war_on_actions.txt` exposes `on_war_started` and `on_join_war_as_secondary` with the joining character and war. Probe these in a separate test profile. Bind a verified declaration to one war, then check the joiner and side. Handle same-day callbacks arriving out of order and reconcile against actual participation after reload. A join proves participation. It proves neither a delivered number of troops nor how hard they fought.
4. **When help fails.** CK3 handles acceptance and refusal inside the call interaction and can already impose penalties. No independent general refusal signal has been verified here. A non-call, death, expired alliance, changed defender, early peace and missing evidence are different from observable refusal. Leave doubtful cases unresolved or release them without blame. Never overwrite the entire native interaction to infer a refusal.
5. **At settlement.** The save owns the outcome. Record completion once per undertaking and war. Keep a human-readable account for the people who witnessed it. Confirmed military service gives the helper standing to ask for a defensive return later. Private agreements affect the two parties first. Loading an earlier save must not import obligations from the abandoned future.

### What makes this diplomacy between rulers

The [Diplomacy rulebook](https://renegadegamestudios.com/content/File%20Storage%20for%20site/Rulebooks/Diplomacy/DiplomacyRGS_Rulebook_v6_LR.pdf#page=6) separates private negotiations from actual orders. [Meta’s CICERO research](https://ai.meta.com/research/cicero/) links strategic plans to generated dialogue. The useful lessons here are uncertainty about follow-through and grounding speech in what a ruler intends to do. Neither source establishes that an AI can run a CK3 world.

Give each active ruler an alternative to dealing with the player. For example, the duke could independently seek a real marriage alliance with Ysabel’s house. If CK3 confirms one, she faces competing calls. The player can discover the change, seek Odo’s help, or take the truce while the duke is still willing. This triangle creates a reason to care about someone else’s diplomatic life. Until an AI-to-AI action is supported and tested, observe native changes and react to them. Never announce a fabricated marriage or secret deal.

| Next arena | A decision for both parties | Evidence that matters |
|---|---|---|
| Defence | Ysabel calls in her favour during your own succession crisis. Help now, ask to be released or risk losing her future trust. | Actual participation in her qualifying war. A private favour cannot compel a native alliance call. |
| Vassal politics | As liege, ask a vassal to stabilise a frontier. As vassal, trade help for backing at court. | Existing watch or aid receipt, then a verified return. No second credit for the same assistance. |
| Succession | Seek a rival’s public recognition before the ruler dies. A claimant may prefer a different heir. | Witnesses and the recorded recognition. Check the actual successor and re-evaluate friendships, claims and faction membership. |
| Factions and marriage | A marriage may remove a dangerous ally from a faction. Another lord may be willing to back a claimant instead. | The native marriage, resulting alliance and actual faction roster, checked separately. |
| Peace | Offer an adversary a reason to prefer a quiet border. Use the year to recover or pursue a different alliance. | A bilateral truce and its actual expiry. No automatic transfer of a disputed title. |

### Protect attention and performance

Keep money, map movement, siege, construction, day-to-day council duties and normal wars in CK3. For the experiment, allow an optional negotiation at an existing hearing. Avoid another mandatory visit, confirmation or model call. A player must still be able to use a lawful override. Current Envoy requires an available voter and a working engine for the usual landed offensive hearing. Before widening that gate, test a deterministic fallback for missing advisers, model failure and timeout. Never create an automatic declaration, a free assent or a permanent lockout.

[Smarter Kingdoms](../smarter/common/scripted_effects/envoy_strategy.txt) already checks a small circle quarterly and gives selected rulers short-lived priorities. Start there. Re-evaluate the two parties and directly affected third parties when a relevant alliance, war, title, payment or death changes. Cache routine assessments. Spend model time on conversations the player actually reads. NPC decisions in the background can use the same legal checks and motives without generating prose for every pair.

**Illustrative workload, not a benchmark.** With 20 rulers, a quarterly check of every ordered pair examines 20 × 19 × 4 = 1,520 relationships per year. A cap of three relevant contacts per ruler per quarter gives at most 240 planned checks, plus urgent events. Neither number measures CK3 frame time. With ten plausible crises in a decade, two compulsory 30-second exchanges each add ten minutes. If the player elects to negotiate three of those crises with one extra exchange each, that costs 90 seconds. These are assumed durations and counts. Measure actual waiting and reading separately.

### Decide with a playtest

1. **Observe first.** In a disposable profile check the war identity and join callbacks, shared allies, absence of a call, changed cause against the same enemy, same-day conclusion, a succession and reload. Require zero false betrayals, duplicate transfers, disclosure leaks or bypasses of CK3’s checks. If identity fails, stop at the advisory letter.
2. **Compare three versions.** Use the same opening situations for current Envoy, a clearer forecast with unchanged votes, and one disclosed assurance with one conditional voter. Include an easy offensive war with no bargain needed, a marginal war, an impossible war, an opponent willing to settle and a player receiving a request. Rotate order. Record the intended choice before and after, the actual action, consideration owed and whether a player could explain who changed sides and why.
3. **Run ten years each** as a weak count, a powerful vassal and an independent ruler. Include one session with unavailable AI. Separate voluntary conversation time from forced waiting. Compare AI-only throughput over equal game dates and speeds against the same starting saves. Track unwanted interruptions, repeated offers, revotes, price of obligations, war frequency, missed defensive calls and rich rulers accumulating easy favours.
4. **Initial decision criteria, open to adjustment.** Require no new mandatory exchange for a routine action, no indefinite wait, no paid AI-to-AI chatter, at most one unsolicited new bargaining prompt per year by default and less than 5% median slowdown in matched background runs. Measure multiple runs. A small difference within run-to-run variation calls for more data. Say no to automatic expansion if players can ignore all promises, if opening every negotiation is always optimal, or if the forecast alone produces equally good decisions.

The deciding question is whether someone willingly gave up a useful opportunity today because of a relationship they wanted tomorrow. A higher share of approved wars alone would tell us little.
