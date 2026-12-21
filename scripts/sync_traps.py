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
TRAP_CACHE = CACHE_DIR / "trap"
PF_HOST = "pathfinder" + ".family"

LIST_ENDPOINTS = ("/api/traps", "/api/trap", "/api/trapList")
INFO_ENDPOINTS = ("/api/trapInfo", "/api/trapsInfo")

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

def fetch_json(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "pf1e-srd-ru-sync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as err:
        return err.code, ""
def load_list(delay: float) -> list[dict]:
    list_file = CACHE_DIR / "list_trap.json"
    if list_file.exists() and list_file.stat().st_size > 0:
        data = json.loads(list_file.read_text(encoding="utf-8"))
    else:
        data = None
        for ep in LIST_ENDPOINTS:
            code, raw = fetch_json(f"https://{PF_HOST}{ep}")
            if code == 200 and raw:
                data = json.loads(raw)
                list_file.parent.mkdir(parents=True, exist_ok=True)
                list_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                if delay > 0:
                    time.sleep(delay)
                break
        if data is None:
            raise RuntimeError(f"List endpoint not found among {LIST_ENDPOINTS}")

    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return next((v for v in data.values() if isinstance(v, list)), [])
    return []

def fetch_info(alias: str, delay: float) -> dict | None:
    TRAP_CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = TRAP_CACHE / f"{alias}.json"
    if cache_file.exists():
        raw = cache_file.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None
    qs = urllib.parse.urlencode({"alias": alias})
    for ep in INFO_ENDPOINTS:
        code, raw = fetch_json(f"https://{PF_HOST}{ep}?{qs}")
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
                "SELECT name, subtype, source, url FROM sections WHERE LOWER(TRIM(type)) = 'trap' AND COALESCE(TRIM(name), '') != ''"
            ):
                sl = to_slug(name)
                if sl and sl not in idx:
                    idx[sl] = (
                        resolve_book(src or db_path.name, book_map),
                        clean_str(sub),
                        str(url or f"pfsrd://trap/{sl}"),
                    )
    return idx

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.2)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()

    items = load_list(args.delay)
    print(f"Traps in list: {len(items)}")
    if args.probe and items:
        first = items[0]
        print("Sample item keys:", list(first.keys()))
        alias = clean_str(first.get("alias"))
        info = fetch_info(alias, args.delay) if alias else None
        print("Sample info keys:", list(info.keys()) if isinstance(info, dict) else info)
        return

    book_map = load_book_map()
    psrd_idx = build_psrd_index(book_map)
    matched = 0
    extra = 0

    with sqlite3.connect(TRANS_DB) as conn:
        conn.executescript(SCHEMA_SQL)
        for item in items:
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
                book, psrd_sub, source_key = hit
                matched += 1
            else:
                book_obj = src.get("book") or item.get("book") or {}
                raw_book = (
                    clean_str(book_obj.get("abbreviation") or book_obj.get("name"))
                    if isinstance(book_obj, dict)
                    else clean_str(book_obj)
                ) or "core_rulebook"
                book = resolve_book(raw_book, book_map)
                psrd_sub = ""
                source_key = f"pf://trap/{alias}"
                extra += 1

            trap_type = clean_str(src.get("trapType") or src.get("type") or psrd_sub)
            desc = clean_str(src.get("description") or src.get("shortDescription"))
            body = clean_str(src.get("fullDescription") or src.get("body"))
            translator = extract_translator(src.get("helpers"))

            conn.execute(
                """
                INSERT INTO ru_sections
                  (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                VALUES ('trap', ?, 1, 2, NULL, ?, ?, ?, ?, ?, ?, ?, 'auto')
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
                (trap_type, name_ru, book, desc, body, sl, source_key, translator),
            )
            sec_id = conn.execute(
                "SELECT section_id FROM ru_sections WHERE source_key = ?", (source_key,)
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
                    clean_str(src.get("cr")),
                    trap_type,
                    clean_str(src.get("perception")),
                    clean_str(src.get("disableDevice") or src.get("disable_device")),
                    clean_str(src.get("trigger")),
                    clean_str(src.get("reset")),
                    clean_str(src.get("effect")),
                    clean_str(src.get("duration")),
                ),
            )
        conn.commit()
    print(f"Matched to PSRD: {matched}, extra (pf://trap/...): {extra}")

if __name__ == "__main__":
    main()
