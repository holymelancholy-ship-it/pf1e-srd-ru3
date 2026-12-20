import json
from pathlib import Path
import re
import sqlite3
import urllib.request

BASE_DIR = Path(__file__).resolve().parent.parent
PSRD_DIR = BASE_DIR / "data" / "psrd"
TRANS_DB = BASE_DIR / "data" / "translations.db"
BOOKS_JSON = BASE_DIR / "data" / "books.json"
CACHE_DIR = BASE_DIR / "data" / "cache" / "pf_api"
LIST_FILE = CACHE_DIR / "list_trap.json"
PF_HOST = "pathfinder" + ".family"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ru_trap_details (
  trap_details_id INTEGER PRIMARY KEY AUTOINCREMENT,
  section_id INTEGER NOT NULL UNIQUE,
  cr TEXT,
  trap_type TEXT,
  perception TEXT,
  disable_device TEXT,
  trigger TEXT,
  reset TEXT,
  effect TEXT,
  duration TEXT,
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
        return str(val.get("name") or val.get("alias") or "").strip()
    if isinstance(val, list):
        return ", ".join(clean_str(x) for x in val if x).strip()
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

def load_list() -> list[dict]:
    if LIST_FILE.exists() and LIST_FILE.stat().st_size > 0:
        return json.loads(LIST_FILE.read_text(encoding="utf-8"))
    req = urllib.request.Request(
        f"https://{PF_HOST}/api/traps",
        headers={"User-Agent": "pf1e-srd-ru-sync/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    LIST_FILE.parent.mkdir(parents=True, exist_ok=True)
    LIST_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data if isinstance(data, list) else []

def build_psrd_index(book_map: dict[str, str]) -> dict[str, tuple[str, str]]:
    idx: dict[str, tuple[str, str]] = {}
    for db_path in sorted(PSRD_DIR.resolve().glob("book-*.db")):
        with sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True) as conn:
            has_sec = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sections'"
            ).fetchone()
            if not has_sec:
                continue
            for name, src, url in conn.execute(
                "SELECT name, source, url FROM sections WHERE LOWER(TRIM(type)) = 'trap' AND COALESCE(TRIM(name), '') != ''"
            ):
                sl = to_slug(name)
                if sl and sl not in idx:
                    idx[sl] = (
                        resolve_book(src or db_path.name, book_map),
                        str(url or f"pfsrd://trap/{sl}"),
                    )
    return idx

def main() -> None:
    items = load_list()
    print("Sample keys:", list(items[0].keys()) if items else [])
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

            hit = psrd_idx.get(to_slug(eng_name)) or psrd_idx.get(sl)
            if hit:
                book, source_key = hit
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
                source_key = f"pf://trap/{alias}"
                extra += 1

            trap_type = clean_str(item.get("type"))
            desc = clean_str(item.get("description"))
            body = clean_str(item.get("fullDescription") or item.get("body"))
            perception = clean_str(item.get("dcPerception") or item.get("perception"))
            disable_dev = clean_str(item.get("dcDisableDevice") or item.get("disableDevice"))

            conn.execute(
                """
                INSERT INTO ru_sections
                  (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                VALUES ('trap', ?, 1, 2, NULL, ?, ?, ?, ?, ?, ?, '', 'auto')
                ON CONFLICT(source_key) DO UPDATE SET
                  subtype = excluded.subtype,
                  name = excluded.name,
                  source = excluded.source,
                  description = excluded.description,
                  body = excluded.body,
                  url = excluded.url
                WHERE ru_sections.status != 'verified'
                """,
                (trap_type, name_ru, book, desc, body, sl, source_key),
            )
            sec_id = conn.execute(
                "SELECT section_id FROM ru_sections WHERE source_key = ?",
                (source_key,),
            ).fetchone()[0]

            conn.execute(
                """
                INSERT INTO ru_trap_details
                  (section_id, cr, trap_type, perception, disable_device, trigger, reset, effect, duration)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(section_id) DO UPDATE SET
                  cr = excluded.cr,
                  trap_type = excluded.trap_type,
                  perception = excluded.perception,
                  disable_device = excluded.disable_device,
                  trigger = excluded.trigger,
                  reset = excluded.reset,
                  effect = excluded.effect,
                  duration = excluded.duration
                """,
                (
                    sec_id,
                    clean_str(item.get("cr")),
                    trap_type,
                    perception,
                    disable_dev,
                    clean_str(item.get("trigger")),
                    clean_str(item.get("reset")),
                    clean_str(item.get("effect")),
                    clean_str(item.get("duration")),
                ),
            )
        conn.commit()

    print(f"Total traps: {len(items)}")
    print(f"Matched to PSRD: {matched}, extra (pf://trap/...): {extra}")
    if unknown_books:
        print(f"Unknown books ({len(unknown_books)}): {sorted(unknown_books)}")

if __name__ == "__main__":
    main()
