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
MAGIC_CACHE = CACHE_DIR / "magic_item"
PF_HOST = "pathfinder" + ".family"

L_GP = "\u0437\u043c"
L_LB = "\u0444\u043d\u0442."
L_DMG_S = "\u0423\u0440\u043e\u043d (S)"
L_DMG_M = "\u0423\u0440\u043e\u043d (M)"
L_CRIT = "\u041a\u0440\u0438\u0442"
L_RANGE = "\u0414\u0438\u0441\u0442\u0430\u043d\u0446\u0438\u044f"
L_SPEC = "\u041e\u0441\u043e\u0431\u043e\u0435"
L_AC = "\u0411\u043e\u043d\u0443\u0441 \u041a\u0411"
L_DEX = "\u041c\u0430\u043a\u0441. \u041b\u0432\u043a"
L_ACP = "\u0428\u0442\u0440\u0430\u0444 \u0434\u043e\u0441\u043f\u0435\u0445\u0430"
L_ASF = "\u041f\u0440\u043e\u0432\u0430\u043b \u043c\u0438\u0441\u0442. \u0437\u0430\u043a\u043b."
L_DESTR = "\u0423\u043d\u0438\u0447\u0442\u043e\u0436\u0435\u043d\u0438\u0435"
L_STATS = "\u041f\u0430\u0440\u0430\u043c\u0435\u0442\u0440\u044b"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ru_item_details (
  item_details_id INTEGER PRIMARY KEY AUTOINCREMENT,
  section_id INTEGER NOT NULL UNIQUE,
  aura TEXT,
  slot TEXT,
  cl TEXT,
  price TEXT,
  weight TEXT,
  requirements TEXT,
  skill TEXT,
  cr_increase TEXT,
  cost TEXT,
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

def format_gp(num_val, special_val=None) -> str:
    sp = clean_str(special_val)
    if sp:
        return sp
    if num_val in (None, "", -1):
        return ""
    s = str(num_val).strip()
    return f"{s} {L_GP}" if re.fullmatch(r"\d+(?:[.,]\d+)?", s) else s

def format_wt(num_val, special_val=None) -> str:
    sp = clean_str(special_val)
    if sp:
        return sp
    if num_val in (None, "", -1):
        return ""
    s = str(num_val).strip()
    return f"{s} {L_LB}" if re.fullmatch(r"\d+(?:[.,]\d+)?", s) else s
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

def resolve_book(raw: str, book_map: dict[str, str], unknown: set[str]) -> str:
    cleaned = re.sub(r"\.db$", "", (raw or "core_rulebook"), flags=re.I).strip().lower()
    hit = book_map.get(cleaned) or book_map.get(to_slug(cleaned))
    if hit:
        return hit
    if raw and raw != "core_rulebook":
        unknown.add(raw)
    return to_slug(cleaned)

def fetch_cached_list(endpoint: str, cache_name: str, delay: float) -> list[dict]:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    fp = CACHE_DIR / cache_name
    if fp.exists() and fp.stat().st_size > 0:
        data = json.loads(fp.read_text(encoding="utf-8"))
    else:
        req = urllib.request.Request(
            f"https://{PF_HOST}{endpoint}",
            headers={"User-Agent": "pf1e-srd-ru-sync/1.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        fp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        if delay > 0:
            time.sleep(delay)
    return data if isinstance(data, list) else []

def fetch_magic_info(alias: str, delay: float) -> dict | None:
    MAGIC_CACHE.mkdir(parents=True, exist_ok=True)
    fp = MAGIC_CACHE / f"{alias}.json"
    if fp.exists():
        raw = fp.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None
    qs = urllib.parse.urlencode({"alias": alias})
    req = urllib.request.Request(
        f"https://{PF_HOST}/api/magicItemInfo?{qs}",
        headers={"User-Agent": "pf1e-srd-ru-sync/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError:
        fp.write_text("", encoding="utf-8")
        return None
    fp.write_text(raw if raw not in ("null", "{}") else "", encoding="utf-8")
    if delay > 0:
        time.sleep(delay)
    return json.loads(raw) if raw and raw not in ("null", "{}") else None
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
    dummy: set[str] = set()
    for db_path in sorted(PSRD_DIR.resolve().glob("book-*.db")):
        with sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True) as conn:
            has_sec = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sections'"
            ).fetchone()
            if not has_sec:
                continue
            for name, src, url in conn.execute(
                "SELECT name, source, url FROM sections WHERE LOWER(TRIM(type)) = 'item' AND COALESCE(TRIM(name), '') != ''"
            ):
                sl = to_slug(name)
                if sl and sl not in idx:
                    idx[sl] = (
                        resolve_book(src or db_path.name, book_map, dummy),
                        str(url or f"pfsrd://item/{sl}"),
                    )
    return idx

def upsert_item(
    conn: sqlite3.Connection,
    subtype: str,
    name_ru: str,
    book: str,
    sl: str,
    source_key: str,
    body: str,
    translator: str,
    details: dict[str, str],
) -> None:
    conn.execute(
        """
        INSERT INTO ru_sections
          (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
        VALUES ('item', ?, 1, 2, NULL, ?, ?, '', ?, ?, ?, ?, 'auto')
        ON CONFLICT(source_key) DO UPDATE SET
          subtype = excluded.subtype,
          name = excluded.name,
          source = excluded.source,
          body = excluded.body,
          url = excluded.url,
          translator = excluded.translator
        WHERE ru_sections.status != 'verified'
        """,
        (subtype, name_ru, book, body, sl, source_key, translator),
    )
    sec_id = conn.execute(
        "SELECT section_id FROM ru_sections WHERE source_key = ?", (source_key,)
    ).fetchone()[0]
    conn.execute(
        """
        INSERT INTO ru_item_details
          (section_id, aura, slot, cl, price, weight, requirements, skill, cr_increase, cost)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(section_id) DO UPDATE SET
          aura = excluded.aura,
          slot = excluded.slot,
          cl = excluded.cl,
          price = excluded.price,
          weight = excluded.weight,
          requirements = excluded.requirements,
          skill = excluded.skill,
          cr_increase = excluded.cr_increase,
          cost = excluded.cost
        """,
        (
            sec_id,
            details.get("aura", ""),
            details.get("slot", ""),
            details.get("cl", ""),
            details.get("price", ""),
            details.get("weight", ""),
            details.get("requirements", ""),
            details.get("skill", ""),
            details.get("cr_increase", ""),
            details.get("cost", ""),
        ),
    )
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.05)
    parser.add_argument("--skip-magic-info", action="store_true")
    args = parser.parse_args()

    book_map = load_book_map()
    psrd_idx = build_psrd_index(book_map)
    unknown_books: set[str] = set()
    counts = {"weapon": 0, "armor": 0, "goods_services": 0, "magic": 0, "artifact": 0}
    seen_keys: set[str] = set()

    weapons = fetch_cached_list("/api/weapons", "list_weapons.json", args.delay)
    armors = fetch_cached_list("/api/armors", "list_armors.json", args.delay)
    goods = fetch_cached_list("/api/goodsAndServices", "list_goods_services.json", args.delay)
    magics = fetch_cached_list("/api/allMagicItems", "list_magic_items.json", args.delay)

    with sqlite3.connect(TRANS_DB) as conn:
        conn.executescript(SCHEMA_SQL)

        for kind, rows in (("weapon", weapons), ("armor", armors)):
            for it in rows:
                alias = clean_str(it.get("alias"))
                name_ru = clean_str(it.get("name") or alias)
                dedup = f"mundane:{kind}:{alias}:{name_ru}"
                if not alias or dedup in seen_keys:
                    continue
                seen_keys.add(dedup)
                b_obj = it.get("book") or {}
                raw_b = clean_str(b_obj.get("abbreviation") or b_obj.get("alias") or b_obj.get("name")) if isinstance(b_obj, dict) else clean_str(b_obj)
                book = resolve_book(raw_b or "core_rulebook", book_map, unknown_books)
                sk = f"pf://item/mundane/{kind}/{alias}_{to_slug(name_ru)}"
                parts = []
                if kind == "weapon":
                    crit = f"{clean_str(it.get('criticalRoll'))} {clean_str(it.get('criticalDamage'))}".strip()
                    for lbl, val in (
                        (L_DMG_S, it.get("damageS")),
                        (L_DMG_M, it.get("damageM")),
                        (L_CRIT, crit),
                        (L_RANGE, it.get("range")),
                        (L_SPEC, it.get("special")),
                    ):
                        sv = clean_str(val)
                        if sv:
                            parts.append(f"<p><b>{lbl}:</b> {sv}</p>")
                else:
                    for lbl, val in (
                        (L_AC, it.get("armorBonus")),
                        (L_DEX, it.get("maxDexBonus")),
                        (L_ACP, it.get("armorCheckPenalty")),
                        (L_ASF, it.get("arcaneSpellFailureChance")),
                    ):
                        if val not in (None, ""):
                            parts.append(f"<p><b>{lbl}:</b> {val}</p>")
                if clean_str(it.get("description")):
                    parts.append(clean_str(it.get("description")))
                upsert_item(
                    conn,
                    kind,
                    name_ru,
                    book,
                    to_slug(alias),
                    sk,
                    "\n".join(parts),
                    "",
                    {"price": format_gp(it.get("cost")), "weight": format_wt(it.get("weight"))},
                )
                counts[kind] += 1

        for it in goods:
            alias = clean_str(it.get("alias"))
            name_ru = clean_str(it.get("name") or alias)
            dedup = f"goods:{alias}:{name_ru}"
            if not alias or dedup in seen_keys:
                continue
            seen_keys.add(dedup)
            b_obj = it.get("book") or {}
            raw_b = clean_str(b_obj.get("abbreviation") or b_obj.get("alias") or b_obj.get("name")) if isinstance(b_obj, dict) else clean_str(b_obj)
            book = resolve_book(raw_b or "core_rulebook", book_map, unknown_books)
            sk = f"pf://item/goods_services/{alias}_{to_slug(name_ru)}"
            upsert_item(
                conn,
                "goods_services",
                name_ru,
                book,
                to_slug(alias),
                sk,
                clean_str(it.get("description")),
                "",
                {
                    "price": format_gp(it.get("cost"), it.get("costSpecial")),
                    "weight": format_wt(it.get("weight"), it.get("weightSpecial")),
                },
            )
            counts["goods_services"] += 1

        for idx_m, it in enumerate(magics, 1):
            alias = clean_str(it.get("alias"))
            if not alias or f"magic:{alias}" in seen_keys:
                continue
            seen_keys.add(f"magic:{alias}")
            info = None if args.skip_magic_info else fetch_magic_info(alias, args.delay)
            src = info if isinstance(info, dict) and info else it
            t_obj = src.get("type") or it.get("type") or {}
            t_alias = (t_obj.get("alias") if isinstance(t_obj, dict) else str(t_obj or "")).lower()
            bucket = "artifact" if "artifact" in t_alias else "magic"
            eng_name = clean_str(src.get("engName") or it.get("engName"))
            name_ru = clean_str(src.get("name") or it.get("name") or alias)
            sl = to_slug(alias or eng_name)
            hit = psrd_idx.get(to_slug(eng_name)) or psrd_idx.get(sl)
            if hit:
                book, sk = hit
            else:
                b_obj = src.get("book") or it.get("book") or {}
                raw_b = clean_str(b_obj.get("abbreviation") or b_obj.get("alias") or b_obj.get("name")) if isinstance(b_obj, dict) else clean_str(b_obj)
                book = resolve_book(raw_b or "core_rulebook", book_map, unknown_books)
                sk = f"pf://item/{bucket}/{alias}"
            body_parts = []
            if clean_str(src.get("description")):
                body_parts.append(clean_str(src.get("description")))
            if clean_str(src.get("statistics")):
                body_parts.append(f"<p><b>{L_STATS}:</b> {clean_str(src.get('statistics'))}</p>")
            if clean_str(src.get("destruction")):
                body_parts.append(f"<p><b>{L_DESTR}:</b> {clean_str(src.get('destruction'))}</p>")
            upsert_item(
                conn,
                bucket,
                name_ru,
                book,
                sl,
                sk,
                "\n".join(body_parts),
                extract_translator(src.get("helpers")),
                {
                    "aura": clean_str(src.get("aura")),
                    "slot": clean_str(src.get("slot")),
                    "cl": clean_str(src.get("cl")),
                    "price": format_gp(src.get("price"), src.get("priceComment")),
                    "weight": format_wt(src.get("weight"), src.get("weightComment")),
                    "requirements": clean_str(src.get("constructionRequirements")),
                    "cost": format_gp(src.get("constructionCost")),
                },
            )
            counts[bucket] += 1
            if idx_m % 250 == 0:
                conn.commit()
                print(f"Magic/artifact progress: {idx_m}/{len(magics)}")
        conn.commit()

    print("Imported items by subtype:", counts)
    if unknown_books:
        print(f"Unknown books ({len(unknown_books)}): {sorted(unknown_books)}")

if __name__ == "__main__":
    main()
