import json
import os
import re
import urllib.request

BASE_URL = "https://pathfinder.family"
API_URL = BASE_URL + "/api/traits"
TARGET_DIR = "."  # Запускать внутри папки RU
TARGET_FOLDERS = {"trait", "racial_trait"}
NOT_FOUND_LOG = "not_found_traits.txt"


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize_name(name: str) -> str:
    cleaned = re.sub(r"['’]s\b", "", str(name), flags=re.IGNORECASE)
    return re.sub(r"[^a-z0-9]", "", cleaned.lower())


def wrap_p(text: str) -> str:
    t = str(text or "").strip()
    if not t:
        return ""
    return t if t.startswith("<") else f"<p>{t}</p>"


def extract_translator(helpers) -> str | None:
    if not helpers:
        return None
    if isinstance(helpers, list):
        names = [
            h.get("name").strip()
            for h in helpers
            if isinstance(h, dict) and h.get("name")
        ]
        return ", ".join(names) if names else None
    if isinstance(helpers, str):
        return helpers.strip() or None
    return None


def apply_entry_fields(target: dict, api_item: dict, is_root: bool = True) -> None:
    if not target.get("engName") and target.get("name"):
        target["engName"] = target["name"]

    ru_name = (api_item.get("name") or "").strip()
    if ru_name:
        target["name"] = ru_name

    benefit = (api_item.get("benefit") or "").strip()
    if benefit:
        target["body"] = wrap_p(benefit)

    prereq = (api_item.get("prerequisites") or "").strip()
    if prereq:
        target["prerequisites"] = prereq

    if is_root:
        type_obj = api_item.get("type")
        if isinstance(type_obj, dict):
            alias = (type_obj.get("alias") or "").strip()
            type_name = (type_obj.get("name") or "").strip()
            if alias:
                target["subtype"] = alias
            if type_name:
                target["trait_type"] = type_name
            parent_obj = type_obj.get("parentType")
            if isinstance(parent_obj, dict) and parent_obj.get("name"):
                target["trait_parent_type"] = parent_obj["name"].strip()

        translator = extract_translator(api_item.get("helpers"))
        if translator:
            target["translator"] = translator


def pick_best_match(candidates: list[dict], source_norm: str) -> dict | None:
    if not candidates:
        return None
    if len(candidates) == 1 or not source_norm:
        return candidates[0]
    for item in candidates:
        book_name = ((item.get("book") or {}).get("name") or "").strip()
        if normalize_name(book_name) == source_norm:
            return item
    return candidates[0]


def translate_sections_recursive(
    sections: list, index: dict[str, list[dict]], source_norm: str
) -> int:
    hits = 0
    for sec in sections:
        if not isinstance(sec, dict):
            continue
        sec_title = (sec.get("engName") or sec.get("name") or "").strip()
        matched = pick_best_match(index.get(normalize_name(sec_title), []), source_norm)
        if matched:
            apply_entry_fields(sec, matched, is_root=False)
            hits += 1
        if isinstance(sec.get("sections"), list):
            hits += translate_sections_recursive(sec["sections"], index, source_norm)
    return hits


def main():
    print(f"1. Загружаю каталог штрихов с {API_URL}...")
    catalog = fetch_json(API_URL)

    index: dict[str, list[dict]] = {}
    for item in catalog:
        if not isinstance(item, dict):
            continue
        for key in ("engName", "alias"):
            val = item.get(key)
            if val:
                norm = normalize_name(val)
                index.setdefault(norm, []).append(item)

    print(f"Загружено записей в API: {len(catalog)}")

    trait_files = []
    for root, _, files in os.walk(TARGET_DIR):
        parts = {p.lower() for p in os.path.normpath(root).split(os.sep)}
        if parts & TARGET_FOLDERS:
            for fname in files:
                if fname.endswith(".json"):
                    trait_files.append(os.path.join(root, fname))

    print(f"2. Найдено JSON-файлов (trait + racial_trait): {len(trait_files)}\n")

    updated = 0
    not_found = []

    for file_path in trait_files:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        eng_title = (data.get("engName") or data.get("name") or "").strip()
        stem = os.path.splitext(os.path.basename(file_path))[0]
        source_norm = normalize_name(data.get("source") or "")

        matched = pick_best_match(
            index.get(normalize_name(eng_title), [])
            or index.get(normalize_name(stem), []),
            source_norm,
        )

        section_hits = 0
        if matched:
            apply_entry_fields(data, matched, is_root=True)

        if isinstance(data.get("sections"), list):
            section_hits = translate_sections_recursive(
                data["sections"], index, source_norm
            )

        if not matched and section_hits == 0:
            not_found.append(f"{file_path} -> '{eng_title}'")
            continue

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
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
