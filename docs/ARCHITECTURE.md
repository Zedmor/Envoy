# How Envoy works

[Overview](../README.md) · [Player guide](PLAY.md) · [Development](DEVELOPMENT.md)

The game owns the court, money, relationships and decisions. A hidden Windows Python process turns selected game reports into dialogue and renders the reply inside CK3. The selected engine runs through Codex in WSL or the Anthropic Messages API from Windows. The player only interacts with CK3.

## Follow an event through the system

```mermaid
sequenceDiagram
    actor Player
    participant Game as CK3
    participant Bridge as Windows controller
    participant Agent as Selected dialogue engine
    participant DB as Local chronicle
    Player->>Game: Consult council
    Game-->>Bridge: CASE and current court ticket via debug.log
    Bridge->>DB: Read history witnessed by those present
    Bridge->>Agent: Visible replies, people and relevant history
    loop While the answer streams
        Agent-->>Bridge: Dialogue fragments
        Bridge-->>Game: Refresh the hearing panel
    end
    Agent-->>Bridge: Complete structured response
    Bridge->>Bridge: Validate voters, choices and reactions
    Bridge->>DB: Store advice
    Bridge-->>Game: Publish tally and guarded effects for each reply
    Player->>Game: Select a reply in the original event
    Game->>Game: Check the case, apply political effects and select option
    Game-->>Bridge: STAKE per adviser and one RULING
    Bridge->>DB: Record the confirmed decision
```

The first hearing costs one model turn. A persuasion or intimidation round costs another. Committing an answer, polling the UI, checking eligibility and running autonomous politics use local code.

## Source map

| File or folder | Responsibility |
| --- | --- |
| [deploy.py](../deploy.py) and [event_windows.py](../event_windows.py) | Build the isolated profiles, read installed data and patch the relevant controls. Generate the trait checks from the local version. |
| [living](../living) | CK3 interactions, events, scripted triggers and effects, GUI, political memory, opinions and translations. |
| [smarter](../smarter) | Neighbouring rulers' strategic plans, autonomous decrees and war priorities. Other scoring adjustments are inserted during deployment. |
| [background.py](../companion/background.py) | Launch CK3, protect each profile with a Windows mutex and start the hidden controller after log activity. Allow up to two restarts. |
| [bridge.py](../companion/bridge.py) | Parse complete game reports into a `Court`. Generate bounded script commands and replace files atomically. |
| [app.py](../companion/app.py) and [native.py](../companion/native.py) | Run the session, private audiences and formal votes. Render the chamber, writing controls and event hearings. The native controller uses a Tcl event loop. |
| [envoy_letters.txt](../living/common/scripted_effects/envoy_letters.txt) and [confidences.py](../companion/confidences.py) | Select recent contacts, report known facts, decide who can be consulted and list permitted native interaction dialogs. |
| [annotations.py](../companion/annotations.py) and [hints.py](../companion/hints.py) | Resolve names against a recorded roster, match bilingual resource terms and supply hover help. |
| [council.py](../companion/council.py) and [stream.py](../companion/stream.py) | Build prompts, define schemas, run a dialogue turn, expose speech fragments, validate the result and store witnessed history. |
| [politics.py](../companion/politics.py) | Calculate political interests, blocs, skill checks, party-specific knowledge, majority and response effects. |
| [deliberation.py](../companion/deliberation.py) and [rulings.py](../companion/rulings.py) | Track an event independently of a formal motion. Forecast each choice, write guarded effects and match the game's response. |

## Native integration

The installer copies Envoy's own scripts and reads the user's installed templates. It adds a hearing button to the two standard event windows, binds the displayed labels, and makes local variants of the selection controls. A disabled reply keeps its original position. The player can still select an ordinary event response without consulting anyone.

For a consulted event, the native handler checks that the selected option remains valid and its text still matches the stored label. Its row number selects `run/envoy_answer_0.txt` through `envoy_answer_7.txt`. The script checks the player, campaign, court ticket, case identifier and current seats. It consumes the identifier before applying changes. The original `EventOption.Select` still handles the vanilla consequences. There is no model command for choosing a reply.

Offensive war uses a different route. The declaration window checks the defender and the selected cause before it enables CK3's own send action. An accepted mandate gives the player an opportunity to declare. The [war rules](PLAY.md#declaring-war) describe which wars are outside the gate.

## Meetings, letters and information

[Character interactions](../living/common/character_interactions/envoy_audience.txt) distinguish an invitation from a letter. CK3 scores the selected direction of travel. The on-accept effect rechecks eligibility before starting a native round trip. Local meetings skip travel. The player’s own journey opens the travel planner. Only the outbound destination can trigger an [arrival callback](../living/events/envoy_post.txt).

The player owns the conversation in both directions. The saved scope `envoy_host` always refers to that player and `envoy_visitor` to the other speaker. At a stop on the player’s route, CK3 still considers the player travelling. The one-day `envoy_visiting` reference allows [attendance](../living/common/scripted_effects/envoy_meetings.txt) and opinion receipts for that specific encounter. The stationary host must still be available. Character identity prevents a single speaker appearing twice.

Both the [character menu](../living/common/character_interactions/envoy_include.txt) and the sidebar call `envoy_ask_listener`. The menu accepts the command immediately so the game can stay paused. The [willingness check](../living/common/scripted_triggers/envoy_meetings.txt) decides whether the character joins. The guest must be local and available. One-day lists on the player store accepted and declined character references. A new meeting clears both. Dismissal removes one accepted guest.

In each report, `HERE` marks someone at the location. Only the original guest and local people with an `ATTENDS` record enter the conversation. `DECLINED` records refusals and `INVITEE` identifies the latest answer. Five suggested slots prioritise pins, then local courtiers. Seven additional slots cover people invited by portrait. The maximum is eight guests including the original one. Each answer issues a fresh ticket. The game checks membership and location again before changing opinions.

The controller gives one-to-one meetings the correspondent's existing history. A group uses the exact sorted set of attendees, campaign and ruler. Changing the guest list changes the draft key as well. A private memory search may retrieve a group exchange if the character is in its saved witness list. A group search stays within its own conversation.

### Assignments and authority

The [assignment controller](../companion/delegation.py) records unsigned proposals in the local chronicle. An agent may use `court_assignment` to check its current work or select a candidate from its own catalogue. A matching, validated reply creates a reviewable draft. An optional local `assignment-draft.json` can pin choices from an older turn for review. Import checks the saved recipient and campaign. Only a player action can submit an instruction.

The [game effects](../living/common/scripted_effects/envoy_delegation.txt) store permission on the player character, bind the actual councillor and check for replacement. The HUD checks orders at most once per game day outside snapshots. Snapshots also check orders, including the quarterly update. The marshal uses a fixed wartime and peacetime policy. [Generated checks](../companion/bargains.py) distinguish an eligible slot for planning from permission to build. Waiting, building, complete and stopped are separate states. A charge attempt consumes its pending permission before the game effect runs. The model never provides executable script.

### Great Council guests

The declaration window supplies the defender. The law, heir, grant, revocation and decision windows can pass an advisory question. After binding the standing seats, [the snapshot](../living/common/scripted_effects/envoy_snapshot.txt) invokes `envoy_summon_magnates`. CK3 ranks available, co-located, unseated powerful direct vassals by military strength and supplies up to three temporary character references. The next snapshot clears them. [Attendance](../living/common/scripted_triggers/envoy_meetings.txt) is checked again before applying reactions to a spoken argument.

`Court.members("council")` defines the electorate. `Court.witnesses("council", "war")` also includes the guests. The bridge deduplicates by character ID, stores witnessed turns and limits shared history to sessions everyone present attended. A separate draft key includes the war ticket. The guest briefing omits household accounts, intelligence, private plans and bargaining records. Local and liege Crown Authority inform arguments. CK3 still decides legality.

One streamed request returns guest speeches in `counsel`, seated votes in `ballots` and opinions for all listeners in `reactions`. The public vote schema constrains any pledged votes. Only seats count toward a majority, a mandate and the consequences of overruling the council. Guest consent authorises no expenditure or military service.

### War briefings

[The declaration patch](../deploy.py) copies each side’s `CharacterItem.GetComposition` and alliance count, plus the selected cause’s price in whole units, before it requests a debate. Use the displayed soldier counts. The separate strength comparison can return a different total. [The snapshot](../living/common/scripted_effects/envoy_politics.txt) reads `GetPlayerArmyComposition` separately for the ruler’s levies, capacity, unraised soldiers, men-at-arms and knights. [The bridge](../companion/bridge.py) accepts estimates only in a war frame. A missing roll and a roll with zero entries have different meanings.

For each allied ruler the game checks `can_potentially_call_ally_trigger`, rank, hostility and the minimum strength applicable to an AI caller. [The forecast](../companion/politics.py) uses a subset of the installed CK3 1.21 call interaction. It considers opinion, defence, divided alliances, friendship and strong reasons to refuse. The neutral band is an Envoy estimate. Existing campaigns can delay assistance. Agreement, deployment and arrival are separate questions. Full eligibility needs a war target. Some routes to joining a war lie outside formal alliances.

Every voter receives the same dated comparison. Codex can request `court_muster` and `court_allies` through an attending officer. Formal war votes, soundings and appeals expose only these two read-only lookups. They use the current report without writing to a game command file. Engines without dynamic tools receive the detailed roll in the brief. Guest access to household business stays restricted. [The tests](../tests/test_war.py) cover shared allies, missing evidence, access and vote instructions.

### Diplomatic missions

[Orders](../companion/diplomacy.py) come from a finite list recomputed on confirmation. They refer to CK3 scopes in a specific campaign and court ticket. The model can advise on the choice, but only a player confirmation writes the instruction. [Two hidden events](../living/events/envoy_diplomacy.txt) carry the original order number. [The game effects](../living/common/scripted_effects/envoy_diplomacy.txt) require that number and the expected stage. A later court snapshot can change the current ticket without invalidating a messenger already on the road. Recall removes the live order. A stale delivery cannot spend gold.

The other ruler chooses on arrival using [CK3 predicates](../living/common/scripted_triggers/envoy_diplomacy.txt). This costs no background model calls. Military strength comes from the day of the answer. The return leg checks the characters and terms again. A request to an ally binds a defender and an ally. The next matching declaration marks the particular war for 120 days. The join callback checks the side, principals and signer before it records an obligation. A voluntary defence of the same ally discharges that obligation.

The local controller can display private receipts. The council enquiry returns only shared clauses, shared reports, public border truces and observed debts. An ordinary outgoing letter drops the diplomacy record. A new promise or report starts private even if the previous one was shared. [Player instructions](PLAY.md#diplomatic-missions) describe the expiry periods and choices.

### Mail and read receipts

For an unsolicited letter the game creates a unique writing token and emits a separate sender snapshot. The mail worker prepares a validated opening, then stores it locally by campaign, ruler, serial, token and sender. The game waits for both a prepared text and an arrived messenger before notifying. The local mailbox links a private turn to its courier. On first use, existing delivered replies are matched to sent turns for the same campaign, ruler and character in delivery order. Previously opened unsolicited letters are recovered where a cached letter confirms the medium. Visits stay out of the mail archive. Opening a reply acknowledges its own courier. An already open conversation acknowledges only a reply that occupies the newest turn in the visible conversation. Travel progress uses CK3 dates recorded when each timer starts.

[Courier delivery](../companion/courier.py) stores pending text and answers in a local SQLite queue. CK3 owns the recipient reference and travel timers. A letter carries a sequence number scoped to the current campaign and sender. The game binds the addressee on dispatch. Later stages use that saved character even if the office changes hands. A failed identity check cannot pass a proposal to the successor.

| Stage | Trigger and effect |
| --- | --- |
| Queued | Wait behind the same person's active letter. The text stays local and contributes no opinion, prompt history or arrival badge. |
| Sealed | Bind one of four courier slots to a valid current recipient and start the outward timer. |
| On the road | Wait 1, 3, 7 or 18 game days according to distance at dispatch. |
| Delivered to recipient | Start a model turn. No dialogue is visible to the sender yet. |
| Reply on its way | Apply the bounded reaction once. Start the return timer. |
| Delivered to sender | Show a native notification. Append the exchange and mark the reply unread in one local transaction. Repeated acknowledgements have no further effect. |

The stock `event_outcome` filter forces a toast. Envoy defines separate feed and banner types in [envoy_mail.txt](../living/common/messages/envoy_mail.txt). The installer adds click targets to the local HUD and message history templates only for types flagged `envoy_mail`. Both surfaces share one seal. The description ends in № followed by twice the courier sequence for a reply or twice the contact serial plus one for an opening letter. The body stays local.

A click sends a `MAILBOX` record containing campaign, ruler, sender and the stamped description. The controller checks these against the mailbox or a completed, cached opening. A known correspondent opens directly at the recorded turn. A missing correspondent requires a fresh CK3 character scope. An unopened letter also requires the live contact, matching serial, writing token and game eligibility. A stale notification falls back to the inbox. Login replay ignores these clicks. Viewing an old exchange pages through SQLite independently of the history provided to the model.

The queue is keyed by campaign, player and recipient ID. Follow-ups reuse the active slot without consuming another one. After a delivery or loss and on controller restart, `Post.advance` promotes the lowest waiting sequence in each idle slot. Only the active letter can process game acknowledgements. After a successful exchange, CK3 must match both the last sequence and its delivery receipt before reusing the saved recipient. After a loss a fresh binding requires a matching character in the current report. If neither check can establish an address, the remaining letters cannot be delivered.

Promotion refreshes the current travel time and available terms. If a former office holder is known only by the saved address, the letter uses the last known distance and guest permissions. The model sees prior delivered exchanges at the reading step, including the immediately preceding reply. Opening or dismissing an inbox entry has no effect on dispatch.

[Enquiries](../companion/research.py) are available to Codex in ordinary conversations. A turn receives a fixed list of allowed speakers for each lookup. The controller checks the requested topic and speaker again. It can look up the speaker's children, tutors, possible matches, nearby rulers, accounts or witnessed words. CK3 queries use fixed script templates, a fresh request identifier, player and speaker checks and a bounded wait. No model-supplied text is interpolated into a command. Competence, loyalties and personality still shape the character’s interpretation. Some questions will have no answer.

The marshal’s `court_order` report includes county control, baseline, corruption and current marshal duty. The steward and spouse can request `court_estates` with a savings target or protected sum. These tools require the right household relationship and reject a known rival. The receiver of a delayed letter must still hold that office. The account tool subtracts current expenses from income and rounds the wait up to full months for each distinct outlay. When income cannot close a gap it returns no estimate. A witnessed council signature supplies a comparison for later enquiries. The bridge strips the original account snapshot from recent dialogue and keeps the comparison inside the relevant tool.

Live dialogue sends up to three recent entries with the enquiries enabled. The recall tool searches at most 500 rows and returns at most four matching memories. It filters by campaign, ruler and recorded witnesses. Group chat never receives a private transcript. A private correspondent may remember sittings of the full council they attended. All group speakers share one generation, so restricted household lookups are unavailable to mixed groups. The other providers use the existing snapshot and history path. They do not have these dynamic tools.

[Launcher options](../companion/features.py) write a fixed yes/no scripted trigger before the game starts. With stories off, agenda generation, custom petitions, seasonal opposition and neighbouring commissions are inactive. Honouring a sworn oath, war consequences and player-initiated actions are independent of this flag. Existing saves keep effects that have already occurred.

### Public records and private negotiations

[realm.py](../companion/realm.py) generates a common CK3 reader for snapshots, unsolicited letters and Codex enquiries. Each framed roll belongs to the current player or one described person. A complete war carries leaders, a start date, the participant’s role, targets, score and the actual participant list. The reader uses the casus belli for the institutional aim and distinguishes a recorded declaration from present leadership. Every regiment contributes its current soldiers to a breakdown inside its ruler’s strength. The engine supplies an independent levy figure for the player. Foreign levy numbers cannot safely be inferred from the remainder.

The local SQLite table `realm_events` keys records by campaign, character, event day and content. It stores the first date Envoy saw a record and excludes events observed after the current game date. Going back and playing a different branch past that date can still produce conflicting recollections in one campaign. Current observations have priority. Repeated snapshots of one war do not create daily declarations. Additive CK3 hooks log starts, secondary entrants, changes of defender and resolutions for participants. The hooks never choose a side or resolve a war.

The controller imports available CK3 memories, excluding private, intimate, lover, intrigue, murder, scheme and Envoy agreement entries. Envoy cannot recover expired memories it never saw or capture every event window. The prompt includes only the player and present speakers. Each gets up to 12 dated entries in private or six in a group, with space reserved for war history. Codex can search older public entries using `court_events` and fetch updated rosters and holding details using `court_domain`. The installer generates building checks from local CK3 definitions. Only a requested detail lookup runs the full building scan. An automatic read at letter receipt checks both the courier serial and the speaker. Failure leaves the dispatch date visible to the model.

[separate_peace.py](../companion/separate_peace.py) compiles the current offer checks and the approval script. A numeric stamp links a proposal to CK3’s war reference, both leaders and the signer on the opposing character. Only a structured offer from the correct speaker can become an approval. Approval rechecks the ticket, opposing sides, exclusions and funds. After removing the single participant, the script verifies the same war and leaders remain and the participant is absent before applying payment, opinion, truce, memory and receipt. Only the newest unread reply can restore a matching proposal.

## Character initiative

[CK3 effects](../living/common/scripted_effects/envoy_incoming.txt) choose an eligible speaker from current conditions after the quarterly report, at war entry or following a split ballot at the liege’s table. The game keeps the caller, subject, serial and cooldowns. A willing, available visitor can ask in person. The invitation toast passes its portrait to `envoy_meet_inviter`. A thirty-day age check, a current sender match and the ordinary availability checks guard the meeting. Right-clicking dismisses only the banner. Otherwise a hidden delivery timer follows the same distance bands as an outgoing letter. [Eligibility](../living/common/scripted_triggers/envoy_incoming.txt) is checked again on delivery and acceptance.

A pending request adds a `CONTACTING` record to the snapshot. No model request is made for a notice, refusal or expiry. The Inbox checks the live sender and serial. On acceptance, CK3 opens the ordinary meeting or correspondence and includes `INITIATED` in that snapshot alone. The [opening rules](../companion/incoming.py) require exactly one matching sender. A resumed log cannot trigger a fresh request. The opening carries no player text, vote or reaction. Follow-ups, terms, approvals and witnessed memory use the existing conversation paths.

## Agreements across a direct feudal relationship

[Realm requests](../living/common/scripted_effects/envoy_incoming.txt) can select the direct liege or a qualifying direct vassal for war aid or a watch in their own land. They use the existing contact queue and courier timers. A request carries a subject. The available terms come from a fresh report when the player receives the caller.

[estates.py](../companion/estates.py) fixes the positions of the liege, vassal, beneficiary and helper for each agreement. The same mapping generates the game’s offer checks and the approval effect. CK3 selects a specific county for each eligible holder. Private conversations show the player’s terms and give the speaker their own stake in the bargain. A councillor who is also a count can discuss their land in private. The council as a group cannot commit that count’s levies.

On approval [the game rules](../living/common/scripted_triggers/envoy_estates.txt) check the current direct relationship, personal holdings, funding, current war and active obligations as applicable. The county key stays fixed. A newly eligible county cannot silently replace it. A watch consumes the liege’s gold. War aid transfers gold to the recipient. Both use the ordinary agreement memories, ticket and receipt.

### Returning help

The [obligation checks](../living/common/scripted_triggers/envoy_obligations.txt) use CK3’s directed opinion modifiers for a shared watch and war aid as proof. The recipient of the original service holds the opinion of the helper. This also works on a 0.17 campaign. A separate timed list on that recipient tracks which helpers have already received a return for each kind of service. Reversing the parties or changing the original deed addresses a different record.

[obligations.py](../companion/obligations.py) generates separate rows for the unpaid service and the available returns. Private offers include the source, direction, other party’s position and form of return in the key. The personal record remains visible even when no return is affordable. A conversation with additional listeners, a scheme meeting or a council sitting receives no list of favours. A delayed reply must still match the current offer and signatory.

Once the effect succeeds, the order records which signer originally helped and which service was given or settled. [The snapshot](../living/common/scripted_effects/envoy_snapshot.txt) calls [the service effects](../living/common/scripted_effects/envoy_obligations.txt) before recapturing the court. A new service resets that pair’s settlement for the deed and starts a 90-day delay for unsolicited reminders. Settlement preserves the underlying opinion, the watch and the wartime cooldown. Only fresh CK3 evidence can open another claim. The text model cannot spend gold or assign a debt through dialogue.

## A seat on another ruler’s council

The [seat triggers](../living/common/scripted_triggers/envoy_sittings.txt) compare the player with the five office scopes of the current direct liege. The HUD catches a new appointment while playing. Game start, quarterly debt checks and the war-start hook also feed the [summons effects](../living/common/scripted_effects/envoy_sittings.txt). The invitation expires in CK3 time. Declining it or letting it lapse sends no dialogue request.

On acceptance the game exports a session number, the player’s office, the chair and eligible colleagues under separate `bench_` roles. The assistant sees the agenda, the chair’s resources and the witnessed discussion. Personal enquiries and side deals are unavailable here. The local chronicle keeps these speeches apart from the player’s council and correspondence. Individual witnesses can recall the exchange in private.

The model supplies a position for each eligible AI voter. [The ballot code](../companion/sittings.py) validates the complete roster, counts one human vote or abstention and resolves a tie using the chair’s position. CK3 rechecks the campaign, ticket, session number, chair, office, colleagues and war before applying a single fixed decree. Consuming the invitation and rotating the ticket prevent a second vote. Only a matching game receipt seals the result in the chronicle.

## Correspondence and privacy

The portrait interaction opens the private composer directly. The installer removes the previous Envoy character-sheet override when it identifies that specific edit. The scripted GUI checks that the sender is a landed player and the recipient is a living AI character. CK3 remembers up to three recent addressees. The council, other ruler contacts and current guest all resolve to stable character IDs, so a change of office cannot hand a private conversation to the new officeholder.

The chamber borrows the **unsaved text buffer** behind `GetPresetSaveName`. The native edit box binds it to one draft per campaign, ruler and recipient. An inquiry also includes the subject's ID. Closing the chamber restores the previous string. The bridge never selects or saves a game-rule preset. Send and Enter use the same one-use command. The game frames the body in a `WORDS` record. A validated turn acknowledges the matching draft, leaving a newer edit or a failed request available to retry.

The controller stores the speaker roster and confirmed opinion receipts with the exchange in local SQLite. It removes both fields before composing prompts. It formats up to twelve exchanges on the visible page from the latest eighty in that channel. After stripping embedded markup it inserts character IDs and icons from an allowlist. Ambiguous names stay plain. Long messages wrap with room for the icons.

A neutral answer acknowledges the turn without changing opinion or political memory. The transcript still records the exchange. Ordinary silent witnesses ignore minor reactions. CK3 limits positive conversational changes to one per listener and ruler in a game day, including letters. Insults and the costs of threats still apply. The courier stores the applied delta on the outward receipt and returns it when the reply arrives. Old in-flight letters without this field keep the previous interpretation.

An inbox entry points to a current offer, a pending council motion or a conversation. It carries no authority to act. A private sounding records an inclination. Only a later pledge can constrain a fresh ballot. A new court report invalidates pending private terms. Changed seats also invalidate the old vote and its signature.

The game reports only category flags for hooks, secrets the ruler already knows and the ruler's own schemes. They live separately from ordinary character records. A confidential question sends a restricted public description of its subject to one adviser. The optional disclosure switch adds the displayed flags for one turn. Switching listeners or changing the facts clears the switch. An adviser can remember past disclosures in their own private channel. The source letter, secret contents and agent lists are never copied into the question.

**Actions & intrigue** checks the displayed character's ID, then uses CK3's `IsPlayerInteractionShown` and `IsPlayerInteractionValid`. A player's click calls `OpenPlayerInteraction` and marks the court for refresh. CK3 owns targeting, costs, acceptance and execution. Model output cannot launch a dialog or send an interaction.

### Private commissions and court backing

The [installer](../deploy.py) patches the player’s scheme cards in the local `gui/window_intrigue.gui`. It keeps the original agent widget intact inside a taller grid cell. A filled slot supplies the character scope for letters and meeting requests. The group control passes the actual scheme scope to [a scripted effect](../living/common/scripted_effects/envoy_conspirators.txt). The game verifies ownership, checks local attendance and willingness, and records the selected serial for one day. Failed gatherings preserve the previous audience. Only this scheme’s commissions appear in the closed meeting. Refusals and absences are for the player’s sidebar. Incoming letters omit those lists and the meeting subject.

[The intrigue catalogue](../companion/intrigue.py) generates the CK3 checks for known roles. A court report includes sidebar shortcuts for up to six of the ruler’s own scheme agents, five councillors of the direct liege and three other courtiers ordered by diplomacy. Shortcuts are separate from speakers. They are excluded from archived rosters and private enquiries. The Codex household lookup exposes only public posts and courtiers.

A scheme receives a serial and a reference to its target in the game. The companion intersects occupied slots across the actual listeners using the serial, scheme type and subject. It withholds these terms from the council. CK3 checks the owner, live target, serial, slot holder, witnesses, gold and absence of any prior commission again when the ruler approves. Payment follows confirmation of the scheme modifier. The private receipt stays with the witnesses. It is excluded from the public accord record.

Court backing uses the saved direct liege and [live eligibility checks](../living/common/scripted_triggers/envoy_court_support.txt). The game verifies the office, relationship, price or hook and the presence of the other endorsement at signing. The second agreement grants prestige only while both opinion modifiers apply. A change of liege or expired backing invalidates stale terms. Appointments still use CK3’s own interactions.

## Direct offers and counteroffers

[The catalogue](../companion/bargains.py) generates the CK3 availability checks at install time. A report combines the existing single `TERM` per sponsor for formal motions with `DUTY` and multiple `BID` records. County and holding records carry both an internal title key and a display name. Keys are restricted by title tier, character role and a fixed list of actions. The reply schema includes two additional, NPC-initiated options when CK3 permits them. The attachment list excludes both the shorter truce and the truce secured by a favour. Full council sees official business. Meetings and letters also allow bilateral deals.

- A selected attachment travels as `ruler_proposes` alongside the player’s words. Only the named recipient’s choices enter a courier payload. A delayed reply is compared with the current person, action, location and known previous duty.
- Codex can ask `court_bargain` for the named speaker’s alternatives, priorities, relative strength and obligations. It reads the scoped report. It has no authority to spend or sign. An ordinary reply selects one key or `none`. Only a speaker who actually responded can propose an agreement. The key can differ from the player’s request.
- A follow-up on an existing agreement can return `stand`. This preserves only the previously consenting person and exact terms. It lets another witness object without generating another offer. Withdrawal, changed terms or a replacement officeholder invalidate it.
- After any opinion receipts, approval issues one guarded command. [Diplomatic conditions](../living/common/scripted_triggers/envoy_exchange.txt) run again in CK3. A task change checks the officeholder and the target, then verifies the assignment. Construction checks ownership, district, slot, queue, funds and CK3’s construction trigger. The script charges the quoted cost only on a newly started queue and only when CK3 left the balance unchanged.
- A fresh report replaces the ticket. A repeated poll cannot execute the previous payment. The chat requires a matching sponsor, action and ticket on `SIGNED` before recording a completed deal. A rejected order never becomes a signed memory. Courses of action involving additional parties or choices use a separate, player-clicked native form. Opening one creates no signature.

## Keeping the interface responsive

The play and visual lab launchers use `-filewatcher` with debug mode off. On CK3 1.21.2 the game still emits reports to `debug.log` and processes the scripted HUD inbox in normal play. The watcher makes changed GUI files visible while the game runs. Removing both launch flags leaves the council display stale. The separate automated engine harness retains developer mode for its isolated script tests.

- CK3 emits tagged records to the profile's `logs/debug.log`. The reader waits for a complete message, including multiline speech. Replaying old entries reconstructs context without automatically repeating old requests.
- The controller checks for changes about every half-second. One worker handles generation. The preview exposes the latest valid fragment for the current speaker. Ballots, opinion changes and deals wait for the whole response to pass validation.
- Native panels are generated under `mod/living/gui`. Text is escaped, wrapped or shortened with a tooltip. Temporary files are replaced atomically so CK3 sees complete panels. The open, idle chamber checks for changed campaign facts roughly every five seconds.
- `Panel.welcome` draws the listeners returned by `Court.witnesses`. Each portrait has a distinct widget name within its parent. In the transcript, the recorded roster resolves a speaker’s name to a character ID. `face` accepts only known role scopes and CK3 checks the live ID again before drawing. A former officeholder keeps their original link even when the portrait can no longer be resolved.
- `Panel.exchange_cards` groups the speaker, role and wrapped text. When a live reply exceeds the viewport, the preview keeps the newest words together with their speaker. The final scroll view rebuilds the complete exchange from storage. Only the preview can drop earlier lines.
- The HUD checks `run/envoy_inbox.txt`, `run/envoy_post.txt` and `run/envoy_research.txt` in separate frames on a four-second cycle. CK3 can drop commands started together. A dedicated mail worker keeps generated letters from blocking a live discussion. Both workers share one lock for the game enquiry file. A preview ballot can update the displayed votes. Only explicit confirmation can send an agreement for ratification. If a receipt takes longer than 25 seconds, the controller requests a fresh report. It does not repeat the payment.
- CK3 checks eligibility again when an agreement is applied. A changed petitioner, expired offer, missing sponsor or changed audience can invalidate old terms. Official game effects and the recorded terms take precedence over any generated explanation.

## Privacy and boundaries

**What goes to the selected provider.** Each generated turn can include what you typed, the date, ruler and realm reports, the people present, their political and personal details, eligible proposals and relevant memories. Consulting an event adds its visible text and replies. The bridge selects data from reports. It does not upload a save file. Avoid putting unrelated personal information into dialogue.

**Who knows what.** The local chronicle separates campaigns, player characters and private channels by character identity. A private audience can recall council sessions its participants witnessed. A full council prompt excludes private exchanges. Up to ten recent eligible records and two older witnessed commitments, threats or decisions can enter a prompt. A private commitment can constrain a council ballot without disclosing the private transcript.

**Where it stays.** The profile contains plain-text dialogue in `audiences.sqlite3`, debug logs and generated panel files. Keep the entire profile private. The launcher clears live panels at startup and the controller clears them on a normal exit. SQLite history lives outside a CK3 save, so loading an earlier save of the same campaign can preserve later dialogue. Back up both together. A different player character gets a separate history.

**Codex by default.** Windows calls `wsl.exe -d Ubuntu`, running the bridge with `/usr/bin/python3 -I`. The bridge runs `/usr/bin/codex app-server --stdio` with ChatGPT login required. The native path checks the provider, account type and `gpt-6.3-astra`. It removes API key environment variables and disables shell tools, web search, apps, plugins and configured MCP servers for that process. Only Envoy's bounded enquiries are registered for ordinary conversation. The login stays with Codex in WSL. Requests use your account allowance. An unavailable model stops that exchange.

**Personal Claude Code installation.** [claude_code.py](../companion/claude_code.py) runs the player's own executable in Ubuntu. Before CK3 starts and before each turn, it checks the CLI's [sign-in status](https://code.claude.com/docs/en/cli-reference). Only the status code crosses back to Windows. The plan launcher stops on a missing login, a different authentication method or a conflicting provider setting. Envoy never opens token files, signs anyone in or hosts requests.

The Windows controller waits for the Ubuntu helper to confirm the check before writing the prompt to standard input. Each exchange starts a fresh Sonnet session with safe mode, restricted mode, no built-in tools, no MCP servers and no saved CLI session. Only the structured response tool is expected. Envoy previews dialogue from its incremental JSON arguments and checks the final structured object, session and process exit before passing the reply to the game logic. Plain assistant commentary and diagnostics are excluded from the transcript. The local CLI sends the selected context to Anthropic.

**Optional Anthropic API.** The API launcher selects a fixed Sonnet model for the whole session. [launch.py](../companion/launch.py) removes the Anthropic API key from the game's launch environment and passes it only to the selected companion. A masked prompt accepts a session key when the Windows environment does not supply one. Envoy never writes the key to a file. The launcher keeps the companion environment in memory to support restarts. No Claude Code credentials are read.

[claude_api.py](../companion/claude_api.py) sends the selected context over HTTPS directly to the [Messages API](https://platform.claude.com/docs/en/api/messages/create) with a fixed model, no tools and the same structured reply fields. It removes the unsupported array upper bound from the [wire schema](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules) and retains the local speech count check. Only text deltas enter the preview. A reply requires the expected model, a complete stream, a normal end of turn and the expected field structure. The same political validation and CK3 guards apply to both providers.

**Changing engines.** Exit the game and choose a different launcher. There is no automatic fallback or cross-provider retry. The launchers share the same chronicle. A new provider can therefore receive earlier relevant exchanges that the current participants witnessed. A separate campaign has a separate history.

**What the model can decide.** The model writes character speech and constrained votes, reactions and offers. Ruler and listener traits, office, culture, date, known facts, commitments and political rules shape each response. Period dialogue is an interpretation and can include mistakes. Generated prose never becomes executable script. Only known actions and checked values can enter generated effects. The HUD can run local scripts with debug mode off. Treat the checkout and profile as trusted code and avoid untrusted overrides.
