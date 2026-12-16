import json
import os
import re
import urllib.request

BASE_URL = "https://pathfinder.family"
API_URL = BASE_URL + "/api/animalCompanions"

TARGET_DIR = "."  # Запускать внутри папки RU
NOT_FOUND_LOG = "not_found_animal_companions.txt"

MANUAL_ALIASES = {
    "elephantmastodon": "mastodon",
    "morayeel": "giantMorayEel",
    "gylptodon": "glyptodon",
    "hippo": "hippopotamus",
    "mantaraycompanion": "mantaRay",
    "stingraycompanion": "stingray",
    "badgerwolverine": "wolverine",
}

ABILITY_KEYS = [
    ("Strength", "Сил"),
    ("Dexterity", "Лвк"),
    ("Constitution", "Вын"),
    ("Intelligence", "Инт"),
    ("Wisdom", "Мдр"),
    ("Charisma", "Хар"),
]


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize_name(name: str) -> str:
    cleaned = re.sub(r"['’]s\b", "", str(name), flags=re.IGNORECASE)
    return re.sub(r"[^a-z0-9]", "", cleaned.lower())


def build_name_variants(name: str) -> list[str]:
    variants = [name]
    if "," in name:
        parts = [p.strip() for p in name.split(",") if p.strip()]
        if len(parts) == 2:
            variants.append(f"{parts[1]} {parts[0]}")
    return variants


def format_abilities(api_item: dict, prefix: str) -> str:
    parts = []
    for key, label in ABILITY_KEYS:
        val = api_item.get(f"{prefix}{key}")
        if val is None or val == "":
            continue
        if prefix == "update" and isinstance(val, (int, float)):
            sign = "+" if val >= 0 else ""
            parts.append(f"{label} {sign}{val}")
        else:
            parts.append(f"{label} {val}")
    return ", ".join(parts)


def set_if_present(target: dict, field: str, value):
    if isinstance(value, str) and value.strip():
        target[field] = value.strip()


def apply_ru_translation(psrd_data: dict, api_item: dict) -> dict:
    if not psrd_data.get("engName") and psrd_data.get("name"):
        psrd_data["engName"] = psrd_data["name"]

    set_if_present(psrd_data, "name", api_item.get("name"))
    set_if_present(psrd_data, "description", api_item.get("description"))
    set_if_present(psrd_data, "prerequisites", api_item.get("prerequisites"))
    set_if_present(psrd_data, "size", api_item.get("startSize"))
    set_if_present(psrd_data, "speed", api_item.get("startSpeed"))
    set_if_present(psrd_data, "ac", api_item.get("startAc"))
    set_if_present(psrd_data, "attack", api_item.get("startAttack"))
    set_if_present(psrd_data, "special_attacks", api_item.get("startSpecialAttacks"))
    set_if_present(psrd_data, "special_qualities", api_item.get("startSpecialQualities"))
    set_if_present(psrd_data, "cmd", api_item.get("startCombatManeuverDefense"))
    set_if_present(psrd_data, "bonus_feat", api_item.get("startBonusFeat"))
    set_if_present(psrd_data, "racial_skill_modifiers", api_item.get("startRacialSkillModifiers"))
    set_if_present(psrd_data, "languages", api_item.get("startLanguages"))

    start_abilities = format_abilities(api_item, "start")
    if start_abilities:
        psrd_data["ability_scores"] = start_abilities

    if api_item.get("type"):
        psrd_data["companion_category"] = api_item["type"]

    sections = psrd_data.get("sections")
    if isinstance(sections, list):
        for sec in sections:
            if not isinstance(sec, dict) or sec.get("subtype") != "advancement":
                continue
            set_if_present(sec, "name", api_item.get("name"))
            if api_item.get("updateLevel") is not None:
                sec["level"] = f"{api_item['updateLevel']}-й"
            set_if_present(sec, "size", api_item.get("updateSize"))
            set_if_present(sec, "speed", api_item.get("updateSpeed"))
            set_if_present(sec, "ac", api_item.get("updateAc"))
            set_if_present(sec, "attack", api_item.get("updateAttack"))
            set_if_present(sec, "special_attacks", api_item.get("updateSpecialAttacks"))
            set_if_present(sec, "special_qualities", api_item.get("updateSpecialQualities"))
            set_if_present(sec, "cmd", api_item.get("updateCombatManeuverDefense"))
            set_if_present(sec, "bonus_feat", api_item.get("updateBonusFeat"))
            set_if_present(sec, "racial_skill_modifiers", api_item.get("updateRacialSkillModifiers"))
            set_if_present(sec, "languages", api_item.get("updateLanguages"))

            upd_abilities = format_abilities(api_item, "update")
            if upd_abilities:
                sec["ability_scores"] = upd_abilities

    if api_item.get("masteryDescription"):
        psrd_data["mastery_description"] = api_item["masteryDescription"].strip()
        if api_item.get("masteryLevel") is not None:
            psrd_data["mastery_level"] = f"{api_item['masteryLevel']}-й"

    return psrd_data


def main():
    print(f"1. Загружаю каталог верных зверей с {API_URL}...")
    catalog = fetch_json(API_URL)

    index = {}
    for item in catalog:
        if not isinstance(item, dict):
            continue
        for key in ("engName", "alias"):
            val = item.get(key)
            if val:
                index[normalize_name(val)] = item

    print(f"Загружено записей из API: {len(catalog)}")

    ac_files = []
    for root, _, files in os.walk(TARGET_DIR):
        parts = os.path.normpath(root).split(os.sep)
        if "animal_companion" in parts:
            for fname in files:
                if fname.endswith(".json"):
                    ac_files.append(os.path.join(root, fname))

    print(f"2. Найдено JSON-файлов в '{TARGET_DIR}': {len(ac_files)}\n")

    updated = 0
    not_found = []

    for file_path in ac_files:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        eng_title = data.get("engName") or data.get("name") or ""
        stem = os.path.splitext(os.path.basename(file_path))[0]

        candidates = [*build_name_variants(eng_title), stem]
        for cand in list(candidates):
            manual_alias = MANUAL_ALIASES.get(normalize_name(cand))
            if manual_alias:
                candidates.insert(0, manual_alias)

        matched = None
        for candidate in candidates:
            matched = index.get(normalize_name(candidate))
            if matched:
                break

        if not matched:
            not_found.append(f"{file_path} -> '{eng_title}'")
            continue

        updated_data = apply_ru_translation(data, matched)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(updated_data, f, ensure_ascii=False, indent=2)
        updated += 1

    if not_found:
        with open(NOT_FOUND_LOG, "w", encoding="utf-8") as f:
            f.write("\n".join(not_found))
        print(f"Не найдено в API: {len(not_found)} (список в {NOT_FOUND_LOG})")
    elif os.path.exists(NOT_FOUND_LOG):
        os.remove(NOT_FOUND_LOG)

    print(f"Готово! Обновлено файлов: {updated}")


if __name__ == "__main__":
    main()
