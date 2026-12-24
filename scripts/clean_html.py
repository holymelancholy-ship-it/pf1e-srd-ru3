"""Shared HTML sanitizer for incoming PF1e books and rules."""

from __future__ import annotations

import re
import sqlite3
import sys
from html import escape
from html.parser import HTMLParser
from pathlib import Path

ALLOWED_TAGS = {
    "p", "h2", "h3", "h4", "h5", "h6",
    "ul", "ol", "li",
    "b", "strong", "i", "em", "sup", "sub", "br",
    "a", "span", "div",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td", "caption",
}
VOID_TAGS = {"br"}
DROP_WITH_CONTENT = {"script", "style", "svg", "noscript", "iframe", "form", "button"}
ALLOWED_CLASSES = {
    "indent",
    "textHeader",
    "textSubheader",
    "tableBlock",
    "tableHeader",
    "commonTable",
    "fullPageTable",
    "class-h5-inline",
    "stat-block-2",
    "item-stat-line",
    "item-section-hdr",
    "cr-meta-line",
    "cr-lore",
    "cr-section-hdr",
    "cr-magic-block",
    "fraction",
    "table-responsive",
}

SHELL_RX = re.compile(
    r"^\s*<div\b[^>]*class=[\"'][^\"']*\bcontainer\b[^\"']*[\"'][^>]*>"
    r"\s*<main\b[^>]*>[\s\S]*?"
    r"(?:<img\b[^>]*\b(?:addFavourite|removeFavourite)\b[^>]*>\s*)+",
    re.I,
)
TAIL_RX = re.compile(r"\s*</main>\s*</div>\s*$", re.I)
DIV_TOKEN_RX = re.compile(r"<(/?)div\b[^>]*>", re.I)


def unwrap_single_outer_div(s: str) -> str:
    st = s.strip()
    first = DIV_TOKEN_RX.match(st)
    if not first or first.group(1) == "/":
        return st
    depth = 0
    for m in DIV_TOKEN_RX.finditer(st):
        depth += -1 if m.group(1) == "/" else 1
        if depth == 0:
            if m.end() == len(st):
                return st[first.end():m.start()].strip()
            return st
    return st


class _WhitelistParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self.drop_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in DROP_WITH_CONTENT:
            self.drop_depth += 1
            return
        if self.drop_depth or t not in ALLOWED_TAGS:
            return
        kept: list[str] = []
        for k, v in attrs:
            kl = k.lower()
            val = (v or "").strip()
            if kl == "class" and val:
                good = [c for c in val.split() if c in ALLOWED_CLASSES]
                if good:
                    kept.append(f'class="{" ".join(good)}"')
            elif t == "a" and kl == "href" and val and not val.lower().startswith("javascript:"):
                kept.append(f'href="{escape(val, quote=True)}"')
            elif t in ("td", "th") and kl in ("colspan", "rowspan") and val.isdigit():
                kept.append(f'{kl}="{val}"')
        attr_str = (" " + " ".join(kept)) if kept else ""
        self.out.append(f"<{t}{attr_str}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if not self.drop_depth and t in VOID_TAGS:
            self.out.append(f"<{t}>")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in DROP_WITH_CONTENT:
            if self.drop_depth > 0:
                self.drop_depth -= 1
            return
        if not self.drop_depth and t in ALLOWED_TAGS and t not in VOID_TAGS:
            self.out.append(f"</{t}>")

    def handle_data(self, data: str) -> None:
        if not self.drop_depth:
            self.out.append(data)

    def handle_entityref(self, name: str) -> None:
        if not self.drop_depth:
            self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if not self.drop_depth:
            self.out.append(f"&#{name};")


def clean_html(raw: str) -> str:
    if not raw:
        return ""
    step = TAIL_RX.sub("", SHELL_RX.sub("", raw)).strip()
    step = unwrap_single_outer_div(step)
    parser = _WhitelistParser()
    parser.feed(step)
    parser.close()
    cleaned = "".join(parser.out).strip()
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned


def _db_dry_run(target_type: str) -> None:
    db = Path("data/translations.db")
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
        rows = conn.execute(
            """
            SELECT section_id, COALESCE(body, '')
            FROM ru_sections
            WHERE LOWER(TRIM(COALESCE(type, ''))) = ?
            """,
            (target_type.lower(),),
        ).fetchall()
    changed = 0
    saved_chars = 0
    for _, body in rows:
        after = clean_html(body)
        if after != body.strip():
            changed += 1
            saved_chars += len(body) - len(after)
    print(f"DRY-RUN type={target_type!r}: rows={len(rows)}, would_clean={changed}, delta_chars={saved_chars}")



def _db_apply(target_type: str) -> None:
    import shutil
    from datetime import datetime

    db = Path("data/translations.db")
    bdir = Path("data/backups")
    bdir.mkdir(parents=True, exist_ok=True)
    bak = bdir / f"translations_pre_clean_{target_type.lower()}_{datetime.now():%Y%m%d_%H%M%S}.db"
    shutil.copy2(db, bak)
    print("Backup created:", bak)

    with sqlite3.connect(db) as conn:
        rows = conn.execute(
            """
            SELECT section_id, COALESCE(body, '')
            FROM ru_sections
            WHERE LOWER(TRIM(COALESCE(type, ''))) = ?
            """,
            (target_type.lower(),),
        ).fetchall()
        updated = 0
        saved_chars = 0
        for sid, body in rows:
            after = clean_html(body)
            if after != body.strip():
                conn.execute("UPDATE ru_sections SET body = ? WHERE section_id = ?", (after, sid))
                updated += 1
                saved_chars += len(body) - len(after)
        conn.commit()
    print(f"APPLIED type={target_type!r}: updated={updated}/{len(rows)}, delta_chars={saved_chars}")

if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--db-check":
        _db_dry_run(sys.argv[2] if len(sys.argv) >= 3 else "rules")
    elif len(sys.argv) >= 2 and sys.argv[1] == "--apply":
        _db_apply(sys.argv[2] if len(sys.argv) >= 3 else "rules")
    else:
        print(clean_html(sys.stdin.read()))
