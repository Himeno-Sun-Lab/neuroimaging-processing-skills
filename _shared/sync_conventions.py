#!/usr/bin/env python3
"""
sync_conventions.py

把 _shared/conventions.md 里维护的约定条款，内联同步进各 skill 的
SKILL.md 对应的 marker 区间之间。

用法：
    python3 sync_conventions.py --conventions _shared/conventions.md \
        --skill-dir dicom-to-nifti --skill-dir dwi-processing ...

    # 或者不传 --skill-dir，自动扫描 --root 下所有含 SKILL.md 的一级子目录
    python3 sync_conventions.py --conventions _shared/conventions.md --root .

行为：
    - 解析 conventions.md 中每个 "## <section-id>" 段落为一条约定正文。
    - 在目标 SKILL.md 中查找
        <!-- CONVENTIONS:<section-id>:START -->
        ...
        <!-- CONVENTIONS:<section-id>:END -->
      并把中间内容替换为最新正文（marker 本身保留）。
    - 目标 SKILL.md 中不存在的 section-id 会被跳过并给出提示（不报错），
      因为不是每个 skill 都需要引用每条约定。
    - _shared/ 目录本身不会、也不应该被打进任何 skill 的分发 zip。
"""

import argparse
import re
import sys
from pathlib import Path


def parse_conventions(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    sections = {}
    # 按 "## section-id" 切分，忽略文件顶部的说明性 HTML 注释块
    parts = re.split(r"^## (\S+)\s*$", text, flags=re.MULTILINE)
    # parts[0] 是第一个 "## " 之前的内容（说明块），之后是 id, body, id, body...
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
                     help="扫描该目录下所有一级子目录的 SKILL.md")
    args = ap.parse_args()

    sections = parse_conventions(args.conventions)
    if not sections:
        print("警告：conventions.md 中没有解析到任何 '## section-id' 段落。", file=sys.stderr)

    targets = []
    for d in args.skill_dir:
        p = Path(d) / "SKILL.md"
        if p.exists():
            targets.append(p)
        else:
            print(f"跳过：{p} 不存在", file=sys.stderr)
    if args.root:
        targets.extend(find_skill_mds(args.root))

    if not targets:
        print("没有找到任何目标 SKILL.md，检查 --skill-dir / --root 参数。", file=sys.stderr)
        sys.exit(1)

    for skill_md in targets:
        updated = sync_skill_md(skill_md, sections)
        if updated:
            print(f"[更新] {skill_md}: {', '.join(updated)}")
        else:
            print(f"[无变化] {skill_md}")


if __name__ == "__main__":
    main()
