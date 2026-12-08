#!/usr/bin/env python3
"""Ingest a GitHub issue or comment into reasons/*.md and refresh stats."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REASONS_DIR = ROOT / "reasons"

CATEGORY_STEMS = {
    "appreciation": "appreciation",
    "赞赏": "appreciation",
    "bookmark": "bookmark",
    "收藏": "bookmark",
    "usage": "usage",
    "在用": "usage",
    "recommendation": "recommendation",
    "推荐": "recommendation",
    "learning": "learning",
    "学习": "learning",
    "fun": "fun",
    "好玩": "fun",
    "other": "other",
    "其他": "other",
}

DEFAULT_TEXT = {
    "appreciation": "thank-you / support the author",
    "bookmark": "save for later",
    "usage": "I use it or it solved a problem",
    "recommendation": "someone or a post pointed me here",
    "learning": "study the code, architecture, or docs",
    "fun": "joke, delight, clever demo",
    "other": "other reason",
}

KEYWORD_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("appreciation", re.compile(r"thank|appreciat|support|赞赏|感谢|支持|like", re.I)),
    ("bookmark", re.compile(r"bookmark|later|save for|收藏|以后|书签", re.I)),
    ("usage", re.compile(r"\buse\b|using|depend|solved|在用|使用|解决", re.I)),
    ("recommendation", re.compile(r"recommend|friend|coworker|hn\b|reddit|推荐|朋友|同事", re.I)),
    ("learning", re.compile(r"learn|study|architecture|docs?|学习|架构|文档", re.I)),
    ("fun", re.compile(r"fun|joke|laugh|delight|好玩|整活|搞笑", re.I)),
]


def section(body: str, heading: str) -> str:
    """Extract a GitHub Issue Form field value by its markdown heading."""
    pattern = rf"###\s*{re.escape(heading)}\s*\n+(.*?)(?=\n###\s|\Z)"
    m = re.search(pattern, body, re.S | re.I)
    if not m:
        return ""
    text = m.group(1).strip()
    if text in {"", "_No response_", "None"}:
        return ""
    return text


def resolve_stem(label: str) -> str | None:
    label = label.strip()
    if not label:
        return None
    # Form options look like: "Bookmark / 收藏 — save for later"
    head = re.split(r"\s*[—–\-|/]\s*", label, maxsplit=1)[0].strip()
    # Also try first English token
    for key, stem in CATEGORY_STEMS.items():
        if label.lower().startswith(key.lower()) or head.lower().startswith(key.lower()):
            return stem
        if key.lower() in head.lower().split():
            return stem
    # Direct stem
    low = head.lower()
    if low in CATEGORY_STEMS:
        return CATEGORY_STEMS[low]
    return None


def classify_free_text(text: str) -> str:
    for stem, pattern in KEYWORD_RULES:
        if pattern.search(text):
            return stem
    return "other"


def parse_issue_form(body: str) -> tuple[str, str, str]:
    """Return (stem, repo, note) from an issue form body."""
    raw_cat = section(body, "Why do you star? / 你为什么点 star？")
    if not raw_cat:
        # Older / English-only heading fallbacks
        for h in ("Category", "Why do you star?", "你为什么点 star？"):
            raw_cat = section(body, h)
            if raw_cat:
                break

    stem = resolve_stem(raw_cat) if raw_cat else None
    repo = section(body, "Repository (optional) / 仓库（可选）") or section(body, "Repository (optional)")
    note = (
        section(body, "Extra note (optional) / 补充说明（可选）")
        or section(body, "Why did you star it?")
        or section(body, "Extra note (optional)")
    )

    if stem is None:
        stem = classify_free_text(f"{raw_cat}\n{note}")
    return stem, repo.strip(), note.strip()


def parse_comment(body: str) -> tuple[str, str, str]:
    """Return (stem, repo, note) from a free-form comment.

    Preferred: `[Bookmark] optional text`
    Else: keyword classification on the whole comment.
    """
    body = body.strip()
    m = re.match(r"^\[\s*([^\]/]+)(?:\s*/\s*[^\]]+)?\s*\]\s*(.*)$", body, re.S)
    if m:
        stem = resolve_stem(m.group(1)) or classify_free_text(m.group(1))
        rest = m.group(2).strip()
        return stem, "", rest

    return classify_free_text(body), "", body


def build_bullet(*, stem: str, repo: str, note: str, author: str, ref: str) -> str:
    text = note or DEFAULT_TEXT.get(stem, "reason")
    text = " ".join(text.split())
    if repo:
        if re.match(r"https?://", repo):
            link = repo
        elif re.match(r"^[\w.-]+/[\w.-]+$", repo):
            link = f"https://github.com/{repo}"
        else:
            link = repo
        core = f"I starred [{repo.split('/')[-1] if '/' in repo else repo}]({link}) — {text}"
    else:
        core = text
    who = f"@{author}" if author and author != "ghost" else "anonymous"
    return f"- {core} — {who} ({ref})"


def append_reason(stem: str, bullet: str) -> Path:
    path = REASONS_DIR / f"{stem}.md"
    if not path.exists():
        raise SystemExit(f"unknown category file: {path}")
    existing = path.read_text(encoding="utf-8")
    # Deduplicate exact bullet or same issue/comment ref
    ref_m = re.search(r"\((#[0-9]+(?:-comment-[0-9]+)?)\)$", bullet)
    if ref_m and ref_m.group(1) in existing:
        print(f"skip duplicate ref {ref_m.group(1)}")
        return path
    if not existing.endswith("\n"):
        existing += "\n"
    path.write_text(existing + bullet + "\n", encoding="utf-8")
    print(f"appended → {path.relative_to(ROOT)}")
    return path


def refresh_stats() -> None:
    subprocess.check_call([sys.executable, str(ROOT / "scripts" / "update_stats.py")])


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--body-file", required=True)
    p.add_argument("--author", required=True)
    p.add_argument("--ref", required=True, help="e.g. #12 or #1-comment-34")
    p.add_argument("--mode", choices=("issue", "comment"), default="issue")
    args = p.parse_args()

    body = Path(args.body_file).read_text(encoding="utf-8")
    if args.mode == "issue":
        stem, repo, note = parse_issue_form(body)
    else:
        stem, repo, note = parse_comment(body)

    bullet = build_bullet(stem=stem, repo=repo, note=note, author=args.author, ref=args.ref)
    append_reason(stem, bullet)
    refresh_stats()
    print(f"stem={stem}")
    print(f"bullet={bullet}")


if __name__ == "__main__":
    main()
