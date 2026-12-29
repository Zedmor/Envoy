"""A private, voluntary return for one specific service between a direct liege and vassal."""

if __package__:
    from .estates import BUSINESS, OTHER, PLAYER, WATCH, sides
else:
    from estates import BUSINESS, OTHER, PLAYER, WATCH, sides

# Each four-field bid names the direction and source, the speaker's rank relative
# to the player, and either a return or the bare record (even if both are poor).
DEEDS = ("watch", "war")
# Saved as numbers because the game validates named flags before any orders arrive.
RECEIPTS = {"new_watch": 1, "new_war": 2, "return_watch": 3, "return_war": 4}
CLAIMS = {f"{act}_{deed}": (act == "call", deed) for act in ("call", "repay") for deed in DEEDS}
RANKS = {"liege": (OTHER, PLAYER), "vassal": (PLAYER, OTHER)}
RETURNS = ("backing", "relief")


def parties(code):
    claim, _ = CLAIMS[code]
    return (OTHER, PLAYER) if claim else (PLAYER, OTHER)


def proof(code):
    debtor, helper = parties(code)
    deed = CLAIMS[code][1]
    return f"envoy_owed_service = {{ DEBTOR = {debtor} HELPER = {helper} DEED = {deed} }}"


def eligible(code, service):
    debtor, helper = parties(code)
    return {
        "backing": f"envoy_can_back = {{ DEBTOR = {debtor} }}",
        "relief": f"envoy_can_relieve = {{ DEBTOR = {debtor} HELPER = {helper} }}",
    }[service]


def bond(rank):
    lord, vassal = RANKS[rank]
    return f"envoy_direct_service = {{ LORD = {lord} VASSAL = {vassal} }}"


def reports():
    lines = []
    for rank in RANKS:
        lines.append(f"if = {{ limit = {{ {bond(rank)} }}")
        for code in CLAIMS:
            prefix = f"ENVOY|BID| $ROLE$ |{code}|{rank}|"
            lines.append(f'if = {{ limit = {{ {proof(code)} }} debug_log = "{prefix}owed"')
            for service in RETURNS:
                lines.append(
                    f'if = {{ limit = {{ {eligible(code, service)} }} debug_log = "{prefix}{service}" }}'
                )
            lines.append("}")
        lines.append("}")
    return "\n".join(lines)


def records(c, room):
    members = c.members(room)
    if room in ("sitting", "council", "great") or len(members) != 1 or (room == "meeting" and c.plot):
        return {}
    role = members[0]
    return {
        row[1]: row[2]
        for row in c.bids
        if len(row) == 4
        and row[0] == role
        and row[1] in CLAIMS
        and row[2] in RANKS
        and (role not in RANKS or role == row[2])
        and row[3] == "owed"
    }


def allowed(c, room, code, rank, service):
    if service not in RETURNS or records(c, room).get(code) != rank:
        return False
    if service == "backing":
        return True
    other = c.people[c.members(room)[0]]
    if CLAIMS[code][0]:
        return (c.war or c.gold < 0) and other["gold"] >= 15
    return (other.get("war", False) or other["gold"] < 0) and c.gold >= 5


def record(code):
    if code in CLAIMS:
        _, helper = parties(code)
        action = "return_" + CLAIMS[code][1]
    elif code in BUSINESS:
        _, (_, helper) = sides(code)
        action = "new_watch" if code in WATCH else "new_war"
    else:
        return ""
    return f"""save_scope_value_as = {{ name = envoy_service_kind value = {RECEIPTS[action]} }}
        save_scope_value_as = {{ name = envoy_player_helped value = {"yes" if helper == PLAYER else "no"} }}"""


def order(item):
    code, rank, service = item.code, item.title, item.place
    debtor, helper = parties(code)
    lord, _ = RANKS[rank]
    before = f"{bond(rank)} {proof(code)} {eligible(code, service)}"
    if service == "backing":
        act = f"envoy_back_at_court = {{ LORD = {lord} DEBTOR = {debtor} HELPER = {helper} }}"
    else:
        act = f"{debtor} = {{ pay_short_term_gold = {{ target = {helper} gold = 5 }} }}"
    effect = f"""hidden_effect = {{
        {act}
        {helper} = {{ add_opinion = {{ target = {debtor} modifier = envoy_honoured_service years = 2 }} }}
    }}"""
    after = f"""{helper} = {{ has_opinion_modifier = {{ target = {debtor} modifier = envoy_honoured_service }} }}"""
    return before, effect, after


def summary(code, ru=False):
    claim, deed = CLAIMS[code]
    if ru:
        return ("Вам должны" if claim else "Ваш долг") + (" · стража" if deed == "watch" else " · война")
    return ("They owe you" if claim else "You owe them") + (" · watch" if deed == "watch" else " · war aid")


def label(item, ru=False):
    claim, _ = CLAIMS[item.code]
    if item.place == "backing":
        return (
            ("Просить поддержки" if claim else "Поддержать при дворе")
            if ru
            else ("Ask for backing" if claim else "Speak for them")
        )
    return (
        ("Просить 5 золота" if claim else "Дать 5 золота")
        if ru
        else ("Request 5 gold" if claim else "Offer 5 gold")
    )


def detail(item, ru=False):
    claim, deed = CLAIMS[item.code]
    if ru:
        intro = "За стражу" if deed == "watch" else "За помощь в войне"
        opinion = "Ваше мнение о собеседнике +5" if claim else "Мнение собеседника о вас +5"
        if item.place == "backing":
            court = "совета сюзерена" if item.title == "liege" else "вашего совета"
            terms = (
                ("Вам" if claim else "От вас")
                + f" 25 престижа. Мнение {court} о "
                + ("вас +10" if claim else "собеседнике +10")
            )
        else:
            terms = "Вам 5 золота" if claim else "С вас 5 золота"
        return f"{intro} · {terms}. {opinion}. Мнения на 2 года."
    intro = "Settles watch" if deed == "watch" else "Settles war aid"
    opinion = "Your opinion of them +5" if claim else "Their opinion of you +5"
    if item.place == "backing":
        court = "Their" if item.title == "liege" else "Your"
        terms = (
            ("Receive" if claim else "Give")
            + f" 25 prestige. {court} other councillors’ opinion of "
            + ("you +10" if claim else "them +10")
        )
    else:
        terms = "Receive 5 gold" if claim else "Pay 5 gold"
    return f"{intro} · {terms}. {opinion}. Opinions last 2 years."


def question(item, ru=False):
    claim, deed = CLAIMS[item.code]
    if ru:
        if claim:
            past = (
                "помните мою помощь со стражей?"
                if deed == "watch"
                else "помните, как моё серебро помогло вам на войне?"
            )
            return past + (
                " Замолвите теперь за меня слово перед советом?"
                if item.place == "backing"
                else " В ответ на ту услугу пришлёте мне пять золотых?"
            )
        past = "вы помогли мне со стражей." if deed == "watch" else "вы прислали мне серебро на войну."
        return past + (
            " Позвольте мне в ответ выступить за вас перед советом."
            if item.place == "backing"
            else " Примете в ответ пять золотых?"
        )
    if claim:
        past = (
            "remember when I helped guard your lands?"
            if deed == "watch"
            else "remember the silver I sent for your campaign?"
        )
        return past + (
            " Will you speak for me before the council in return?"
            if item.place == "backing"
            else " Will you send five gold in return?"
        )
    past = "you helped guard my lands." if deed == "watch" else "you sent silver for my campaign."
    return past + (
        " May I repay you by speaking for you before the council?"
        if item.place == "backing"
        else " Will you accept five gold in return?"
    )


def stake(code, rank):
    claim, deed = CLAIMS[code]
    giver, recipient = ("The player", "you") if claim else ("You", "the player")
    service = (
        "helped " + recipient + " guard a county"
        if deed == "watch"
        else "sent " + recipient + " ten gold for a war"
    )
    return f"You are the player's direct {rank}. {giver} {service}. " + (
        "You owe the player." if claim else "The player owes you."
    )


def interest(item):
    claim, _ = CLAIMS[item.code]
    terms = ("You spend" if claim else "You gain") + (
        " 25 prestige in public backing." if item.place == "backing" else " five gold in relief."
    )
    return stake(item.code, item.title) + " " + terms + " This settles only that service."
