import argparse
import html
import json
from pathlib import Path
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = Path(__file__).resolve().parent.parent
TRANS_DB = BASE_DIR / "data" / "translations.db"
CACHE_DIR = BASE_DIR / "data" / "cache" / "pf_api"
ARCH_CACHE = CACHE_DIR / "class_archetype"
PF_HOST = "pathfinder" + ".family"

INFO_ENDPOINTS = (
    "/api/archetypeInfo",
    "/api/classArchetypeInfo",
)


def to_camel(slug: str) -> str:
    parts = [p for p in re.split(r"[_-]+", (slug or "").strip()) if p]
    if not parts:
        return ""
    return parts[0].lower() + "".join(p[:1].upper() + p[1:] for p in parts[1:])


def extract_translator(helpers) -> str:
    if not isinstance(helpers, list) or not helpers:
        return ""
    mains: list[str] = []
    has_others = False
    for h in helpers:
        if not isinstance(h, dict):
            continue
        if h.get("isMain"):
            name = html.unescape(str(h.get("name") or "").strip())
            if name:
                mains.append(name)
        else:
            has_others = True
    text = ", ".join(mains)
    if has_others:
        text = f"{text} \u0438 \u043a\u043e\u043c\u043f\u0430\u043d\u0438\u044f" if text else "\u0438 \u043a\u043e\u043c\u043f\u0430\u043d\u0438\u044f"
    return text


def fetch_archetype_info(alias: str, delay: float) -> dict | None:
    ARCH_CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = ARCH_CACHE / f"{alias}.json"
    if cache_file.exists():
        raw = cache_file.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None

    qs = urllib.parse.urlencode({"alias": alias})
    for ep in INFO_ENDPOINTS:
        url = f"https://{PF_HOST}{ep}?{qs}"
        req = urllib.request.Request(url, headers={"User-Agent": "pf1e-srd-ru-sync/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("utf-8", errors="replace").strip()
        except urllib.error.HTTPError as err:
            if err.code in (400, 404, 500):
                continue
            raise
        if raw and raw not in ("null", "{}"):
            cache_file.write_text(raw, encoding="utf-8")
            if delay > 0:
                time.sleep(delay)
            return json.loads(raw)

    cache_file.write_text("", encoding="utf-8")
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--all", action="store_true", help="Перезаписать даже заполненные")
    args = parser.parse_args()

    with sqlite3.connect(TRANS_DB) as conn:
        total, empty_before = conn.execute(
            """
            SELECT COUNT(*),
                   SUM(CASE WHEN COALESCE(TRIM(translator), '') = '' THEN 1 ELSE 0 END)
            FROM ru_sections
            WHERE type = 'class_archetype' AND parent_id IS NULL
            """
        ).fetchone()
        print(f"Archetypes total: {total}, empty translator before: {empty_before}")

        t_aliases = {
            sk: (alias or "").strip()
            for sk, alias in conn.execute(
                "SELECT source_key, alias FROM translations WHERE entity_type = 'class_archetype'"
            )
        }

        where_extra = "" if args.all else "AND COALESCE(TRIM(translator), '') = ''"
        targets = conn.execute(
            f"""
            SELECT section_id, source_key, url
            FROM ru_sections
            WHERE type = 'class_archetype' AND parent_id IS NULL {where_extra}
            ORDER BY url
            """
        ).fetchall()

        filled = 0
        no_helpers = 0
        for sec_id, sk, url_slug in targets:
            candidates = list(
                dict.fromkeys(
                    c
                    for c in (
                        t_aliases.get(sk, ""),
                        to_camel(url_slug or ""),
                        (url_slug or "").strip(),
                    )
                    if c
                )
            )
            data = None
            for cand in candidates:
                data = fetch_archetype_info(cand, args.delay)
                if isinstance(data, dict) and data:
                    break

            tr = extract_translator(data.get("helpers")) if isinstance(data, dict) else ""
            if not tr and isinstance(data, dict):
                tr = str(data.get("translator") or "").strip()

            if not tr:
                no_helpers += 1
                continue

            conn.execute(
                "UPDATE ru_sections SET translator = ? WHERE section_id = ? OR parent_id = ?",
                (tr, sec_id, sec_id),
            )
            conn.execute(
                "UPDATE translations SET translator = ? WHERE source_key = ?",
                (tr, sk),
            )
            filled += 1

        conn.commit()
        empty_after = conn.execute(
            """
            SELECT SUM(CASE WHEN COALESCE(TRIM(translator), '') = '' THEN 1 ELSE 0 END)
            FROM ru_sections
            WHERE type = 'class_archetype' AND parent_id IS NULL
            """
        ).fetchone()[0]

    print(f"Filled now: {filled}, still without translator on site: {no_helpers}")
    print(f"Empty translator after: {empty_after}")


if __name__ == "__main__":
    main()
