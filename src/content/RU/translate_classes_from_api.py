import json
import os
import re
import time
import urllib.parse
import urllib.request
from playwright.sync_api import sync_playwright

BASE_URL = "https://pathfinder.family"
TARGET_DIR = "."  # Запускать внутри папки RU
NOT_FOUND_LOG = "not_found_classes.txt"

SECTION_TITLE_MAP = {
    "role": "Роль",
    "alignment": "Мировоззрение",
    "starting wealth": "Начальное богатство",
    "class skills": "Классовые навыки",
    "skill ranks per level": "Пунктов навыков за уровень",
    "class features": "Классовые особенности",
    "weapon and armor proficiency": "Владение оружием и доспехами",
    "ex-barbarians": "Бывшие варвары",
    "ex-clerics": "Бывшие жрецы",
    "ex-druids": "Бывшие друиды",
    "ex-monks": "Бывшие монахи",
    "ex-paladins": "Бывшие паладины",
    "code of conduct": "Кодекс поведения",
    "associates": "Соратники",
}

def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))

def normalize_name(name: str) -> str:
    cleaned = re.sub(r"['’]s\b", "", str(name), flags=re.IGNORECASE)
    return re.sub(r"[^a-z0-9]", "", cleaned.lower())

def extract_translator(helpers) -> str | None:
    if not helpers:
        return None
    if isinstance(helpers, list):
        names = [h.get("name").strip() for h in helpers if isinstance(h, dict) and h.get("name")]
        return ", ".join(names) if names else None
    if isinstance(helpers, str):
        return helpers.strip() or None
    return None

def wrap_p(text: str) -> str:
    t = str(text or "").strip()
    if not t:
        return ""
    return t if t.startswith("<") else f"<p>{t}</p>"

def build_html_progression_table(api_data: dict, ru_class_name: str) -> str:
    """Генерирует HTML-таблицу развития класса из массивов tableFeatures и tableSpellCount."""
    rows = api_data.get("tableFeatures")
    if not isinstance(rows, list) or not rows:
        return ""

    spell_rows = api_data.get("tableSpellCount") if isinstance(api_data.get("tableSpellCount"), list) else []
    spell_by_level = {}
    spell_circles = []

    for sr in spell_rows:
        if not isinstance(sr, dict):
            continue
        lvl = sr.get("level") or sr.get("classLevel")
        if lvl is not None:
            spell_by_level[lvl] = sr
            for k in sr.keys():
                if k not in ("level", "classLevel", "id") and k not in spell_circles:
                    spell_circles.append(k)

    headers = ["Уровень", "БМА", "Стойкость", "Реакция", "Воля", "Особое"]
    for c in spell_circles:
        headers.append(f"{c} круг" if str(c).isdigit() else str(c))

    html = [f"<table><caption>Таблица: {ru_class_name}</caption><thead><tr>"]
    for h in headers:
        html.append(f"<th>{h}</th>")
    html.append("</tr></thead><tbody>")

    for idx, r in enumerate(rows):
        if not isinstance(r, dict):
            continue
        row_cls = "odd" if idx % 2 == 0 else "even"
        lvl = r.get("level") or r.get("classLevel") or (idx + 1)
        bab = r.get("bab") or r.get("baseAttackBonus") or ""
        fort = r.get("fort") or r.get("fortitude") or r.get("fortSave") or ""
        ref = r.get("ref") or r.get("reflex") or r.get("refSave") or ""
        will = r.get("will") or r.get("willSave") or ""

        specials = r.get("features") or r.get("special") or r.get("abilities") or ""
        if isinstance(specials, list):
            spec_names = [s.get("name") if isinstance(s, dict) else str(s) for s in specials]
            specials = ", ".join([s for s in spec_names if s])

        html.append(f'<tr class="{row_cls}">')
        html.append(f"<td>{lvl}</td><td>{bab}</td><td>{fort}</td><td>{ref}</td><td>{will}</td><td>{specials}</td>")

        if spell_circles:
            s_data = spell_by_level.get(lvl, {})
            for c in spell_circles:
                val = s_data.get(c, "—")
                html.append(f"<td>{val if val is not None else '—'}</td>")

        html.append("</tr>")

    html.append("</tbody></table>")
    return "".join(html)

def collect_api_blocks(api_data: dict) -> dict:
    ability_lookup = {}

    def walk_api(node):
        if isinstance(node, dict):
            ru_name = node.get("name")
            eng_name = node.get("engName")
            alias = node.get("alias")
            desc = node.get("description") or node.get("body") or node.get("text")

            if ru_name and isinstance(desc, str) and desc.strip():
                entry = {"name": ru_name.strip(), "body": wrap_p(desc)}
                if eng_name:
                    ability_lookup[normalize_name(eng_name)] = entry
                if alias:
                    ability_lookup[normalize_name(alias)] = entry

            for v in node.values():
                walk_api(v)
        elif isinstance(node, list):
            for item in node:
                walk_api(item)

    walk_api(api_data)
    return ability_lookup

def translate_sections_in_place(sections: list, api_data: dict, ability_lookup: dict, ru_class_name: str) -> list:
    if not isinstance(sections, list):
        return sections

    for sec in sections:
        if not isinstance(sec, dict):
            continue

        orig_name = (sec.get("name") or "").strip()
        norm_sec_name = normalize_name(orig_name)
        lower_sec_name = orig_name.lower()

        if lower_sec_name in SECTION_TITLE_MAP:
            sec["name"] = SECTION_TITLE_MAP[lower_sec_name]
        elif orig_name.startswith("Table: "):
            sec["name"] = orig_name.replace("Table: ", "Таблица: ", 1)

        if lower_sec_name == "role" and api_data.get("role"):
            sec["body"] = wrap_p(api_data["role"])

        elif lower_sec_name == "starting wealth" and api_data.get("startingWealth"):
            sec["body"] = wrap_p(api_data["startingWealth"])

        elif lower_sec_name == "class skills":
            skills = api_data.get("skills") or api_data.get("classSkills")
            if isinstance(skills, list) and skills:
                names = [s.get("name") if isinstance(s, dict) else str(s) for s in skills]
                names = [n for n in names if n]
                if names:
                    sec["body"] = f"<p><strong>Классовые навыки:</strong> {', '.join(names)}.</p>"
            elif isinstance(skills, str) and skills.strip():
                sec["body"] = wrap_p(skills)

        elif lower_sec_name == "skill ranks per level":
            ranks = api_data.get("skillRanksPerLevel") or api_data.get("skillsPerLevel")
            if ranks:
                sec["body"] = f"<p>{ranks} + модификатор Интеллекта.</p>"

        elif lower_sec_name == "weapon and armor proficiency":
            prof = api_data.get("weaponAndArmorProficiency") or api_data.get("proficiencies")
            if isinstance(prof, str) and prof.strip():
                sec["body"] = wrap_p(prof)

        elif sec.get("type") == "table" and "starting wealth" not in lower_sec_name:
            prog_table = build_html_progression_table(api_data, ru_class_name)
            if prog_table:
                sec["body"] = prog_table

        elif norm_sec_name in ability_lookup:
            matched = ability_lookup[norm_sec_name]
            sec["name"] = matched["name"]
            if matched["body"]:
                sec["body"] = matched["body"]

        if isinstance(sec.get("sections"), list):
            translate_sections_in_place(sec["sections"], api_data, ability_lookup, ru_class_name)

    return sections

def apply_ru_translation(psrd_data: dict, api_data: dict) -> dict:
    if not psrd_data.get("engName") and psrd_data.get("name"):
        psrd_data["engName"] = psrd_data["name"]

    ru_name = (api_data.get("name") or psrd_data.get("name") or "").strip()
    psrd_data["name"] = ru_name
    psrd_data["translator"] = extract_translator(api_data.get("helpers"))

    if api_data.get("alignment"):
        psrd_data["alignment"] = str(api_data["alignment"]).strip()

    if api_data.get("hitDie") or api_data.get("hitDice"):
        psrd_data["hit_die"] = str(api_data.get("hitDie") or api_data.get("hitDice")).strip()

    # Главное исправление: берём вступительный текст из fullDescription!
    intro_text = ""
    for k in ["fullDescription", "description", "body", "text"]:
        val = api_data.get(k)
        if isinstance(val, str) and val.strip():
            intro_text = wrap_p(val)
            break
    if intro_text:
        psrd_data["body"] = intro_text

    ability_lookup = collect_api_blocks(api_data)
    if isinstance(psrd_data.get("sections"), list):
        translate_sections_in_place(psrd_data["sections"], api_data, ability_lookup, ru_name)

    return psrd_data

def main():
    norm_to_entry = {}  # norm_name -> (alias, category)

    print("1. Загружаю каталоги классов, престиж-классов и NPC...")
    for endpoint, category in [
        ("/api/classes", "class"),
        ("/api/prestigeClasses", "prestige"),
        ("/api/npcs", "npc"),
    ]:
        try:
            items = fetch_json(BASE_URL + endpoint)
            if isinstance(items, list):
                for item in items:
                    alias = item.get("alias")
                    eng_name = item.get("engName")
                    if alias:
                        norm_to_entry[normalize_name(alias)] = (alias, category)
                    if eng_name and alias:
                        norm_to_entry[normalize_name(eng_name)] = (alias, category)
        except Exception as e:
            print(f"   Предупреждение при загрузке {endpoint}: {e}")

    class_files = []
    for root, _, files in os.walk(TARGET_DIR):
        parts = os.path.normpath(root).split(os.sep)
        if "class" in parts:
            for f in files:
                if f.endswith(".json"):
                    class_files.append(os.path.join(root, f))

    print(f"2. Найдено JSON-файлов классов: {len(class_files)}\n")

    updated = 0
    not_found = []
    api_cache = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()

        for idx, file_path in enumerate(class_files, 1):
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            eng_title = data.get("engName") or data.get("name") or ""
            file_stem = os.path.splitext(os.path.basename(file_path))[0]

            found = (
                norm_to_entry.get(normalize_name(eng_title))
                or norm_to_entry.get(normalize_name(file_stem))
            )

            if not found:
                not_found.append(f"{file_path} -> '{eng_title}'")
                continue

            alias, category = found
            cache_key = f"{category}:{alias}"

            if cache_key in api_cache:
                api_data = api_cache[cache_key]
            else:
                captured = None
                api_candidates = [
                    f"/api/classInfo?alias={alias}",
                    f"/api/prestigeClassInfo?alias={alias}",
                    f"/api/npcInfo?alias={alias}",
                ]
                for cand in api_candidates:
                    try:
                        direct = fetch_json(BASE_URL + cand)
                        if isinstance(direct, dict) and direct.get("name"):
                            captured = direct
                            break
                    except Exception:
                        pass

                if captured is None:
                    page_url = (
                        f"{BASE_URL}/npc/{alias}" if category == "npc"
                        else f"{BASE_URL}/class/prestige/{alias}" if category == "prestige"
                        else f"{BASE_URL}/class/{alias}"
                    )

                    def handle_response(response):
                        nonlocal captured
                        if "/api/" in response.url and "application/json" in response.headers.get("content-type", ""):
                            try:
                                resp_json = response.json()
                                if isinstance(resp_json, dict) and (resp_json.get("alias") == alias or "features" in resp_json):
                                    captured = resp_json
                            except Exception:
                                pass

                    page.on("response", handle_response)
                    try:
                        page.goto(page_url, wait_until="networkidle", timeout=30000)
                        if captured is None:
                            page.wait_for_timeout(1500)
                    except Exception:
                        pass
                    finally:
                        page.remove_listener("response", handle_response)

                api_cache[cache_key] = captured
                api_data = captured
                time.sleep(0.3)

            if not api_data:
                not_found.append(f"{file_path} -> '{eng_title}' ({category}: {alias})")
                continue

            updated_data = apply_ru_translation(data, api_data)
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(updated_data, f, ensure_ascii=False, indent=2)

            updated += 1
            print(f"[{idx}/{len(class_files)}] Обновлён: {updated_data['name']} ({alias})")

        browser.close()

    if not_found:
        with open(NOT_FOUND_LOG, "w", encoding="utf-8") as f:
            f.write("\n".join(not_found))
        print(f"\nНе найдено: {len(not_found)} (список в {NOT_FOUND_LOG})")
    elif os.path.exists(NOT_FOUND_LOG):
        os.remove(NOT_FOUND_LOG)

    print(f"\nГотово! Успешно обновлено файлов: {updated}")

if __name__ == "__main__":
    main()
