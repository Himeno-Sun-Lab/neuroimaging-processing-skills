#!/usr/bin/env python3
"""
check_references.py

Scan references to local files in all .md files inside each skill folder (references/,
scripts/, assets/ paths, and backtick-quoted *.md / *.json filenames),
and detect two kinds of problems:

  1. Dangling reference: the referenced file does not exist inside this skill folder.
  2. Cross-skill reference: the reference path points to a file inside another skill folder
     (unreadable at runtime, because each skill can only reliably access files inside its own folder).

Usage:
    python3 check_references.py --root .            # scan all first-level subdirectories under root that contain SKILL.md
    python3 check_references.py --skill-dir dicom-to-nifti --skill-dir cross-modal-registration

Notes:
    - Only references that "look like local file paths" are checked. Conceptual mentions of a bare skill name
      (e.g. `batch-queue-management` in backticks, without / or an extension) are not file references;
      they describe collaboration relationships, and the script ignores them.
    - Content inside CONVENTIONS markers is inlined text without file references and is unaffected.
"""

import argparse
import re
from pathlib import Path

# Only check references to "skill-internal docs/resources":
#   1. *.md filenames in backticks (cross-references between docs within the skill)
#   2. relative paths starting with references/ scripts/ assets/ (.md/.py/.sh/.json)
# Explicitly excluded: data output filenames (.nii/.txt/.h5/.mat/.tsv/.bval/.bvec, etc.),
# external tool commands (e.g. antsRegistrationSyN.sh, dcm2niix -- these are software commands, not local files).
# Signature of an external command: a bare .sh/.py without a references//scripts//assets/ prefix is treated as a command, not a file.
REF_PATTERNS = [
    re.compile(r"`([^`\s]+?\.md)`"),
    re.compile(r"(?<![`\w])((?:references|scripts|assets)/[^\s`)，。]+\.(?:md|py|sh|json))"),
]

# References containing these characters are naming templates/wildcards, not concrete files; skip them
PLACEHOLDER = re.compile(r"[<>*\[\]]")

# Project-root-level files (not internal docs of any skill, but runtime project context/config files).
# Mentions of these in SKILL.md are conceptual references (telling Claude to look in the project root), not files that should exist inside the skill; skip them.
PROJECT_LEVEL_FILES = {"CLAUDE.md", "AGENT.md", "AGENTS.md", "README.md", "pipeline.md"}

# Known skill folder names (used to identify cross-skill references). Filled automatically at runtime.
KNOWN_SKILLS = set()


def collect_refs(md_text: str) -> set:
    refs = set()
    for pat in REF_PATTERNS:
        for m in pat.finditer(md_text):
            ref = m.group(1).strip()
            if PLACEHOLDER.search(ref):
                continue  # naming template/wildcard (e.g. references/*.md, desc-<atlas>_...), not a concrete file
            if ref in PROJECT_LEVEL_FILES:
                continue  # project-root-level file (CLAUDE.md/AGENT.md, etc.), a conceptual mention, not an in-skill doc
            refs.add(ref)
    return refs


def resolve_candidates(ref: str, md_file: Path, skill_root: Path) -> list:
    """Return candidate actual paths this reference may correspond to (used to check existence)."""
    candidates = []
    # relative to the directory containing the md file
    candidates.append((md_file.parent / ref).resolve())
    # relative to the skill root
    candidates.append((skill_root / ref).resolve())
    # bare filename: common subdirectories under the skill root
    if "/" not in ref:
        for sub in ("references", "scripts", "assets"):
            candidates.append((skill_root / sub / ref).resolve())
    return candidates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=None)
    ap.add_argument("--skill-dir", action="append", default=[])
    args = ap.parse_args()

    skill_roots = []
    if args.root:
        skill_roots.extend(sorted(p.parent for p in args.root.glob("*/SKILL.md")))
    for d in args.skill_dir:
        p = Path(d)
        if (p / "SKILL.md").exists():
            skill_roots.append(p)

    skill_roots = [r.resolve() for r in skill_roots]
    for r in skill_roots:
        KNOWN_SKILLS.add(r.name)

    problems = 0
    for skill_root in skill_roots:
        for md_file in sorted(skill_root.rglob("*.md")):
            text = md_file.read_text(encoding="utf-8")
            for ref in collect_refs(text):
                candidates = resolve_candidates(ref, md_file, skill_root)
                exists_here = any(c.exists() for c in candidates)

                # cross-skill check: does the reference explicitly point into another known skill folder
                cross = None
                for other in KNOWN_SKILLS:
                    if other != skill_root.name and re.search(rf"\b{re.escape(other)}/", ref):
                        cross = other
                        break

                if cross:
                    print(f"[CROSS-SKILL] {md_file}:  reference `{ref}` points to a file inside skill `{cross}`, unreadable at runtime")
                    problems += 1
                elif not exists_here:
                    print(f"[DANGLING]    {md_file}:  reference `{ref}` has no corresponding file within this skill")
                    problems += 1

    if problems == 0:
        print("✓ No dangling or cross-skill file references found.")
    else:
        print(f"\nFound {problems} problem(s) in total. Fix them as in-skill references or change them to conceptual mentions (name the skill only, without pointing to its files).")


if __name__ == "__main__":
    main()
