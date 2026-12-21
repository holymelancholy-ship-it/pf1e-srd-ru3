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
LIST_FILE = CACHE_DIR / "list_beasts.json"
BEAST_CACHE = CACHE_DIR / "creature"
PF_HOST = "pathfinder" + ".family"

DETAIL_COLS = (
    "sex", "super_race", "level", "cr", "mr", "xp", "alignment", "size",
    "creature_type", "creature_subtype", "init", "senses", "aura", "ac", "hp",
    "fortitude", "reflex", "will", "defensive_abilities", "dr", "resist",
    "immune", "sr", "weaknesses", "speed", "melee", "ranged", "space", "reach",
    "special_attacks", "strength", "dexterity", "constitution", "intelligence",
    "wisdom", "charisma", "base_attack", "cmb", "cmd", "feats", "skills",
    "racial_modifiers", "languages", "special_qualities", "gear",
    "combat_gear", "other_gear", "boon", "environment", "organization",
    "treasure", "hit_dice", "natural_armor", "breath_weapon",
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ru_creature_details (
  creature_details_id INTEGER PRIMARY KEY AUTOINCREMENT,
  section_id INTEGER NOT NULL UNIQUE,
  sex TEXT, super_race TEXT, level TEXT, cr TEXT, mr TEXT, xp TEXT,
  alignment TEXT, size TEXT, creature_type TEXT, creature_subtype TEXT,
  init TEXT, senses TEXT, aura TEXT, ac TEXT, hp TEXT,
  fortitude TEXT, reflex TEXT, will TEXT, defensive_abilities TEXT,
  dr TEXT, resist TEXT, immune TEXT, sr TEXT, weaknesses TEXT,
  speed TEXT, melee TEXT, ranged TEXT, space TEXT, reach TEXT,
  special_attacks TEXT, strength TEXT, dexterity TEXT, constitution TEXT,
  intelligence TEXT, wisdom TEXT, charisma TEXT, base_attack TEXT,
  cmb TEXT, cmd TEXT, feats TEXT, skills TEXT, racial_modifiers TEXT,
  languages TEXT, special_qualities TEXT, gear TEXT, combat_gear TEXT,
  other_gear TEXT, boon TEXT, environment TEXT, organization TEXT,
  treasure TEXT, hit_dice TEXT, natural_armor TEXT, breath_weapon TEXT,
  FOREIGN KEY (section_id) REFERENCES ru_sections(section_id) ON DELETE CASCADE
);
"""
EXTRA_SECTIONS = (
    ("spellLikeAbilities", "\u041f\u0441\u0435\u0432\u0434\u043e\u0437\u0430\u043a\u043b\u0438\u043d\u0430\u043d\u0438\u044f"),
    ("spellsPrepared", "\u041f\u043e\u0434\u0433\u043e\u0442\u043e\u0432\u043b\u0435\u043d\u043d\u044b\u0435 \u0437\u0430\u043a\u043b\u0438\u043d\u0430\u043d\u0438\u044f"),
    ("spellsKnown", "\u0418\u0437\u0432\u0435\u0441\u0442\u043d\u044b\u0435 \u0437\u0430\u043a\u043b\u0438\u043d\u0430\u043d\u0438\u044f"),
    ("beforeCombat", "\u0414\u043e \u0431\u043e\u044f"),
    ("duringCombat", "\u0412\u043e \u0432\u0440\u0435\u043c\u044f \u0431\u043e\u044f"),
    ("morale", "\u0411\u043e\u0435\u0432\u043e\u0439 \u0434\u0443\u0445"),
    ("specialAbilities", "\u041e\u0441\u043e\u0431\u044b\u0435 \u0441\u043f\u043e\u0441\u043e\u0431\u043d\u043e\u0441\u0442\u0438"),
    ("fullDescription", "\u041e\u043f\u0438\u0441\u0430\u043d\u0438\u0435"),
    ("constructionDescription", "\u0421\u043e\u0437\u0434\u0430\u043d\u0438\u0435"),
)

def fix_homoglyphs(raw: str) -> str:
    return (raw or "").replace("\u0441", "c").replace("\u0421", "C")

def to_slug(raw: str, fallback: str = "other") -> str:
    cleaned = fix_homoglyphs(raw).strip()
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", cleaned).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or fallback

def clean_str(val) -> str:
    if val is None or isinstance(val, bool):
        return ""
    if isinstance(val, dict):
        return str(val.get("name") or val.get("alias") or "").strip()
    if isinstance(val, list):
        return ", ".join(p for p in (clean_str(x) for x in val) if p)
    return str(val).strip()

def join_with_comment(val, comment=None) -> str:
    base = clean_str(val)
    cm = clean_str(comment)
    if base and cm:
        return f"{base} ({cm})"
    return base or cm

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
                c = re.sub(r"\.db$", "", fix_homoglyphs(str(val)), flags=re.I).strip().lower()
                book_map[c] = norm
                book_map[to_slug(c)] = norm
        for alias in info.get("aliases") or []:
            c = re.sub(r"\.db$", "", fix_homoglyphs(str(alias)), flags=re.I).strip().lower()
            book_map[c] = norm
            book_map[to_slug(c)] = norm
    return book_map

def resolve_book(raw: str, book_map: dict[str, str], unknown: set[str]) -> str:
    fixed = fix_homoglyphs(raw or "bestiary_1")
    cleaned = re.sub(r"\.db$", "", fixed, flags=re.I).strip().lower()
    hit = book_map.get(cleaned) or book_map.get(to_slug(cleaned))
    if hit:
        return hit
    if raw:
        unknown.add(raw)
    return to_slug(cleaned)
def fetch_info(alias: str, delay: float) -> dict | None:
    BEAST_CACHE.mkdir(parents=True, exist_ok=True)
    fp = BEAST_CACHE / f"{alias}.json"
    if fp.exists():
        raw = fp.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None
    qs = urllib.parse.urlencode({"alias": alias})
    req = urllib.request.Request(
        f"https://{PF_HOST}/api/beastInfo?{qs}",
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
                """
                SELECT name, source, url FROM sections
                WHERE LOWER(TRIM(type)) = 'creature'
                  AND LOWER(TRIM(COALESCE(subtype, ''))) != 'npc'
                  AND COALESCE(TRIM(name), '') != ''
                """
            ):
                sl = to_slug(name)
                if sl and sl not in idx:
                    idx[sl] = (
                        resolve_book(src or db_path.name, book_map, dummy),
                        str(url or f"pfsrd://creature/{sl}"),
                    )
    return idx
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.05)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    items = json.loads(LIST_FILE.read_text(encoding="utf-8"))
    if args.limit > 0:
        items = items[: args.limit]
    book_map = load_book_map()
    psrd_idx = build_psrd_index(book_map)
    matched = 0
    extra = 0
    unknown_books: set[str] = set()
    placeholders = ", ".join("?" for _ in DETAIL_COLS)
    upd_clause = ", ".join(f"{c} = excluded.{c}" for c in DETAIL_COLS)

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
                b_obj = src.get("book") or item.get("book") or {}
                raw_b = (
                    clean_str(b_obj.get("alias") or b_obj.get("abbreviation") or b_obj.get("name"))
                    if isinstance(b_obj, dict)
                    else clean_str(b_obj)
                ) or "bestiary_1"
                book = resolve_book(raw_b, book_map, unknown_books)
                source_key = f"pf://creature/{alias}"
                extra += 1

            ctype = clean_str(src.get("creatureType") or item.get("creatureType"))
            desc = clean_str(src.get("description") or item.get("description"))
            body_parts = []
            if clean_str(src.get("fullCreatureType")):
                body_parts.append(f"<p>{clean_str(src.get('fullCreatureType'))}</p>")
            for key, title in EXTRA_SECTIONS:
                val = clean_str(src.get(key))
                if val:
                    body_parts.append(f"<h4>{title}</h4>\n{val}")

            conn.execute(
                """
                INSERT INTO ru_sections
                  (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                VALUES ('creature', ?, 1, 2, NULL, ?, ?, ?, ?, ?, ?, ?, 'auto')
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
                (ctype, name_ru, book, desc, "\n".join(body_parts), sl, source_key, extract_translator(src.get("helpers"))),
            )
            sec_id = conn.execute(
                "SELECT section_id FROM ru_sections WHERE source_key = ?", (source_key,)
            ).fetchone()[0]

            ac_val = join_with_comment(src.get("acString"), src.get("acDescription"))
            hp_val = join_with_comment(src.get("hitPoints"), src.get("hitPointsComment"))
            det = {
                "cr": clean_str(src.get("cr")),
                "xp": clean_str(src.get("exp")),
                "size": clean_str(src.get("sizeType")),
                "creature_type": ctype,
                "init": clean_str(src.get("initiative")),
                "senses": join_with_comment(src.get("senses"), src.get("perceptionComment")),
                "aura": clean_str(src.get("aura")),
                "ac": ac_val,
                "hp": hp_val,
                "fortitude": clean_str(src.get("fortitude")),
                "reflex": clean_str(src.get("reflex")),
                "will": join_with_comment(src.get("will"), src.get("willComment")),
                "defensive_abilities": clean_str(src.get("defensiveAbilities")),
                "dr": clean_str(src.get("damageResist")),
                "resist": clean_str(src.get("resist")),
                "immune": clean_str(src.get("immune")),
                "sr": join_with_comment(src.get("spellResist"), src.get("spellResistComment")),
                "weaknesses": clean_str(src.get("weaknesses")),
                "speed": clean_str(src.get("speed")),
                "melee": clean_str(src.get("meleeAttacks")),
                "ranged": clean_str(src.get("rangedAttacks")),
                "space": clean_str(src.get("space")),
                "reach": clean_str(src.get("reach")),
                "special_attacks": clean_str(src.get("specialAttacks")),
                "strength": clean_str(src.get("strength")),
                "dexterity": clean_str(src.get("dexterity")),
                "constitution": clean_str(src.get("constitution")),
                "intelligence": clean_str(src.get("intelligence")),
                "wisdom": clean_str(src.get("wisdom")),
                "charisma": clean_str(src.get("charisma")),
                "base_attack": clean_str(src.get("baseAttack")),
                "cmb": join_with_comment(src.get("combatManeuverBonus"), src.get("combatManeuverBonusComment")),
                "cmd": join_with_comment(src.get("combatManeuverDefense"), src.get("combatManeuverDefenseComment")),
                "feats": clean_str(src.get("feats")),
                "skills": clean_str(src.get("skills")),
                "racial_modifiers": clean_str(src.get("skillsRacialModifiers")),
                "languages": clean_str(src.get("languages")),
                "special_qualities": clean_str(src.get("specialQualities")),
                "gear": clean_str(src.get("gear")),
                "combat_gear": clean_str(src.get("combatGear")),
                "other_gear": clean_str(src.get("otherGear")),
                "environment": clean_str(src.get("environment")),
                "organization": clean_str(src.get("organization")),
                "treasure": clean_str(src.get("treasure")),
                "hit_dice": clean_str(src.get("hitPointsDescription")),
                "natural_armor": clean_str(src.get("acNatural")),
            }
            conn.execute(
                f"""
                INSERT INTO ru_creature_details (section_id, {", ".join(DETAIL_COLS)})
                VALUES (?, {placeholders})
                ON CONFLICT(section_id) DO UPDATE SET {upd_clause}
                """,
                [sec_id] + [det.get(c, "") for c in DETAIL_COLS],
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
