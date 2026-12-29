"""Validate assets and docs shipped with the source tree on every platform."""

import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class Distribution(unittest.TestCase):
    def test_links_and_screenshots(self):
        images = set()
        for page in [ROOT / "README.md", ROOT / "IDEAS.md", *(ROOT / "docs").glob("*.md")]:
            for raw in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
                ref = urlsplit(raw)
                if ref.scheme or ref.netloc:
                    continue
                with self.subTest(page=page.name, link=raw):
                    path = (page.parent / unquote(ref.path)).resolve() if ref.path else page
                    self.assertTrue(path.is_relative_to(ROOT))
                    self.assertTrue(path.exists(), path)
                    if path.suffix in (".png", ".jpg"):
                        images.add(path)
                        with path.open("rb") as f:
                            magic = b"\xff\xd8\xff" if path.suffix == ".jpg" else b"\x89PNG\r\n\x1a\n"
                            self.assertEqual(f.read(len(magic)), magic)
                    if ref.fragment:
                        headings = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.MULTILINE)
                        anchors = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
                        self.assertIn(ref.fragment, anchors)
        self.assertEqual(
            images, {img for img in (ROOT / "docs/images").iterdir() if img.suffix in (".png", ".jpg")}
        )
        self.assertTrue(images)

    def test_localisation_has_all_keys_in_both_languages(self):
        for mod in ("living", "smarter"):

            def keys(lang, mod=mod):
                (path,) = (ROOT / mod / "localization" / lang).glob("*.yml")
                text = path.read_text(encoding="utf-8-sig")
                self.assertEqual(text.splitlines()[0], f"l_{lang}:")
                labels = re.findall(r"^\s+(\w+):", text, re.MULTILINE)
                self.assertTrue(labels)
                self.assertEqual(len(set(labels)), len(labels), path)
                return set(labels)

            self.assertSetEqual(keys("english"), keys("russian"))

    def test_braces_in_mod_scripts(self):
        for mod in ("living", "smarter"):
            for path in (ROOT / mod).rglob("*"):
                if path.suffix not in (".gui", ".txt"):
                    continue
                with self.subTest(path=path.name):
                    source = path.read_text(encoding="utf-8-sig")
                    text = re.sub(r'"(?:[^"\\]|\\.)*"|#[^\n]*', "", source)
                    depth = 0
                    for token in re.findall(r"[{}]", text):
                        depth += 1 if token == "{" else -1
                        self.assertGreaterEqual(depth, 0)
                    self.assertEqual(depth, 0)

    def test_coalition_eligibility_is_resolved_before_forgiveness(self):
        text = (ROOT / "living/common/scripted_effects/envoy_politics.txt").read_text(encoding="utf-8-sig")
        decay = text.index("change_variable = { name = envoy_grudge add = -1 }")
        self.assertLess(text.index("ENVOY|PLOT|forming"), decay)
        self.assertLess(text.index("ENVOY|OPPOSITION|"), decay)
        self.assertLess(text.rindex("var:envoy_grudge >= 5"), decay)

    def test_meeting_requires_consent_in_both_directions(self):
        common = ROOT / "living/common"
        menu = (common / "character_interactions/envoy_audience.txt").read_text(encoding="utf-8-sig")
        letter, meeting = menu.split("envoy_meet_interaction = {")
        self.assertIn("envoy_open_letter = yes", letter)
        self.assertIn("needs_confirmation = { always = no }", letter)
        self.assertNotIn("needs_confirmation", meeting)
        self.assertIn("auto_accept = no", meeting)
        self.assertIn("use_diplomatic_range = yes", meeting)
        self.assertIn("send_options_exclusive = yes", meeting)
        self.assertEqual(meeting.count("send_option = {"), 2)
        options, acceptance = meeting.split("ai_accept = {")
        sending = options.split("can_send = {")[1].split("options_heading")[0]
        self.assertIn("is_at_same_location = scope:actor", sending)
        for direction in ("envoy_invite_here", "envoy_visit_them"):
            self.assertIn("flag = " + direction, options)
            self.assertIn("scope:" + direction + " = yes", sending)
        self.assertIn("scope:envoy_invite_here = yes", acceptance)
        accepted, declined = acceptance.split("on_decline = {")
        self.assertIn("envoy_accept_meeting = yes", accepted.split("on_accept = {")[1])
        self.assertNotIn("envoy_accept_meeting", declined)
        self.assertIn("hidden_effect = {", accepted.split("on_accept = {")[1])
        for outcome in ("local_result", "visit_result", "host_result", "privacy", "decline_result"):
            self.assertIn("custom_tooltip = envoy_meet_" + outcome, meeting)
        flush = (
            (common / "scripted_effects/envoy_snapshot.txt")
            .read_text()
            .split("envoy_finish_dispatch = {", 1)[1]
        )
        self.assertRegex(flush, r"^\s*hidden_effect = \{\s*while = \{\s*count = 26")
        travel = (common / "scripted_effects/envoy_meetings.txt").read_text(encoding="utf-8-sig")
        self.assertEqual(travel.count("start_travel_plan = {"), 2)
        self.assertEqual(travel.count("return_trip = yes"), 2)
        self.assertEqual(travel.count("on_arrival_destinations = all_but_last"), 2)
        self.assertIn("players_use_planner = yes", travel)
        self.assertIn("destination = scope:envoy_host.location", travel)
        self.assertIn("destination = scope:envoy_visitor.location", travel)
        self.assertNotIn("set_location", travel)
