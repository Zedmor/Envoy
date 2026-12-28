"""Private consultation rules. No scheme text, agent list or secret contents enter the model."""

from politics import disposition

LEVERAGE = {
    "strong_hook": ("Strong hook on them", "Сильное влияние на них", "strong_hook"),
    "weak_hook": ("Weak hook on them", "Слабое влияние на них", "weak_hook"),
    "hook_on_me": ("They hold a hook on you", "У них есть влияние на вас", "hook"),
    "known_secret": ("You know a secret", "Вам известна тайна", "secret"),
    "sway": ("Sway in progress", "Вы склоняете к себе", "scheme"),
    "befriend": ("Befriending", "Вы заводите дружбу", "scheme"),
    "fabricate_hook": ("Fabricating a hook", "Вы создаёте влияние", "scheme"),
    "hostile_scheme": ("Your hostile scheme", "Ваша враждебная схема", "scheme"),
}
# The game's own interaction checks and descriptions remain authoritative.
INTERACTIONS = {
    "envoy_meet_interaction": ("Request a meeting", "Попросить о встрече"),
    "sway_interaction": ("Sway", "Склонить к себе"),
    "befriend_interaction": ("Befriend", "Подружиться"),
    "gift_interaction": ("Send gift", "Послать подарок"),
    "negotiate_alliance_interaction": ("Negotiate alliance", "Обсудить союз"),
    "call_ally_interaction": ("Call ally", "Призвать союзника"),
    "invite_to_court_interaction": ("Invite to court", "Пригласить ко двору"),
    "arrange_marriage_interaction": ("Arrange marriage", "Устроить брак"),
    "educate_child_interaction": ("Educate child", "Дать образование"),
    "offer_guardianship_interaction": ("Offer guardianship", "Предложить опеку"),
    "ransom_interaction": ("Ransom", "Потребовать выкуп"),
    "release_from_prison_interaction": ("Negotiate release", "Обсудить освобождение"),
    "learn_language_interaction": ("Learn language", "Изучить язык"),
    "invite_agent_to_scheme_interaction": ("Invite as agent", "Пригласить в агенты"),
    "fabricate_hook_interaction": ("Fabricate hook", "Создать влияние"),
    "blackmail_interaction": ("Blackmail", "Шантажировать"),
    "expose_secret_interaction": ("Expose secret", "Раскрыть тайну"),
    "force_join_faction_interaction": ("Force into faction", "Принудить к фракции"),
}
QUESTIONS = {
    "loyalty": (
        "Where do loyalties lie?",
        "Кому хранит верность?",
        "Whose side would {name} take in a quarrel? What do you actually know, and what would you ask first?",
        "На чью сторону в распре встанет {name}? Что тебе известно наверняка и что стоит выяснить сперва?",
    ),
    "bargain": (
        "What might win them?",
        "Чем склонить к себе?",
        "How might I win over {name} without promising too much? Who could speak for me, and what might it cost?",
        "Как склонить на свою сторону такого человека, как {name}, не обещая лишнего? Кто за меня поручится и какова цена?",
    ),
    "risk": (
        "Who stands to gain?",
        "Кому это выгодно?",
        "Let us speak of {name}. Who would profit from discord between us? How can we test our suspicions without making an enemy?",
        "Речь о таком человеке, как {name}. Кому выгоден разлад между нами? Как проверить подозрения и не нажить врага?",
    ),
}


def confidants(c, subject):
    """Council seats first, then adult friends and close relatives in the roster."""
    if subject not in c.people:
        return []
    seats = c.members("council")
    seen = {c.people[subject]["id"], c.player_id}
    roles = []
    for r in dict.fromkeys(("spymaster", "spouse", "chancellor", *seats, *c.people)):
        p = c.people.get(r)
        if not p or p["id"] in seen or not c.members(r):
            continue
        ties = set(p.get("ties_to_ruler", []))
        if r not in seats and not ties.intersection({"friend", "family"}):
            continue
        if ties.intersection({"child", "imprisoned"}) or int(p.get("age", 18)) < 16:
            continue
        roles.append(r)
        seen.add(p["id"])
    return roles


def confidence(c, listener, subject, disclose):
    if listener not in confidants(c, subject):
        raise ValueError("The requested confidant is no longer available.")
    target = c.people[subject]
    context = {
        k: target[k]
        for k in ("name", "land", "age", "culture", "faith", "sex", "public_programme")
        if k in target
    }
    context["public_ties"] = sorted(
        set(target.get("ties_to_ruler", ())) & {"family", "ally", "truce", "opposition"}
    )
    if subject in c.members("council"):
        context["office"] = subject
    if disclose:
        context["shared_by_ruler"] = sorted(c.leverage.get(subject, set()) & LEVERAGE.keys())
    return context


def caution(c, listener):
    p = c.people[listener]
    memory = disposition(c, listener)
    return (
        p["opinion"] < 0
        or memory["grievance"] >= 4
        or memory["trust"] < 0
        or bool(set(p.get("ties_to_ruler", ())) & {"rival", "opposition"})
    )
