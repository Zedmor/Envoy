"""A real CK3 character requests the floor. Only acceptance can start dialogue."""

TOPICS = {
    "13": (
        "A favour remembered",
        "Ответная услуга",
        "You helped the player. Ask for an available return for that specific service. If no such debt is still open, acknowledge that and do not demand repayment.",
    ),
    "1": (
        "War preparations",
        "Сборы в поход",
        "As marshal you sought the ruler out over the war. Press one difficult choice about men, supplies or defence.",
    ),
    "2": (
        "An empty treasury",
        "Пустая казна",
        "The steward is concerned about the ruler's debts. Explain who would pay for a remedy and why it matters to you.",
    ),
    "3": (
        "A family concern",
        "Семейная забота",
        "You noticed the burden on your spouse. Speak personally. Neither diagnose a sickness nor invent its cause.",
    ),
    "4": (
        "Unrest in the counties",
        "Порядок в графствах",
        "As chancellor you are concerned about weak authority in a county. Raise a concrete local trade-off without inventing a revolt.",
    ),
    "5": (
        "A grievance",
        "Старая обида",
        "You still bear a grievance. Draw on a witnessed slight if recorded. Otherwise ask for a change in how you are heard without inventing an incident.",
    ),
    "6": (
        "A vassal’s concern",
        "Недовольство вассала",
        "You have little faith in your liege. Seek a concession that would make cooperation worthwhile. Do not invent a faction.",
    ),
    "7": (
        "Peace on the border",
        "Мир на границе",
        "You were fighting elsewhere when you sought to secure this border. Sound out a truce in your own interest. Never claim that peace is already agreed.",
    ),
    "8": (
        "A young heir",
        "Юный наследник",
        "Your spouse's heir was still a child. Raise a family concern over upbringing, patronage or protection. Do not assume parentage or invent a guardian.",
    ),
    "11": (
        "Aid for a campaign",
        "Помощь в войне",
        "You were at war when you sought financial help from your liege or vassal. Explain what their help would mean to you. If the war is over, acknowledge that. Only ask for available terms.",
    ),
    "12": (
        "A shared county watch",
        "Совместная стража",
        "You need help keeping order on your own land. Ask your direct liege for coin or your vassal for men. Name the exact eligible county in your domain. If that is no longer possible, seek advice instead.",
    ),
    "10": (
        "A request for help",
        "Просьба о помощи",
        "You sought out a past correspondent because your own treasury was in debt. Ask for help on terms you would accept. You may seek counsel instead if you have recovered. Do not claim assistance was promised.",
    ),
    "9": (
        "After the vote",
        "После голосования",
        "You and the player voted differently at the council of the player's liege. The witnessed result, if supplied, labels the player's own vote. You took the other side. Ask privately what would bridge that difference, without inventing a promise or vote.",
    ),
}


def sender(c, room):
    note = c.incoming
    if not note.get("accepted") or note.get("topic") not in TOPICS:
        return None
    visit = note["kind"] == "meeting"
    if (
        c.reason not in (("meeting",) if visit else ("private", "composing"))
        or (room == "meeting") != visit
    ):
        return None
    members = c.members(room)
    if len(members) != 1 or c.people[members[0]]["id"] != note["person"]:
        return None
    return members[0]


def opening(c, room, history):
    role = sender(c, room)
    if not role:
        return False
    return not any(turn.get("initiated") == c.incoming["serial"] for turn in history)


def brief(c, role):
    topic = c.incoming["topic"]
    data = {"initiator": role, "reason": TOPICS[topic][2], "delivery": c.incoming["kind"]}
    if topic == "4" and c.counties:
        data["county"] = min(c.counties, key=lambda row: row["control"])["county"]
        if c.district:
            data["eligible_for_watch"] = c.district
    elif topic == "8":
        data["heir"] = c.heir
    elif topic == "9" and c.incoming.get("decision"):
        data["witnessed_result"] = c.incoming["decision"]
    data["instructions"] = (
        "You approached the player of your own accord. They have said nothing yet. "
        "Open with one short, specific speech. Say why you sought them, what is at stake for you, "
        "and give them a question, objection or proposal worth answering. Speak according to your "
        "traits, office and relationship. Do not presume agreement. Circumstances may have changed. "
        "Keep the approach private. Only offer available terms that serve your interest. "
        "For a letter write from afar, with no shared scene or immediate answer."
    )
    return data
