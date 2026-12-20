import html
import json
from pathlib import Path
import re
import sqlite3

BASE_DIR = Path(__file__).resolve().parent.parent
PSRD_DIR = BASE_DIR / "data" / "psrd"
TRANS_DB = BASE_DIR / "data" / "translations.db"
LIST_FILE = BASE_DIR / "data" / "cache" / "pf_api" / "list_animal_companion.json"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ru_sections (
  section_id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT,
  subtype TEXT,
  lft INTEGER,
  rgt INTEGER,
  parent_id INTEGER,
  name TEXT,
  abbrev TEXT,
  source TEXT,
  description TEXT,
  body TEXT,
  image TEXT,
  alt TEXT,
  url TEXT,
  create_index INTEGER,
  source_key TEXT UNIQUE,
  translator TEXT DEFAULT '',
  status TEXT DEFAULT 'auto'
);

CREATE TABLE IF NOT EXISTS ru_animal_companion_details (
  animal_companion_details_id INTEGER PRIMARY KEY AUTOINCREMENT,
  section_id INTEGER NOT NULL UNIQUE,
  ac TEXT,
  attack TEXT,
  cmd TEXT,
  ability_scores TEXT,
  special_abilities TEXT,
  special_qualities TEXT,
  special_attacks TEXT,
  size TEXT,
  speed TEXT,
  bonus_feat TEXT,
  level TEXT,
  FOREIGN KEY (section_id) REFERENCES ru_sections(section_id) ON DELETE CASCADE
);
"""


def norm_en(text: str) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", text or "").strip().lower()
    return re.sub(r"[^a-z0-9]+", " ", cleaned).strip()


def compact_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def clean_str(val) -> str:
    return "" if val is None else str(val).strip()


def build_psrd_index() -> tuple[dict[str, dict], dict[str, dict]]:
    by_norm: dict[str, dict] = {}
    by_compact: dict[str, dict] = {}
    for db_path in sorted(PSRD_DIR.glob("book-*.db")):
        with sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT section_id, name, url
                FROM sections
                WHERE type = 'animal_companion' AND COALESCE(subtype, '') != 'advancement'
                """
            ).fetchall()
            for r in rows:
                name = clean_str(r["name"])
                if not name:
                    continue
                entry = {
                    "book": db_path.name,
                    "source_key": clean_str(r["url"]) or f"{db_path.name}:{r['section_id']}",
                    "name_en": name,
                }
                by_norm.setdefault(norm_en(name), entry)
                by_compact.setdefault(compact_key(name), entry)
    return by_norm, by_compact


def format_abilities(item: dict, prefix: str) -> str:
    labels = (
        ("Strength", "Сил"),
        ("Dexterity", "Лвк"),
        ("Constitution", "Вын"),
        ("Intelligence", "Инт"),
        ("Wisdom", "Мдр"),
        ("Charisma", "Хар"),
    )
    parts: list[str] = []
    for eng, rus in labels:
        raw = item.get(f"{prefix}{eng}")
        if raw is None or str(raw).strip() == "":
            continue
        if prefix == "update" and isinstance(raw, (int, float)) and raw > 0:
            parts.append(f"{rus} +{raw}")
        else:
            parts.append(f"{rus} {raw}")
    return ", ".join(parts)


def join_non_empty(*vals: str) -> str:
    return "; ".join(v for v in vals if v)
def upsert_details(conn: sqlite3.Connection, section_id: int, row: dict) -> None:
    conn.execute(
        """
        INSERT INTO ru_animal_companion_details
          (section_id, ac, attack, cmd, ability_scores, special_abilities,
           special_qualities, special_attacks, size, speed, bonus_feat, level)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(section_id) DO UPDATE SET
          ac = excluded.ac,
          attack = excluded.attack,
          cmd = excluded.cmd,
          ability_scores = excluded.ability_scores,
          special_abilities = excluded.special_abilities,
          special_qualities = excluded.special_qualities,
          special_attacks = excluded.special_attacks,
          size = excluded.size,
          speed = excluded.speed,
          bonus_feat = excluded.bonus_feat,
          level = excluded.level
        """,
        (
            section_id,
            row["ac"],
            row["attack"],
            row["cmd"],
            row["ability_scores"],
            row["special_abilities"],
            row["special_qualities"],
            row["special_attacks"],
            row["size"],
            row["speed"],
            row["bonus_feat"],
            row["level"],
        ),
    )


def main() -> None:
    items = json.loads(LIST_FILE.read_text(encoding="utf-8"))
    by_norm, by_compact = build_psrd_index()
    matched = 0
    extra = 0
    adv_count = 0
    beast_count = 0

    with sqlite3.connect(TRANS_DB) as conn:
        conn.executescript(SCHEMA_SQL)
        for item in items:
            alias = clean_str(item.get("alias"))
            if not alias:
                continue

            raw_type = clean_str(item.get("type")) or "animalCompanion"
            eng_name = clean_str(item.get("engName"))
            name_ru = re.sub(
                r"\s*\([^)]*\)\s*$", "", clean_str(item.get("name")) or alias
            ).strip()
            match = (
                by_norm.get(norm_en(eng_name))
                or by_compact.get(compact_key(eng_name))
                or by_compact.get(compact_key(alias))
            )
            if match:
                source_key = match["source_key"]
                source_book = match["book"]
                matched += 1
            else:
                book = item.get("book") if isinstance(item.get("book"), dict) else {}
                source_key = f"pf://animal_companion/{alias}"
                source_book = (
                    clean_str(book.get("abbreviation") or book.get("name"))
                    or "pf-family"
                )
                extra += 1

            desc = clean_str(item.get("description"))
            body_parts: list[str] = []
            prereq = clean_str(item.get("prerequisites"))
            if prereq:
                body_parts.append(f"<p><b>Требования:</b> {prereq}</p>")
            mastery_desc = clean_str(item.get("masteryDescription"))
            if mastery_desc:
                m_lvl = clean_str(item.get("masteryLevel"))
                head = f"Мастерство ({m_lvl}-й уровень)" if m_lvl else "Мастерство"
                body_parts.append(f"<p><b>{head}:</b> {mastery_desc}</p>")

            beast = item.get("beast")
            if isinstance(beast, dict):
                b_name = clean_str(beast.get("name"))
                b_alias = clean_str(beast.get("alias"))
                if b_name or b_alias:
                    label = html.escape(b_name or b_alias)
                    body_parts.append(
                        f'<p><b>Бестиарий:</b> <span data-beast-alias="{html.escape(b_alias)}">{label}</span></p>'
                    )
                    beast_count += 1

            conn.execute(
                """
                INSERT INTO ru_sections
                  (type, subtype, parent_id, name, source, description, body, url, source_key, translator, status)
                VALUES ('animal_companion', ?, NULL, ?, ?, ?, ?, ?, ?, '', 'auto')
                ON CONFLICT(source_key) DO UPDATE SET
                  subtype = excluded.subtype,
                  name = excluded.name,
                  source = excluded.source,
                  description = excluded.description,
                  body = excluded.body,
                  url = excluded.url
                WHERE ru_sections.status != 'verified'
                """,
                (
                    f"base:{raw_type}",
                    name_ru,
                    source_book,
                    desc,
                    "\n".join(body_parts),
                    alias,
                    source_key,
                ),
            )
            base_id = conn.execute(
                "SELECT section_id FROM ru_sections WHERE source_key = ?",
                (source_key,),
            ).fetchone()[0]

            start_extra = join_non_empty(
                f"Навыки: {clean_str(item.get('startRacialSkillModifiers'))}"
                if clean_str(item.get("startRacialSkillModifiers"))
                else "",
                f"Языки: {clean_str(item.get('startLanguages'))}"
                if clean_str(item.get("startLanguages"))
                else "",
            )
            upsert_details(
                conn,
                base_id,
                {
                    "ac": clean_str(item.get("startAc")),
                    "attack": clean_str(item.get("startAttack")),
                    "cmd": clean_str(item.get("startCombatManeuverDefense")),
                    "ability_scores": format_abilities(item, "start"),
                    "special_abilities": start_extra,
                    "special_qualities": clean_str(item.get("startSpecialQualities")),
                    "special_attacks": clean_str(item.get("startSpecialAttacks")),
                    "size": clean_str(item.get("startSize")),
                    "speed": clean_str(item.get("startSpeed")),
                    "bonus_feat": clean_str(item.get("startBonusFeat")),
                    "level": "",
                },
            )

            upd_extra = join_non_empty(
                f"Навыки: {clean_str(item.get('updateRacialSkillModifiers'))}"
                if clean_str(item.get("updateRacialSkillModifiers"))
                else "",
                f"Языки: {clean_str(item.get('updateLanguages'))}"
                if clean_str(item.get("updateLanguages"))
                else "",
            )
            upd_row = {
                "ac": clean_str(item.get("updateAc")),
                "attack": clean_str(item.get("updateAttack")),
                "cmd": clean_str(item.get("updateCombatManeuverDefense")),
                "ability_scores": format_abilities(item, "update"),
                "special_abilities": upd_extra,
                "special_qualities": clean_str(item.get("updateSpecialQualities")),
                "special_attacks": clean_str(item.get("updateSpecialAttacks")),
                "size": clean_str(item.get("updateSize")),
                "speed": clean_str(item.get("updateSpeed")),
                "bonus_feat": clean_str(item.get("updateBonusFeat")),
                "level": clean_str(item.get("updateLevel")),
            }
            if any(v for k, v in upd_row.items() if k != "level"):
                adv_key = f"{source_key}#advancement"
                conn.execute(
                    """
                    INSERT INTO ru_sections
                      (type, subtype, parent_id, name, source, description, body, url, source_key, translator, status)
                    VALUES ('animal_companion', 'advancement', ?, ?, ?, '', '', ?, ?, '', 'auto')
                    ON CONFLICT(source_key) DO UPDATE SET
                      parent_id = excluded.parent_id,
                      name = excluded.name,
                      source = excluded.source,
                      url = excluded.url
                    WHERE ru_sections.status != 'verified'
                    """,
                    (base_id, name_ru, source_book, alias, adv_key),
                )
                adv_id = conn.execute(
                    "SELECT section_id FROM ru_sections WHERE source_key = ?",
                    (adv_key,),
                ).fetchone()[0]
                upsert_details(conn, adv_id, upd_row)
                adv_count += 1

    print(f"Всего в списке: {len(items)}")
    print(f"Сопоставлено с PSRD-Data: {matched}")
    print(f"Добавлено сверх базы (pf://animal_companion/...): {extra}")
    print(f"Ссылок на бестиарий (beast): {beast_count}")
    print(f"Дочерних строк улучшения (advancement): {adv_count}")


if __name__ == "__main__":
    main()
