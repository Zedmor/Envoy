"""Dated public facts must survive changes of room, office and war leadership."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "companion"))

import realm
import research
from bridge import Feed
from council import Chronicle, audience
from courier import Post
from stream import Preview

from lab.example_court import example


def roll(day=400):
    return [
        ["asof", str(day), "3 Mar 1100"],
        ["liege", "Queen Jean"],
        ["war", "1 Jan 1100", "Liberty War"],
        ["attacker", "1007", "Josias"],
        ["defender", "91", "Queen Jean"],
        ["cause", "liberty_faction_war"],
        ["score", "-15"],
        ["force", "attack", "1007", "Josias", "600", "720", "50", "2"],
        ["role", "subject"],
        ["unit", "Bowmen"],
        ["number", "35"],
        ["unit", "Bowmen"],
        ["number", "15"],
        ["force", "attack", "44", "Ralf", "400", "420", "10", "3"],
        ["unit", "Siege engines"],
        ["number", "10"],
        ["force", "defend", "91", "Queen Jean", "900", "950", "100", "5"],
        ["force", "defend", "92", "King Tom", "800", "810", "70", "4"],
        ["unit", "Riders"],
        ["number", "70"],
        ["war", "2 Feb 1100", "Claim to Hill"],
        ["attacker", "101", "Count Alex"],
        ["defender", "77", "Duchess Ann"],
        ["cause", "claim_cb"],
        ["target", "Hill"],
        ["force", "attack", "101", "Count Alex", "300", "310", "100", "4"],
        ["levies", "196"],
        ["force", "attack", "1007", "Josias", "600", "720", "50", "2"],
        ["role", "subject"],
        ["force", "defend", "77", "Duchess Ann", "700", "750", "60", "3"],
        ["seat", "marshal", "Flynn"],
        ["county", "North"],
        ["holding", "Port"],
        ["building", "meadowlands_pastures_1"],
        ["work", "Mill"],
        ["ally", "Absent ally"],
        ["event", "offensive_war", "350", "2 Jan 1100", "Начало войны", "Я объявил войну королеве"],
        ["event", "memory", "355", "4 Jan 1100", "Wedding", "I married Ada"],
        ["event", "private", "355", "4 Jan 1100", "SECRET", "Anything"],
        ["event", "memory", "500", "Winter", "FUTURE", "Anything"],
        ["endroll"],
    ]


class PublicRecords(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.c = example()
        self.c.public["peer"] = realm.parse(roll())
        self.c.public["spouse"] = realm.parse(
            [["asof", "400", "3 Mar"], ["liege", "Unrelated stranger"], ["endroll"]]
        )
        self.db = Chronicle(self.path)
        self.addCleanup(self.db.db.close)
        self.tools = research.Enquiries(self.path, self.c, "peer", Preview(self.c, "peer"), self.db)

    def test_two_wars_two_roles_no_double_count(self):
        info = self.c.public["peer"]
        self.assertEqual(info["council"]["marshal"], "Flynn")
        self.assertEqual(info["counties"], ["North"])
        self.assertEqual(info["holdings"][0]["construction"], "Mill")
        self.assertEqual(len(info["events"]), 2)
        a, b = info["wars"]
        self.assertEqual(a["role"], "attack_leader")
        self.assertIn("lower", a["objective"])
        self.assertEqual(a["attacker_score"], -15)
        self.assertEqual((a["attack_total"], a["defend_total"]), (1000, 1700))
        self.assertEqual(a["attack_regiments"], {"Bowmen": 50, "Siege engines": 10})
        self.assertEqual(a["defend_regiments"], {"Riders": 70})
        self.assertEqual(b["role"], "attack_support")
        self.assertEqual(b["attack_total"], 900)
        self.assertEqual(b["attack"][0]["levies"], 196)
        self.assertEqual(b["targets"], ["Hill"])
        r = roll()
        self.assertFalse(realm.parse(r[:-1]))
        self.assertFalse(realm.parse(r[:8] + [r[7]] + r[8:]))
        self.assertFalse(realm.parse([x for x in r if x[0] != "role"]))
        self.assertFalse(realm.parse([r[0], ["unit", "text"], ["number", "bad"], r[-1]]))

    def test_prompt_corrects_prior_denial_in_both_channels(self):
        c = self.c
        c.routes["peer"] = 3
        isolated = Post.isolate(c, "peer")
        self.assertEqual(set(isolated.public), {"peer"})

        def ask(prompt, schema):
            facts = json.loads(prompt.splitlines()[-1])
            self.assertIn("Current records supersede", prompt)
            record = facts["public_records"]["peer"]
            self.assertTrue(facts["present"]["peer"]["war"])
            self.assertIn("объявил", record["history"][0][-1])
            self.assertIn("Liberty War", prompt)
            self.assertIn("King Tom", prompt)
            self.assertNotIn("Unrelated stranger", prompt)
            self.assertNotIn("FUTURE", prompt)
            self.assertNotIn("SECRET", prompt)
            return {
                "lines": [{"role": "peer", "speech": "I led our rising."}],
                "offer": "none",
                "reactions": {"peer": 0},
            }

        for letter in (True, False):
            audience(
                isolated if letter else c,
                "peer",
                "Why?",
                [{"ruler": "You denied leading it."}],
                {},
                invoke=ask,
                letter=letter,
            )

    def test_durable_actor_scope_and_earlier_save(self):
        c = self.c
        for _ in range(2):
            realm.observe(self.db.db, c)
        self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM realm_events").fetchone()[0], 4)
        c.people["steward"]["id"] = c.people["peer"]["id"]
        matches = realm.search(self.db.path, c, "steward", 400, "ОБЪЯВИЛ")
        self.assertEqual(len(matches), 1)
        self.assertFalse(realm.search(self.db.path, c, "steward", 399, ""))
        self.assertFalse(realm.search(self.db.path, c, "marshal", 410, ""))
        self.assertEqual(
            self.tools.call("court_events", {"speaker": "peer", "about": "married"})["events"][0][-1],
            "I married Ada",
        )
        self.assertIsNone(self.tools.call("court_events", {"speaker": "peer", "about": "x" * 101}))
        self.assertIsNone(self.tools.call("court_events", {"speaker": "spouse", "about": ""}))
        c.campaign += 1
        self.assertFalse(realm.search(self.db.path, c, "steward", 500, ""))

    def test_feed_and_war_resolution_between_visits(self):
        lines = [
            "BEGIN|private|1234|9876|101|Count Alex|3 Mar|100|300|4|1",
            "PERSON|peer|1007|Baron Josias|0|12|600|1|2|1",
        ]
        lines.extend("PUBLIC|peer$ |" + "|".join(row) for row in roll())
        lines.extend(
            [
                "END",
                "ANNAL|begin|1234|410|18 Mar|white_peace",
                "ANNAL|war|Liberty War",
                "ANNAL|attacker|Josias",
                "ANNAL|defender|Jean",
                "ANNAL|member|1007",
                "ANNAL|end",
            ]
        )
        path = self.path / "logs/debug.log"
        path.parent.mkdir()
        path.write_text("".join("ENVOY|" + s + "\n" for s in lines), encoding="utf-8")
        (_, event), (_, c) = Feed(self.path).resume()
        self.assertEqual(c.public["peer"], self.c.public["peer"])
        for _ in range(2):
            realm.annal(self.db.db, event)
        self.assertEqual(len(realm.search(self.db.path, c, "peer", 411, "white_peace")), 1)
        self.assertFalse(realm.search(self.db.path, c, "peer", 409, "white_peace"))
        self.assertFalse(realm.search(self.db.path, self.c, "steward", 411, "white_peace"))
        self.assertEqual(realm.clean("\x15ONCLICK:TITLE,21 \x15L; River\x15!\x15! Vale"), "River Vale")
        self.assertIn("on_join_war_as_secondary", realm.war_hooks())

    def test_domain_read_only_both_identities_and_nonce(self):
        t = self.tools
        n = "a01bcde23456"
        script = research.build(self.c, "peer", "peer", "domain", n, (1, 77))
        for term in (
            "envoy_post_1 = 77",
            "var:envoy_post_1_peer",
            "every_war_participant",
            "maa_current_troops_count",
            "has_memory_category = private",
            "has_memory_type = envoy_agreement",
            "envoy_buildings",
        ):
            self.assertIn(term, script)
        for term in ("remove_participant", "set_variable", "pay_short_term_gold"):
            self.assertNotIn(term, script)
        rows = [["start", "101"], ["speaker", "1007"], *roll(), ["host"], *roll(), ["end"]]
        text = "".join("ENVOYREAD|" + n + "|" + "|".join(row) + "\n" for row in rows)
        text = text.replace(n + "|building", n + "$|building")
        self.assertIsNone(research.parse(text, n, 101, 1))
        parsed = research.parse(text, n, 101, 1007)
        self.assertTrue(research.report(roll(), "domain")["unavailable"])
        self.assertTrue(research.report(parsed[:-1], "domain")["unavailable"])
        records = research.report(parsed, "domain")
        with patch.object(t, "query", return_value=records):
            result = t.call("court_domain", {"speaker": "peer"})
            self.assertEqual(result["speaker"]["holdings"][0]["buildings"], ["meadowlands_pastures_1"])
        self.assertIsNone(t.call("court_domain", {"speaker": "spouse"}))
        self.assertIsNone(t.call("court_domain", {"speaker": "peer", "script": "no"}))
        buildings = self.path / "common/buildings"
        buildings.mkdir(parents=True)
        (buildings / "example.txt").write_text("north_1 = {\n cost = { }\n}\n")
        effect = realm.effects(self.path, ["valid_2", "x|y"])
        self.assertIn("has_building = north_1", effect)
        self.assertNotIn("has_building = cost", effect)
        self.assertNotIn("x|y", effect)

    def test_ck3_reader_waits_for_full_message_and_persists_both_rolls(self):
        path = self.path / "run/envoy_research.txt"
        log = self.path / "logs/debug.log"
        path.parent.mkdir()
        log.parent.mkdir()
        log.touch()
        n = "0123456789ab"
        first = [["start", "101"], ["speaker", "1007"], *roll()]
        second = [["host"], ["asof", "400", "3 Mar"], ["endroll"], ["end"]]
        chunks = iter([first, second])

        def flush(_):
            with log.open("a", encoding="utf-8") as output:
                for row in next(chunks):
                    print("ENVOYREAD|" + n + "|" + "|".join(row), file=output)

        with (
            patch("research.secrets.token_hex", return_value=n),
            patch("research.time.sleep", side_effect=flush),
        ):
            result = self.tools.query("domain", "peer")
        self.assertEqual(result["speaker"]["wars"][1]["attack_total"], 900)
        self.assertNotIn(n, path.read_text(encoding="utf-8-sig"))
        self.assertTrue(realm.search(self.db.path, self.c, "peer", 400, "married"))
        self.assertFalse(realm.search(self.db.path, self.c, "player", 400, "married"))

    def test_lapsed_terms_are_absent_from_model_choices(self):
        c = self.c
        c.war = c.people["peer"]["war"] = True
        c.routes = {"peer": 1}
        c.add("BID", ["peer", "separate_peace", "25", "Count Alex"])
        key = "peer:separate_peace:25"
        c.public["player"] = realm.parse(roll())
        self.tools.mail = (1, 75)
        stopped = realm.parse([["asof", "440", "12 May"], ["endroll"]])

        def reply(prompt, schema):
            self.assertNotIn(key, schema["properties"]["offer"]["enum"])
            self.assertIn("expired_proposal", prompt)
            self.assertNotIn("ruler_proposes", prompt)
            return {
                "lines": [{"role": "peer", "speech": "The war ended."}],
                "reactions": {"peer": 0},
                "offer": "none",
            }

        reply.tools = self.tools
        with patch.object(self.tools, "refresh", return_value={"player": stopped, "peer": stopped}):
            result = audience(c, "peer", "Take my terms.", [], {}, letter=True, invoke=reply, requested=key)
            self.assertEqual(result["offer"], "none")

    def test_mail_gets_current_wars_or_dated_fallback(self):
        t = self.tools
        t.mail = (1, 55)
        rec = realm.parse([["asof", "420", "30 Mar"], ["endroll"]])
        with patch.object(
            t, "query", return_value={"player": rec.copy(), "speaker": rec.copy()}
        ) as refresh:
            facts = realm.brief(self.c, ["peer"], t)
            refresh.assert_called_once_with("domain", "peer", refresh=True)
            self.assertFalse(facts["peer"]["wars"])
            self.assertEqual(facts["peer"]["date"], "30 Mar")
            self.assertEqual(len(self.c.public["peer"]["wars"]), 2)
        with patch.object(t, "query", return_value={"unavailable": True}):
            self.assertIn("dispatch only", realm.brief(self.c, ["peer"], t)["source"])
