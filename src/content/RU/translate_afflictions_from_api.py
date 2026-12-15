import json
import os
import re
import time
import urllib.parse
import urllib.request

BASE_URL = "https://pathfinder.family"
AFFLICTIONS_LIST_URL = BASE_URL + "/api/afflictions"
AFFLICTION_INFO_URL = BASE_URL + "/api/afflictionInfo?alias="

TARGET_DIR = "."  # Запускать внутри папки RU
NOT_FOUND_LOG = "not_found_afflictions.txt"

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

def apply_ru_translation(psrd_data: dict, api_data: dict) -> dict:
    # Сохраняем английское название в engName, чтобы не потерять при повторных прогонах
    if not psrd_data.get("engName") and psrd_data.get("name"):
        psrd_data["engName"] = psrd_data["name"]

    if api_data.get("name"):
        psrd_data["name"] = api_data["name"].strip()

    psrd_data["translator"] = extract_translator(api_data.get("helpers"))

    # Способ заражения (ingested, injury, contact, inhaled -> в API обычно лежит в 'type' или 'subType')
    sub_type = api_data.get("subType")
    if isinstance(sub_type, dict) and sub_type.get("name"):
        psrd_data["contracted"] = sub_type["name"].strip().lower()
    elif isinstance(api_data.get("type"), str) and api_data["type"].strip():
        psrd_data["contracted"] = api_data["type"].strip().lower()

    # Тип недуга (disease, poison, curse, madness)
    main_type = api_data.get("mainType")
    if isinstance(main_type, dict) and main_type.get("name"):
        psrd_data["subtype"] = main_type["name"].strip().lower()

    # Плоские поля PSRD-Data: save, onset, frequency, cure, effect
    for key in ("save", "onset", "frequency", "cure"):
        val = api_data.get(key)
        if isinstance(val, str) and val.strip():
            psrd_data[key] = val.strip()

    # Эффект (если в API разделён на initialEffect и secondaryEffect — объединяем, иначе берём effect)
    init_eff = (api_data.get("initialEffect") or "").strip()
    sec_eff = (api_data.get("secondaryEffect") or "").strip()
    main_eff = (api_data.get("effect") or "").strip()

    if init_eff or sec_eff:
        parts = []
        if init_eff:
            parts.append(f"первичный — {init_eff}")
        if sec_eff:
            parts.append(f"вторичный — {sec_eff}")
        psrd_data["effect"] = "; ".join(parts)
    elif main_eff:
        psrd_data["effect"] = main_eff

    # Если в API есть дополнительное художественное описание — сохраняем в body (или description, если оно было в файле)
    desc = (api_data.get("description") or "").strip()
    if desc:
        if "description" in psrd_data:
            psrd_data["description"] = desc
        else:
            psrd_data["body"] = desc if desc.startswith("<") else f"<p>{desc}</p>"

    return psrd_data

def main():
    print(f"1. Загружаю каталог недугов с {AFFLICTIONS_LIST_URL}...")
    catalog = fetch_json(AFFLICTIONS_LIST_URL)

    norm_to_item = {}
    for item in catalog:
        alias = item.get("alias")
        eng_name = item.get("engName")
        if alias:
            norm_to_item[normalize_name(alias)] = item
        if eng_name:
            norm_to_item[normalize_name(eng_name)] = item

    print(f"Загружено недугов в API: {len(catalog)}\n")

    aff_files = []
    for root, _, files in os.walk(TARGET_DIR):
        parts = os.path.normpath(root).split(os.sep)
        if "affliction" in parts:
            for f in files:
                if f.endswith(".json"):
                    aff_files.append(os.path.join(root, f))

    print(f"2. Найдено JSON-файлов недугов: {len(aff_files)}\n")

    updated = 0
    not_found = []

    for idx, file_path in enumerate(aff_files, 1):
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        eng_title = data.get("engName") or data.get("name") or ""
        file_stem = os.path.splitext(os.path.basename(file_path))[0]

        matched = (
            norm_to_item.get(normalize_name(eng_title))
            or norm_to_item.get(normalize_name(file_stem))
        )

        if not matched:
            not_found.append(f"{file_path} -> '{eng_title}'")
            continue

        api_data = matched
        alias = matched.get("alias")
        if alias:
            try:
                detailed = fetch_json(AFFLICTION_INFO_URL + urllib.parse.quote(str(alias)))
                if isinstance(detailed, dict) and detailed.get("name"):
                    api_data = {**matched, **detailed}
                time.sleep(0.1)
            except Exception:
                pass

        updated_data = apply_ru_translation(data, api_data)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(updated_data, f, ensure_ascii=False, indent=2)

        updated += 1
        if idx % 20 == 0 or idx == len(aff_files):
            print(f"Обработано: {idx}/{len(aff_files)} | Переведено: {updated}")

    if not_found:
        with open(NOT_FOUND_LOG, "w", encoding="utf-8") as f:
            f.write("\n".join(not_found))
        print(f"\nНе найдено в API: {len(not_found)} (список в {NOT_FOUND_LOG})")
    elif os.path.exists(NOT_FOUND_LOG):
        os.remove(NOT_FOUND_LOG)

    print(f"\nГотово! Успешно переведено недугов: {updated}")

if __name__ == "__main__":
    main()
