#!/usr/bin/env python3
"""Extract clean, deduped track names from a Rekordbox Collection XML export."""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse


DEFAULT_INPUT = Path("input/rekordbox.xml")
DEFAULT_OUTPUT_DIR = Path("output")


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(value.strip().split())


def display_name(artist: str, title: str) -> str:
    if artist and title:
        return f"{artist} - {title}"
    return title or artist


def normalize_display_name(value: str) -> str:
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", ascii_value.lower())).strip()


def is_local_file_track(location: str | None) -> bool:
    if not location:
        return False

    parsed = urlparse(location)
    if parsed.scheme != "file":
        return False

    path = unquote(parsed.path)
    return path.startswith("/") and not path.startswith("/v4/catalog/")


def parse_rekordbox_tracks(xml_path: Path) -> list[dict[str, str]]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    tracks: list[dict[str, str]] = []
    seen: set[str] = set()

    for track in root.findall(".//TRACK"):
        if not is_local_file_track(track.attrib.get("Location")):
            continue

        artist = clean_text(track.attrib.get("Artist"))
        title = clean_text(track.attrib.get("Name"))
        name = display_name(artist, title)
        if not name:
            continue

        normalized = normalize_display_name(name)
        if normalized in seen:
            continue
        seen.add(normalized)

        tracks.append(
            {
                "display_name": name,
                "artist": artist,
                "title": title,
                "normalized_display_name": normalized,
            }
        )

    return sorted(tracks, key=lambda item: item["normalized_display_name"])


def format_mtime(path: Path) -> str:
    modified = datetime.fromtimestamp(path.stat().st_mtime)
    return modified.strftime("%Y-%m-%d %I:%M %p")


def write_outputs(tracks: list[dict[str, str]], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    txt_path = output_dir / "rekordbox_tracks.txt"
    json_path = output_dir / "rekordbox_tracks.json"

    txt_path.write_text("\n".join(track["display_name"] for track in tracks) + ("\n" if tracks else ""), encoding="utf-8")
    json_path.write_text(json.dumps(tracks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return txt_path, json_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Path to exported Rekordbox XML.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Directory for generated outputs.")
    args = parser.parse_args()

    xml_path = args.input
    if not xml_path.exists():
        parser.error(f"Rekordbox XML not found: {xml_path}")

    print(f"Using Rekordbox XML: {xml_path}")
    print(f"Last modified: {format_mtime(xml_path)}")

    tracks = parse_rekordbox_tracks(xml_path)
    txt_path, json_path = write_outputs(tracks, args.output_dir)

    print(f"Extracted {len(tracks)} unique tracks.")
    print(f"Wrote {txt_path}")
    print(f"Wrote {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
