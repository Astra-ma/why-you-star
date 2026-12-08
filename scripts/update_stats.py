#!/usr/bin/env python3
"""Count reason entries per category and refresh README stats blocks."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REASONS_DIR = ROOT / "reasons"

# filename stem -> (English label, Chinese label)
CATEGORIES = [
    ("appreciation", "Appreciation", "赞赏"),
    ("bookmark", "Bookmark", "收藏"),
    ("usage", "Usage", "在用"),
    ("recommendation", "Recommendation", "推荐"),
    ("learning", "Learning", "学习"),
    ("fun", "Fun", "好玩"),
    ("other", "Other", "其他"),
]

BULLET_RE = re.compile(r"^\s*-\s+\S")
START = "<!-- STATS:START -->"
END = "<!-- STATS:END -->"
BLOCK_RE = re.compile(
    re.escape(START) + r".*?" + re.escape(END),
    re.DOTALL,
)


def count_entries(path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
    in_comment = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if "<!--" in line:
            in_comment = True
        if in_comment:
            if "-->" in line:
                in_comment = False
            continue
        if BULLET_RE.match(line):
            count += 1
    return count


def collect() -> list[tuple[str, str, str, int]]:
    rows = []
    for stem, en, zh in CATEGORIES:
        n = count_entries(REASONS_DIR / f"{stem}.md")
        rows.append((stem, en, zh, n))
    return rows


def pct(n: int, total: int) -> str:
    if total == 0:
        return "0.0%"
    return f"{100.0 * n / total:.1f}%"


def mermaid_pie(rows: list[tuple[str, str, str, int]], *, chinese: bool) -> str:
    total = sum(r[3] for r in rows)
    lines = ['```mermaid', "%%{init: {'theme': 'base'}}%%", "pie showData"]
    title = "点 star 的原因分布" if chinese else "Why people star"
    lines.append(f'    title {title} (n={total})')
    for _, en, zh, n in rows:
        if n <= 0:
            continue
        label = zh if chinese else en
        # Mermaid pie labels cannot contain unescaped quotes
        label = label.replace('"', "'")
        lines.append(f'    "{label}" : {n}')
    lines.append("```")
    if total == 0:
        return "_No reasons collected yet._"
    return "\n".join(lines)


def table_en(rows: list[tuple[str, str, str, int]]) -> str:
    total = sum(r[3] for r in rows)
    out = [
        "| Category | Count | Share |",
        "|---|---:|---:|",
    ]
    for stem, en, _, n in rows:
        out.append(f"| [{en}](./reasons/{stem}.md) | {n} | {pct(n, total)} |")
    out.append(f"| **Total** | **{total}** | **100%** |")
    return "\n".join(out)


def table_zh(rows: list[tuple[str, str, str, int]]) -> str:
    total = sum(r[3] for r in rows)
    out = [
        "| 分类 | 数量 | 占比 |",
        "|---|---:|---:|",
    ]
    for stem, _, zh, n in rows:
        out.append(f"| [{zh}](./reasons/{stem}.md) | {n} | {pct(n, total)} |")
    out.append(f"| **合计** | **{total}** | **100%** |")
    return "\n".join(out)


def stats_block_en(rows: list[tuple[str, str, str, int]]) -> str:
    return "\n".join(
        [
            START,
            "## Live stats",
            "",
            "Auto-updated from [`reasons/`](./reasons/) whenever entries change.",
            "",
            table_en(rows),
            "",
            mermaid_pie(rows, chinese=False),
            "",
            END,
        ]
    )


def stats_block_zh(rows: list[tuple[str, str, str, int]]) -> str:
    return "\n".join(
        [
            START,
            "## 实时统计",
            "",
            "根据 [`reasons/`](./reasons/) 自动汇总，有新条目时更新。",
            "",
            table_zh(rows),
            "",
            mermaid_pie(rows, chinese=True),
            "",
            END,
        ]
    )


def upsert(path: Path, block: str) -> bool:
    text = path.read_text(encoding="utf-8")
    if START in text and END in text:
        new = BLOCK_RE.sub(block, text, count=1)
    else:
        # Insert before research / 研究 section, else before License / 许可
        anchors = [
            "\n---\n\n## Snapshot from research",
            "\n---\n\n## 研究速览",
            "\n---\n\n## License",
            "\n---\n\n## 许可",
        ]
        new = None
        for anchor in anchors:
            if anchor in text:
                new = text.replace(anchor, "\n\n" + block + "\n" + anchor, 1)
                break
        if new is None:
            new = text.rstrip() + "\n\n" + block + "\n"
    if new == text:
        return False
    path.write_text(new, encoding="utf-8")
    return True


def main() -> None:
    rows = collect()
    changed = []
    for path, block in (
        (ROOT / "README.md", stats_block_en(rows)),
        (ROOT / "README.zh-CN.md", stats_block_zh(rows)),
    ):
        if path.exists() and upsert(path, block):
            changed.append(path.name)
    total = sum(r[3] for r in rows)
    summary = ", ".join(f"{en}={n}" for _, en, _, n in rows if n)
    print(f"total={total} ({summary or 'empty'})")
    print("updated:" + (", ".join(changed) if changed else " (no file changes)"))


if __name__ == "__main__":
    main()
