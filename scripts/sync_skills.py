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
SKILL_CACHE = CACHE_DIR / "skill"
PF_HOST = "pathfinder" + ".family"

UNLOCK_RE = re.compile(
    r'\x3ch2\b[^\x3e]*id="skillUnlock"[^\x3e]*\x3e([\s\S]*?)\x3c/h2\x3e([\s\S]*)$',
    re.IGNORECASE,
)
TAG_RE = re.compile(r"\x3c[^\x3e]+\x3e")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ru_skill_attributes (
  skill_attribute_id INTEGER PRIMARY KEY AUTOINCREMENT,
  section_id INTEGER NOT NULL UNIQUE,
  attribute TEXT,
  trained_only INTEGER,
  armor_check_penalty INTEGER,
  FOREIGN KEY (section_id) REFERENCES ru_sections(section_id) ON DELETE CASCADE
);
"""


def to_slug(raw: str, fallback: str = "other") -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", (raw or "").strip()).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or fallback


def clean_str(val) -> str:
    return "" if val is None else str(val).strip()


def to_flag(val) -> int:
    if isinstance(val, bool):
        return 1 if val else 0
    s = clean_str(val).lower()
    return 1 if s in ("1", "true", "yes", "da", "\u0434\u0430") else 0


def fetch_json(url: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "pf1e-srd-ru-sync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace").strip()
    except urllib.error.HTTPError as err:
        return err.code, ""


def load_list(delay: float) -> list[dict]:
    list_file = CACHE_DIR / "list_skill.json"
    if list_file.exists() and list_file.stat().st_size > 0:
        data = json.loads(list_file.read_text(encoding="utf-8"))
    else:
        code, raw = fetch_json(f"https://{PF_HOST}/api/skills")
        if code != 200 or not raw:
            raise RuntimeError(f"/api/skills returned status={code}")
        data = json.loads(raw)
        list_file.parent.mkdir(parents=True, exist_ok=True)
        list_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        if delay > 0:
            time.sleep(delay)

    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("skillsWithClasses", "skills", "items"):
            val = data.get(key)
            if isinstance(val, list):
                return val
    raise RuntimeError("Unexpected /api/skills payload shape")


def fetch_info(alias: str, delay: float) -> dict | None:
    SKILL_CACHE.mkdir(parents=True, exist_ok=True)
    cache_file = SKILL_CACHE / f"{alias}.json"
    if cache_file.exists():
        raw = cache_file.read_text(encoding="utf-8").strip()
        return json.loads(raw) if raw else None
    qs = urllib.parse.urlencode({"alias": alias})
    code, raw = fetch_json(f"https://{PF_HOST}/api/skillInfo?{qs}")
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
    mains: list[str] = []
    has_others = False
    for h in helpers:
        if not isinstance(h, dict):
            continue
        if h.get("isMain"):
            name = html.unescape(clean_str(h.get("name")))
            if name:
                mains.append(name)
        else:
            has_others = True
    text = ", ".join(mains)
    if has_others:
        text = f"{text} \u0438 \u043a\u043e\u043c\u043f\u0430\u043d\u0438\u044f" if text else "\u0438 \u043a\u043e\u043c\u043f\u0430\u043d\u0438\u044f"
    return text


def build_psrd_index() -> dict[str, tuple[str, int | None, int | None]]:
    idx: dict[str, tuple[str, int | None, int | None]] = {}
    for db_path in sorted(PSRD_DIR.resolve().glob("book-*.db")):
        with sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True) as conn:
            has_sec = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sections'"
            ).fetchone()
            if not has_sec:
                continue
            has_sa = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='skill_attributes'"
            ).fetchone()
            sql = (
                """
                SELECT s.name, s.url, a.trained_only, a.armor_check_penalty
                FROM sections s
                LEFT JOIN skill_attributes a ON a.section_id = s.section_id
                WHERE LOWER(TRIM(s.type)) = 'skill' AND COALESCE(TRIM(s.name), '') != ''
                """
                if has_sa
                else """
                SELECT name, url, NULL, NULL
                FROM sections
                WHERE LOWER(TRIM(type)) = 'skill' AND COALESCE(TRIM(name), '') != ''
                """
            )
            for name, url, trained, acp in conn.execute(sql):
                sl = to_slug(name)
                if sl and sl not in idx:
                    idx[sl] = (str(url or f"pfsrd://skill/{sl}"), trained, acp)
    return idx


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.2)
    args = parser.parse_args()

    items = load_list(args.delay)
    psrd_idx = build_psrd_index()
    matched = 0
    extra = 0
    unlocks = 0

    with sqlite3.connect(TRANS_DB) as conn:
        conn.executescript(SCHEMA_SQL)
        for item in items:
            alias = clean_str(item.get("alias"))
            if not alias:
                continue
            info = fetch_info(alias, args.delay)
            if not isinstance(info, dict):
                continue

            name_ru = clean_str(item.get("name") or info.get("name") or alias)
            sl = to_slug(alias)
            hit = psrd_idx.get(sl)
            if hit:
                source_key, psrd_trained, psrd_acp = hit
                matched += 1
            else:
                source_key = f"pf://skill/{alias}"
                psrd_trained, psrd_acp = 0, 0
                extra += 1

            desc = clean_str(info.get("description"))
            full_html = clean_str(info.get("fullDescription"))
            um = UNLOCK_RE.search(full_html)
            if um:
                main_body = full_html[: um.start()].strip()
                unlock_title = re.sub(r"\s+", " ", TAG_RE.sub(" ", um.group(1))).strip()
                unlock_body = um.group(2).strip()
            else:
                main_body = full_html
                unlock_title = ""
                unlock_body = ""

            rgt = 4 if unlock_body else 2
            translator = extract_translator(info.get("helpers"))

            conn.execute(
                """
                INSERT INTO ru_sections
                  (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                VALUES ('skill', '', 1, ?, NULL, ?, 'core_rulebook', ?, ?, ?, ?, ?, 'auto')
                ON CONFLICT(source_key) DO UPDATE SET
                  rgt = excluded.rgt,
                  name = excluded.name,
                  source = excluded.source,
                  description = excluded.description,
                  body = excluded.body,
                  url = excluded.url,
                  translator = excluded.translator
                WHERE ru_sections.status != 'verified'
                """,
                (rgt, name_ru, desc, main_body, sl, source_key, translator),
            )
            sec_id = conn.execute(
                "SELECT section_id FROM ru_sections WHERE source_key = ?",
                (source_key,),
            ).fetchone()[0]

            ability = info.get("ability") if isinstance(info.get("ability"), dict) else {}
            attr = clean_str(ability.get("alias") or ability.get("name"))
            acp = (
                to_flag(ability.get("isSkillArmorPenalty"))
                if "isSkillArmorPenalty" in ability
                else (psrd_acp or 0)
            )
            trained = (
                to_flag(info.get("isTrainedOnly"))
                if "isTrainedOnly" in info
                else (psrd_trained or 0)
            )

            conn.execute(
                """
                INSERT INTO ru_skill_attributes
                  (section_id, attribute, trained_only, armor_check_penalty)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(section_id) DO UPDATE SET
                  attribute = excluded.attribute,
                  trained_only = excluded.trained_only,
                  armor_check_penalty = excluded.armor_check_penalty
                """,
                (sec_id, attr, trained, acp),
            )

            conn.execute(
                "DELETE FROM ru_sections WHERE parent_id = ? AND subtype = 'skill_unlock'",
                (sec_id,),
            )
            if unlock_body:
                conn.execute(
                    """
                    INSERT INTO ru_sections
                      (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                    VALUES ('section', 'skill_unlock', 2, 3, ?, ?, 'core_rulebook', '', ?, ?, ?, ?, 'auto')
                    """,
                    (
                        sec_id,
                        unlock_title,
                        unlock_body,
                        f"{sl}_unlock",
                        f"{source_key}#skill_unlock",
                        translator,
                    ),
                )
                unlocks += 1
        conn.commit()

    print(f"Skills in list: {len(items)}")
    print(f"Matched to PSRD: {matched}, extra (pf://skill/...): {extra}")
    print(f"Skill unlock child sections: {unlocks}")


if __name__ == "__main__":
    main()
