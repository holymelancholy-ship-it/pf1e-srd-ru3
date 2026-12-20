import json
import os
import re
import sqlite3
from pathlib import Path

DRY_RUN = True
ONLY_VERIFIED = False

SRC_ROOT = Path(r"C:\Soft\Git\pf1e-srd-ru4")
DST_ROOT = Path(r"C:\Soft\Git\pf1e-srd-ru3\src\content")
TRANSLATIONS_DB = SRC_ROOT / "data" / "translations.db"
BOOKS_JSON = SRC_ROOT / "data" / "books.json"

ENTITY_TO_CATEGORY = {
    "class": "class",
    "prestige": "prestige",
    "npc": "npc",
    "feat": "feat",
    "race": "racial_trait",
    "skill": "skill",
    "class_archetype": "class_archetype",
}


def win_long(path: Path) -> str:
    raw = os.path.abspath(str(path))
    if os.name == "nt" and not raw.startswith("\\\\?\\"):
        return "\\\\?\\" + raw
    return raw


def to_slug(text: str, fallback: str = "entry") -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", (text or "").strip()).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or fallback


def load_book_slug_map() -> dict[str, str]:
    if not BOOKS_JSON.exists():
        return {}
    data = json.loads(BOOKS_JSON.read_text(encoding="utf-8"))
    mapping: dict[str, str] = {}
    for slug, info in (data.get("books") or {}).items():
        norm = to_slug(slug)
        mapping[slug.lower()] = norm
        mapping[norm] = norm
        for key in ("abbr", "engTitle", "ruTitle"):
            val = info.get(key)
            if val:
                mapping[str(val).strip().lower()] = norm
        for alias in info.get("aliases") or []:
            mapping[str(alias).strip().lower()] = norm
    return mapping


def read_json(path: Path) -> dict:
    lp = win_long(path)
    if not os.path.exists(lp):
        return {}
    with open(lp, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, payload: dict) -> None:
    lp = win_long(path)
    os.makedirs(os.path.dirname(lp), exist_ok=True)
    with open(lp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main() -> None:
    book_map = load_book_slug_map()
    conn = sqlite3.connect(TRANSLATIONS_DB)
    conn.row_factory = sqlite3.Row
    sql = """
        SELECT source_key, source_book, entity_type, alias, name_en, name_ru, body_ru, status
        FROM translations
    """
    if ONLY_VERIFIED:
        sql += " WHERE status = 'verified'"

    rows = conn.execute(sql).fetchall()
    conn.close()

    updated = 0
    created = 0
    skipped = 0

    for row in rows:
        category = ENTITY_TO_CATEGORY.get(row["entity_type"])
        if not category:
            skipped += 1
            continue

        raw_book = (row["source_book"] or "other").strip().lower()
        book_slug = book_map.get(raw_book, to_slug(raw_book, "other"))
        slug = to_slug(row["alias"] or row["name_en"] or row["source_key"])

        ru_path = DST_ROOT / "RU" / book_slug / category / f"{slug}.json"
        existed = os.path.exists(win_long(ru_path))
        payload = read_json(ru_path)

        if row["name_ru"]:
            payload["name"] = row["name_ru"]
        if row["name_en"]:
            payload["engName"] = row["name_en"]
            payload["eng_name"] = row["name_en"]
        if row["body_ru"]:
            payload["body"] = row["body_ru"]
        payload.setdefault("type", category)
        payload.setdefault("source", row["source_book"] or book_slug)

        if not DRY_RUN:
            write_json(ru_path, payload)

        if existed:
            updated += 1
        else:
            created += 1

    mode = "DRY_RUN" if DRY_RUN else "WRITE"
    print(f"[{mode}] updated={updated}, created={created}, skipped={skipped}")


if __name__ == "__main__":
    main()
