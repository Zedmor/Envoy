"""Hover explanations shared by the two in-game council views."""

HINTS = {
    "diplomacy": (
        "Review a mission, private evidence or a debt. Review orders before committing. Time passes on the game clock.",
        "Посольства, личные донесения и долги. Перед отправкой проверьте условия. Время идёт по календарю игры.",
    ),
    "mission_confirm": (
        "Issue the exact instruction shown here. The game checks eligibility again. An open war hearing is adjourned.",
        "Утвердить указанное поручение. Игра вновь проверит условия. Военный совет будет отложен.",
    ),
    "favours": (
        "In Offers, ask for or return help once. A watch counts for three years, war aid for two. Public support costs 25 prestige. Relief costs 5 gold during war or debt. Both parties must agree.",
        "В предложениях можно попросить ответную услугу или вернуть долг. Стража помнится 3 года, помощь в войне — 2. Поддержка стоит 25 престижа, помощь при войне или долгах — 5 золота. Нужно согласие обоих.",
    ),
    "service": (
        "Discuss a joint watch or war aid with a direct liege or vassal. Each side must agree before CK3 applies the terms.",
        "Обсудите стражу или помощь в войне с прямым сюзереном или вассалом. Нужны согласие собеседника и ваше одобрение.",
    ),
    "receive_contact": (
        "Hear the sender privately. No promise, expense or opinion change until you respond.",
        "Личный разговор. До вашего ответа нет обязательств, расходов или перемен мнения.",
    ),
    "pass_contact": (
        "Decline this request. No cost or opinion change.",
        "Отклонить просьбу без расходов и изменения мнения.",
    ),
    "hear_caller": (
        "Ask for the opening words again. Sends nothing in your name.",
        "Повторно получить обращение. От вашего имени ничего не отправляется.",
    ),
    "room_sitting": (
        "Each councillor gets one vote. The liege votes and breaks ties. Voting ends the debate. The decree replaces any previous one for 180 days. Those who agree gain +2 opinion of you for a year, opponents lose 2.",
        "У каждого один голос. При равенстве решает голос сюзерена. Голосование завершает обсуждение. Указ заменит прежний на 180 дней. На год мнение сторонников о вас +2, противников −2.",
    ),
    "hear_chair": (
        "Ask the chair to open the debate. No vote is cast.",
        "Попросить сюзерена открыть заседание без голосования.",
    ),
    "offers": (
        "Choose terms to add to a message. The other person may accept, refuse or counter. You decide whether to sign.",
        "Выберите условия для сообщения. Собеседник может согласиться, отказаться или предложить свои. Решение за вами.",
    ),
    "approve": (
        "Approve these exact terms without a vote. CK3 checks again before acting.",
        "Одобрить без голосования. Игра ещё раз проверит условия перед выполнением.",
    ),
    "decline": (
        "Close the offer without signing. Earlier reactions remain.",
        "Закрыть предложение без согласия. Прежняя реакция сохранится.",
    ),
    "detach": ("Remove the proposal and keep your words.", "Убрать условия, сохранив текст сообщения."),
    "conspirators": (
        "Only willing local agents of this scheme can attend. Anyone away or unwilling hears nothing. To contact one agent, expand the scheme and choose the letter or meeting icon.",
        "Участвуют только согласившиеся агенты этой схемы поблизости. Остальные ничего не услышат. Для личного обращения раскройте список агентов и выберите значок письма или встречи.",
    ),
    "attend": (
        "Ask them to join. They may decline. If they accept, they hear new messages only. Each group keeps a separate record and draft.",
        "Позвать на встречу. Гость может отказаться. В случае согласия он услышит только дальнейшую беседу. У каждой группы свои записи и черновик.",
    ),
    "excuse": (
        "Ask this guest to leave. They remember what they heard and will hear nothing further.",
        "Попросить удалиться. Гость запомнит услышанное, но не услышит дальнейшую беседу.",
    ),
    "declined": (
        "They declined. You may ask again at a future meeting.",
        "Приглашение отклонено. Вы сможете позвать этого человека на следующую встречу.",
    ),
    "capacity": (
        "Eight guests are present. Excuse a guest before inviting another.",
        "На встрече восемь гостей. Чтобы пригласить ещё кого-то, попросите одного из гостей удалиться.",
    ),
    "room_meeting": (
        "Return to the meeting. Keep the game paused while you talk. The visit lasts one game day.",
        "Вернуться к личной встрече. Оставьте игру на паузе во время беседы. Встреча длится один игровой день.",
    ),
    "archive": (
        "Letters you have opened, newest first. Reading them again has no cost and sends no reply.",
        "Прочитанные письма, начиная с последних. Повторное чтение бесплатно и не отправляет ответ.",
    ),
    "mail_open": (
        "Read this letter. Other unread messages stay unread. Opening the inbox alone changes nothing.",
        "Прочесть это письмо. Остальные останутся непрочитанными. Просмотр списка ничего не меняет.",
    ),
    "business": (
        "The number counts unread replies and new requests. Track couriers, offers and votes here. Unsigned offers expire when the court report changes.",
        "Счётчик показывает непрочитанные ответы и новые обращения. Здесь также можно следить за гонцами, предложениями и голосованиями. Неподписанные предложения действуют до обновления сведений о дворе.",
    ),
    "aside": (
        "Remove these terms from the inbox. No payment or opinion change. You can negotiate again.",
        "Убрать предложение из списка. Платы и изменения мнения нет. Условия можно обсудить заново.",
    ),
    "effects": (
        "Opinion modifiers confirmed by CK3 for one year. Existing limits and other modifiers affect the total.",
        "Игра подтвердила изменения мнения на год. Итог зависит от пределов и других модификаторов.",
    ),
    "profile": (
        "View traits, personal history and the terms this person can offer.",
        "Показать черты, отношения и доступные условия соглашения.",
    ),
    "dealings": (
        "See your leverage and open a CK3 interaction. Review the game's own requirements, costs and risks before sending.",
        "Показать ваши рычаги влияния и открыть взаимодействия CK3. Перед отправкой проверьте условия, расходы и риски в игре.",
    ),
    "confidants": (
        "Choose a single adviser to discuss this person. Your private correspondence stays sealed. Choosing alone has no effect.",
        "Обсудите этого человека наедине с выбранным советником. Переписка останется у вас. Сам выбор ни на что не влияет.",
    ),
    "disclose": (
        "Only the next message shares the listed facts with this adviser. Secret contents and agent names stay hidden. Earlier disclosures can be remembered.",
        "Передать перечисленные сведения советнику только в следующем письме. Содержание тайн и имена агентов останутся скрытыми. О прежних признаниях собеседник может помнить.",
    ),
    "close": (
        "Return to the map. Your draft stays in this conversation until you quit CK3.",
        "Вернуться к карте. Черновик сохранится в этой беседе до выхода из игры.",
    ),
    "hide_meeting": (
        "Hide the conversation. You can return while the guests are still here.",
        "Скрыть беседу. Пока гости здесь, к встрече можно вернуться.",
    ),
    "end_meeting": (
        "Dismiss everyone and close the chat. Unsigned offers lapse. Memories, signed agreements and travel plans remain. The game stays paused if already paused.",
        "Отпустить всех и закрыть беседу. Неподписанные предложения утратят силу. Воспоминания, заключённые договоры и планы путешествий сохранятся. Пауза не снимается.",
    ),
    "find": (
        "Find a living character, right-click their portrait and choose Write privately or Request a meeting.",
        "Нажмите правой кнопкой на портрет живого персонажа и выберите «Написать лично» или «Попросить о встрече».",
    ),
    "recent": (
        "Reopen this correspondence. Only this person hears your words.",
        "Вернуться к переписке. Письмо прочтёт только этот человек.",
    ),
    "crown": (
        "Your authority shapes bargaining over military burdens. Your liege’s laws can restrict declarations. CK3 checks whether you may go to war.",
        "Ваша власть влияет на переговоры о воинских повинностях. Законы сюзерена могут ограничить право объявлять войны. Это право проверяет CK3.",
    ),
    "war_guests": (
        "Up to three powerful direct vassals are invited to speak first. Guests hear your argument and may change their opinion of you. Only seated councillors vote, once each. CK3 checks the legality of war.",
        "До трёх влиятельных прямых вассалов получают приглашение и говорят первыми. Ваши доводы могут изменить их мнение о вас. Голосуют лишь советники, по одному разу. Законность войны проверяет CK3.",
    ),
    "orders": (
        "Review proposed jobs and active orders. Approval covers one task at the stated cost. Delegating gives the named marshal ongoing control of routine duties until revoked or replaced. You retain command of armies.",
        "Здесь видны предложения и поручения. Одобрение касается одного задания по указанной цене. Маршал сам выбирает обычные задания до отзыва полномочий или замены. Вы командуете армиями.",
    ),
    "room_great": (
        "Discuss war, laws, succession and the burdens of the realm. Up to three powerful vassals here may advise. Only councillors vote. Speaking alone enacts nothing.",
        "Обсудите войну, законы, наследование и повинности. До трёх влиятельных вассалов на месте могут дать совет. Голосуют лишь советники. Сама беседа ничего не меняет в законах.",
    ),
    "attendance": (
        "Only available councillors at your location hear this discussion. Hover over a name to see the office. Each councillor has one vote.",
        "Вас слышат только свободные советники в том же месте. Наведите курсор на имя, чтобы увидеть должность. У каждого советника один голос.",
    ),
    "room_council": (
        "Everyone seated here hears your words. You can discuss strategy or put a proposal to a vote.",
        "Вас услышат все члены совета. Обсудите планы или внесите предложение на голосование.",
    ),
    "rooms": (
        "Scroll to see your council, rulers and recent contacts. Choose a name for private correspondence.",
        "Прокрутите список советников, правителей и недавних собеседников. Выберите имя для личной переписки.",
    ),
    "messages": (
        "Choose Read history for earlier exchanges. Select an underlined name to inspect that person.",
        "Нажмите «Вся беседа», чтобы вернуться к прежним словам. Нажмите на подчёркнутое имя, чтобы узнать о персонаже.",
    ),
    "scrollback": (
        "Scroll through the exchange above. Choose Latest to return to the newest words.",
        "Прокрутите беседу. Кнопка «К последним» вернёт вас к последним словам.",
    ),
    "earlier": ("Read the previous twelve exchanges.", "Открыть двенадцать более ранних бесед."),
    "later": ("Read the next twelve exchanges.", "Открыть двенадцать более поздних бесед."),
    "latest": ("Return to the most recent exchange.", "Вернуться к последней беседе."),
    "reports": (
        "Toggle the political report. Read about factions, the succession and foreign rulers without taking a turn.",
        "Открыть или закрыть донесения о группировках, престолонаследии и соседях. Время не пройдёт.",
    ),
    "return": (
        "Return to the conversation. Reading the ledger costs nothing.",
        "Вернуться к беседе. Просмотр записей бесплатный.",
    ),
    "domain": (
        "Compare the treasury, monthly balance, soldiers and county control to the last recorded decree.",
        "Сравнить казну, месячный баланс, войска и контроль с записями при последнем указе.",
    ),
    "county_next": ("Show the next seven counties.", "Показать следующие семь графств."),
    "county_prev": ("Show the previous seven counties.", "Показать предыдущие семь графств."),
    "auto": (
        "Toggle automatic hearings when you enter a war or fall into debt. Plus means enabled.",
        "Созывать совет при вступлении в войну или появлении долга. Плюс означает, что слушания включены.",
    ),
    "floor": (
        "Invite someone to raise a concern. Listening alone has no opinion cost.",
        "Предоставить слово собеседнику. Само слушание не изменит мнение.",
    ),
    "manner": (
        "Cycle through plain speech, persuasion, intimidation and deceit. Threats can breed fear and grievance. A detected lie costs trust.",
        "Сменить тон. Доступны прямая речь, убеждение, запугивание и обман. Угрозы вызывают страх и обиду. Разоблачённая ложь подрывает доверие.",
    ),
    "sound": (
        "Privately ask how they might vote and why. Their answer is tentative. Asking can change their opinion.",
        "Наедине спросить, как и почему советник намерен голосовать. Ответ ни к чему не обязывает. Вопрос может изменить мнение о вас.",
    ),
    "leaning": (
        "An informal answer. They can change their mind before the vote.",
        "Предварительный ответ. Советник может передумать до голосования.",
    ),
    "manage_schemes": (
        "Open CK3’s intrigue window. Recruit agents there and wait for their acceptance before discussing a commission.",
        "Открыть окно интриг. Пригласите агентов и дождитесь согласия, прежде чем обсуждать поручение.",
    ),
    "mandates": (
        "Discuss terms in private. Only an agent in your current scheme can take a commission. A recommendation can improve your standing without guaranteeing an office.",
        "Обсудите условия наедине. Поручение доступно только агенту действующей схемы. Поручительство улучшает положение при дворе, но не гарантирует должность.",
    ),
    "motions": (
        "Choose a matter for a formal vote. You can speak first. Ordinary offers need only your approval.",
        "Выберите вопрос для голосования. Сначала можно выступить. Для обычных предложений достаточно вашего согласия.",
    ),
    "division": (
        "More than half of all seated voters must support the motion. Abstentions count towards the total. Guests have no vote.",
        "Нужно больше половины голосов советников. Воздержавшиеся входят в общее число. Гости не голосуют.",
    ),
    "vote": (
        "Call the vote now without sending the draft. A majority requires more than half of all seats present. Review the result before acting.",
        "Голосовать сейчас, не отправляя черновик. Для большинства нужно больше половины голосов советников. Прежде чем действовать, изучите итог.",
    ),
    "solicit": (
        "Your next message asks for a commitment. One appeal per voter. Return to the council and call another vote.",
        "Попросите советника поддержать вас. К каждому можно обратиться один раз. Затем вернитесь в совет и проведите новое голосование.",
    ),
    "submit": (
        "Put these exact terms before the council. No money changes hands yet.",
        "Передать условия на обсуждение совета. Деньги пока остаются у вас.",
    ),
    "topic_rents": (
        "Ask immediately about rents and the cost to your subjects. Everyone present hears you.",
        "Сразу спросить о доходах и последствиях для подданных. Вас услышит весь совет.",
    ),
    "topic_safety": (
        "Ask immediately about allies, defence and reserves. Everyone present hears you.",
        "Сразу спросить о союзниках, обороне и запасах. Вас услышит весь совет.",
    ),
    "topic_review": (
        "Ask immediately what has changed since the accord. Everyone present hears you.",
        "Сразу обсудить перемены со дня договора. Вас услышит весь совет.",
    ),
    "war": (
        "Seek leave to declare this war. Defying a refusal costs 10 base tyranny. You still send the declaration in CK3.",
        "Запросить согласие на войну. Вопреки отказу вы получите 10 базовой тирании. Объявить войну нужно в окне игры.",
    ),
    "succession": (
        "Supporters give the heir +15 opinion, opponents −10 for three years. Defiance costs 5 base tyranny. Succession law stays unchanged.",
        "На три года мнение сторонников о наследнике +15, противников −10. За неповиновение совету 5 базовой тирании. Закон не изменится.",
    ),
    "oath": (
        "Swear to avoid declaring war for a year. Keeping your word earns +8 opinion, breaking it costs 20.",
        "Дать клятву год не объявлять войн. Сдержите слово и получите +8 к мнению. Нарушение стоит 20.",
    ),
    "redress": (
        "An apology costs 50 prestige and needs both the petitioner's support and a majority.",
        "Извинение стоит 50 престижа. Нужны согласие просителя и большинство голосов.",
    ),
    "Trust": (
        "How far your word is believed. An exposed lie can undermine later appeals.",
        "Насколько верят вашему слову. Разоблачённая ложь осложнит новые просьбы.",
    ),
    "Respect": (
        "How much weight your judgement carries. Failed threats can diminish respect.",
        "Насколько ценят ваши суждения. Неудачная угроза может лишить вас уважения.",
    ),
    "Fear": (
        "Fear can secure support under pressure while leaving a lasting grievance.",
        "Страх может принести голос под давлением, но оставить обиду.",
    ),
    "Grievance": (
        "Accumulated resentment can bring opponents together. Heeding counsel helps repair relations.",
        "Обиды могут сплотить противников. Внимание к советам помогает восстановить отношения.",
    ),
    "prev": ("Read the previous page of advice.", "Прочесть предыдущую страницу обсуждения."),
    "next": ("Read the next page of advice.", "Прочесть следующую страницу обсуждения."),
    "retry": (
        "Ask again about this event. No event answer is chosen.",
        "Ещё раз обсудить событие. Ответ останется за вами.",
    ),
    "back": (
        "Return to the original event to make your decision.",
        "Вернуться к событию и принять решение.",
    ),
    "pick": (
        "Preview who will feel heard or slighted. Only your answer in the event counts.",
        "Узнайте, кто почувствует поддержку или обиду. Решение принимается в окне события.",
    ),
    "write": (
        "Write up to 420 characters here. Enter sends to the named audience. Switching conversations keeps your draft.",
        "Введите до 420 знаков. Enter отправит сообщение указанным адресатам. При смене беседы черновик сохранится.",
    ),
    "busy": ("Wait for the current exchange to finish.", "Дождитесь завершения беседы."),
    "unavailable": ("Unavailable at this stage.", "Сейчас недоступно."),
}
