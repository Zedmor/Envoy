"""Local business between a direct lord and a vassal. Both directions use the same rules."""

import re

# Each row fixes the human's position and the beneficiary of the agreement.
WATCH = {
    "fund_home": (True, True),
    "fund_vassal": (True, False),
    "guard_home": (False, True),
    "guard_liege": (False, False),
}
AID = {
    "aid_vassal": (True, False),
    "ask_vassal": (True, True),
    "aid_liege": (False, False),
    "ask_liege": (False, True),
}
BUSINESS = {**WATCH, **AID}

PLAYER = "scope:envoy_signer"
OTHER = "scope:envoy_partner"


def sides(code):
    lord, home = BUSINESS[code]
    return (
        (PLAYER, OTHER) if lord else (OTHER, PLAYER),
        (PLAYER, OTHER) if home else (OTHER, PLAYER),
    )


def check(code):
    (lord, vassal), (recipient, helper) = sides(code)
    pair = f"envoy_direct_service = {{ LORD = {lord} VASSAL = {vassal} }}"
    if code in WATCH:
        return f"{pair} envoy_can_share_watch = {{ LORD = {lord} VASSAL = {vassal} }}"
    return f"{pair} envoy_can_send_aid = {{ DONOR = {helper} RECIPIENT = {recipient} }}"


def read_business():
    rows = []
    for code in BUSINESS:
        if code in WATCH:
            _, (holder, _) = sides(code)
            body = f"""{holder} = {{
                ordered_held_title = {{
                    limit = {{ envoy_watch_needed = yes }}
                    order_by = {{ value = 100 subtract = county_control_baseline }}
                    max = 1 check_range_bounds = no
                    debug_log = "ENVOY|BID| $ROLE$ |{code}|[THIS.Title.GetKey]|[THIS.Title.GetNameNoTierNoTooltip]"
                }}
            }}"""
        else:
            body = f'debug_log = "ENVOY|BID| $ROLE$ |{code}"'
        rows.append(f"if = {{ limit = {{ {check(code)} }} {body} }}")
    return "\n".join(rows)


def allowed(c, room, code, title, place):
    members = c.members(room)
    if room in ("council", "sitting") or len(members) != 1:
        return False
    role = members[0]
    other = c.people[role]
    lord, home = BUSINESS[code]
    if role == ("liege" if lord else "vassal"):
        return False
    if code in WATCH:
        funded = c.gold >= 5 if lord else other.get("gold", 0) >= 20
        return bool(funded and place and re.fullmatch(r"c_[a-zA-Z0-9_]{1,84}", title))
    if title or place:
        return False
    if home:
        return c.war and other.get("gold", 0) >= 30 and other.get("opinion", -1) >= 0
    return other.get("war", False) and c.gold >= 10


def order(item):
    code = item.code
    (lord, vassal), (beneficiary, helper) = sides(code)
    before = check(code)
    if code in WATCH:
        title = f"title:{item.title}"
        before += f" {title} = {{ holder ?= {beneficiary} envoy_watch_needed = yes }}"
        effect = f"""hidden_effect = {{
            {lord} = {{ remove_short_term_gold = 5 }}
            {vassal} = {{ add_character_modifier = {{ modifier = envoy_watch_service years = 3 }} }}
            {title} = {{ add_county_modifier = {{ modifier = envoy_wardens years = 3 }} }}
            {beneficiary} = {{ add_opinion = {{ target = {helper} modifier = envoy_watch_help years = 3 }} }}
        }}"""
        after = f"{title} = {{ has_county_modifier = envoy_wardens }} {vassal} = {{ has_character_modifier = envoy_watch_service }}"
    else:
        effect = f"""hidden_effect = {{
            {helper} = {{ pay_short_term_gold = {{ target = {beneficiary} gold = 10 }} }}
            {beneficiary} = {{ add_opinion = {{ target = {helper} modifier = envoy_war_help years = 2 }} }}
        }}"""
        after = f"{beneficiary} = {{ has_opinion_modifier = {{ target = {helper} modifier = envoy_war_help }} }}"
    return before, effect, after


def label(item, ru=False):
    _, home = BUSINESS[item.code]
    if item.code in WATCH:
        return ("Стража · " if ru else "Watch · ") + item.place
    return (("Просить помощи", "Помочь в войне") if ru else ("Request war aid", "Send war aid"))[not home]


def detail(item, ru=False):
    lord, home = BUSINESS[item.code]
    if item.code in WATCH:
        if ru:
            share = (
                "С вас 5 золота, с вассала −10% ополчения"
                if lord
                else "С сюзерена 5 золота, с вас −10% ополчения"
            )
            return f"{item.place} · {share}. На 3 года · базовый контроль +10, ниже базы +0,2/мес. Владелец получает +8 к мнению о помощнике."
        share = "You pay 5 gold, vassal −10% levies" if lord else "Liege pays 5 gold, you lose 10% levies"
        return f"{item.place} · {share}. 3 years · +10 baseline control, +0.2/month below it. Holder gains +8 opinion of helper."
    if ru:
        return (
            "Вам 10 золота на войну. Ваше мнение о дарителе +10 на 2 года."
            if home
            else "С вас 10 золота на войну. Мнение получателя о вас +10 на 2 года."
        ) + " Без вступления в войну."
    return (
        "Receive 10 gold for your war. Your opinion of the donor +10 for 2 years."
        if home
        else "Send 10 gold for their war. Their opinion of you +10 for 2 years."
    ) + " No entry into the war."


def question(item, ru=False):
    lord, home = BUSINESS[item.code]
    if item.code in WATCH:
        if lord:
            return (
                f"я дам пять золотых на стражу в графстве {item.place}. Выделите десятую часть ополчения на три года?"
                if ru
                else f"I will pay five gold for a watch in {item.place}. Will you spare one man in ten for three years?"
            )
        return (
            f"я выделю десятую часть ополчения на три года. Дадите пять золотых на стражу в графстве {item.place}?"
            if ru
            else f"I can spare one man in ten for three years. Will you pay five gold for a watch in {item.place}?"
        )
    if home:
        return (
            "поможете мне десятью золотыми на ведение войны?"
            if ru
            else "will you send ten gold to help pay for my campaign?"
        )
    return (
        "я готов дать десять золотых на вашу войну. Примете помощь?"
        if ru
        else "I can spare ten gold for your campaign. Will you accept my aid?"
    )


def interest(item):
    lord, home = BUSINESS[item.code]
    role = "You are the player's direct vassal. " if lord else "You are the player's direct liege. "
    if item.code in WATCH:
        cost = (
            "You supply one soldier in ten for three years."
            if lord
            else "You spend five gold on the watch."
        )
        return (
            role
            + cost
            + (
                " It protects the player's county. Ask why this merits your help."
                if home
                else " It protects your county. Weigh the benefit against your other needs."
            )
        )
    return role + (
        "You pay ten gold. Weigh your own finances and the danger if their war goes badly."
        if home
        else "You receive ten gold for your campaign, with no military commitment or hook."
    )
