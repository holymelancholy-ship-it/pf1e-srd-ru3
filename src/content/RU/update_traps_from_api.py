import html
import json
import os
import re
import urllib.request

TRAPS_API_URL = "https://pathfinder.family" + "/api/traps"
RU_DIR = r"C:\Soft\Git\pf1e-srd-ru3\src\content\RU"

DRY_RUN = False
REPORT_FILE = "traps_update_report.txt"
REQUEST_TIMEOUT = 15
EXCLUDED_BOOKS = {
    "advanced_players_guide",
    "advanced_race_guide",
    "bestiary",
    "bestiary_2",
    "bestiary_3",
    "bestiary_4",
    "core_rulebook",
    "game_mastery_guide",
    "monster_codex",
    "mythic_adventures",
    "npc_codex",
    "technology_guide",
    "ultimate_campaign",
    "ultimate_combat",
    "ultimate_equipment",
    "ultimate_magic",
}

BOOK_SYNONYMS = {
    "advanced_player_guide": "advanced_players_guide",
    "apg": "advanced_players_guide",
    "cr": "core_rulebook",
    "crb": "core_rulebook",
    "rr": "rise_of_the_runelords",
    "hlh": "hollow_last_hope",
    "dd": "dragon_demand",
    "dragons_demand": "dragon_demand",
    "mlg": "masks_of_the_living_god",
    "ce": "crypt_of_the_everflame",
    "cgd": "city_of_golden_death",
    "ue": "ultimate_equipment",
    "rpt": "ruby_phoenix_tournament",
    "the_ruby_phoenix_tournament": "ruby_phoenix_tournament",
}

# Исправление опечаток из API pathfinder.family
ALIAS_FIXES = {
    "asid_arrow": "acid_arrow",
    "desctuction": "destruction",
    "wall_scythe": "wall_scythe",
}

CYR_TO_LAT = str.maketrans("аеорсухАЕОРСУХ", "aeopcyxAEOPCYX")


def safe_path(path: str) -> str:
    full = os.path.abspath(path)
    if os.name == "nt" and not full.startswith("\\\\?\\"):
        return "\\\\?\\" + full
    return full


def norm_slug(raw: str) -> str:
    s = html.unescape(str(raw or "")).translate(CYR_TO_LAT).strip()
    s = s.replace("’", "").replace("'", "")
    s = re.sub(r"([a-zа-яё])([A-ZА-ЯЁ])", r"\1_\2", s)
    s = re.sub(r"([A-ZА-ЯЁ]+)([A-ZА-ЯЁ][a-zа-яё])", r"\1_\2", s)
    s = re.sub(r"([a-zA-Zа-яА-ЯёЁ])(\d)", r"\1_\2", s)
    s = re.sub(r"(\d)([a-zA-Zа-яА-ЯёЁ])", r"\1_\2", s)
    s = re.sub(r"[^a-z0-9а-яё]+", "_", s.lower())
    return re.sub(r"_+", "_", s).strip("_")


def norm_trap_key(raw: str) -> str:
    s = norm_slug(raw)
    s = re.sub(r"_v\d+$", "", s)
    s = re.sub(r"_trap$", "", s)
    return ALIAS_FIXES.get(s, s)


def norm_book_key(raw: str) -> str:
    s = norm_slug(raw)
    return BOOK_SYNONYMS.get(s, s)
def clean_html(raw) -> str:
    if raw is None:
        return ""
    text = html.unescape(str(raw)).strip()
    if not text:
        return ""
    text = re.sub(r"<a\b[^>]*>(.*?)</a>", r"\1", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"</?dfn\b[^>]*>", "", text, flags=re.IGNORECASE)
    return re.sub(r"[ \t]+", " ", text).strip()


def format_cr(val) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, str):
        return val.strip()
    num = float(val)
    if abs(num - 0.5) < 0.01:
        return "1/2"
    if abs(num - (1 / 3)) < 0.02:
        return "1/3"
    if abs(num - 0.25) < 0.01:
        return "1/4"
    if abs(num - (1 / 6)) < 0.02:
        return "1/6"
    if abs(num - 0.125) < 0.01:
        return "1/8"
    if num.is_integer():
        return str(int(num))
    return str(val)


def format_dc(val) -> str:
    if val is None or val == "":
        return ""
    s = str(val).strip()
    if re.fullmatch(r"\d+", s):
        return f"СЛ {s}"
    return clean_html(s)


def clean_title(raw: str) -> str:
    title = clean_html(raw)
    return re.sub(r",\s*v\d+$", "", title, flags=re.IGNORECASE).strip()


def fetch_traps() -> list[dict]:
    req = urllib.request.Request(TRAPS_API_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("items", "data", "traps", "results"):
            if isinstance(data.get(key), list):
                return data[key]
    return []
def collect_local_traps(ru_dir: str) -> list[dict]:
    items: list[dict] = []
    if not os.path.isdir(safe_path(ru_dir)):
        return items

    for cur_root, _, files in os.walk(safe_path(ru_dir)):
        norm_root = cur_root.replace("\\", "/").lower()
        if not (norm_root.endswith("/trap") or "/trap/" in norm_root):
            continue
        for fname in files:
            if not fname.lower().endswith(".json"):
                continue
            full_path = os.path.join(cur_root, fname)
            rel = os.path.relpath(full_path, safe_path(ru_dir))
            parts = rel.replace("\\", "/").split("/")
                    book_slug = norm_book_key(raw_book) or "other_sources"
        if book_slug in EXCLUDED_BOOKS:
            skipped += 1
            continue

            stem = os.path.splitext(fname)[0]
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    doc = json.load(f)
            except Exception:
                continue

            keys = []
            for raw in (stem, doc.get("engName"), doc.get("name")):
                k = norm_trap_key(str(raw or ""))
                if k and k not in keys:
                    keys.append(k)

            items.append(
                {
                    "path": full_path,
                    "rel": rel,
                    "book": book_slug,
                    "keys": keys,
                    "doc": doc,
                }
            )
    return items


def apply_trap_fields(doc: dict, api: dict) -> dict:
    updated = dict(doc)

    name_ru = clean_title(api.get("name") or "")
    if name_ru:
        updated["name"] = name_ru

    cr_str = format_cr(api.get("cr"))
    if cr_str:
        updated["cr"] = cr_str

    trap_type = clean_html(api.get("type"))
    if trap_type:
        updated["trap_type"] = trap_type

    perception = format_dc(api.get("dcPerception"))
    if perception:
        updated["perception"] = perception

    disable = format_dc(api.get("dcDisableDevice"))
    if disable:
        updated["disable_device"] = disable

    trigger = clean_html(api.get("trigger"))
    if trigger:
        updated["trigger"] = trigger

    duration = clean_html(api.get("duration")).rstrip("; ")
    if duration:
        updated["duration"] = duration

    reset = clean_html(api.get("reset"))
    if reset:
        updated["reset"] = reset

    effect = clean_html(api.get("effect"))
    if effect:
        updated["effect"] = effect

    return updated
def main() -> None:
    api_traps = fetch_traps()
    local_traps = collect_local_traps(RU_DIR)
    print(f"API ловушек: {len(api_traps)} | локальных JSON в RU: {len(local_traps)}", flush=True)

    by_book_and_key: dict[tuple[str, str], dict] = {}
    by_key_only: dict[str, list[dict]] = {}

    for row in api_traps:
        if not isinstance(row, dict):
            continue
        book_info = row.get("book") if isinstance(row.get("book"), dict) else {}
        book_key = norm_book_key(
            str(book_info.get("alias") or book_info.get("name") or book_info.get("abbreviation") or "")
        )
        added_keys = set()
        for raw_name in (row.get("engName"), row.get("alias")):
            tk = norm_trap_key(str(raw_name or ""))
            if not tk or tk in added_keys:
                continue
            added_keys.add(tk)
            by_book_and_key[(book_key, tk)] = row
            by_key_only.setdefault(tk, []).append(row)


    matched = 0
    missed = 0
    report: list[str] = []

    for item in local_traps:
        hit = None
        for tk in item["keys"]:
            if (item["book"], tk) in by_book_and_key:
                hit = by_book_and_key[(item["book"], tk)]
                break
        if hit is None:
            for tk in item["keys"]:
                cands = by_key_only.get(tk) or []
                if len(cands) == 1:
                    hit = cands[0]
                    break

        if not hit:
            missed += 1
            report.append(f"[MISS_LOCAL] {item['rel']} (ключи: {', '.join(item['keys'])})")
            continue

        new_doc = apply_trap_fields(item["doc"], hit)
        if not DRY_RUN:
            with open(safe_path(item["path"]), "w", encoding="utf-8") as f:
                json.dump(new_doc, f, ensure_ascii=False, indent=4)
                f.write("\n")

        matched += 1
        mode = "DRY" if DRY_RUN else "OK"
        report.append(f"[{mode}] {item['rel']} <- {hit.get('alias')} ({new_doc.get('name')})")

    summary = f"Готово (DRY_RUN={DRY_RUN}): обновлено={matched}, не найдено в API={missed}"
    report.append("")
    report.append(summary)
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(report))
    print(summary, flush=True)


if __name__ == "__main__":
    main()
