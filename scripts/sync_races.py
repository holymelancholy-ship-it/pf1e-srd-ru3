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
RACE_CACHE = CACHE_DIR / "race"
PF_HOST = "pathfinder" + ".family"

IRREGULAR_SINGULAR = {
    "dwarves": "dwarf",
    "elves": "elf",
    "halfelves": "halfelf",
    "halforcs": "halforc",
}


def norm_en(text: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", text or "").strip().lower()
    return re.sub(r"[^a-z0-9]+", " ", cleaned).strip()


def compact_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def key_variants(text: str) -> list[str]:
    base = compact_key(text)
    if not base:
        return []
    out = [base]
    if base in IRREGULAR_SINGULAR:
        out.append(IRREGULAR_SINGULAR[base])
    if base.endswith("ves") and len(base) > 4:
        out.append(base[:-3] + "f")
        out.append(base[:-3] + "fe")
    if base.endswith("ies") and len(base) > 4:
        out.append(base[:-3] + "y")
    if base.endswith("s") and len(base) > 3:
        out.append(base[:-1])
    else:
        out.append(base + "s")
    return list(dict.fromkeys(out))


def load_race_list(delay: float) -> list[dict]:
    list_file = CACHE_DIR / "list_race.json"
    if list_file.exists() and list_file.stat().st_size > 0:
        return json.loads(list_file.read_text(encoding="utf-8"))
    url = f"https://{PF_HOST}/api/races"
    req = urllib.request.Request(url, headers={"User-Agent": "pf1e-srd-ru-sync/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    list_file.parent.mkdir(parents=True, exist_ok=True)
    list_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if delay > 0:
        time.sleep(delay)
    return data


def fetch_race_info(alias: str, delay: float) -> dict | None:
    RACE_CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = RACE_CACHE / f"{alias}.json"
    if cache_file.exists():
        raw = cache_file.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None

    url = f"https://{PF_HOST}/api/raceInfo?" + urllib.parse.urlencode({"alias": alias})
    req = urllib.request.Request(url, headers={"User-Agent": "pf1e-srd-ru-sync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as err:
        if err.code in (400, 404, 500):
            cache_file.write_text("", encoding="utf-8")
            return None
        raise

    if not raw or raw in ("null", "{}"):
        cache_file.write_text("", encoding="utf-8")
        return None
    data = json.loads(raw)
    cache_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if delay > 0:
        time.sleep(delay)
    return data


def build_psrd_race_index() -> tuple[dict[str, list[dict]], dict[str, list[dict]]]:
    by_norm: dict[str, list[dict]] = {}
    by_compact: dict[str, list[dict]] = {}
    for db_path in sorted(PSRD_DIR.glob("book-*.db")):
        with sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT section_id, name, url FROM sections WHERE type = 'race'"
            ).fetchall()
            for r in rows:
                name = (r["name"] or "").strip()
                if not name:
                    continue
                entry = {
                    "book": db_path.name,
                    "source_key": str(r["url"] or f"{db_path.name}:{r['section_id']}"),
                    "name_en": name,
                }
                by_norm.setdefault(norm_en(name), []).append(entry)
                for variant in key_variants(name):
                    by_compact.setdefault(variant, []).append(entry)
    return by_norm, by_compact
def wrap_section(section_id: str, inner_html: str) -> str:
    clean = str(inner_html or "").strip()
    return f'<section data-section="{section_id}">{clean}</section>' if clean else ""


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
    return f"<p>{text}</p>"


def format_replaced_traits(replaced) -> str:
    if not isinstance(replaced, list) or not replaced:
        return ""
    labels: list[str] = []
    for item in replaced:
        if isinstance(item, dict):
            t = str(item.get("name") or "").strip()
            if t:
                labels.append(html.escape(t))
        elif str(item).strip():
            labels.append(html.escape(str(item).strip()))
    return f" <i>(заменяет: {', '.join(labels)})</i>" if labels else ""


def render_named_list(items, show_replaced: bool = False) -> str:
    if not isinstance(items, list) or not items:
        return ""
    rows: list[str] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        name = html.escape(str(item.get("name") or "").strip())
        desc = str(item.get("description") or "").strip()
        replaced = format_replaced_traits(item.get("baseRaceTraits")) if show_replaced else ""
        if name or desc:
            head = f"<b>{name}</b>{replaced}" if name else ""
            sep = ": " if head and desc else ""
            rows.append(f"<li>{head}{sep}{desc}</li>")
    return f"<ul>{''.join(rows)}</ul>" if rows else ""


def render_names_inner(names_desc: str, names) -> str:
    out: list[str] = []
    desc = str(names_desc or "").strip()
    male: list[str] = []
    female: list[str] = []
    if isinstance(names, list):
        for entry in names:
            if not isinstance(entry, dict):
                continue
            val = html.escape(str(entry.get("name") or "").strip())
            if not val:
                continue
            if entry.get("isMale"):
                male.append(val)
            else:
                female.append(val)
    if desc:
        out.append(f"<p>{desc}</p>")
    if male:
        out.append(f"<p><b>Мужские имена:</b> {', '.join(male)}</p>")
    if female:
        out.append(f"<p><b>Женские имена:</b> {', '.join(female)}</p>")
    return "\n".join(out)


def render_race_html(item: dict, data: dict) -> tuple[str, str]:
    raw_name = (
        data.get("name")
        or item.get("name")
        or item.get("rusName")
        or item.get("title")
        or item.get("alias")
        or ""
    )
    name_ru = re.sub(r"\s*\([^)]*\)\s*$", "", str(raw_name)).strip()
    desc = str(data.get("description") or "").strip()
    blocks = [
        wrap_section("intro", f"<p>{desc}</p>" if desc else ""),
        wrap_section("physical", f"<p>{str(data.get('physicalDescription') or '').strip()}</p>" if data.get("physicalDescription") else ""),
        wrap_section("society", f"<p>{str(data.get('society') or '').strip()}</p>" if data.get("society") else ""),
        wrap_section("relations", f"<p>{str(data.get('relations') or '').strip()}</p>" if data.get("relations") else ""),
        wrap_section("alignment", f"<p>{str(data.get('alignmentAndReligion') or '').strip()}</p>" if data.get("alignmentAndReligion") else ""),
        wrap_section("adventurers", f"<p>{str(data.get('adventurers') or '').strip()}</p>" if data.get("adventurers") else ""),
        wrap_section("names", render_names_inner(data.get("namesDescription"), data.get("names"))),
        wrap_section("traits", render_named_list(data.get("baseRaceTraits"))),
        wrap_section("alterTraits", render_named_list(data.get("alterRaceTraits"), show_replaced=True)),
        wrap_section("advClasses", render_named_list(data.get("adventurerClass"))),
        wrap_section("favored", render_named_list(data.get("favoredClass"))),
        wrap_section("extra", str(data.get("additionalDescription") or "").strip()),
        wrap_section("helpers", format_helpers(data.get("helpers"))),
    ]
    return name_ru, "\n".join(b for b in blocks if b)


def find_psrd_matches(
    eng_name: str,
    alias: str,
    by_norm: dict[str, list[dict]],
    by_compact: dict[str, list[dict]],
) -> list[dict]:
    found: dict[str, dict] = {}
    for entry in by_norm.get(norm_en(eng_name), []):
        found[entry["source_key"]] = entry
    for variant in key_variants(eng_name) + key_variants(alias):
        for entry in by_compact.get(variant, []):
            found[entry["source_key"]] = entry
    return list(found.values())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.25)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    races = load_race_list(args.delay)
    by_norm, by_compact = build_psrd_race_index()
    matched_count = 0
    extra_count = 0

    with sqlite3.connect(TRANS_DB) as tconn:
        for idx, item in enumerate(races, start=1):
            if args.limit and idx > args.limit:
                break
            alias = str(item.get("alias") or "").strip()
            if not alias:
                continue
            data = fetch_race_info(alias, args.delay)
            if not isinstance(data, dict) or not data:
                continue

            eng_name = str(
                data.get("engName")
                or item.get("engName")
                or item.get("englishName")
                or ""
            ).strip()
            matches = find_psrd_matches(eng_name, alias, by_norm, by_compact)
            name_ru, body_ru = render_race_html(item, data)

            if matches:
                targets = matches
                matched_count += len(matches)
            else:
                book = data.get("book") if isinstance(data.get("book"), dict) else {}
                targets = [
                    {
                        "source_key": f"pf://race/{alias}",
                        "book": str(book.get("abbreviation") or book.get("name") or "pf-family").strip(),
                        "name_en": eng_name or alias,
                    }
                ]
                extra_count += 1

            for target in targets:
                tconn.execute(
                    """
                    INSERT INTO translations (source_key, source_book, entity_type, alias, name_en, name_ru, body_ru, status, updated_at)
                    VALUES (?, ?, 'race', ?, ?, ?, ?, 'auto', CURRENT_TIMESTAMP)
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
                    (target["source_key"], target["book"], alias, target["name_en"], name_ru, body_ru),
                )

    print(f"Сопоставлено с PSRD-Data: {matched_count}")
    print(f"Добавлено сверх базы (pf://race/...): {extra_count}")


if __name__ == "__main__":
    main()
