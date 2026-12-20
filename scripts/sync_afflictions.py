import json
from pathlib import Path
import re
import sqlite3

BASE_DIR = Path(__file__).resolve().parent.parent
PSRD_DIR = BASE_DIR / "data" / "psrd"
TRANS_DB = BASE_DIR / "data" / "translations.db"
BOOKS_JSON = BASE_DIR / "data" / "books.json"
LIST_FILE = BASE_DIR / "data" / "cache" / "pf_api" / "list_api_afflictions.json"

LBL_COST = "\u0421\u0442\u043e\u0438\u043c\u043e\u0441\u0442\u044c"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ru_affliction_details (
  affliction_details_id INTEGER PRIMARY KEY AUTOINCREMENT,
  section_id INTEGER NOT NULL UNIQUE,
  contracted TEXT,
  save TEXT,
  onset TEXT,
  frequency TEXT,
  effect TEXT,
  initial_effect TEXT,
  secondary_effect TEXT,
  cure TEXT,
  FOREIGN KEY (section_id) REFERENCES ru_sections(section_id) ON DELETE CASCADE
);
"""

def to_slug(raw: str, fallback: str = "other") -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", (raw or "").strip()).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or fallback

def clean_str(val) -> str:
    if val is None:
        return ""
    if isinstance(val, dict):
        return str(val.get("alias") or val.get("name") or "").strip()
    if isinstance(val, list):
        return ", ".join(clean_str(x) for x in val if x).strip()
    return str(val).strip()

def label_str(val) -> str:
    if val is None:
        return ""
    if isinstance(val, dict):
        return str(val.get("name") or val.get("alias") or "").strip()
    if isinstance(val, list):
        return ", ".join(label_str(x) for x in val if x).strip()
    return str(val).strip()

def load_book_map() -> dict[str, str]:
    book_map: dict[str, str] = {}
    if not BOOKS_JSON.exists():
        return book_map
    data = json.loads(BOOKS_JSON.read_text(encoding="utf-8"))
    for slug, info in (data.get("books") or {}).items():
        norm = to_slug(slug)
        book_map[slug.lower()] = norm
        book_map[norm] = norm
        for key in ("abbr", "engTitle", "ruTitle", "psrd_db", "db", "file"):
            val = info.get(key)
            if val:
                c = re.sub(r"\.db$", "", str(val), flags=re.I).strip().lower()
                book_map[c] = norm
                book_map[to_slug(c)] = norm
        for alias in info.get("aliases") or []:
            c = re.sub(r"\.db$", "", str(alias), flags=re.I).strip().lower()
            book_map[c] = norm
            book_map[to_slug(c)] = norm
    return book_map

def resolve_book(raw: str, book_map: dict[str, str]) -> str:
    cleaned = re.sub(r"\.db$", "", (raw or "core_rulebook"), flags=re.I).strip().lower()
    return book_map.get(cleaned) or book_map.get(to_slug(cleaned)) or to_slug(cleaned)
def build_psrd_index(book_map: dict[str, str]) -> dict[str, tuple[str, str, str]]:
    idx: dict[str, tuple[str, str, str]] = {}
    for db_path in sorted(PSRD_DIR.resolve().glob("book-*.db")):
        with sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True) as conn:
            has_sec = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sections'"
            ).fetchone()
            if not has_sec:
                continue
            for name, sub, src, url in conn.execute(
                "SELECT name, subtype, source, url FROM sections WHERE LOWER(TRIM(type)) = 'affliction' AND COALESCE(TRIM(name), '') != ''"
            ):
                sl = to_slug(name)
                if sl and sl not in idx:
                    idx[sl] = (
                        resolve_book(src or db_path.name, book_map),
                        clean_str(sub),
                        str(url or f"pfsrd://affliction/{sl}"),
                    )
    return idx

def main() -> None:
    items = json.loads(LIST_FILE.read_text(encoding="utf-8"))
    book_map = load_book_map()
    psrd_idx = build_psrd_index(book_map)
    matched = 0
    extra = 0
    unknown_books: set[str] = set()

    with sqlite3.connect(TRANS_DB) as conn:
        conn.executescript(SCHEMA_SQL)
        for item in items:
            alias = clean_str(item.get("alias"))
            if not alias:
                continue

            eng_name = clean_str(item.get("engName"))
            name_ru = clean_str(item.get("name") or alias)
            sl = to_slug(alias or eng_name)

            psrd_hit = psrd_idx.get(to_slug(eng_name)) or psrd_idx.get(sl)
            if psrd_hit:
                book, psrd_sub, source_key = psrd_hit
                matched += 1
            else:
                book_obj = item.get("book") or {}
                raw_book = (
                    clean_str(book_obj.get("abbreviation") or book_obj.get("name"))
                    if isinstance(book_obj, dict)
                    else clean_str(book_obj)
                ) or "core_rulebook"
                book = resolve_book(raw_book, book_map)
                if raw_book.lower() not in book_map and to_slug(raw_book) not in book_map:
                    unknown_books.add(raw_book)
                psrd_sub = ""
                source_key = f"pf://affliction/{alias}"
                extra += 1

            main_sub = clean_str(item.get("mainType")) or psrd_sub
            sec_labels = label_str(item.get("secondaryTypes"))
            type_desc = label_str(item.get("typeDescription"))
            contracted = "; ".join(v for v in (sec_labels, type_desc) if v)

            body_parts: list[str] = []
            cost_val = label_str(item.get("cost"))
            if cost_val:
                unit = " зм" if re.fullmatch(r"\d[\d\s.,]*", cost_val) else ""
                body_parts.append(f"<p><b>{LBL_COST}:</b> {cost_val}{unit}</p>")
            desc_html = label_str(item.get("description"))
            if desc_html:
                body_parts.append(desc_html)

            conn.execute(
                """
                INSERT INTO ru_sections
                  (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                VALUES ('affliction', ?, 1, 2, NULL, ?, ?, '', ?, ?, ?, '', 'auto')
                ON CONFLICT(source_key) DO UPDATE SET
                  subtype = excluded.subtype,
                  name = excluded.name,
                  source = excluded.source,
                  description = '',
                  body = excluded.body,
                  url = excluded.url
                WHERE ru_sections.status != 'verified'
                """,
                (main_sub, name_ru, book, "\n".join(body_parts), sl, source_key),
            )
            sec_id = conn.execute(
                "SELECT section_id FROM ru_sections WHERE source_key = ?",
                (source_key,),
            ).fetchone()[0]

            conn.execute(
                """
                INSERT INTO ru_affliction_details
                  (section_id, contracted, save, onset, frequency, effect, initial_effect, secondary_effect, cure)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(section_id) DO UPDATE SET
                  contracted = excluded.contracted,
                  save = excluded.save,
                  onset = excluded.onset,
                  frequency = excluded.frequency,
                  effect = excluded.effect,
                  initial_effect = excluded.initial_effect,
                  secondary_effect = excluded.secondary_effect,
                  cure = excluded.cure
                """,
                (
                    sec_id,
                    contracted,
                    label_str(item.get("save")),
                    label_str(item.get("onset")),
                    label_str(item.get("frequency")),
                    label_str(item.get("effect")),
                    label_str(item.get("initialEffect")),
                    label_str(item.get("secondaryEffect")),
                    label_str(item.get("cure")),
                ),
            )
        conn.commit()

    print(f"Total afflictions: {len(items)}")
    print(f"Matched to PSRD: {matched}, extra (pf://affliction/...): {extra}")
    if unknown_books:
        print(f"Unknown books ({len(unknown_books)}): {sorted(unknown_books)}")

if __name__ == "__main__":
    main()
