import json
from pathlib import Path
import re
import sqlite3

BASE_DIR = Path(__file__).resolve().parent.parent
PSRD_DIR = BASE_DIR / "data" / "psrd"
TRANS_DB = BASE_DIR / "data" / "translations.db"
BOOKS_JSON = BASE_DIR / "data" / "books.json"
LIST_FILE = BASE_DIR / "data" / "cache" / "pf_api" / "list_trait.json"

def to_slug(raw: str, fallback: str = "other") -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", (raw or "").strip()).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or fallback

def clean_str(val) -> str:
    return "" if val is None else str(val).strip()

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
    cleaned = re.sub(r"\.db$", "", (raw or "other"), flags=re.I).strip().lower()
    return book_map.get(cleaned) or book_map.get(to_slug(cleaned)) or to_slug(cleaned)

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
                "SELECT name, source, url FROM sections WHERE LOWER(TRIM(type)) = 'trait' AND COALESCE(TRIM(name), '') != ''"
            ):
                sl = to_slug(name)
                if sl and sl not in idx:
                    idx[sl] = (
                        resolve_book(src or db_path.name, book_map),
                        str(url or f"pfsrd://trait/{sl}"),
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
        for item in items:
            alias = clean_str(item.get("alias"))
            if not alias:
                continue

            eng_name = clean_str(item.get("engName"))
            name_ru = re.sub(
                r"\s*\([^)]*\)\s*$", "", clean_str(item.get("name")) or alias
            ).strip()
            sl = to_slug(alias or eng_name)

            psrd_hit = psrd_idx.get(to_slug(eng_name)) or psrd_idx.get(sl)
            if psrd_hit:
                book, source_key = psrd_hit
                matched += 1
            else:
                book_obj = item.get("book") or {}
                raw_book = (
                    clean_str(book_obj.get("abbreviation") or book_obj.get("name"))
                    if isinstance(book_obj, dict)
                    else clean_str(book_obj)
                ) or "other"
                book = resolve_book(raw_book, book_map)
                if raw_book.lower() not in book_map and to_slug(raw_book) not in book_map:
                    unknown_books.add(raw_book)
                source_key = f"pf://trait/{alias}"
                extra += 1

            subtype = clean_str(item.get("type"))
            benefit = clean_str(item.get("benefit"))
            prereq = clean_str(item.get("prerequisites"))

            body_parts: list[str] = []
            if prereq:
                body_parts.append(f"<p><b>\u0422\u0440\u0435\u0431\u043e\u0432\u0430\u043d\u0438\u044f:</b> {prereq}</p>")
            if benefit:
                body_parts.append(f"<p>{benefit}</p>")

            conn.execute(
                """
                INSERT INTO ru_sections
                  (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                VALUES ('trait', ?, 1, 2, NULL, ?, ?, ?, ?, ?, ?, '', 'auto')
                ON CONFLICT(source_key) DO UPDATE SET
                  subtype = excluded.subtype,
                  name = excluded.name,
                  source = excluded.source,
                  description = excluded.description,
                  body = excluded.body,
                  url = excluded.url
                WHERE ru_sections.status != 'verified'
                """,
                (subtype, name_ru, book, benefit, "\n".join(body_parts), sl, source_key),
            )
        conn.commit()

    print(f"Total traits: {len(items)}")
    print(f"Matched to PSRD: {matched}, extra (pf://trait/...): {extra}")
    if unknown_books:
        print(f"Unknown books ({len(unknown_books)}): {sorted(unknown_books)}")

if __name__ == "__main__":
    main()
