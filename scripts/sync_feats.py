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
FEAT_CACHE = CACHE_DIR / "feat"
PF_HOST = "pathfinder" + ".family"


def norm_en(text: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", text or "").strip().lower()
    return re.sub(r"[^a-z0-9]+", " ", cleaned).strip()


def compact_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def load_feat_list(delay: float) -> list[dict]:
    list_file = CACHE_DIR / "list_feat.json"
    if list_file.exists() and list_file.stat().st_size > 0:
        return json.loads(list_file.read_text(encoding="utf-8"))
    url = f"https://{PF_HOST}/api/feats"
    req = urllib.request.Request(url, headers={"User-Agent": "pf1e-srd-ru-sync/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    list_file.parent.mkdir(parents=True, exist_ok=True)
    list_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if delay > 0:
        time.sleep(delay)
    return data


def fetch_feat_info(alias: str, delay: float) -> dict | None:
    FEAT_CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = FEAT_CACHE / f"{alias}.json"
    if cache_file.exists():
        raw = cache_file.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None

    url = f"https://{PF_HOST}/api/featInfo?" + urllib.parse.urlencode({"alias": alias})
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


def build_psrd_feat_index() -> tuple[dict[str, dict], dict[str, dict]]:
    by_norm: dict[str, dict] = {}
    by_compact: dict[str, dict] = {}
    for db_path in sorted(PSRD_DIR.glob("book-*.db")):
        with sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT section_id, name, url FROM sections WHERE type = 'feat'"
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
                by_norm.setdefault(norm_en(name), entry)
                by_compact.setdefault(compact_key(name), entry)
    return by_norm, by_compact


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
    return f"<p><b>Помощь с переводом:</b> {text}</p>"


def render_feat_html(data: dict) -> tuple[str, str]:
    name_ru = re.sub(r"\s*\([^)]*\)\s*$", "", str(data.get("name") or "")).strip()
    parts: list[str] = []

    types = data.get("types")
    if isinstance(types, list) and types:
        t_names = ", ".join(
            html.escape(str(t.get("name", ""))) for t in types if t.get("name")
        )
        if t_names:
            parts.append(f"<p><b>Тип:</b> {t_names}</p>")

    intro = str(data.get("fullDescription") or data.get("description") or "").strip()
    if intro:
        parts.append(f"<p>{intro}</p>")

    prereq = str(data.get("prerequisites") or data.get("requirements") or "").strip()
    if prereq:
        parts.append(f"<p><b>Требования:</b> {prereq}</p>")

    for field, label in (
        ("benefit", "Преимущество"),
        ("normal", "Обычно"),
        ("special", "Примечание"),
    ):
        val = str(data.get(field) or "").strip()
        if val:
            parts.append(f"<p><b>{label}:</b> {val}</p>")

    helpers_html = format_helpers(data.get("helpers"))
    if helpers_html:
        parts.append(helpers_html)

    return name_ru, "\n".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.25)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    feats = load_feat_list(args.delay)
    by_norm, by_compact = build_psrd_feat_index()
    matched_count = 0
    extra_count = 0

    with sqlite3.connect(TRANS_DB) as tconn:
        for idx, item in enumerate(feats, start=1):
            if args.limit and idx > args.limit:
                break
            alias = str(item.get("alias") or "").strip()
            if not alias:
                continue
            data = fetch_feat_info(alias, args.delay)
            if not isinstance(data, dict) or not data.get("name"):
                continue

            eng_name = str(data.get("engName") or "").strip()
            match = (
                by_norm.get(norm_en(eng_name))
                or by_compact.get(compact_key(eng_name))
                or by_compact.get(compact_key(alias))
            )

            name_ru, body_ru = render_feat_html(data)
            if match:
                source_key = match["source_key"]
                source_book = match["book"]
                name_en = match["name_en"]
                matched_count += 1
            else:
                book = data.get("book") if isinstance(data.get("book"), dict) else {}
                source_key = f"pf://feat/{alias}"
                source_book = str(book.get("abbreviation") or book.get("name") or "pf-family").strip()
                name_en = eng_name or alias
                extra_count += 1

            tconn.execute(
                """
                INSERT INTO translations (source_key, source_book, entity_type, alias, name_en, name_ru, body_ru, status, updated_at)
                VALUES (?, ?, 'feat', ?, ?, ?, ?, 'auto', CURRENT_TIMESTAMP)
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
                (source_key, source_book, alias, name_en, name_ru, body_ru),
            )

    print(f"Сопоставлено с PSRD-Data: {matched_count}")
    print(f"Добавлено сверх базы (pf://feat/...): {extra_count}")


if __name__ == "__main__":
    main()
