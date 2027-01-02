"""Private settlements with one opponent. All authority stays in CK3."""

import re

PRICES = {"separate_peace": 0, "paid_withdrawal": 25}
# Restrict this to ordinary wars over land. Scripted wars, rebellions and
# religious expeditions can have special rules for their participants.
CAUSES = (
    "claim_cb",
    "de_jure_cb",
    "individual_county_de_jure_cb",
    "individual_duchy_de_jure_cb",
    "county_conquest_cb",
    "duchy_conquest_cb",
    "ducal_conquest_cb",
)

# In the player's scope. Avoid ambiguous exits or issuing a truce across wars.
PARTIES = """is_ai = no is_alive = yes is_landed = yes is_adult = yes is_imprisoned = no
    is_at_war_with = scope:envoy_partner
    NOT = { has_truce = scope:envoy_partner }
    scope:envoy_partner = {
        is_ai = yes is_alive = yes is_adult = yes is_landed = yes is_imprisoned = no
        NOT = { has_truce = scope:envoy_signer }
    }
    any_character_war = { count = 1 is_participant = scope:envoy_partner }"""

# In the war's scope. Exclude title holders and potential claimants on the
# attacking side. A claimant's interests may outlive their alliance.
WAR = (
    """
    is_war_leader = scope:envoy_signer
    NOT = { is_war_leader = scope:envoy_partner }
    OR = {
        AND = { primary_attacker = scope:envoy_signer is_defender = scope:envoy_partner }
        AND = { primary_defender = scope:envoy_signer is_attacker = scope:envoy_partner }
    }
    OR = { """
    + " ".join(f"using_cb = {cause}" for cause in CAUSES)
    + """ }
    casus_belli = {
        NOT = { any_target_title = { holder ?= scope:envoy_partner } }
    }
    trigger_if = {
        limit = { is_attacker = scope:envoy_partner using_cb = claim_cb }
        casus_belli = {
            NOT = { any_target_title = { scope:envoy_partner = { has_claim_on = prev } } }
        }
    }
"""
)

LEADERS = """OR = {
    AND = { primary_attacker = scope:envoy_signer primary_defender = scope:envoy_partner }
    AND = { primary_defender = scope:envoy_signer primary_attacker = scope:envoy_partner }
}"""


def label(item, ru=False):
    if PRICES[item.code]:
        return "Сепаратный мир · 25 золотых" if ru else "Separate peace · 25 gold"
    return "Сепаратный мир · без платы" if ru else "Separate peace · no payment"


def question(item, ru=False):
    if ru:
        price = "За это заплачу 25 золотых." if PRICES[item.code] else "Серебра не предлагаю."
        return f"уведёте ли вы своих воинов с этой войны и заключите со мной перемирие на год? {price}"
    price = "I will pay you 25 gold." if PRICES[item.code] else "I offer no silver."
    return f"will you leave this war and swear a year's peace with me? {price}"


def detail(item, ru=False):
    if ru:
        return (
            label(item, True)
            + f". Союзник выходит. Между вами год перемирия. Войну продолжает {item.place}. Мнение этого правителя о союзнике −40 с восстановлением за 10 лет."
        )
    return (
        label(item)
        + f". This ally leaves. A one-year truce binds you both. {item.place} stays at war and loses 40 opinion of the ally, fading over 10 years."
    )


def valid(c, room, role, code, stamp, leader):
    return (
        (room == role or (room == "meeting" and len(c.members(room)) == 1))
        and c.war
        and c.people[role].get("war")
        and bool(re.fullmatch(r"[1-9][0-9]{0,8}", stamp))
        and bool(leader.strip())
        and (not PRICES[code] or c.gold >= PRICES[code])
    )


GUIDANCE = """Only the opposing supporting ruler can offer a separate peace. Weigh loyalty to the named leader,
family, military losses, the chance of victory and the dishonour of desertion. You may refuse or ask for terms.
Choose the exact listed key only if willing to leave this war in return for a personal one-year truce and the stated
payment from the player. Conditional interest or an invitation to bargain means none. A ruler who agrees still waits
for the player's seal. The leaders fight on. Do not promise to end their war, break an alliance or change sides."""


def read():
    # Stamp the exact war and its current leaders once per opponent. Saving
    # a war reference on the character avoids relying on a translated name.
    bids = []
    for code, price in PRICES.items():
        bid = f"""scope:envoy_partner = {{
            debug_log = "ENVOY|BID| $ROLE$ |{code}|[THIS.Var('envoy_exit_stamp').GetValue|0]|[THIS.Var('envoy_exit_chief').Char.GetNameNoTooltip]"
        }}"""
        bids.append(f"if = {{ limit = {{ gold >= {price} }} {bid} }}" if price else bid)
    return f"""if = {{
        limit = {{ {PARTIES} }}
        every_character_war = {{
            limit = {{ {WAR} }}
            save_scope_as = envoy_exit_candidate
            primary_attacker = {{ save_scope_as = envoy_exit_a }}
            primary_defender = {{ save_scope_as = envoy_exit_d }}
            if = {{ limit = {{ primary_attacker = scope:envoy_signer }}
                primary_defender = {{ save_scope_as = envoy_exit_other }} }}
            else = {{ primary_attacker = {{ save_scope_as = envoy_exit_other }} }}
            if = {{
                limit = {{
                    scope:envoy_partner = {{ NOT = {{ AND = {{
                        has_variable = envoy_exit_stamp
                        var:envoy_exit_war ?= scope:envoy_exit_candidate
                        var:envoy_exit_signer ?= scope:envoy_signer
                        var:envoy_exit_a ?= scope:envoy_exit_a
                        var:envoy_exit_d ?= scope:envoy_exit_d
                    }} }} }}
                }}
                scope:envoy_signer = {{
                    if = {{ limit = {{ NOT = {{ has_variable = envoy_exit_seq }} }}
                        set_variable = {{ name = envoy_exit_seq value = 0 }} }}
                    change_variable = {{ name = envoy_exit_seq add = 1 }}
                }}
                scope:envoy_partner = {{
                    set_variable = {{ name = envoy_exit_stamp value = scope:envoy_signer.var:envoy_exit_seq }}
                    set_variable = {{ name = envoy_exit_signer value = scope:envoy_signer }}
                    set_variable = {{ name = envoy_exit_war value = scope:envoy_exit_candidate }}
                    set_variable = {{ name = envoy_exit_a value = scope:envoy_exit_a }}
                    set_variable = {{ name = envoy_exit_d value = scope:envoy_exit_d }}
                    set_variable = {{ name = envoy_exit_chief value = scope:envoy_exit_other }}
                }}
            }}
            scope:envoy_signer = {{ {" ".join(bids)} }}
        }}
    }}"""


def still_opposed(c, role, records):
    """Suppress stale terms at letter receipt. Only CK3 can ratify a match."""

    def shared(info):
        return {
            (w["started"], w["name"], w["attacker"], w["defender"], w["role"])
            for w in info[role]["wars"]
            for p in info["player"]["wars"]
            if w["role"] in ("attack_support", "defend_support")
            and p["role"] == ("defend_leader" if w["role"] == "attack_support" else "attack_leader")
            and all(p[k] == w[k] for k in ("started", "name", "attacker", "defender"))
        }

    return all(role in data and "player" in data for data in (c.public, records)) and bool(
        shared(c.public) & shared(records)
    )


def order(item):
    price = PRICES[item.code]
    payment = f"pay_short_term_gold = {{ target = scope:envoy_partner gold = {price} }}" if price else ""
    leaders = """primary_attacker = scope:envoy_partner.var:envoy_exit_a
                 primary_defender = scope:envoy_partner.var:envoy_exit_d"""
    before = f"""{PARTIES}
        {"gold >= 25" if price else ""}
        scope:envoy_partner = {{
            has_variable = envoy_exit_stamp
            var:envoy_exit_stamp ?= {item.title}
            var:envoy_exit_signer ?= scope:envoy_signer
            exists = var:envoy_exit_chief
            var:envoy_exit_war ?= {{ {leaders} {WAR} }}
            exists = var:envoy_exit_war
        }}
    """
    effect = """scope:envoy_partner.var:envoy_exit_war = {
        save_scope_as = envoy_exit_war
        remove_participant = scope:envoy_partner
    }"""
    after = f"""exists = scope:envoy_exit_war
        scope:envoy_exit_war = {{ {leaders} NOT = {{ is_participant = scope:envoy_partner }} }}"""
    settle = f"""{payment}
        scope:envoy_partner.var:envoy_exit_chief = {{
            add_opinion = {{ target = scope:envoy_partner modifier = left_war_early }}
        }}
        add_truce_both_ways = {{ character = scope:envoy_partner years = 1 name = envoy_truce }}
        scope:envoy_partner = {{ remove_variable = envoy_exit_stamp }}
    """
    return before, effect, after, settle
