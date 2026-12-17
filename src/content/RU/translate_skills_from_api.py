import json
import os
import re
import time
import urllib.parse
import urllib.request

BASE_URL = "https://pathfinder.family"
SKILL_INFO_URL = BASE_URL + "/api/skillInfo?alias="
TARGET_DIR = "."  # Запускать внутри папки RU
INCLUDE_SKILL_UNLOCK = False  # True — добавить Unchained-блок отдельной секцией
STRIP_INTERNAL_LINKS = True   # True — убрать <a href="/...">, оставив текст

SKILL_MAP = {
    "acrobatics": ("acrobatics", "Акробатика"),
    "appraise": ("appraise", "Оценка"),
    "bluff": ("bluff", "Блеф"),
    "climb": ("climb", "Лазание"),
    "craft": ("craft", "Ремесло"),
    "diplomacy": ("diplomacy", "Дипломатия"),
    "disabledevice": ("disableDevice", "Механика"),
    "disguise": ("disguise", "Маскировка"),
    "escapeartist": ("escapeArtist", "Изворотливость"),
    "fly": ("fly", "Полёт"),
    "handleanimal": ("handleAnimal", "Дрессировка"),
    "heal": ("heal", "Лечение"),
    "intimidate": ("intimidate", "Запугивание"),
    "knowledge": ("knowledge", "Знание"),
    "linguistics": ("linguistics", "Языкознание"),
    "perception": ("perception", "Внимание"),
    "perform": ("perform", "Исполнение"),
    "profession": ("profession", "Профессия"),
    "ride": ("ride", "Верховая езда"),
    "sensemotive": ("senseMotive", "Проницательность"),
    "sleightofhand": ("sleightOfHand", "Ловкость рук"),
    "spellcraft": ("spellcraft", "Колдовство"),
    "stealth": ("stealth", "Скрытность"),
    "survival": ("survival", "Выживание"),
    "swim": ("swim", "Плавание"),
    "usemagicdevice": ("useMagicDevice", "Использование магических устройств"),
}

SECTION_TITLES = {
    "check": ("check", "Проверка"),
    "проверка": ("check", "Проверка"),
    "action": ("action", "Действие"),
    "действие": ("action", "Действие"),
    "try again": ("try_again", "Повторная попытка"),
    "повторная попытка": ("try_again", "Повторная попытка"),
    "повторные попытки": ("try_again", "Повторная попытка"),
    "special": ("special", "Примечания"),
    "примечания": ("special", "Примечания"),
    "примечание": ("special", "Примечания"),
    "особое": ("special", "Примечания"),
    "restriction": ("restriction", "Ограничения"),
    "ограничения": ("restriction", "Ограничения"),
    "untrained": ("untrained", "Без изучения"),
    "без изучения": ("untrained", "Без изучения"),
}

def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))

def normalize_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())

def clean_html(html: str) -> str:
    text = str(html or "").strip()
    if STRIP_INTERNAL_LINKS:
        text = re.sub(r'<a\b[^>]*>(.*?)</a>', r"\1", text, flags=re.IGNORECASE | re.DOTALL)
    return text.strip()

def split_full_description(html: str) -> tuple[dict[str, str], str]:
    """Режет fullDescription по <span class="textHeader">...</span> и отделяет skillUnlock."""
    unlock_match = re.search(
        r'(<h2[^>]*id=["\']skillUnlock["\'][^>]*>.*)',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    unlock_html = unlock_match.group(1).strip() if unlock_match else ""
    main_html = html[: unlock_match.start()].strip() if unlock_match else html

    header_re = re.compile(
        r'<span[^>]*class=["\'][^"\']*textHeader[^"\']*["\'][^>]*>\s*([^<:]+?)\s*:?\s*</span>',
        flags=re.IGNORECASE,
    )
    matches = list(header_re.finditer(main_html))
    buckets: dict[str, str] = {}

    for i, m in enumerate(matches):
        raw_title = m.group(1).strip().lower()
        canonical = SECTION_TITLES.get(raw_title, (raw_title, m.group(1).strip()))[0]
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(main_html)
        chunk = main_html[start:end].strip()
        # Чистим обрывки открытого <p> в начале и закрытого </p> перед следующим заголовком
        chunk = re.sub(r"</p>\s*<p[^>]*>\s*$", "", chunk).strip()
        if chunk and not chunk.startswith(("<p", "<div", "<table", "<ul", "<ol")):
            chunk = f"<p>{chunk}"
        if chunk.startswith("<p") and not chunk.endswith(("</p>", "</div>", "</table>")):
            chunk = f"{chunk}</p>"
        buckets[canonical] = clean_html(chunk)

    return buckets, clean_html(unlock_html)

def extract_tables(html: str) -> tuple[list[str], str]:
    table_re = re.compile(r"<table\b.*?</table>", flags=re.IGNORECASE | re.DOTALL)
    tables = table_re.findall(html)
    without_tables = re.sub(
        r'<div[^>]*class=["\'][^"\']*tableBlock[^"\']*["\'][^>]*>\s*<table\b.*?</table>\s*</div>',
        "",
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    without_tables = table_re.sub("", without_tables).strip()
    return tables, without_tables

def fill_nested_tables(node: dict, tables_iter):
    if node.get("type") == "table":
        tbl = next(tables_iter, None)
        if tbl:
            node["body"] = tbl
    for sub in node.get("sections") or []:
        if isinstance(sub, dict):
            fill_nested_tables(sub, tables_iter)

def main():
    skill_files = []
    for root, _, files in os.walk(TARGET_DIR):
        parts = [p.lower() for p in os.path.normpath(root).split(os.sep)]
        if "skill" in parts:
            for fname in sorted(files):
                if fname.endswith(".json"):
                    skill_files.append(os.path.join(root, fname))

    updated = 0
    for fpath in skill_files:
        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)

        eng_title = (data.get("engName") or data.get("name") or "").strip()
        stem = os.path.splitext(os.path.basename(fpath))[0]
        mapped = SKILL_MAP.get(normalize_key(eng_title)) or SKILL_MAP.get(normalize_key(stem))
        if not mapped:
            print(f"[ПРОПУСК] Нет в SKILL_MAP: {fpath} ({eng_title})")
            continue

        alias, fallback_ru = mapped
        api_data = fetch_json(SKILL_INFO_URL + urllib.parse.quote(alias))
        time.sleep(0.15)

        if not data.get("engName") and data.get("name"):
            data["engName"] = data["name"]
        data["name"] = (api_data.get("name") or fallback_ru).strip()

        if api_data.get("description"):
            data["description"] = clean_html(api_data["description"])

        ability = api_data.get("ability")
        if isinstance(ability, dict) and ability.get("name"):
            data["attribute_ru"] = ability["name"].strip()

        buckets, unlock_html = split_full_description(api_data.get("fullDescription") or "")

        for sec in data.get("sections") or []:
            if not isinstance(sec, dict):
                continue
            sec_key_raw = (sec.get("engName") or sec.get("name") or "").strip().lower()
            meta = SECTION_TITLES.get(sec_key_raw)
            if not meta:
                continue
            canon, ru_title = meta
            if not sec.get("engName") and sec.get("name"):
                sec["engName"] = sec["name"]
            sec["name"] = ru_title

            if canon in buckets:
                tables, prose = extract_tables(buckets[canon])
                if tables and isinstance(sec.get("sections"), list):
                    sec["body"] = prose
                    fill_nested_tables(sec, iter(tables))
                else:
                    sec["body"] = buckets[canon]

        if INCLUDE_SKILL_UNLOCK and unlock_html:
            data.setdefault("sections", []).append({
                "name": "Силы совершенствования навыка",
                "type": "section",
                "source": "Pathfinder Unchained",
                "body": unlock_html,
            })

        with open(fpath, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        updated += 1
        print(f"[OK] {os.path.relpath(fpath, TARGET_DIR)} -> {data['name']} (секций: {len(buckets)})")

    print(f"\nГотово! Обновлено файлов: {updated}/{len(skill_files)}")

if __name__ == "__main__":
    main()
