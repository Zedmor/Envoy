"""Small allowlist for CK3 rich text. Call only after removing all player/model markup."""

import re
from collections import defaultdict

# Map public terms to native texticons and game concepts. A population mention
# denotes inhabitants, not the popular-opinion score or a military headcount.
RESOURCES = {
    "strong_hook": ("unspent_strong_hook_icon", ""),
    "weak_hook": ("weak_hook_icon", ""),
    "hook": ("hook_on_me_icon", ""),
    "secret": ("secret_icon", ""),
    "scheme": ("scheme_icon", ""),
    "friend": ("friend_icon", ""),
    "rival": ("rival_icon", ""),
    "alliance": ("alliance_icon", ""),
    "gold": ("gold_icon", r"gold|золот(?:о|а|у|ом|е|ых|ые|ыми|ого|ой|ую|ому)"),
    "soldiers": (
        "soldier_icon",
        r"soldiers?|troops?|воин(?:ы|ов|ам|ами|а|у)|войск[аоу]?|ратник(?:и|ов|а|ами)",
    ),
    "levies": ("soldier_icon", r"levies|levy|ополчени[еяю]|ополчением|ополченц(?:ы|ев|а)"),
    "popular_opinion": (
        "popular_opinion_icon",
        r"popular opinion|народн(?:ое|ого|ому|ым) мнени\w*|мнени\w* народа",
    ),
    "population": (
        "popular_opinion_icon",
        r"population|inhabitants|населени[еяю]|населением|жител(?:и|ей|ям|ями)",
    ),
    "opinion": ("opinion_icon", r"opinions?|мнени[еяю]|мнением"),
    "prestige": ("prestige_icon", r"prestige|престиж(?:а|у|ем)?"),
    "piety": ("piety_icon", r"piety|благочести[еяю]"),
    "county_control": ("control_icon", r"(?:baseline )?control|(?:базов\w* )?контрол[ьяюе]"),
    "domain": ("domain_icon", r"domain|домен(?:а|у|ом|е)?"),
    "dread": ("dread_icon", r"dread|ужас(?:а|у|ом)?"),
    "stress": ("stress_icon", r"stress|стресс(?:а|у|ом)?"),
    "legitimacy": ("legitimacy_icon", r"legitimacy|легитимност[ьи]"),
    "influence": ("influence_icon", r"influence|влияни[еяю]"),
    "taxes": ("gold_icon", r"tax(?:es)?|income|налог(?:и|ов|ам|а|у|ами|ах)?|доход(?:ы|ов|ам|а|у)?"),
    "knight": ("knight_icon", r"knights?|рыцар(?:и|ей|ям|я|ь)"),
    "tyranny": ("portrait_punishment_icon", r"tyranny|тирани[яию]"),
    "supply": ("supply_icon", r"supplies|supply|снабжени[еяю]"),
    "trade_good": ("trade_goods_icon", r"trade goods?|торгов\w* товар\w*"),
    "war": ("war_icon", r"at war|в состоянии войны"),
    **{
        skill + "_skill": ("skill_" + skill + "_icon", "")
        for skill in ("diplomacy", "martial", "stewardship", "intrigue", "learning", "prowess")
    },
}
TERMS = re.compile(
    r"(?<!\w)(?:"
    + "|".join(f"(?P<{k}>{regex})" for k, (_, regex) in RESOURCES.items() if regex)
    + r")(?!\w)",
    re.IGNORECASE,
)
MARKUP = re.compile(r"#(?:ONCLICK:CHARACTER,\d+|TOOLTIP:(?:CHARACTER,\d+|GAME_CONCEPT,\w+)|L) |#!")
ICON = re.compile(r"@[a-z0-9_]+!")


def badge(concept):
    icon = f"@{RESOURCES[concept][0]}!"
    return icon if concept == "population" else f"#TOOLTIP:GAME_CONCEPT,{concept} {icon}#!"


def directory(court):
    """Resolve people when a line is spoken, including characters who later lose office."""
    roster = [(court.player_id, court.player, court.identity.get("first"))]
    roster.extend((p["id"], p["name"], p.get("first")) for p in court.people.values())
    roster.extend(
        (cid, name, None) for slot, (cid, name) in court.contacts.items() if slot in ("previous", "older")
    )
    if court.enemy:
        roster.append((court.enemy.get("id"), court.enemy.get("name"), None))
    roster.append((court.successor, court.heir, None))
    roster.append((court.sibling_id, court.sibling, None))
    return roster


class Names:
    def __init__(self, roster):
        ids = defaultdict(set)
        for cid, name, first in roster:
            if type(cid) is not int or not 0 < cid < 2**53 or not name:
                continue
            short = name.split(" (")[0].split(" of ")[0]
            for text in [name, short, first]:
                if text:
                    ids[text].add(cid)
            # Common case endings for a known Russian given name. Never guess
            # a person's identity from rank, partial spelling or a numeric string.
            if first and re.fullmatch(r"[А-ЯЁ][а-яё]{2,}", first):
                stems = [(first, ("а", "у", "ом", "е"))]
                if first[-1] in "аяйь":
                    stems = [
                        (
                            first[:-1],
                            {
                                "а": ("ы", "и", "е", "у", "ой"),
                                "я": ("и", "ю", "ей", "е"),
                                "й": ("я", "ю", "ем", "е"),
                                "ь": ("я", "ю", "ем", "е"),
                            }[first[-1]],
                        )
                    ]
                elif first[-1] in "оеуиыэюё":
                    stems = []
                for stem, suffixes in stems:
                    for suffix in suffixes:
                        ids[stem + suffix].add(cid)
        self.ids = {
            name: next(iter(matches))
            for name, matches in ids.items()
            if len(matches) == 1 and len(name) > 1
        }
        options = "|".join(map(re.escape, sorted(self.ids, key=len, reverse=True)))
        self.pattern = re.compile(r"(?<![\w-])(?:" + options + r")(?![\w-])") if options else None

    def link(self, plain):
        if not self.pattern:
            return plain

        def person(match):
            name = match[0]
            cid = self.ids[name]
            return f"#ONCLICK:CHARACTER,{cid} #TOOLTIP:CHARACTER,{cid} #L {name}#!#!#!"

        return self.pattern.sub(person, plain)


def decorate(plain, names=None, resources=False, prefix=None):
    """Never run substitution inside previously emitted markup."""
    link = names.link if names else str
    if prefix:
        return badge(prefix) + " " + link(plain)
    if not resources:
        return link(plain)
    pieces = []
    pos = 0
    for match in TERMS.finditer(plain):
        pieces.extend((link(plain[pos : match.start()]), badge(match.lastgroup), " ", match[0]))
        pos = match.end()
    return "".join(pieces) + link(plain[pos:])
