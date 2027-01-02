"""One catalogue for the game's checks, the conversation and the signed instruction."""

import re
from dataclasses import dataclass

if __package__:
    from . import diplomacy, estates, intrigue, obligations, realm, separate_peace
else:
    import diplomacy
    import estates
    import intrigue
    import obligations
    import realm
    import separate_peace

DUTIES = {
    "collect_taxes": ("steward", "Manage estates", "Управлять поместьями"),
    "develop_county": ("steward", "Increase prosperity", "Повысить процветание"),
    "train_commanders": ("marshal", "Train commanders", "Обучать командиров"),
    "organize_levies": ("marshal", "Organize army", "Организовать армию"),
    "increase_control": ("marshal", "Restore control", "Восстановить контроль"),
    "domestic_affairs": ("chancellor", "Domestic affairs", "Внутренние дела"),
    "foreign_affairs": ("chancellor", "Foreign affairs", "Международные отношения"),
    "disrupt_schemes": ("spymaster", "Disrupt schemes", "Помешать проискам"),
    "support_schemes": ("spymaster", "Support schemes", "Поддерживать происки"),
    "religious_relations": ("chaplain", "Religious relations", "Религиозные отношения"),
}
LOCAL = {"develop_county", "increase_control"}
WORKS = {
    "farming_fields_1": ("villages", "Fields", "Поля"),
    "meadowlands_pastures_1": ("villages", "Pastures", "Пастбища"),
    "communal_woodland_1": ("villages", "Woodland", "Общинные леса"),
    "pit_mining_1": ("villages", "Open pits", "Открытые шахты"),
    "market_fairs_1": ("villages", "Village market", "Деревенский рынок"),
    "blacksmiths_forge_1": ("villages", "Forge", "Кузница"),
    "communal_mill_1": ("villages", "Mill", "Мельница"),
    "local_bailiffs_1": ("villages", "Bailiffs", "Дом бейлифа"),
    "roadside_inns_1": ("villages", "Roadside inn", "Придорожная таверна"),
    "day_market_1": ("market", "Day market", "Дневной рынок"),
    "livestock_market_1": ("market", "Livestock market", "Скотный рынок"),
    "watchtowers_1": ("border_forts", "Watchtowers", "Дозорные башни"),
    "toll_gates_1": ("border_forts", "Toll gates", "Таможенная застава"),
    "mustering_grounds_1": ("military", "Muster grounds", "Сборные пункты"),
    "archery_ranges_1": ("military", "Archery ranges", "Стрельбища"),
    "ramparts_1": ("walls", "Ramparts", "Валы"),
    "wharf_1": ("port", "Wharf", "Причалы"),
    "pb_villages_01": ("villages", "Villages", "Деревни"),
    "pb_market_01": ("market", "Market", "Рынок"),
    "pb_military_01": ("military", "Military district", "Военный район"),
    "pb_walls_01": ("walls", "Walls", "Стены"),
    "pb_border_forts_01": ("border_forts", "Border forts", "Пограничные укрепления"),
    "pb_port_01": ("port", "Port", "Порт"),
}
# These involve subtargets, variable costs or further consent. Open CK3's own form.
FORMS = {
    "negotiate_alliance_interaction": ("Negotiate alliance", "Обсудить союз"),
    "call_ally_interaction": ("Call ally", "Призвать союзника"),
    "invite_to_court_interaction": ("Invite to court", "Пригласить ко двору"),
    "arrange_marriage_interaction": ("Arrange marriage", "Устроить брак"),
    "educate_child_interaction": ("Educate child", "Дать образование"),
    "offer_guardianship_interaction": ("Offer guardianship", "Предложить опеку"),
    "ransom_interaction": ("Ransom", "Потребовать выкуп"),
    "release_from_prison_interaction": ("Negotiate release", "Обсудить освобождение"),
    "gift_interaction": ("Send gift", "Послать подарок"),
    "join_war_interaction": ("Offer to join a war", "Вступить в войну"),
    "offer_peace_interaction": ("Offer peace", "Предложить мир"),
    "offer_vassalization_interaction": ("Offer vassalage", "Предложить вассалитет"),
    "offer_fealty_interaction": ("Swear fealty", "Присягнуть на верность"),
    "liege_modify_vassal_contract_interaction": ("Revise their contract", "Изменить договор вассала"),
    "vassal_modify_vassal_contract_interaction": ("Revise my contract", "Изменить мой договор"),
    "grant_titles_interaction": ("Grant titles", "Даровать титулы"),
    "grant_independence_interaction": ("Grant independence", "Даровать независимость"),
    "offer_ward_interaction": ("Offer ward", "Предложить воспитанника"),
    "offer_hostage_interaction": ("Offer hostage", "Предложить заложника"),
    "exchange_hostage_interaction": ("Exchange hostages", "Обменяться заложниками"),
    "return_hostage_interaction": ("Return hostage", "Вернуть заложника"),
    "pay_ransom_interaction": ("Pay ransom", "Заплатить выкуп"),
    "request_council_interaction": ("Request council seat", "Просить место в совете"),
    "offer_tributary_status_interaction": ("Discuss tribute", "Обсудить дань"),
    "become_tributary_interaction": ("Offer to pay tribute", "Предложить платить дань"),
}
# The player may ask in their own words. These are concessions for the other
# side to volunteer, never buttons that compel their consent.
COUNTERS = {"halfyear", "surety"}
DEALS = {
    "halfyear": (
        "Pay 9 gold for six months of mutual peace.",
        "Заплатить 9 золотых за взаимное перемирие на полгода.",
    ),
    "surety": (
        "One year of mutual peace. They gain a favour hook on you. No gold. No new Envoy borrowing for three years.",
        "Перемирие на год. Вы даёте собеседнику влияние на вас. Без платы золотом. Три года нельзя брать новые займы в Envoy.",
    ),
    "advance": (
        "Receive 15 gold. They gain a favor hook on you.",
        "Вам 15 золота. Собеседник получит влияние на вас.",
    ),
    "sponsor": (
        "Pay 15 gold. Gain a favor hook on them.",
        "Заплатить 15 золота за влияние на собеседника.",
    ),
    "indemnity": (
        "Receive 15 gold for a mutual truce of one year.",
        "Вам 15 золота за взаимное перемирие на год.",
    ),
    "silver": ("Give 5 gold freely. Nothing owed.", "Подарить 5 золота без обязательств."),
}
ACCORDS = ("pact", "tribute", "pledge", "patronage")


def price(code):
    return 50 if code.startswith("pb_") else 30


def office(role):
    return "cp:councillor_" + ("court_chaplain" if role == "chaplain" else role)


def site(code, *, planning=False):
    district = WORKS[code][0] + "_district"
    slot = (
        f"NOT = {{ province_has_district = {district} }}"
        if code.startswith("pb_")
        else f"""any_built_regular_district = {{ district_type = district_type:{district} free_building_slots > 0 }}
            NOT = {{ has_building_or_higher = {code} }}"""
    )
    structural = f"has_holding = yes has_ongoing_holding_construction = no {slot}"
    return structural if planning else structural + f" can_start_building_construction_for_owner = {code}"


def county(code):
    if code == "increase_control":
        return "OR = { county_control < county_control_baseline has_county_corruption_trigger = yes }"
    return ""


def read_effect(game=None):
    """Compile the static CK3 checks once at installation. No model input."""
    lines = [
        "envoy_bargains = {",
        "save_scope_as = envoy_signer",
        "scope:envoy_speaker = { save_scope_as = envoy_partner }",
    ]
    for code in FORMS:
        # A valid form alone can open an empty chooser. Check the target and the
        # player's household for at least one compatible match first.
        match = (
            """OR = {
            can_marry_character_trigger = { CHARACTER = scope:envoy_partner }
            any_courtier = { NOT = { this = scope:envoy_partner } can_marry_character_trigger = { CHARACTER = scope:envoy_partner } }
        }"""
            if code == "arrange_marriage_interaction"
            else ""
        )
        if code == "offer_peace_interaction":
            match = "any_character_war = { " + separate_peace.LEADERS + " }"
        lines.append(f"""if = {{ limit = {{ is_character_interaction_valid = {{ recipient = scope:envoy_partner interaction = {code} }} {match} }}
            debug_log = "ENVOY|BID| $ROLE$ |{code}" }}""")
    lines.append(separate_peace.read())
    lines.append("if = { limit = { envoy_eligible = yes }")
    lines.extend(
        [intrigue.read_support(), intrigue.read_plots(), estates.read_business(), obligations.reports()]
    )
    for code in (*ACCORDS, *DEALS):
        lines.append(f"""if = {{ limit = {{ envoy_can_{code} = yes }}
            debug_log = "ENVOY|BID| $ROLE$ |{code}" }}""")
    lines.extend(["}", "}", "envoy_orders = {", "save_scope_as = envoy_signer"])
    for role in dict.fromkeys(v[0] for v in DUTIES.values()):
        cp = office(role)
        lines.append(f"""if = {{ limit = {{ exists = var:envoy_{role} exists = {cp} var:envoy_{role} = {cp} }}
            {cp} = {{ save_scope_as = envoy_partner }}
            if = {{ limit = {{ envoy_eligible = yes tgp_has_access_to_ministry_trigger = no }}""")
        for code, (holder, *_) in DUTIES.items():
            if role != holder:
                continue
            check = f"{cp} = {{ is_performing_council_task = task_{code} }}"
            lines.append(f"""if = {{ limit = {{ {check} }} debug_log = "ENVOY|DUTY|{role}|{code}" }}""")
            row = f"ENVOY|BID|{role}|{code}"
            if code in LOCAL:
                body = f'''every_held_title = {{ limit = {{ tier = tier_county {county(code)} }}
                    debug_log = "{row}|[THIS.Title.GetKey]|[THIS.Title.GetNameNoTierNoTooltip]" }}'''
            else:
                body = f'debug_log = "{row}"'
            lines.append(f"else = {{ {body} }}")
        if role == "steward":
            lines.append(
                "if = { limit = { OR = { NOT = { has_variable = envoy_work_state } var:envoy_work_state ?= 3 var:envoy_work_state ?= 4 } } every_directly_owned_province = {"
            )
            for code in WORKS:
                lines.append(f"""if = {{ limit = {{ scope:envoy_signer = {{ gold >= {price(code)} }} {site(code)} }}
                    barony = {{ debug_log = "ENVOY|BID|steward|{code}|[THIS.Title.GetKey]|[THIS.Title.GetNameNoTierNoTooltip]" }} }}""")
                # The affordability test hides valid sites when in debt. A plan
                # reserves no funds. Re-test all rules before starting work.
                if not code.startswith("pb_"):
                    lines.append(f"""else_if = {{ limit = {{ scope:envoy_signer = {{ gold < {price(code)} }} {site(code, planning=True)} }}
                        barony = {{ debug_log = "ENVOY|SITE|{code}|[THIS.Title.GetKey]|[THIS.Title.GetNameNoTierNoTooltip]" }} }}""")
            lines.append("} }")
        lines.append("} }")
    return "\n".join([*lines, "}", intrigue.read_contacts(), work_checks(), realm.effects(game, WORKS), ""])


@dataclass(frozen=True)
class Choice:
    role: str
    code: str
    person: int
    title: str = ""
    place: str = ""
    previous: str = ""
    deferred: bool = False

    def question(self, ru=False):
        if self.code in separate_peace.PRICES:
            return separate_peace.question(self, ru)
        # Ask in the player's voice. The attachment also carries the exact, untranslated key.
        if self.code in intrigue.JOBS or self.code in intrigue.PATRONS:
            return intrigue.question(self, ru)
        if self.code in obligations.CLAIMS:
            return obligations.question(self, ru)
        if self.code in estates.BUSINESS:
            return estates.question(self, ru)
        if self.code in WORKS:
            cost = price(self.code)
            if ru:
                return f"вот мой замысел для владения {self.place} — {WORKS[self.code][2].lower()}. Возьмётесь за дело за {cost} золотых?"
            project = WORKS[self.code][1].lower()
            article = "" if project.endswith("s") else "a "
            return f"I have {article}{project} in mind for {self.place}. Will you oversee the work for {cost} gold?"
        if self.code in DUTIES:
            target = (" в графстве " if ru else " in ") + self.place if self.place else ""
            duty = DUTIES[self.code][1 + ru].lower()
            if ru:
                action = {
                    "domestic_affairs": "заняться внутренними делами",
                    "foreign_affairs": "заняться внешними делами",
                    "religious_relations": "заняться делами веры",
                }.get(self.code, duty)
                return f"можете ли вы отложить нынешнее поручение и {action}{target}?"
            action = {
                "domestic_affairs": "attend to domestic affairs",
                "foreign_affairs": "attend to foreign affairs",
                "religious_relations": "tend to matters of faith",
                "organize_levies": "muster the levies",
            }.get(self.code, duty)
            return f"would you set aside your present duty to {action}{target}?"
        if self.code in FORMS:
            return (
                ("обсудим это дело? " if ru else "shall we discuss this matter? ")
                + FORMS[self.code][ru]
                + "."
            )
        return {
            "halfyear": (
                "will you take 9 gold for six months of peace?",
                "примете 9 золотых за полгода мира?",
            ),
            "surety": (
                "will you take a favour in exchange for a year of peace?",
                "примете услугу в обмен на год мира?",
            ),
            "silver": ("will you accept a gift of 5 gold?", "примете от меня в дар 5 золотых?"),
            "advance": (
                "will you grant me 15 gold if I owe you a favour?",
                "дадите мне 15 золотых за ответную услугу?",
            ),
            "patronage": (
                "will you grant me 15 gold if I owe you a favour?",
                "дадите мне 15 золотых за ответную услугу?",
            ),
            "sponsor": (
                "will you owe me a favour for 15 gold?",
                "окажете мне услугу в обмен на 15 золотых?",
            ),
            "indemnity": (
                "will you pay me 15 gold for a year of peace?",
                "заплатите мне 15 золотых за год мира?",
            ),
            "tribute": (
                "I offer you 15 gold for a year of peace. Do you agree?",
                "предлагаю вам 15 золотых за год мира. Вы согласны?",
            ),
            "pact": (
                "shall we swear to keep the peace for three years?",
                "поклянёмся хранить мир три года?",
            ),
            "pledge": (
                "will you pledge three years of loyalty for 15 gold?",
                "за 15 золотых поклянётесь мне в верности на три года?",
            ),
            "survey": (
                "will you survey my estates for 5 gold?",
                "проведёте перепись владений за 5 золотых?",
            ),
            "muster": ("will you raise a muster for 5 gold?", "проведёте военные сборы за 5 золотых?"),
            "reeves": (
                f"will you appoint a watch in {self.place} for 5 gold?",
                f"за 5 золотых устроите местную стражу в графстве {self.place}?",
            ),
        }[self.code][ru]

    def detail(self, ru=False):
        if self.code in separate_peace.PRICES:
            return separate_peace.detail(self, ru)
        from bridge import TERMS
        from chamber import RUTERMS

        if self.code in intrigue.JOBS or self.code in intrigue.PATRONS:
            return intrigue.detail(self, ru)
        if self.code in obligations.CLAIMS:
            return obligations.detail(self, ru)
        if self.code in estates.BUSINESS:
            return estates.detail(self, ru)
        if self.code == "arrange_marriage_interaction":
            return (
                "Устроить брак · В игре нужно выбрать подходящую пару и получить согласие."
                if ru
                else "Arrange marriage · Requires an eligible match and consent in CK3."
            )
        if self.code in FORMS:
            return FORMS[self.code][ru] + (
                " · Условия и решение в CK3" if ru else " · Final terms and decision in CK3"
            )
        if self.code in DUTIES:
            label = DUTIES[self.code][1 + ru]
            old = (
                DUTIES[self.previous][1 + ru]
                if self.previous
                else ("текущее поручение" if ru else "current duty")
            )
            return (
                label
                + (" · " + self.place if self.place else "")
                + (" · Заменит " if ru else " · Replaces ")
                + old
            )
        if self.code in WORKS:
            return (
                (
                    ("При накоплении средств · " if ru else "When affordable · ")
                    if self.deferred
                    else ("Строить · " if ru else "Build · ")
                )
                + WORKS[self.code][1 + ru]
                + " · "
                + self.place
                + f" · −{price(self.code)}"
                + (" золота" if ru else " gold")
            )
        if self.code in DEALS:
            return DEALS[self.code][ru]
        return (self.place + " · " if self.place else "") + (RUTERMS if ru else TERMS)[self.code]


def choices(c, room):
    from bridge import ALL_ROLES, EVENTS

    result = {}
    if room in ("sitting", "great"):
        return {}
    restricted = room == "meeting" and c.plot
    for role in c.members(room):
        if role not in ALL_ROLES:
            continue
        cid = c.people[role]["id"]
        term = c.terms.get(role)
        if not restricted and (role, term) in EVENTS:
            result[role] = Choice(role, term, cid, place=c.district if term == "reeves" else "")
        previous = c.duties.get(role, "")
        if previous not in DUTIES or DUTIES[previous][0] != role:
            previous = ""
        plans = c.sites if role == "steward" and c.gold < 30 and not restricted else []
        for row in [*c.bids, *plans]:
            if len(row) not in (2, 4) or row[0] != role:
                continue
            code = row[1]
            if restricted and (code not in intrigue.JOBS or len(row) != 4 or row[2] != str(c.plot[0])):
                continue
            if room == "council" and code not in DUTIES and code not in WORKS:
                continue
            if code == term or code == previous:
                continue
            title, place = row[2:] if len(row) == 4 else ("", "")
            if code in separate_peace.PRICES:
                if not separate_peace.valid(c, room, role, code, title, place):
                    continue
            elif code in WORKS:
                if (
                    role != "steward"
                    or (c.gold < price(code) and row not in plans)
                    or c.work.get("state") in (1, 2)
                    or not re.fullmatch(r"b_[a-zA-Z0-9_]{1,84}", title)
                ):
                    continue
            elif code in DUTIES:
                if DUTIES[code][0] != role or (
                    code in LOCAL and not re.fullmatch(r"c_[a-zA-Z0-9_]{1,84}", title)
                ):
                    continue
            elif code in intrigue.JOBS or code in intrigue.PATRONS:
                if not intrigue.shared(c, room, code, title, place):
                    continue
            elif code in obligations.CLAIMS:
                if not obligations.allowed(c, room, code, title, place):
                    continue
            elif code in estates.BUSINESS:
                if not estates.allowed(c, room, code, title, place):
                    continue
            elif code not in (*ACCORDS, *DEALS, *FORMS):
                continue
            if (
                len(row) == 4
                and code not in separate_peace.PRICES
                and code not in WORKS
                and code not in LOCAL
                and code not in obligations.CLAIMS
                and code not in estates.WATCH
                and code not in intrigue.JOBS
                and code not in intrigue.PATRONS
            ):
                continue
            key = ":".join(filter(None, (role, code, title)))
            if code in obligations.CLAIMS:
                key += ":" + place
            result[key] = Choice(
                role, code, cid, title, place, previous if code in DUTIES else "", row in plans
            )

    def group(pair):
        item = pair[1]
        section = 0 if item.code in DUTIES else 1 if item.code in WORKS else 3 if item.code in FORMS else 2
        if item.code in intrigue.JOBS or item.code in intrigue.PATRONS:
            section = -1
        if item.code in estates.BUSINESS:
            section = -1
        if item.code in obligations.CLAIMS or item.code in separate_peace.PRICES:
            section = -2
        return (section, c.members(room).index(item.role), item.title)

    return dict(sorted(result.items(), key=group))


def order(item):
    """Return live preconditions, the action and an observable postcondition."""
    code = item.code
    if code in WORKS:
        province = f"title:{item.title}.title_province"
        grant = f"""set_variable = {{ name = envoy_builder value = scope:envoy_partner }}
            set_variable = {{ name = envoy_site value = title:{item.title} }}
            set_variable = {{ name = envoy_project value = flag:{code} }}"""
        free = "OR = { NOT = { has_variable = envoy_work_state } var:envoy_work_state ?= 3 var:envoy_work_state ?= 4 }"
        if item.deferred:
            return (
                f"{free} title:{item.title}.holder ?= scope:envoy_signer {province} = {{ {site(code, planning=True)} }}",
                grant + " set_variable = { name = envoy_work_state value = 1 }",
                f"var:envoy_work_state = 1 var:envoy_project = flag:{code}",
            )
        return (
            f"""{free} gold >= {price(code)} title:{item.title}.holder ?= scope:envoy_signer
                {province} = {{ {site(code)} }}""",
            f"""save_scope_value_as = {{ name = envoy_funds value = gold }}
                {province} = {{ start_building_construction_for_holder = {code} }}
                if = {{ limit = {{ {province} = {{ has_ongoing_holding_construction = yes }} gold = scope:envoy_funds }}
                    remove_short_term_gold = {price(code)} }}
                if = {{ limit = {{ {province} = {{ has_ongoing_holding_construction = yes }} }}
                    {grant} set_variable = {{ name = envoy_work_state value = 2 }} }}""",
            f"{province} = {{ has_ongoing_holding_construction = yes }}",
        )
    cp = office(item.role)
    test = f"{cp} = {{ is_performing_council_task = task_{code} }}"
    checks = f"NOT = {{ {test} }}"
    if item.previous:
        checks += f" {cp} = {{ is_performing_council_task = task_{item.previous} }}"
    arg = ""
    if code in LOCAL:
        checks += f" title:{item.title} = {{ holder ?= scope:envoy_signer {county(code)} }}"
        arg = f"target = title:{item.title}.title_province"
        test += f" title:{item.title} = {{ is_target_of_council_task = task_{code} }}"
    return checks, f"{cp} = {{ set_council_task = {{ task_type = task_{code} {arg} }} }}", test


def work_checks():
    """Compile one allowlisted, one-shot state machine into the installed mod."""
    read, check = [], []
    for code, (district, *_) in WORKS.items():
        current = f"var:envoy_project = flag:{code}"
        done = (
            f"province_has_district = {district}_district"
            if code.startswith("pb_")
            else f"has_building_or_higher = {code}"
        )
        read.append(f'if = {{ limit = {{ {current} }} debug_log = "ENVOY|PROJECT|{code}" }}')
        check.append(f"""if = {{
            limit = {{ {current} }}
            if = {{
                limit = {{ var:envoy_site.title_province = {{ {done} }} }}
                envoy_work_finished = yes
            }}
            else_if = {{
                limit = {{ var:envoy_work_state = 2 }}
                if = {{
                    limit = {{ var:envoy_site.title_province = {{ has_ongoing_holding_construction = no }} }}
                    envoy_work_failed = yes
                }}
            }}
            else_if = {{
                limit = {{ gold >= {price(code)} is_imprisoned = no
                    var:envoy_builder = {{ is_alive = yes is_ai = yes is_adult = yes is_imprisoned = no NOT = {{ is_at_war_with = scope:envoy_signer }} }}
                    var:envoy_site.title_province = {{ has_ongoing_holding_construction = no }}
                }}
                if = {{
                    limit = {{ var:envoy_site.title_province = {{ {site(code)} }} }}
                    # Consume the order before attempting the charge. A failed
                    # postcondition must never retry a potentially paid order.
                    set_variable = {{ name = envoy_work_state value = 4 }}
                    save_scope_value_as = {{ name = envoy_funds value = gold }}
                    var:envoy_site.title_province = {{ start_building_construction_for_holder = {code} }}
                    if = {{
                        limit = {{ var:envoy_site.title_province = {{ has_ongoing_holding_construction = yes }} }}
                        if = {{ limit = {{ gold = scope:envoy_funds }} remove_short_term_gold = {price(code)} }}
                        envoy_work_started = yes
                    }}
                    else = {{ envoy_work_failed = yes }}
                }}
                else = {{ envoy_work_failed = yes }}
            }}
        }}""")
    return (
        "envoy_read_project = {\n"
        + "\n".join(read)
        + "\n}\nenvoy_inspect_site = {\n"
        + "\n".join(check)
        + "\n}"
    )


def instruction(c, room, item):
    from bridge import attendance, guard

    if item not in choices(c, room).values() or item.code in FORMS:
        raise ValueError("No current agreement")
    role, code = item.role, item.code
    conditions = f"exists = var:envoy_{role}"
    if room == "meeting":
        conditions += " " + attendance(c)
    private = code in intrigue.JOBS or code in intrigue.PATRONS
    settlement = ""
    if (
        code in separate_peace.PRICES
        or private
        or code in DUTIES
        or code in WORKS
        or code in estates.BUSINESS
        or code in obligations.CLAIMS
    ):
        if code in separate_peace.PRICES:
            before, effect, after, settlement = separate_peace.order(item)
        elif code in obligations.CLAIMS:
            before, effect, after = obligations.order(item)
        elif code in estates.BUSINESS:
            before, effect, after = estates.order(item)
        elif private:
            before, effect, after = intrigue.order(c, room, item)
        else:
            before, effect, after = order(item)
            conditions += f" exists = {office(role)} {office(role)} = var:envoy_{role} tgp_has_access_to_ministry_trigger = no"
        conditions += (" " if settlement else " envoy_eligible = yes ") + before
        action = f"""{effect}
            if = {{ limit = {{ {after} }}
                {settlement}
                save_scope_as = envoy_ratified
                {obligations.record(code)}
                {"" if code in intrigue.JOBS else "envoy_record_accord = yes"}
                debug_log = "ENVOY|SIGNED|{role}|{code}|[THIS.Char.MakeScope.Var('envoy_ticket').GetValue|0]|[THIS.Char.GetGold|2]"
            }}
            else = {{ debug_log = "ENVOY|REFUSED|{role}|{code}" }}"""
    else:
        action = f"envoy_sign = {{ ROLE = {role} TERM = {code} }}"
    return f"""if = {{
    limit = {{ {guard(c)} }}
    save_scope_as = envoy_host
    save_scope_as = envoy_signer
    var:envoy_{role} ?= {{ save_scope_as = envoy_partner }}
    if = {{
        limit = {{ {conditions} }}
        {action}
    }}
    else = {{ debug_log = "ENVOY|REFUSED|{role}|{code}" }}
    hidden_effect = {{
        if = {{ limit = {{ exists = scope:envoy_ratified }} envoy_snapshot = {{ REASON = sealed }} }}
        else = {{ envoy_snapshot = {{ REASON = refused }} }}
    }}
}}
"""


def bargaining_position(c, room, role):
    """What this speaker stands to gain, without disclosing another court's accounts."""
    from politics import disposition, interest

    p = c.people[role]
    motives = disposition(c, role)
    priorities = [interest(p)]
    if p.get("land"):
        priorities.append(diplomacy.interest(c, role))
    elif p.get("war"):
        priorities.append("Avoid a second front. A short peace may be worth paying for.")
    if p["troops"] and c.strength:
        if p["troops"] > 1.25 * c.strength:
            priorities.append(
                "Your greater strength gives leverage. Seek payment for peace unless other dangers press."
            )
        elif p["troops"] < 0.8 * c.strength:
            priorities.append(
                "Your weaker army makes peace valuable. Ask for a free truce before offering silver."
            )
    if motives["grievance"] >= 5 or motives["trust"] < 0 or "rival" in p.get("ties_to_ruler", ()):
        priorities.append("Demand security and weigh past offences. Words alone buy little.")
    if p["greed"] > 20:
        priorities.append("Prefer payment to gratitude. Guard your reserves.")
    if p["honor"] > 20:
        priorities.append("Avoid obligations that conflict with earlier promises.")
    stakes = {
        "advance": "You pay 15. A favour binds the player. Is the claim worth that cost?",
        "patronage": "You pay 15 to bind a subordinate by a favour.",
        "sponsor": "You receive 15 but the player can call in a favour. Avoid dependence unless the need is real.",
        "indemnity": "You pay 15 for one year free from attack. Prefer a free truce.",
        "tribute": "You receive 15 in exchange for one year of peace.",
        "halfyear": "If the price or duration is disputed, you can ask 9 gold for only six months of mutual peace. You regain freedom sooner and earn more per month. Prefer this when they need breathing space or you expect your strength to grow.",
        "surety": "You can demand a real favour from the player for a year of mutual peace instead of coin. Consider how much their future help is worth. No promise of a specific service.",
        "pact": "Three years free from attack also bind your own ambitions.",
        "pledge": "You receive 15 for three years of support.",
        "silver": "You receive 5 without obligation.",
    }
    alternatives = {}
    for key, item in choices(c, room).items():
        if item.role == role and item.code in intrigue.JOBS:
            priorities.append(
                "You already serve this scheme. Weigh the extra pay against your loyalties and the risk of exposure. You can refuse."
            )
        if item.role == role and item.code in intrigue.PATRONS:
            priorities.append(
                "Your standing at the named court is at risk. Is this person trustworthy enough to recommend? Keep the consideration for yourself."
            )
        if item.role == role and item.code in obligations.CLAIMS:
            alternatives[key] = obligations.interest(item)
        elif item.role == role and item.code in estates.BUSINESS:
            alternatives[key] = estates.interest(item)
        elif item.role == role:
            alternatives[key] = stakes.get(item.code, item.detail())
    return {
        "speaker": role,
        "consider": list(dict.fromkeys(priorities)),
        "choices": alternatives,
        "authority": "Weigh these terms privately. The player must approve any agreement.",
    }
