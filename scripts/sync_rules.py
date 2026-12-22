from html.parser import HTMLParser
from pathlib import Path
import re
import sqlite3
import time
import urllib.request

BASE_DIR = Path(__file__).resolve().parent.parent
TRANS_DB = BASE_DIR / "data" / "translations.db"
CACHE_DIR = BASE_DIR / "data" / "cache" / "pf_api" / "rules"
PF_HOST = "pathfinder" + ".family"

RULE_PAGES = (
    ("/bestiary/eidolon", "advanced_players_guide"),
    ("/bestiary/familiar", "core_rulebook"),
    ("/bestiary/phantom", "occult_adventures"),
    ("/bestiary/unchainedEidolon", "pathfinder_unchained"),
    ("/environment/specialArea/irrisen", "irrisen_land_of_eternal_winter"),
    ("/magicItems/runeforgedWeapon", "rise_of_the_runelords"),
    ("/magicItems/specificCursedItems", "core_rulebook"),
    ("/magicItems/tattooMagic", "inner_sea_magic"),
    ("/ability", "core_rulebook"),
    ("/actionsInCombat", "core_rulebook"),
    ("/alignment", "core_rulebook"),
    ("/armors/description", "core_rulebook"),
    ("/bestiary/animalCompanion/description", "core_rulebook"),
    ("/bestiary/appendix/acquiredTemplate", "bestiary"),
    ("/bestiary/appendix/addingRacialHitDice", "bestiary"),
    ("/bestiary/appendix/creatureTypes", "bestiary"),
    ("/bestiary/appendix/encounterTables", "bestiary"),
    ("/bestiary/appendix/inheritedTemplate", "bestiary"),
    ("/bestiary/appendix/monsterCreation", "bestiary"),
    ("/bestiary/appendix/monsterRoles", "bestiary"),
    ("/bestiary/appendix/monstersAsPCs", "bestiary"),
    ("/bestiary/appendix/simpleTemplate", "bestiary"),
    ("/bestiary/appendix/universalMonsterRules", "bestiary"),
    ("/bestiary/description", "bestiary"),
    ("/bigAndLittleCreatures", "core_rulebook"),
    ("/buildingAdventure", "core_rulebook"),
    ("/campaignTips", "core_rulebook"),
    ("/characterCreate", "core_rulebook"),
    ("/combatModifiers", "core_rulebook"),
    ("/combatStatistics", "core_rulebook"),
    ("/commonDictionary", "core_rulebook"),
    ("/conditions", "core_rulebook"),
    ("/dungeons", "core_rulebook"),
    ("/duringGame", "core_rulebook"),
    ("/endingCampaign", "core_rulebook"),
    ("/environment/hazards", "core_rulebook"),
    ("/environmentalRules", "core_rulebook"),
    ("/exploration", "core_rulebook"),
    ("/gameExample", "core_rulebook"),
    ("/haunts/description", "game_mastery_guide"),
    ("/howCombatWorks", "core_rulebook"),
    ("/injuryAndDeath", "core_rulebook"),
    ("/magicItems/armor", "core_rulebook"),
    ("/magicItems/artifacts", "core_rulebook"),
    ("/magicItems/cursedItems", "core_rulebook"),
    ("/magicItems/damagingMagicItems", "core_rulebook"),
    ("/magicItems/intelligentItems", "core_rulebook"),
    ("/magicItems/magicItemCreation", "core_rulebook"),
    ("/magicItems/magicItemDescriptions", "core_rulebook"),
    ("/magicItems/magicItemsOnTheBody", "core_rulebook"),
    ("/magicItems/potions", "core_rulebook"),
    ("/magicItems/purchasingMagicItems", "core_rulebook"),
    ("/magicItems/rings", "core_rulebook"),
    ("/magicItems/rods", "core_rulebook"),
    ("/magicItems/savingThrowsAgainstMagicItemPowers", "core_rulebook"),
    ("/magicItems/scrolls", "core_rulebook"),
    ("/magicItems/staves", "core_rulebook"),
    ("/magicItems/usingItems", "core_rulebook"),
    ("/magicItems/wands", "core_rulebook"),
    ("/magicItems/weapons", "core_rulebook"),
    ("/magicItems/wondrousItems", "core_rulebook"),
    ("/movement", "core_rulebook"),
    ("/movementAndDistance", "core_rulebook"),
    ("/preparingGame", "core_rulebook"),
    ("/rules/archetype", "advanced_players_guide"),
    ("/rules/characterAdvancement", "core_rulebook"),
    ("/rules/class", "core_rulebook"),
    ("/rules/duels", "ultimate_combat"),
    ("/rules/feat", "core_rulebook"),
    ("/rules/mythic/description", "mythic_adventures"),
    ("/rules/mythic/spells", "mythic_adventures"),
    ("/rules/npc", "core_rulebook"),
    ("/rules/skill", "core_rulebook"),
    ("/rules/spell/arcaneSpells", "core_rulebook"),
    ("/rules/spell/castingSpells", "core_rulebook"),
    ("/rules/spell/description", "core_rulebook"),
    ("/rules/spell/divineSpells", "core_rulebook"),
    ("/rules/spell/schools", "core_rulebook"),
    ("/rules/spell/specialAbilities", "core_rulebook"),
    ("/rules/spell/spellDescriptions", "core_rulebook"),
    ("/rules/trait", "ultimate_campaign"),
    ("/specialAbilities", "core_rulebook"),
    ("/specialAttacks", "core_rulebook"),
    ("/specialInitiativeActions", "core_rulebook"),
    ("/specialMaterials", "core_rulebook"),
    ("/startingCampaign", "core_rulebook"),
    ("/thePlanes", "core_rulebook"),
    ("/traps/description", "core_rulebook"),
    ("/urbanAdventures", "core_rulebook"),
    ("/variantRules/armorAsDamageReduction", "ultimate_combat"),
    ("/variantRules/calledShots", "ultimate_combat"),
    ("/vitalStatistics", "core_rulebook"),
    ("/wealthAndMoney", "core_rulebook"),
    ("/weapons/description", "core_rulebook"),
    ("/weather", "core_rulebook"),
    ("/wilderness", "core_rulebook"),
)


def to_slug(raw: str) -> str:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw.strip("/")).lower()
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def extract_main_div(doc: str, h1_pos: int) -> str:
    open_pos = doc.rfind("<div", 0, h1_pos)
    if open_pos == -1:
        return doc[h1_pos:]
    depth = 0
    for m in re.finditer(r"<div\b|</div>", doc[open_pos:], flags=re.I):
        depth += 1 if m.group(0).lower().startswith("<div") else -1
        if depth == 0:
            return doc[open_pos : open_pos + m.end()]
    return doc[open_pos:]


def fetch_html(route: str) -> str:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    fp = CACHE_DIR / f"{to_slug(route)}.html"
    if fp.exists() and fp.stat().st_size > 0:
        return fp.read_text(encoding="utf-8")
    req = urllib.request.Request(
        f"https://{PF_HOST}{route}",
        headers={"User-Agent": "pf1e-srd-ru-sync/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    fp.write_text(raw, encoding="utf-8")
    time.sleep(0.08)
    return raw


def main() -> None:
    saved = 0
    with sqlite3.connect(TRANS_DB) as conn:
        for route, book in RULE_PAGES:
            try:
                raw_html = fetch_html(route)
            except Exception as ex:
                print(f"SKIP {route}: {ex}")
                continue
            cleaned = re.sub(
                r"<(script|style)\b[^>]*>[\s\S]*?</\1>",
                "",
                raw_html,
                flags=re.I,
            )
            h1_m = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", cleaned, flags=re.I)
            if not h1_m:
                print(f"SKIP (no h1) {route}")
                continue
            h1_lines = [
                re.sub(r"<[^>]+>", "", ln).strip()
                for ln in h1_m.group(1).splitlines()
                if re.sub(r"<[^>]+>", "", ln).strip()
            ]
            title = h1_lines[0] if h1_lines else route
            translator = ""
            for ln in h1_lines[1:]:
                if ":" in ln:
                    translator = ln.split(":", 1)[1].strip()
                    break

            article = extract_main_div(cleaned, h1_m.start())
            article = re.sub(r"<h1[^>]*>[\s\S]*?</h1>", "", article, count=1, flags=re.I).strip()
            slug = to_slug(route)
            sk = f"pf://rules/{slug}"
            conn.execute(
                """
                INSERT INTO ru_sections
                  (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                VALUES ('rules', '', 1, 2, NULL, ?, ?, '', ?, ?, ?, ?, 'auto')
                ON CONFLICT(source_key) DO UPDATE SET
                  name = excluded.name,
                  source = excluded.source,
                  body = excluded.body,
                  url = excluded.url,
                  translator = excluded.translator
                WHERE ru_sections.status != 'verified'
                """,
                (title, book, article, slug, sk, translator),
            )
            saved += 1
        conn.commit()
    print(f"Done: saved {saved}/{len(RULE_PAGES)} Russian rule pages")


if __name__ == "__main__":
    main()
