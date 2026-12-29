"""The Workshop upload must be reproducible without Steam, a game or a player profile."""

import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import deploy
import workshop


class Workshop(unittest.TestCase):
    def test_installation_handoff(self):
        root = workshop.ROOT
        guide = root / "INSTALL_FOR_AGENTS.md"
        text = guide.read_text(encoding="utf-8")
        request = next(line[2:] for line in text.splitlines() if line.startswith("> "))
        self.assertIn(f"https://raw.githubusercontent.com/Zedmor/Envoy/main/{guide.name}", request)
        self.assertIn(request, (root / "README.md").read_text(encoding="utf-8"))
        link = f"https://github.com/Zedmor/Envoy/blob/main/{guide.name}"
        self.assertIn(link, (root / "docs/INSTALL.md").read_text(encoding="utf-8"))
        self.assertIn(f"[url={link}]", (root / "workshop/description.bbcode").read_text(encoding="utf-8"))
        self.assertIn(f"https://steamcommunity.com/sharedfiles/filedetails/?id={workshop.ITEM}", text)
        self.assertIn(rf"workshop\content\1158310\{workshop.ITEM}", text)

    def test_source_and_playset_are_separate(self):
        root = workshop.ROOT
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "upload"
            gallery = workshop.GALLERY if shutil.which("ffmpeg") else workshop.GALLERY[:1]
            with patch.object(workshop, "GALLERY", gallery):
                workshop.build(output)
            with self.assertRaises(FileExistsError):
                workshop.build(output)
            item = json.loads((output / "item.json").read_text(encoding="utf-8"))
            self.assertIn("Codex or Claude", item["title"])
            self.assertIn("docs/INSTALL.md", item["description"])
            self.assertIn("Install Envoy.py", item["description"])
            self.assertNotIn("companion", item["description"].lower())
            self.assertEqual(gallery[0], "workshop-cover.jpg")
            self.assertEqual(
                (output / "content/Install Envoy.py").read_bytes(),
                (root / "workshop/install.py").read_bytes(),
            )
            trailer = f"https://www.youtube.com/watch?v={item['youtube_preview']}"
            self.assertIn(f"[url={trailer}]", item["description"])
            readme = (root / "README.md").read_text(encoding="utf-8")
            self.assertIn(f"](docs/images/envoy-trailer.jpg)]({trailer})", readme)
            self.assertIn(f"]({trailer})", readme.split("\n## ", 1)[0])
            chapters = re.findall(r"\]\((https://www\.youtube\.com/watch\?v=[^&)]+)&t=\d+s\)", readme)
            self.assertEqual(set(chapters), {trailer})
            self.assertEqual(item["version"], deploy.VERSION)
            content = output / "content"
            desc = (content / "descriptor.mod").read_text()
            self.assertIn(f'version="{deploy.VERSION}"', desc)
            self.assertIn(f'remote_file_id="{workshop.ITEM}"', desc)
            self.assertNotIn("path=", desc)
            for page in ["CHANGELOG.md", "README.md"]:
                self.assertIn(deploy.VERSION, (root / page).read_text(encoding="utf-8"))
            source = content / "source"
            names = {p.relative_to(source) for p in source.rglob("*") if p.is_file()}
            expected = {Path("doctor.py"), Path("deploy.py"), Path("event_windows.py")}
            for folder, extensions in [
                ("companion", (".py",)),
                ("living", (".gui", ".txt", ".yml")),
                ("smarter", (".txt", ".yml")),
            ]:
                expected.update(
                    p.relative_to(root) for p in (root / folder).rglob("*") if p.suffix in extensions
                )
            self.assertEqual(expected, names)
            for name in names:
                self.assertEqual((source / name).read_bytes(), (root / name).read_bytes())
            loaded = {
                f.relative_to(content)
                for f in content.rglob("*")
                if f.is_file()
                and f.parent != content
                and f.relative_to(content).parts[0] not in ("docs", "source")
            }
            self.assertEqual(loaded, {p.relative_to("smarter") for p in names if p.parts[0] == "smarter"})
            for name in loaded:
                self.assertTrue((content / name).read_bytes().startswith(b"\xef\xbb\xbf"))
            photos = sorted((output / "gallery").iterdir())
            self.assertEqual(len(photos), len(gallery))
            for n, (photo, name) in enumerate(zip(photos, gallery, strict=True)):
                self.assertEqual(photo.name, f"{n:02}-{Path(name).stem}.jpg")
                self.assertLess(photo.stat().st_size, 1_000_000)
                self.assertTrue(photo.read_bytes().startswith(b"\xff\xd8\xff"))
            self.assertEqual(photos[0].read_bytes(), (root / "docs/images" / gallery[0]).read_bytes())

    def test_trailer_requires_one_unambiguous_video_id(self):
        link = "[url=https://www.youtube.com/watch?v=aB3_de-7810]Watch[/url]"
        self.assertEqual(workshop.youtube_preview(link), "aB3_de-7810")
        for description in ("", link.replace("7810", ""), link + link):
            with (
                self.subTest(description=description),
                self.assertRaisesRegex(ValueError, "YouTube trailer"),
            ):
                workshop.youtube_preview(description)

    def test_oversized_secondary_image_stops_packaging(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "audience.jpg"
            src.write_bytes(b"\xff\xd8\xff" + bytes(999_997))
            with self.assertRaisesRegex(ValueError, "under 1 MB"):
                workshop.preview(src, Path(tmp) / "01-audience.jpg")

    def test_manifest_rejects_private_and_outside_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "workshop").mkdir()
            for name in (
                "../deploy.py",
                "/deploy.py",
                "companion/account.json",
                "play/save.ck3",
                "living/user.db",
            ):
                with self.subTest(path=name), self.assertRaises(ValueError):
                    (root / "workshop/manifest.txt").write_text(name)
                    list(workshop.sources(root))
