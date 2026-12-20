import argparse
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sync_pf_family import CACHE_DIR, TRANS_DB, extract_items, http_get_json, render_json_html

SOURCES = (
    ("class", "/api/classes", "/api/classInfo", "pf://class/"),
    ("prestige", "/api/prestigeClasses", "/api/prestigeClassInfo", "pf://prestige/"),
)

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.4)
    args = parser.parse_args()

    with sqlite3.connect(TRANS_DB) as tconn:
        existing_aliases = {
            r[0]
            for r in tconn.execute(
                "SELECT alias FROM translations WHERE entity_type = 'class' AND alias IS NOT NULL"
            ).fetchall()
        }

        added = 0
        for kind, list_ep, info_ep, key_prefix in SOURCES:
            listing = http_get_json(list_ep, None, CACHE_DIR / f"list_all_{kind}.json", args.delay)
            for item in extract_items(listing):
                alias = str(item.get("alias") or "").strip()
                if not alias or alias in existing_aliases:
                    continue

                data = http_get_json(
                    info_ep,
                    {"alias": alias},
                    CACHE_DIR / kind / f"{alias}.json",
                    args.delay,
                )
                if not isinstance(data, dict) or not data.get("name"):
                    print(f"SKIP  [{kind}] {alias}")
                    continue

                name_ru, body_ru = render_json_html(data)
                name_en = str(data.get("engName") or alias).strip()
                book = data.get("book") if isinstance(data.get("book"), dict) else {}
                book_label = str(book.get("abbreviation") or book.get("name") or "pf-family").strip()
                source_key = f"{key_prefix}{alias}"

                tconn.execute(
                    """
                    INSERT INTO translations (source_key, source_book, entity_type, alias, name_en, name_ru, body_ru, status, updated_at)
                    VALUES (?, ?, 'class', ?, ?, ?, ?, 'auto', CURRENT_TIMESTAMP)
                    ON CONFLICT(source_key) DO UPDATE SET
                        source_book = excluded.source_book,
                        alias = excluded.alias,
                        name_en = excluded.name_en,
                        name_ru = excluded.name_ru,
                        body_ru = excluded.body_ru,
                        status = 'auto',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE translations.status != 'verified'
                    """,
                    (source_key, book_label, alias, name_en, name_ru, body_ru),
                )
                existing_aliases.add(alias)
                added += 1
                print(f"ADDED [{kind}] {alias} -> {name_ru} ({book_label})")

    print(f"Всего добавлено отсутствующих в PSRD классов/престижей: {added}")

if __name__ == "__main__":
    main()
    