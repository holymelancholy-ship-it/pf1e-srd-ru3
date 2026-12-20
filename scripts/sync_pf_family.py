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
CACHE_DIR = BASE_DIR / "data" / "cache" / "pf_api"
PF_HOST = "pathfinder" + ".family"

ENDPOINTS: dict[str, dict[str, str | None]] = {
    "class": {"list": None, "info": "/api/classInfo"},
    "prestige": {"list": "/api/prestigeClasses", "info": "/api/prestigeClassInfo"},
    "npc": {"list": "/api/npcs", "info": "/api/npcInfo"},
    "class_archetype": {"list": "/api/archetypes", "info": "/api/archetypeInfo"},
    "feat": {"list": "/api/feats", "info": "/api/featInfo"},
    "race": {"list": "/api/races", "info": "/api/raceInfo"},
    "skill": {"list": "/api/skills", "info": "/api/skillInfo"},
}

FIELD_LABELS: dict[str, str] = {
    "fullDescription": "",
    "description": "",
    "shortDescription": "",
    "role": "Роль",
    "alignment": "Мировоззрение",
    "hitDie": "Кость здоровья",
    "startingWealth": "Стартовое богатство",
    "skillRanksPerLevel": "Пункты навыков за уровень",
    "skills": "Классовые навыки",
    "parentClasses": "Родительские классы",
    "tableFeatures": "Таблица развития",
    "tableSpellCount": "Заклинания в день",
    "features": "Классовые особенности",
    "favoredRace": "Предпочитаемые народы",
    "prerequisites": "Требования",
    "requirements": "Требования",
    "benefit": "Преимущество",
    "normal": "Обычно",
    "special": "Примечание",
}

BLOCK_HEADINGS = {
    "Роль",
    "Требования",
    "Таблица развития",
    "Заклинания в день",
    "Классовые особенности",
    "Предпочитаемые народы",
}

def norm_en(text: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", text).strip().lower()
    return re.sub(r"[^a-z0-9]+", " ", cleaned).strip()

def alias_candidates(name_en: str) -> list[str]:
    words = norm_en(name_en).split()
    if not words:
        return []
    camel = words[0] + "".join(w.capitalize() for w in words[1:])
    kebab = "-".join(words)
    snake = "_".join(words)
    return list(dict.fromkeys([camel, kebab, snake]))

def http_get_json(path: str, params: dict[str, str] | None, cache_file: Path, delay: float):
    if cache_file.exists():
        raw = cache_file.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None

    url = f"https://{PF_HOST}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "pf1e-srd-ru-sync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as err:
        if err.code in (400, 404, 500):
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text("", encoding="utf-8")
            return None
        raise

    if not raw or raw in ("null", "{}"):
        return None
    data = json.loads(raw)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if delay > 0:
        time.sleep(delay)
    return data
def extract_items(payload) -> list[dict]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for val in payload.values():
            if isinstance(val, list) and val and isinstance(val[0], dict):
                return val
    return []

def build_alias_index(section: str, delay: float) -> dict[str, str]:
    list_ep = ENDPOINTS[section]["list"]
    if not list_ep:
        return {}
    data = http_get_json(list_ep, None, CACHE_DIR / f"list_{section}.json", delay)
    index: dict[str, str] = {}
    for item in extract_items(data):
        alias = str(item.get("alias") or "").strip()
        if not alias:
            continue
        for key in ("engName", "enName", "englishName", "originalName", "name"):
            val = item.get(key)
            if isinstance(val, str) and val.strip():
                index[norm_en(val)] = alias
                paren = re.search(r"\(([^)]+)\)", val)
                if paren:
                    index[norm_en(paren.group(1))] = alias
    return index

def format_helpers(helpers) -> str:
    if not isinstance(helpers, list) or not helpers:
        return ""
    mains: list[str] = []
    has_others = False
    for h in helpers:
        if not isinstance(h, dict):
            continue
        if h.get("isMain"):
            name = html.escape(str(h.get("name") or "").strip())
            link = str(h.get("alias") or "").strip()
            if name and link:
                mains.append(
                    f'<a href="{html.escape(link)}" target="_blank" rel="noopener">{name}</a>'
                )
            elif name:
                mains.append(name)
        else:
            has_others = True
    if not mains and not has_others:
        return ""
    text = ", ".join(mains)
    if has_others:
        text = f"{text} и компания" if text else "и компания"
    return f"<h3>Помощь с переводом</h3><p>{text}</p>"

def render_json_html(data: dict) -> tuple[str, str]:
    name_ru = str(data.get("name") or data.get("rusName") or "").strip()
    name_ru = re.sub(r"\s*\([^)]*\)\s*$", "", name_ru).strip()
    parts: list[str] = []

    book = data.get("book")
    if isinstance(book, dict) and book.get("name"):
        parts.append(f"<p><b>Источник:</b> {html.escape(str(book['name']))}</p>")

    skip_keys = {"alias", "name", "rusName", "engName", "enName", "book", "helpers"}
    for key, val in data.items():
        if key in skip_keys or val in (None, "", [], {}):
            continue
        label = FIELD_LABELS.get(key, key)
        if key == "hitDie":
            parts.append(f"<p><b>{label}:</b> d{html.escape(str(val))}</p>")
        elif isinstance(val, str):
            if label in BLOCK_HEADINGS:
                parts.append(f"<h3>{html.escape(label)}</h3><div>{val}</div>")
            elif label:
                parts.append(f"<div><b>{html.escape(label)}:</b> {val}</div>")
            else:
                parts.append(f"<div>{val}</div>")
        elif isinstance(val, (int, float, bool)):
            parts.append(f"<p><b>{html.escape(label)}:</b> {html.escape(str(val))}</p>")
        elif isinstance(val, list):
            labels = [
                html.escape(str(x.get("name")))
                for x in val
                if isinstance(x, dict) and x.get("name")
            ]
            if labels:
                parts.append(f"<p><b>{html.escape(label)}:</b> {', '.join(labels)}</p>")

    helpers_html = format_helpers(data.get("helpers"))
    if helpers_html:
        parts.append(helpers_html)

    return name_ru, "\n".join(parts)

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--section", choices=sorted(ENDPOINTS.keys()), default="class")
    parser.add_argument("--book", default="book-cr.db")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--delay", type=float, default=0.5)
    args = parser.parse_args()

    db_type = "class" if args.section in ("prestige", "npc") else args.section
    info_ep = str(ENDPOINTS[args.section]["info"])
    alias_index = build_alias_index(args.section, args.delay)

    books = sorted(PSRD_DIR.glob("book-*.db")) if args.book == "all" else [PSRD_DIR / args.book]
    processed = 0
    with sqlite3.connect(TRANS_DB) as tconn:
        for book_path in books:
            if not book_path.exists():
                continue
            with sqlite3.connect(f"{book_path.as_uri()}?mode=ro", uri=True) as conn:
                conn.row_factory = sqlite3.Row
                rows = conn.execute(
                    "SELECT section_id, name, url FROM sections WHERE type = ? ORDER BY lft",
                    (db_type,),
                ).fetchall()

            for row in rows:
                if args.limit and processed >= args.limit:
                    return
                name_en = (row["name"] or "").strip()
                if not name_en:
                    continue
                processed += 1

                candidates: list[str] = []
                indexed = alias_index.get(norm_en(name_en))
                if indexed:
                    candidates.append(indexed)
                for c in alias_candidates(name_en):
                    if c not in candidates:
                        candidates.append(c)

                found_alias = ""
                found_data = None
                for cand in candidates:
                    res = http_get_json(
                        info_ep,
                        {"alias": cand},
                        CACHE_DIR / args.section / f"{cand}.json",
                        args.delay,
                    )
                    if isinstance(res, dict) and (res.get("name") or res.get("rusName")):
                        found_alias = cand
                        found_data = res
                        break

                if not found_data:
                    print(f"MISS  [{book_path.name}] {name_en} (проверено: {', '.join(candidates)})")
                    continue

                name_ru, body_ru = render_json_html(found_data)
                source_key = str(row["url"] or f"{book_path.name}:{row['section_id']}")
                tconn.execute(
                    """
                    INSERT INTO translations (source_key, source_book, entity_type, alias, name_en, name_ru, body_ru, status, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 'auto', CURRENT_TIMESTAMP)
                    ON CONFLICT(source_key) DO UPDATE SET
                        alias = excluded.alias,
                        name_ru = excluded.name_ru,
                        body_ru = excluded.body_ru,
                        status = 'auto',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE translations.status != 'verified'
                    """,
                    (source_key, book_path.name, db_type, found_alias, name_en, name_ru, body_ru),
                )
                print(f"SAVED [{book_path.name}] {name_en} -> {name_ru} (alias={found_alias})")

if __name__ == "__main__":
    main()
