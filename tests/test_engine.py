import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import batch, matrix
from lab.journey import verify_journey
from simulate import (
    GAME,
    Effects,
    control,
    forecast,
    installed_rules,
    replay,
    reports,
    sweep,
)


class Simulation(unittest.TestCase):
    def test_reciprocal_trips_require_arrival_and_return_with_original_contact(self):
        def encounter(day):
            return (
                f"ENVOY|BEGIN|meeting|126884|100{day}|101|Alex|{day} Jan 1100|10|120|2|1\n"
                "ENVOY|PERSON|visitor|202|Sarah|5|5|60|1|2|3\nENVOY|HERE|visitor\n"
                f"ENVOY|TRAVELLER|{'visitor' if day == 12 else 'player'}\nENVOY|END\n"
            )

        route = (
            "ENVOYJOURNEY|departure|202\nENVOYJOURNEY|guest_left\n"
            + encounter(12)
            + "ENVOYJOURNEY|guest_returned\nENVOYJOURNEY|player_left\n"
            + encounter(27)
            + "ENVOYJOURNEY|player_returned\n"
        )
        mail = (
            "ENVOYMISSIONS|day|2\nENVOYMISSIONS|day|4\nENVOYMISSIONS|day|7\nENVOYMISSIONS|day|70\n"
            + "".join(
                f"ENVOYJOURNEY|probe|{day}\nENVOY|MAIL|126884|101|227|{phase}|303\n"
                for day, phase in [
                    (0, "out"),
                    (3, "reading"),
                    (4, "reading"),
                    (8, "delivered"),
                    (9, "delivered"),
                ]
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "debug.log"
            log.write_text(mail + route)
            verify_journey(log)
            log.write_text(mail.replace("ENVOYMISSIONS|day|70", "") + route)
            with self.assertRaisesRegex(ValueError, "mission clock"):
                verify_journey(log)
            for invalid in (
                route.replace("guest_left", "player_left"),
                route.replace("player_returned", "lost"),
                route.replace("visitor|202", "visitor|404", 1),
                route.replace("TRAVELLER|player", "TRAVELLER|visitor"),
                route.replace("ENVOY|HERE|visitor", "", 1),
                route + encounter(28),
            ):
                log.write_text(mail + invalid)
                with self.assertRaisesRegex(ValueError, "Expected two visits"):
                    verify_journey(log)

    def test_generated_native_suite(self):
        text = batch({"example": "# a marker"}) + matrix()
        self.assertIn("# a marker", text)
        self.assertNotIn("# ENVOY_", text)
        self.assertEqual(text.count("{"), text.count("}"))
        self.assertEqual(text.count("count = 3"), 6)
        self.assertEqual(text.count("is_target_in_variable_list"), 24)

    @unittest.skipUnless((ROOT / "validation/defiance.txt").exists(), "Local replay data")
    def test_replay_matches_both_wars(self):
        rules = Effects.read()
        self.assertEqual(replay(rules, "assent"), 5)
        self.assertEqual(replay(rules, "defiance"), 6)

    @unittest.skipUnless((ROOT / "validation/defiance.txt").exists(), "Local replay data")
    def test_ordinary_claim_and_foreign_vote(self):
        courts = reports(ROOT / "validation/assent.txt")
        war = next(c for c in courts if c.reason == "war")
        self.assertEqual(war.cause, "Претензии вашего персонажа")
        self.assertEqual(war.enemy["id"], 39500)
        self.assertIn("truce", courts[-1].people["guest"]["ties_to_ruler"])
        self.assertNotIn("guest", courts[-1].terms)

    @unittest.skipUnless((ROOT / "validation/defiance.txt").exists(), "Local replay data")
    def test_all_six_voter_outcomes(self):
        c = next(c for c in reports(ROOT / "validation/defiance.txt") if c.reason == "war")
        rules = Effects.read()
        self.assertEqual(sweep(c, rules), 2916)
        votes = dict.fromkeys(c.members("council"), "nay")
        penalty, changes = forecast(rules, c, votes)
        self.assertEqual(penalty, 10)
        self.assertEqual(changes["steward"][0], -32)
        _, cancelled = forecast(rules, c, votes, declare=False)
        self.assertEqual(cancelled["steward"], (0, c.people["steward"]["memory"]))

    @unittest.skipUnless(GAME.is_dir(), "Needs local CK3 data")
    def test_installed_control_data(self):
        rules = installed_rules(GAME)
        self.assertEqual(rules["baseline"], 35)
        self.assertEqual(control(rules, 35, 35, 36)[1]["all_tax_mult"], -0.2)
        self.assertEqual(control(rules, 35, 35, 36, True)[0], 45)
        self.assertLess(control(rules, 35, 35, 60, True)[0], 45)

    @unittest.skipUnless((ROOT / "validation/defiance.txt").exists(), "Local replay data")
    def test_twelve_year_observer_run(self):
        from engine import audit_history

        path = ROOT / "validation/observer-12y.txt"
        self.assertEqual(audit_history(path, 12), (49, 5))
        draws = reports(path)
        self.assertEqual(sum(c.gold < 0 for c in draws), 14)
        self.assertTrue(all(c.business in ("", "pact") for c in draws if c.gold < 0))
        self.assertEqual(sum(c.business == "pact" and c.gold < 0 for c in draws), 3)
        self.assertEqual(sum(c.business == "tribute" for c in draws), 9)
        self.assertTrue(all(c.gold >= 30 for c in draws if c.business == "tribute"))
