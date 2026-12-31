"""Read diplomatic receipts and prepare limited instructions. CK3 owns every obligation."""

from dataclasses import dataclass

LEGS = (1, 3, 7, 18)
CONTACTS = ("guest", "peer", "neighbor", "liege", "vassal")
FLAGS = {"ready", "balance", "published", "valid", "shown"}


def _number(value):
    return 0 < len(value) <= 14 and value.isascii() and value.isdigit()


def read(data, fields):
    """Typed records from the game. Never interpolate display names into a command."""
    key, *v = fields
    if not v and key in FLAGS:
        data[key] = True
    elif key in ("debt", "called", "who") and len(v) == 1:
        data[key] = v[0]
    elif key == "border" and len(v) == 2:
        data[key] = v
    elif key == "candidate" and len(v) == 2 and _number(v[0]):
        data[key] = [int(v[0]), v[1]]
    elif key == "pledge" and len(v) == 4 and _number(v[0]) and _number(v[2]):
        data[key] = [int(v[0]), v[1], int(v[2]), v[3]]
    elif (
        key == "stage"
        and len(v) == 3
        and v[0] in ("1", "2")
        and v[1] in ("1", "2", "3", "4", "5")
        and v[2] in ("1", "3", "7", "18")
    ):
        data[key] = list(map(int, v))
    elif (
        key == "counter"
        and v in (["2"], ["3"])
        or key == "result"
        and len(v) == 1
        and v[0] in tuple("12345678")
    ):
        data[key] = int(v[0])
    elif (
        key == "intel"
        and len(v) == 5
        and all(_number(x) for x in v[1:])
        and v[2] in ("0", "1")
        and int(v[4]) in LEGS
    ):
        data[key] = {
            "source": v[0],
            "strength": int(v[1]),
            "fighting": v[2] == "1",
            "year": int(v[3]),
            "days_to_arrive": int(v[4]),
        }


def evidence(c):
    """Only disclosed clauses and observed settlements belong in a public hearing."""
    d = c.diplomacy
    result = {}
    if d.get("published") and d.get("intel"):
        result["dated_report_not_current_strength"] = d["intel"]
    if d.get("border"):
        result["one_year_mutual_truce"] = d["border"]
    if d.get("debt"):
        result["defensive_help_owed_to"] = d["debt"]
    if d.get("shown") and d.get("valid") and d.get("pledge") and c.reason == "war":
        cid, name, target, _ = d["pledge"]
        ally = c.war_allies.get("attacker", {}).get(str(cid))
        if (
            c.enemy.get("id") == target
            and ally
            and not set(ally["checks"]).intersection(
                {
                    "blocked",
                    "hostile",
                    "busy",
                    "shared_ally",
                    "spouse_of_opponent",
                    "heir_is_opponent",
                    "friend_of_opponent",
                    "conqueror",
                }
            )
            and str(cid) not in c.war_allies.get("defender", {})
        ):
            result["assurance"] = {
                "ally": name,
                "against": c.enemy["name"],
                "scope": "Next offensive against this ruler. A formal call is still needed. No troops confirmed.",
            }
    return result


def marshal_support(c):
    if "assurance" not in evidence(c) or "marshal" not in c.members("council"):
        return False
    if c.gold < 0 or c.war or {"enemy_truce", "enemy_ally", "oath"}.intersection(c.states):
        return False
    # A conservative sufficient condition. An assurance is not another army to add
    # to either side of the declaration window's totals.
    friend = c.war_allies["attacker"][str(c.diplomacy["pledge"][0])]
    if "defender" not in c.war_allies:
        return False
    possible = sum(
        p["troops"]
        for p in c.war_allies["defender"].values()
        if not {"blocked", "hostile"}.intersection(p["checks"])
    )
    return c.strength + friend["troops"] > c.enemy["troops"] + possible


def interest(c, role):
    """A ruler's own priorities, supplied privately during bargaining."""
    p = c.people[role]
    if p.get("war"):
        return "Protect your current campaign. Value a quiet border over a long commitment."
    if "rival" in p.get("ties_to_ruler", ()):
        return "Avoid dependence on this rival. You may refuse even a lucrative offer."
    if p["troops"] < c.strength and p["opinion"] < 0:
        return "The ruler outmatches you. Sound out a neighbouring court before exposing your flank."
    if p.get("gold", 0) < 15 or p["greed"] > 20:
        return "Seek funding. Offer only the peace necessary to secure a price."
    return "Keep your freedom of action. Look for a credible return before committing."


@dataclass(frozen=True)
class Writ:
    action: str
    role: str = ""
    kind: int = 0
    leg: int = 0


def options(c):
    d = c.diplomacy
    if not d.get("ready"):
        return []
    if d.get("stage"):
        return [Writ("recall")]
    acts = []
    if d.get("counter"):
        if c.gold >= (9 if d["counter"] == 2 else 15):
            acts.append(Writ("accept"))
        acts.append(Writ("decline"))
    if d.get("pledge"):
        if not d.get("shown") and d.get("valid"):
            acts.append(Writ("show"))
        if not d.get("valid"):
            acts.append(Writ("release"))
    if d.get("intel") and not d.get("published"):
        acts.append(Writ("publish"))
    if c.reason == "war" and c.enemy:
        if (
            d.get("candidate")
            and d.get("distance") in LEGS
            and not any(d.get(x) for x in ("counter", "debt", "called", "pledge"))
        ):
            cid = d["candidate"][0]
            ally = c.war_allies.get("attacker", {}).get(str(cid))
            if ally and cid != c.enemy["id"] and not {"blocked", "hostile"}.intersection(ally["checks"]):
                acts.append(Writ("send", "m_choice", 5, d["distance"]))
        return acts
    if not d.get("counter"):
        seen = set()
        for role in CONTACTS:
            p = c.people.get(role)
            leg = c.routes.get(role)
            if not p or not p.get("land") or leg not in LEGS or p["id"] in seen:
                continue
            seen.add(p["id"])
            direct = c.terms.get(role)
            if "chancellor" in c.people and direct in ("pact", "tribute"):
                acts.append(Writ("send", role, 1, leg))
                if direct == "tribute":
                    acts.extend(Writ("send", role, k, leg) for k in (2, 3))
            elif "chancellor" in c.people and [role, "halfyear"] in c.bids:
                acts.extend(Writ("send", role, k, leg) for k in (1, 2))
            acts.append(Writ("send", role, 4, leg))
    acts.append(Writ("disable" if d.get("balance") else "enable"))
    return acts


def instruction(c, item):
    from bridge import guard

    if item not in options(c):
        raise ValueError("Stale diplomatic instruction")
    setup = "save_scope_as = envoy_signer"
    conditions = "NOT = { has_variable = envoy_m_serial }"
    if item.action == "send":
        setup += f"\n    var:envoy_{item.role} ?= {{ save_scope_as = envoy_partner }}"
        conditions += (
            " exists = scope:envoy_partner envoy_m_partner = yes NOT = { has_variable = envoy_m_counter }"
        )
        if item.kind < 4:
            conditions += " envoy_m_minister = yes cp:councillor_chancellor = var:envoy_chancellor"
            conditions += " OR = { envoy_can_pact = yes envoy_can_price_peace = yes }"
            if item.kind > 1:
                conditions += f" gold >= {9 if item.kind == 2 else 15}"
        if item.kind == 5:
            setup += "\n    var:envoy_opponent ?= { save_scope_as = envoy_foe }"
            conditions += " envoy_m_can_answer = yes NOT = { is_at_war_with = scope:envoy_foe } NOR = { has_variable = envoy_support_ally has_variable = envoy_support_due has_variable = envoy_support_called has_variable = envoy_mandate }"
        action = f"envoy_m_launch = {{ KIND = {item.kind} LEG = {item.leg} ROUND = {2 * item.leg} }}"
    elif item.action == "recall":
        conditions = "has_variable = envoy_m_serial"
        action = "envoy_m_close = yes"
    elif item.action == "accept":
        conditions += f" has_variable = envoy_m_counter var:envoy_m_counter = {c.diplomacy['counter']}"
        action = "envoy_m_accept = yes"
    elif item.action == "decline":
        conditions += " has_variable = envoy_m_counter"
        action = "remove_variable = envoy_m_counter remove_variable = envoy_m_result"
    elif item.action == "show":
        conditions += " exists = var:envoy_support_ally exists = var:envoy_support_enemy"
        action = "set_variable = { name = envoy_support_shown days = 90 }"
    elif item.action == "release":
        action = "envoy_end_assurance = yes"
    elif item.action == "publish":
        conditions += " exists = var:envoy_intel_source has_variable = envoy_intel_value"
        action = "set_variable = { name = envoy_intel_shared days = 60 }"
    elif item.action == "enable":
        action = "set_variable = { name = envoy_balance_enabled }"
    else:
        action = "remove_variable = envoy_balance_enabled"
    # The player explicitly adjourns the old hearing. A fresh hearing is required.
    return f"""if = {{
    limit = {{ {guard(c)} }}
    {setup}
    if = {{
        limit = {{ {conditions} }}
        {action}
        envoy_clear_mandate = yes
        envoy_snapshot = {{ REASON = diplomacy }}
    }}
    else = {{ envoy_snapshot = {{ REASON = refused }} }}
}}
"""


# Labels describe the actual limits enforced by the save, before the ruler consents.
TERMS = {
    1: ("Seek three years of mutual peace. Pay nothing.", "Просить перемирия на три года без платы."),
    2: (
        "Seek free peace first. At most 9 gold for six months.",
        "Сначала просить мира без платы. До 9 золотых за полгода.",
    ),
    3: (
        "Seek free peace, then six months for 9 gold. Pay 15 only for a year.",
        "Сначала без платы, затем 9 золотых за полгода. Заплатить 15 только за год.",
    ),
    4: (
        "Request a private report on their forces and current wars. No payment.",
        "Попросить личное донесение об их силах и участии в войне. Без платы.",
    ),
    5: (
        "Seek support for the next offensive against {enemy}. If they join, owe defensive help for two years. No automatic call.",
        "Просить помощи в следующем нападении на {enemy}. В случае участия два года вы обязаны помочь в обороне. Без автопризыва.",
    ),
}
REPLIES = {
    1: ("Three-year truce signed without payment.", "Заключено перемирие на три года без платы."),
    2: ("Paid 9 gold for six months of peace.", "Уплачено 9 золотых за полгода мира."),
    3: ("Paid 15 gold for a year of peace.", "Уплачено 15 золотых за год мира."),
    4: (
        "The report arrived. It remains useful for 60 days.",
        "Донесение доставлено. Срок действия — 60 дней.",
    ),
    5: (
        "An assurance arrived. Valid for up to 90 days from delivery.",
        "Получено заверение. Срок действия — до 90 дней после доставки.",
    ),
    6: ("No agreement. No charge.", "Договориться не удалось. Платы нет."),
    7: (
        "Circumstances changed. No payment or obligation.",
        "Обстоятельства изменились. Без платы и обязательств.",
    ),
    8: (
        "Counteroffer above your limit. Open for 30 days from receipt.",
        "Встречное предложение выше лимита. Действует 30 дней с получения.",
    ),
}
ACTIONS = {
    "recall": (
        "Recall the mission. Discard the reply and pay nothing.",
        "Отозвать посольство. Отказаться от ответа без платы.",
    ),
    "decline": ("Decline the counteroffer without charge.", "Отклонить встречное предложение без платы."),
    "show": (
        "Show the council the assurance alone. Keep all private correspondence sealed.",
        "Показать совету только заверение. Личная переписка останется тайной.",
    ),
    "release": (
        "Set aside the lapsed assurance. No blame.",
        "Снять утратившее силу заверение без обвинений.",
    ),
    "publish": (
        "Share this military report with the council. No private letters.",
        "Передать совету это военное донесение без личных писем.",
    ),
    "enable": (
        "Allow rival diplomacy. When you attack, two AI rulers may sign a one-year truce with each other, at most once in two years.",
        "Разрешить переговоры соперников. При вашем нападении два правителя ИИ могут заключить между собой годовое перемирие. Не чаще раза в два года.",
    ),
    "disable": (
        "Stop new rival truces. Existing ones remain.",
        "Запретить новые перемирия соперников. Прежние сохранятся.",
    ),
}


def explain(c, item, ru=False):
    if item.action == "accept":
        return {
            2: ("Pay 9 gold now for six months of peace.", "Заплатить 9 золотых за полгода мира."),
            3: ("Pay 15 gold now for a year of peace.", "Заплатить 15 золотых за год мира."),
        }[c.diplomacy["counter"]][ru]
    if item.action != "send":
        return ACTIONS[item.action][ru]
    name = c.diplomacy["candidate"][1] if item.kind == 5 else c.people[item.role]["name"]
    detail = TERMS[item.kind][ru].format(enemy=c.enemy.get("name", ""))
    duration = "Дней в пути туда и обратно" if ru else "Round trip in days"
    return f"{name} · {detail} {duration} · {item.leg * 2}"


def summary(c, ru=False):
    d = c.diplomacy

    def t(en, rus):
        return rus if ru else en

    if "stage" in d:
        stage, _kind, days = d["stage"]
        yield " · ".join(
            [
                d.get("who", ""),
                t("Outbound", "В пути") if stage == 1 else t("Reply on the road", "Ответ в пути"),
                t(f"{days} days each way", f"По {days} дн. в пути"),
            ]
        )
    elif d.get("result"):
        yield d.get("who", "") + " · " + REPLIES[d["result"]][ru]
    if d.get("counter"):
        yield {
            2: t("9 gold · six months", "9 золотых · полгода"),
            3: t("15 gold · one year", "15 золотых · год"),
        }[d["counter"]]
    if "border" in d:
        yield t("A year of peace between ", "Годовое перемирие между правителями ") + " / ".join(
            d["border"]
        )
    if d.get("pledge"):
        _, ally, _, enemy = d["pledge"]
        state = (
            t("Lapsed", "Утратило силу")
            if not d.get("valid")
            else t("Shown", "Оглашено")
            if d.get("shown")
            else t("Private", "Тайно")
        )
        yield f"{state} · {ally} → {enemy} · " + t(
            "Next offensive only. Use Call Ally after declaring.",
            "Только следующее нападение. Затем призовите союзника.",
        )
    if "called" in d:
        yield (
            d["called"]
            + " · "
            + t(
                "Waiting for participation. No refusal presumed.", "Участие ожидается. Отказ не установлен."
            )
        )
    if "debt" in d:
        yield (
            d["debt"]
            + " · "
            + t(
                "You owe defensive aid. Join their defence to settle it and gain +15 opinion for two years.",
                "За вами долг. Вступите в их оборонительную войну для расчёта и +15 к мнению на два года.",
            )
        )
    if d.get("intel"):
        r = d["intel"]
        state = t("At war", "В войне") if r["fighting"] else t("At peace", "В мире")
        stamp = t("Shared", "Оглашено") if d.get("published") else t("Private", "Тайно")
        yield f"{stamp} · {r['source']} · {r['year']} · {state} · {r['strength']} " + t(
            f"troops when sent. {r['days_to_arrive']} days in transit.",
            f"воинов при отправке. В пути {r['days_to_arrive']} дн.",
        )
    if c.reason == "war":
        if marshal_support(c):
            yield t(
                "The marshal backs the plan unless already bound or opposed. Call your ally yourself.",
                "Маршал поддержит план, если не связан словом или оппозицией. Союзника призываете вы.",
            )
        else:
            yield t(
                "The marshal weighs a disclosed assurance against both armies, debt, other wars, truces and oaths.",
                "Маршал учтёт оглашённое слово союзника, силы сторон, долги, войны, перемирия и клятвы.",
            )
