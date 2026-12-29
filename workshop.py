"""Build a local Steam upload directory. Never access a player's Steam account or profile."""

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

from deploy import ROOT, VERSION

ITEM = "3865658952"
TITLE = "Envoy - AI Council & Diplomacy | AI Chat Requires Codex or Claude"
TAGS = ("Character Interactions", "Gameplay", "Interface", "1.21 'Florin'")
GALLERY = (
    "workshop-cover.jpg",
    "watch-en.jpg",
    "audience-en.png",
    "assembly-en.png",
    "correspondence-en.png",
    "assignments-en.png",
    "invitation-en.png",
    "negotiation-compact.png",
    "confidant-en.png",
    "stakes-event.png",
    "stakes-debate.png",
)


def sources(root):
    """A reviewed list, independent of the user's working tree and Git installation."""
    for line in (root / "workshop/manifest.txt").read_text(encoding="utf-8").splitlines():
        name = Path(line)
        path = root / name
        if not name.parts or name.is_absolute() or ".." in name.parts or path.resolve() != path:
            raise ValueError(f"Unsafe source path {line}")
        if (
            line in ("doctor.py", "deploy.py", "event_windows.py")
            or name.parent == Path("companion")
            and name.suffix == ".py"
            or name.parts[0] in ("living", "smarter")
            and name.suffix in (".txt", ".gui", ".yml")
        ):
            yield name
        else:
            raise ValueError(f"Unexpected source file {line}")


def preview(source, destination):
    """Steam rejects the entire update if even one gallery image is too large."""
    if source.is_symlink() or source.suffix not in (".jpg", ".png"):
        raise ValueError(f"Check Steam preview {source.name}")
    if source.suffix == ".jpg":
        shutil.copyfile(source, destination)
    else:
        if not shutil.which("ffmpeg"):
            raise RuntimeError("Install FFmpeg to encode the Workshop screenshots.")
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-threads",
                "1",
                "-i",
                str(source),
                "-q:v",
                "1",
                "-pix_fmt",
                "yuvj444p",
                "-frames:v",
                "1",
                str(destination),
            ],
            check=True,
        )
    with destination.open("rb") as f:
        if f.read(3) != b"\xff\xd8\xff" or destination.stat().st_size >= 1_000_000:
            raise ValueError(f"Check Steam preview {source.name}. Each JPEG must be under 1 MB.")


def youtube_preview(description):
    """Use the Workshop trailer link as the gallery video's source of truth."""
    ids = re.findall(r"\[url=https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})\]", description)
    if len(ids) != 1:
        raise ValueError("Expected one YouTube trailer link in workshop/description.bbcode")
    return ids[0]


def build(output, root=ROOT):
    root = root.resolve()
    description = (root / "workshop/description.bbcode").read_text(encoding="utf-8")
    if not 0 < len(description.encode()) < 8000:
        raise ValueError("Check Steam description length")
    video = youtube_preview(description)
    output.mkdir(parents=True, exist_ok=False)
    content = output / "content"
    for name in sources(root):
        src = root / name
        dest = content / "source" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        # The playset runs only the independent strategy scripts. The full
        # companion builds all game-specific overrides locally, after setup.
        if name.parts[0] == "smarter":
            mod = content / name.relative_to("smarter")
            mod.parent.mkdir(parents=True, exist_ok=True)
            mod.write_text(src.read_text(encoding="utf-8-sig"), encoding="utf-8-sig")
    tags = " ".join(f'"{tag}"' for tag in TAGS)
    (content / "descriptor.mod").write_text(
        f'name="{TITLE}"\nversion="{VERSION}"\nsupported_version="1.21.*"\n'
        f'tags={{ {tags} }}\nremote_file_id="{ITEM}"\n',
        encoding="utf-8",
    )
    shutil.copyfile(root / "workshop/START_HERE.txt", content / "START_HERE.txt")
    shutil.copyfile(root / "workshop/install.py", content / "Install Envoy.py")
    shutil.copyfile(root / "CHANGELOG.md", content / "CHANGELOG.md")
    (content / "docs").mkdir()
    for name in ("INSTALL.md", "PLAY.md", "ARCHITECTURE.md"):
        shutil.copyfile(root / "docs" / name, content / "docs" / name)
    (output / "gallery").mkdir()
    for n, name in enumerate(GALLERY):
        file = root / "docs/images" / name
        preview(file, output / "gallery" / f"{n:02}-{file.stem}.jpg")
    metadata = {
        "item": ITEM,
        "title": TITLE,
        "version": VERSION,
        "tags": TAGS,
        "description": description,
        "youtube_preview": video,
    }
    (output / "item.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory outside the installed mod")
    build(parser.parse_args().output)
