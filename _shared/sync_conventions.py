#!/usr/bin/env python3
"""
sync_conventions.py

Sync the convention clauses maintained in _shared/conventions.md inline
into the corresponding marker regions of each skill's SKILL.md.

Usage:
    python3 sync_conventions.py --conventions _shared/conventions.md \
        --skill-dir dicom-to-nifti --skill-dir dwi-processing ...

    # Or omit --skill-dir to auto-scan all first-level subdirectories under --root that contain SKILL.md
    python3 sync_conventions.py --conventions _shared/conventions.md --root .

Behavior:
    - Parse each "## <section-id>" section in conventions.md as one convention body.
    - In the target SKILL.md, find
        <!-- CONVENTIONS:<section-id>:START -->
        ...
        <!-- CONVENTIONS:<section-id>:END -->
      and replace the content in between with the latest body (the markers themselves are kept).
    - section-ids not present in the target SKILL.md are skipped with a notice (not an error),
      because not every skill needs to reference every convention.
    - The _shared/ directory itself is not, and should not be, packed into any skill's distribution zip.
"""

import argparse
import re
import sys
from pathlib import Path


def parse_conventions(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    sections = {}
    # Split on "## section-id", ignoring the explanatory HTML comment block at the top of the file
    parts = re.split(r"^## (\S+)\s*$", text, flags=re.MULTILINE)
    # parts[0] is the content before the first "## " (the explanation block), followed by id, body, id, body...
    for i in range(1, len(parts), 2):
        section_id = parts[i].strip()
        body = parts[i + 1].strip()
        sections[section_id] = body
    return sections


def sync_skill_md(skill_md: Path, sections: dict) -> list:
    text = skill_md.read_text(encoding="utf-8")
    updated_ids = []

    def replace_one(section_id: str, body: str, text: str) -> str:
        pattern = re.compile(
            r"(<!-- CONVENTIONS:" + re.escape(section_id) + r":START -->)"
            r".*?"
            r"(<!-- CONVENTIONS:" + re.escape(section_id) + r":END -->)",
            re.DOTALL,
        )
        if pattern.search(text):
            new_text = pattern.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(2)}", text)
            if new_text != text:
                updated_ids.append(section_id)
            return new_text
        return text

    for section_id, body in sections.items():
        text = replace_one(section_id, body, text)

    skill_md.write_text(text, encoding="utf-8")
    return updated_ids


def find_skill_mds(root: Path) -> list:
    return sorted(root.glob("*/SKILL.md"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--conventions", required=True, type=Path)
    ap.add_argument("--skill-dir", action="append", default=[])
    ap.add_argument("--root", type=Path, default=None,
                     help="Scan SKILL.md in all first-level subdirectories of this directory")
    args = ap.parse_args()

    sections = parse_conventions(args.conventions)
    if not sections:
        print("Warning: no '## section-id' sections were parsed from conventions.md.", file=sys.stderr)

    targets = []
    for d in args.skill_dir:
        p = Path(d) / "SKILL.md"
        if p.exists():
            targets.append(p)
        else:
            print(f"Skipped: {p} does not exist", file=sys.stderr)
    if args.root:
        targets.extend(find_skill_mds(args.root))

    if not targets:
        print("No target SKILL.md found; check the --skill-dir / --root arguments.", file=sys.stderr)
        sys.exit(1)

    for skill_md in targets:
        updated = sync_skill_md(skill_md, sections)
        if updated:
            print(f"[updated] {skill_md}: {', '.join(updated)}")
        else:
            print(f"[no change] {skill_md}")


if __name__ == "__main__":
    main()
