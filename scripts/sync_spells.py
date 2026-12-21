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
PSRD_DIR = BASE_DIR / "data" / "psrd"
TRANS_DB = BASE_DIR / "data" / "translations.db"
BOOKS_JSON = BASE_DIR / "data" / "books.json"
CACHE_DIR = BASE_DIR / "data" / "cache" / "pf_api"
SPELL_CACHE = CACHE_DIR / "spell"
PF_HOST = "pathfinder" + ".family"

L_TARGET = "\u0426\u0435\u043b\u044c"
L_AREA = "\u041e\u0431\u043b\u0430\u0441\u0442\u044c"
L_EFFECT = "\u042d\u0444\u0444\u0435\u043a\u0442"
L_RACES = "\u041d\u0430\u0440\u043e\u0434\u044b"
L_GOD = "\u0411\u043e\u0436\u0435\u0441\u0442\u0432\u043e"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ru_spell_details (
  spell_details_id INTEGER PRIMARY KEY AUTOINCREMENT,
  section_id INTEGER NOT NULL UNIQUE,
  school TEXT,
  subschool_text TEXT,
  descriptor_text TEXT,
  level_text TEXT,
  component_text TEXT,
  casting_time TEXT,
  range TEXT,
  duration TEXT,
  saving_throw TEXT,
  spell_resistance TEXT,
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
        return ", ".join(p for p in (clean_str(x) for x in val) if p)
    return str(val).strip()

def format_levels(val) -> str:
    if not val:
        return ""
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, dict):
        parts = []
        for k, v in val.items():
            name = clean_str(v.get("name") if isinstance(v, dict) else k)
            lvl = v.get("level") if isinstance(v, dict) else v
            if name and lvl not in (None, ""):
                parts.append(f"{name} {lvl}")
        return ", ".join(parts)
    if isinstance(val, list):
        parts = []
        for entry in val:
            if isinstance(entry, dict):
                cls_obj = entry.get("class") or entry.get("cls") or entry
                name = clean_str(cls_obj.get("name") if isinstance(cls_obj, dict) else cls_obj)
                if not name:
                    name = clean_str(entry.get("name") or entry.get("alias"))
                lvl = entry.get("level")
                if lvl is None:
                    lvl = entry.get("circle")
                if name and lvl not in (None, ""):
                    parts.append(f"{name} {lvl}")
                elif name:
                    parts.append(name)
            else:
                txt = clean_str(entry)
                if txt:
                    parts.append(txt)
        return ", ".join(parts)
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
def fetch_json(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "pf1e-srd-ru-sync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as err:
        return err.code, ""

def load_list() -> list[dict]:
    list_file = CACHE_DIR / "list_spell.json"
    data = json.loads(list_file.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return next((v for v in data.values() if isinstance(v, list)), [])
    return []

def fetch_info(alias: str, delay: float) -> dict | None:
    SPELL_CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = SPELL_CACHE / f"{alias}.json"
    if cache_file.exists():
        raw = cache_file.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None
    qs = urllib.parse.urlencode({"alias": alias})
    code, raw = fetch_json(f"https://{PF_HOST}/api/spellInfo?{qs}")
    if code == 200 and raw and raw not in ("null", "{}"):
        cache_file.write_text(raw, encoding="utf-8")
        if delay > 0:
            time.sleep(delay)
        return json.loads(raw)
    cache_file.write_text("", encoding="utf-8")
    return None

def extract_translator(helpers) -> str:
    if not isinstance(helpers, list) or not helpers:
        return ""
    mains = [
        html.unescape(clean_str(h.get("name")))
        for h in helpers
        if isinstance(h, dict) and h.get("isMain")
    ]
    mains = [m for m in mains if m]
    has_others = any(isinstance(h, dict) and not h.get("isMain") for h in helpers)
    text = ", ".join(mains)
    if has_others:
        text = f"{text} \u0438 \u043a\u043e\u043c\u043f\u0430\u043d\u0438\u044f" if text else "\u0438 \u043a\u043e\u043c\u043f\u0430\u043d\u0438\u044f"
    return text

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
                "SELECT name, source, url FROM sections WHERE LOWER(TRIM(type)) = 'spell' AND COALESCE(TRIM(name), '') != ''"
            ):
                sl = to_slug(name)
                if sl and sl not in idx:
                    idx[sl] = (
                        resolve_book(src or db_path.name, book_map),
                        str(url or f"pfsrd://spell/{sl}"),
                    )
    return idx

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.05)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    items = load_list()
    if args.limit > 0:
        items = items[: args.limit]
    book_map = load_book_map()
    psrd_idx = build_psrd_index(book_map)
    matched = 0
    extra = 0
    unknown_books: set[str] = set()

    with sqlite3.connect(TRANS_DB) as conn:
        conn.executescript(SCHEMA_SQL)
        for i, item in enumerate(items, 1):
            alias = clean_str(item.get("alias"))
            if not alias:
                continue
            info = fetch_info(alias, args.delay)
            src = info if isinstance(info, dict) and info else item
            eng_name = clean_str(src.get("engName") or item.get("engName"))
            name_ru = clean_str(src.get("name") or item.get("name") or alias)
            sl = to_slug(alias or eng_name)

            hit = psrd_idx.get(to_slug(eng_name)) or psrd_idx.get(sl)
            if hit:
                book, source_key = hit
                matched += 1
            else:
                book_obj = src.get("book") or item.get("book") or {}
                raw_book = (
                    clean_str(book_obj.get("abbreviation") or book_obj.get("name"))
                    if isinstance(book_obj, dict)
                    else clean_str(book_obj)
                ) or "core_rulebook"
                book = resolve_book(raw_book, book_map)
                if raw_book.lower() not in book_map and to_slug(raw_book) not in book_map:
                    unknown_books.add(raw_book)
                source_key = f"pf://spell/{alias}"
                extra += 1

            school = clean_str(src.get("school"))
            subschool = clean_str(src.get("subSchool"))
            descriptors = clean_str(src.get("schools"))
            levels = format_levels(src.get("classes") or item.get("classes"))
            desc = clean_str(src.get("shortDescription") or item.get("shortDescription"))

            body_parts = []
            for lbl, key in (
                (L_TARGET, "target"),
                (L_AREA, "area"),
                (L_EFFECT, "effect"),
                (L_RACES, "races"),
                (L_GOD, "god"),
            ):
                val = clean_str(src.get(key))
                if val:
                    body_parts.append(f"<p><b>{lbl}:</b> {val}</p>")
            main_desc = clean_str(src.get("description"))
            if main_desc:
                body_parts.append(main_desc)
            translator = extract_translator(src.get("helpers"))

            conn.execute(
                """
                INSERT INTO ru_sections
                  (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                VALUES ('spell', ?, 1, 2, NULL, ?, ?, ?, ?, ?, ?, ?, 'auto')
                ON CONFLICT(source_key) DO UPDATE SET
                  subtype = excluded.subtype,
                  name = excluded.name,
                  source = excluded.source,
                  description = excluded.description,
                  body = excluded.body,
                  url = excluded.url,
                  translator = excluded.translator
                WHERE ru_sections.status != 'verified'
                """,
                (school, name_ru, book, desc, "\n".join(body_parts), sl, source_key, translator),
            )
            sec_id = conn.execute(
                "SELECT section_id FROM ru_sections WHERE source_key = ?", (source_key,)
            ).fetchone()[0]

            conn.execute(
                """
                INSERT INTO ru_spell_details
                  (section_id, school, subschool_text, descriptor_text, level_text,
                   component_text, casting_time, range, duration, saving_throw, spell_resistance)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(section_id) DO UPDATE SET
                  school = excluded.school,
                  subschool_text = excluded.subschool_text,
                  descriptor_text = excluded.descriptor_text,
                  level_text = excluded.level_text,
                  component_text = excluded.component_text,
                  casting_time = excluded.casting_time,
                  range = excluded.range,
                  duration = excluded.duration,
                  saving_throw = excluded.saving_throw,
                  spell_resistance = excluded.spell_resistance
                """,
                (
                    sec_id,
                    school,
                    subschool,
                    descriptors,
                    levels,
                    clean_str(src.get("components")),
                    clean_str(src.get("castingTime")),
                    clean_str(src.get("range")),
                    clean_str(src.get("duration")),
                    clean_str(src.get("savingThrow")),
                    clean_str(src.get("spellResistance")),
                ),
            )
            if i % 200 == 0:
                conn.commit()
                print(f"Progress: {i}/{len(items)}")
        conn.commit()

    print(f"Done: total={len(items)}, matched={matched}, extra={extra}")
    if unknown_books:
        print(f"Unknown books ({len(unknown_books)}): {sorted(unknown_books)}")

if __name__ == "__main__":
    main()
