"""Private mandates. All game identifiers here are fixed or bounded game-generated integers."""

import re

# Eligibility is the occupied slot in an actual scheme. Choosing an agent does not
# select the outcome event. A plot gets one extra commission for its entire life.
SCHEMES = {
    "murder": ("Murder", "Убийство", "assassin poisoner thug infiltrator footpad alibi lookout"),
    "abduct": ("Abduction", "Похищение", "muscle thug footpad lookout"),
    "fabricate_hook": ("Fabricate hook", "Создание влияния", "outcast diplomat thief infiltrator lookout"),
    "claim_throne": ("Claim throne", "Претензия на престол", "diplomat scribe cleric justiciar"),
}
AGENTS = {
    "assassin": ("decisive", "Assassin", "Убийца"),
    "poisoner": ("decisive", "Poisoner", "Отравитель"),
    "thug": ("decisive", "Thug", "Головорез"),
    "muscle": ("decisive", "Muscle", "Силач"),
    "infiltrator": ("haste", "Infiltrator", "Лазутчик"),
    "footpad": ("haste", "Footpad", "Разбойник"),
    "alibi": ("quiet", "Alibi", "Алиби"),
    "lookout": ("quiet", "Lookout", "Дозорный"),
    "outcast": ("decisive", "Outcast", "Изгой"),
    "diplomat": ("decisive", "Diplomat", "Дипломат"),
    "thief": ("quiet", "Thief", "Вор"),
    "scribe": ("haste", "Scribe", "Писец"),
    "cleric": ("quiet", "Cleric", "Священник"),
    "justiciar": ("quiet", "Justiciar", "Юстициарий"),
}
JOBS = {
    kind + "_" + slot: (kind, slot) for kind, (_, _, slots) in SCHEMES.items() for slot in slots.split()
}
DUTY = {
    "decisive": (
        "Take the lead",
        "Взять дело на себя",
        "+10 success chance, −5 secrecy",
        "+10 к шансу успеха, −5 к тайности",
    ),
    "haste": (
        "Hasten the scheme",
        "Ускорить дело",
        "−10 days per phase, −5 secrecy",
        "−10 дн. на этап, −5 к тайности",
    ),
    "quiet": ("Protect the secret", "Хранить тайну", "+10 secrecy", "+10 к тайности"),
}
SUPPORT = {
    "introduce": ("Court introduction", "Представление ко двору", "10 gold", "10 золота", 8),
    "endorse": ("Council backing", "Поручительство советника", "You owe a favour", "С вас услуга", 15),
}
PATRONS = {code + suffix: code for code in SUPPORT for suffix in ("", "_second")}


def read_support():
    rows = []
    for code, other in (("introduce", "envoy_endorsed_at_court"), ("endorse", "envoy_introduced")):
        rows.append(f"""if = {{
          limit = {{ envoy_can_{code} = yes }}
          if = {{ limit = {{ {other} = yes }}
            liege = {{ debug_log = "ENVOY|BID| $ROLE$ |{code}_second|[THIS.Char.GetID]|[THIS.Char.GetNameNoTooltip]" }}
          }}
          else = {{ liege = {{ debug_log = "ENVOY|BID| $ROLE$ |{code}|[THIS.Char.GetID]|[THIS.Char.GetNameNoTooltip]" }} }}
        }}""")
    return "\n".join(rows)


def slot_check(slot, who="scope:envoy_partner"):
    return f"any_scheme_agent_slot = {{ is_filled = yes is_agent_slot_type = agent_{slot} slot_character = {who} }}"


def read_plots():
    rows = []
    for code, (scheme, slot) in JOBS.items():
        rows.append(f"""if = {{ limit = {{ scheme_type = {scheme} {slot_check(slot)} }}
            debug_log = "ENVOY|BID| $ROLE$ |{code}|[THIS.Var('envoy_plot_serial').GetValue|0]|[THIS.Var('envoy_subject').Char.GetNameNoTooltip]"
        }}""")
    kinds = " ".join(f"scheme_type = {kind}" for kind in SCHEMES)
    return f"""
    every_scheme = {{
        limit = {{
            scheme_owner = scope:envoy_signer
            OR = {{ {kinds} }}
            scheme_target_character ?= {{ is_alive = yes }}
            envoy_uncommissioned = yes
            any_scheme_agent_character = {{ this = scope:envoy_partner }}
        }}
        if = {{
            limit = {{ NOT = {{ has_variable = envoy_plot_serial }} }}
            scope:envoy_signer = {{
                if = {{ limit = {{ NOT = {{ has_variable = envoy_plot_count }} }}
                    set_variable = {{ name = envoy_plot_count value = 0 }}
                }}
                change_variable = {{ name = envoy_plot_count add = 1 }}
            }}
            set_variable = {{ name = envoy_plot_serial value = scope:envoy_signer.var:envoy_plot_count }}
            set_variable = {{ name = envoy_subject value = scheme_target_character }}
        }}
        if = {{ limit = {{ var:envoy_subject ?= scheme_target_character var:envoy_plot_serial > 0 }}
        {" ".join(rows)}
        }}
    }}"""


def shared(c, room, code, serial, subject):
    """No general council business. Every listener must know this same scheme."""
    if room == "council" or not subject or not re.fullmatch(r"[1-9][0-9]{0,8}", serial):
        return False
    if code in PATRONS:
        return len(c.members(room)) == 1 and (PATRONS[code] != "introduce" or c.gold >= 10)
    if c.gold < 5:
        return False
    return all(
        any(
            len(row) == 4
            and row[0] == listener
            and row[1] in JOBS
            and JOBS[row[1]][0] == JOBS[code][0]
            and row[2] == serial
            and row[3] == subject
            for row in c.bids
        )
        for listener in c.members(room)
    )


def title(item, ru):
    if item.code in PATRONS:
        return SUPPORT[PATRONS[item.code]][ru] + " · " + item.place
    kind, slot = JOBS[item.code]
    return SCHEMES[kind][ru] + " · " + item.place + " · " + AGENTS[slot][1 + ru]


def detail(item, ru):
    heading = title(item, ru)
    if item.code in PATRONS:
        _, _, en, rus, score = SUPPORT[PATRONS[item.code]]
        text = (
            f"{rus}. Мнение сюзерена +{score}, поручителя +3 на 3 года"
            if ru
            else f"{en}. Liege opinion +{score}, backer +3 for 3 years"
        )
        if item.code.endswith("_second"):
            text += ", +50 престижа" if ru else ", +50 prestige"
        return heading + " · " + text
    task = DUTY[AGENTS[JOBS[item.code][1]][0]]
    return " · ".join(
        (
            heading,
            task[ru],
            "5 золота" if ru else "5 gold",
            task[2 + ru],
            "Одно поручение на схему. Исход не решён."
            if ru
            else "One commission per scheme. Outcome uncertain.",
        )
    )


def question(item, ru):
    if item.code in PATRONS:
        if PATRONS[item.code] == "introduce":
            return (
                f"мне нужна добрая молва при дворе. Замолвите за меня слово за десять золотых, чтобы обо мне услышал мой сюзерен — {item.place}?"
                if ru
                else f"will you speak well of me at the court of {item.place} for ten gold?"
            )
        return (
            f"поручитесь за меня в совете? Пусть {item.place} услышит обо мне от вас. За мной останется услуга."
            if ru
            else f"will you recommend me to {item.place} in return for a favour?"
        )
    kind, slot = JOBS[item.code]
    task = AGENTS[slot][0]
    request = {
        "quiet": ("keep our secret", "уберечь нашу тайну"),
        "haste": ("press the matter forward", "ускорить дело"),
        "decisive": ("take the lead", "взять дело на себя"),
    }[task]
    if slot == "poisoner":
        request = ("serve as our poisoner", "выступить в роли отравителя")
    subject = {
        "murder": ("the plot against", "нашем заговоре"),
        "abduct": ("the abduction of", "похищении"),
        "fabricate_hook": ("gaining leverage over", "поисках рычага влияния"),
        "claim_throne": ("my claim to the throne of", "моих правах на престол"),
    }[kind]
    if ru:
        return (
            f"речь о {subject[1]}. Цель всё та же — {item.place}. Возьмётесь {request[1]} за пять золотых?"
        )
    return f"concerning {subject[0]} {item.place}, will you {request[0]} for five gold?"


def order(c, room, item):
    """The label never goes into executable script. Re-test the exact price, scope and consent."""
    if item.code in PATRONS:
        base = PATRONS[item.code]
        other = "envoy_endorsed_at_court" if base == "introduce" else "envoy_introduced"
        check = "envoy_introduced" if base == "introduce" else "envoy_endorsed_at_court"
        second = "yes" if item.code.endswith("_second") else "no"
        return f"envoy_can_{base} = yes {other} = {second}", f"envoy_{base}_effect = yes", f"{check} = yes"
    kind, slot = JOBS[item.code]
    modifier = "envoy_plot_" + AGENTS[slot][0]
    witnesses = " ".join(
        f"any_scheme_agent_character = {{ this = scope:envoy_signer.var:envoy_{role} }}"
        for role in c.members(room)
        if role != item.role
    )
    match = f"""scheme_owner = scope:envoy_signer scheme_type = {kind}
        var:envoy_plot_serial ?= {item.title}
        var:envoy_subject ?= scheme_target_character
        scheme_target_character ?= {{ is_alive = yes }}
        envoy_uncommissioned = yes
        {slot_check(slot)} {witnesses}"""
    before = f"gold >= 5 any_scheme = {{ {match} }}"
    effect = f"""random_scheme = {{
        limit = {{ {match} }}
        add_scheme_modifier = {{ type = {modifier} }}
        if = {{ limit = {{ has_scheme_modifier = {modifier} }}
            scope:envoy_signer = {{ pay_short_term_gold = {{ target = scope:envoy_partner gold = 5 }} }}
        }}
    }}"""
    after = f"any_scheme = {{ var:envoy_plot_serial ?= {item.title} has_scheme_modifier = {modifier} }}"
    return before, effect, after


# Bookmarks only. These roles are never conversation participants or model instructions.
OFFICES = ("chancellor", "steward", "marshal", "spymaster", "chaplain")
HOUSEHOLD = tuple("household" + str(i) for i in range(1, 4))
NETWORK = tuple("senior_" + name for name in OFFICES) + HOUSEHOLD
AGENT_LINKS = tuple("accomplice" + str(i) for i in range(1, 7))


def read_contacts():
    """Capture the liege's public household separately from the ruler's own known agents."""

    def bookmark(key):
        return f"""save_scope_as = envoy_bookmark
            scope:envoy_player = {{ set_variable = {{ name = envoy_{key} value = scope:envoy_bookmark days = 100 }} }}
            debug_log = "ENVOY|CONTACT|{key}|[THIS.Char.GetID]|[THIS.Char.GetNameNoTooltip]" """

    def collect(keys):
        return "\nelse_".join(
            f"if = {{ limit = {{ NOT = {{ exists = scope:envoy_player.var:envoy_{key} }} }} {bookmark(key)} }}"
            for key in keys
        )

    output = ["envoy_read_contacts = {"]
    for key in (*NETWORK, *AGENT_LINKS):
        output.append(f"if = {{ limit = {{ has_variable = envoy_{key} }} remove_variable = envoy_{key} }}")
    output.append("liege ?= {")
    valid = "is_ai = yes is_adult = yes is_alive = yes is_imprisoned = no"
    for office in OFFICES:
        post = "court_chaplain" if office == "chaplain" else office
        output.append(
            f"cp:councillor_{post} ?= {{ if = {{ limit = {{ {valid} }} {bookmark('senior_' + office)} }} }}"
        )
    output.append(f"""ordered_courtier = {{
        limit = {{ {valid} is_councillor = no }}
        order_by = diplomacy max = 3 check_range_bounds = no
        {collect(HOUSEHOLD)}
    }} }}""")
    kinds = " ".join(f"scheme_type = {kind}" for kind in SCHEMES)
    output.append(f"""every_scheme = {{
        limit = {{ scheme_owner = scope:envoy_player OR = {{ {kinds} }} }}
        every_scheme_agent_character = {{
            limit = {{ {valid} }}
            {collect(AGENT_LINKS)}
        }}
    }} }}""")
    return "\n".join(output)
