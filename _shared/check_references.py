#!/usr/bin/env python3
"""
check_references.py

扫描每个 skill 文件夹内所有 .md 文件里对本地文件的引用（references/、
scripts/、assets/ 路径，以及反引号包裹的 *.md / *.json 文件名），
检测两类问题：

  1. 悬空引用：引用的文件在本 skill 文件夹内不存在。
  2. 跨 skill 引用：引用路径指向了另一个 skill 文件夹内部的文件
     （运行时读不到，因为每个 skill 只能稳定访问自己文件夹内的文件）。

用法：
    python3 check_references.py --root .            # 扫描 root 下所有含 SKILL.md 的一级子目录
    python3 check_references.py --skill-dir dicom-to-nifti --skill-dir cross-modal-registration

说明：
    - 只检查“像本地文件路径”的引用。纯 skill 名字的概念性提及
      （如反引号里的 `batch-queue-management`，不带 / 和扩展名）不算文件引用，
      是说明协作关系用的，脚本会忽略。
    - CONVENTIONS marker 里的内容是内联正文，不含文件引用，不受影响。
"""

import argparse
import re
from pathlib import Path

# 只检查“skill 内部文档/资源”类引用：
#   1. 反引号里的 *.md 文件名（skill 内的说明文档互引）
#   2. references/ scripts/ assets/ 开头的相对路径（.md/.py/.sh/.json）
# 明确排除：数据产物文件名（.nii/.txt/.h5/.mat/.tsv/.bval/.bvec 等）、
# 外部工具命令（如 antsRegistrationSyN.sh、dcm2niix——这些是软件命令不是本地文件）。
# 外部命令的特征：不带 references//scripts//assets/ 前缀的裸 .sh/.py，视为命令而非文件。
REF_PATTERNS = [
    re.compile(r"`([^`\s]+?\.md)`"),
    re.compile(r"(?<![`\w])((?:references|scripts|assets)/[^\s`)，。]+\.(?:md|py|sh|json))"),
]

# 含这些字符的引用是命名模板/通配，不是具体文件，跳过
PLACEHOLDER = re.compile(r"[<>*\[\]]")

# 项目根目录级文件（不是任何 skill 的内部文档，是运行时项目上下文/配置文件）。
# 这些在 SKILL.md 中被提及是概念性引用（告诉 Claude 去项目根找），不是 skill 内应存在的文件，跳过。
PROJECT_LEVEL_FILES = {"CLAUDE.md", "AGENT.md", "AGENTS.md", "README.md", "pipeline.md"}

# 已知的 skill 文件夹名（用于识别跨 skill 引用）。运行时自动填充。
KNOWN_SKILLS = set()


def collect_refs(md_text: str) -> set:
    refs = set()
    for pat in REF_PATTERNS:
        for m in pat.finditer(md_text):
            ref = m.group(1).strip()
            if PLACEHOLDER.search(ref):
                continue  # 命名模板/通配（如 references/*.md、desc-<atlas>_...），非具体文件
            if ref in PROJECT_LEVEL_FILES:
                continue  # 项目根目录级文件（CLAUDE.md/AGENT.md 等），概念性提及非 skill 内文档
            refs.add(ref)
    return refs


def resolve_candidates(ref: str, md_file: Path, skill_root: Path) -> list:
    """返回该引用可能对应的实际路径候选（用于判断是否存在）。"""
    candidates = []
    # 相对 md 文件所在目录
    candidates.append((md_file.parent / ref).resolve())
    # 相对 skill 根
    candidates.append((skill_root / ref).resolve())
    # 裸文件名：skill 根下常见子目录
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

                # 跨 skill 检查：引用是否显式指向另一个已知 skill 文件夹
                cross = None
                for other in KNOWN_SKILLS:
                    if other != skill_root.name and re.search(rf"\b{re.escape(other)}/", ref):
                        cross = other
                        break

                if cross:
                    print(f"[跨SKILL] {md_file}:  引用 `{ref}` 指向 skill `{cross}` 内部文件，运行时读不到")
                    problems += 1
                elif not exists_here:
                    print(f"[悬空]   {md_file}:  引用 `{ref}` 在本 skill 内找不到对应文件")
                    problems += 1

    if problems == 0:
        print("✓ 未发现悬空或跨 skill 的文件引用。")
    else:
        print(f"\n共发现 {problems} 处问题，请修正为 skill 内引用或改为概念性提及（只提 skill 名、不指向对方文件）。")


if __name__ == "__main__":
    main()
