import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

BASE_URL = "https://pathfinder.family"
LIST_ENDPOINTS = [
    BASE_URL + "/api/familiars",
    BASE_URL + "/api/familiarList",
    BASE_URL + "/api/beasts",
    BASE_URL + "/api/bestiary",
    BASE_URL + "/api/beastList",
]
INFO_ENDPOINTS = [
    BASE_URL + "/api/familiarInfo?alias=",
    BASE_URL + "/api/beastInfo?alias=",
]
ENG_DIR = r"C:\Soft\Git\pf1e-srd-ru3\src\content\ENG"
RU_DIR = r"C:\Soft\Git\pf1e-srd-ru3\src\content\RU"

DRY_RUN = False
OVERWRITE_EXISTING = True
REPORT_FILE = "familiars_import_report.txt"
REQUEST_TIMEOUT = 15
REQUEST_DELAY = 0.04

FAMILIAR_ALIASES = {
    # Базовые фамильяры (Core Rulebook / Bestiary / Ultimate Magic)
    "bat", "blueRingedOctopus", "capybara", "cat", "donkeyRat",
    "flyingSquirrel", "fox", "goat", "greenstingScorpion", "hawk",
    "hedgehog", "houseCentipede", "kingCrab", "lizard", "monkey",
    "octopus", "otter", "owl", "pig", "poisonFrog", "porcupine",
    "raccoon", "rat", "raven", "scarletSpider", "snappingTurtle",
    "thrush", "toad", "trumpeterSwan", "turtle", "viper", "weasel",
    # Улучшенные фамильяры (Improved Familiar)
    "arbiter", "augur", "brownie", "cacodaemon", "carbuncle", "cassisian",
    "chuspiki", "clockworkFamiliar", "comozantWyrd", "cythnigot", "doru",
    "faerieDragon", "fuath", "grig", "harbingerArchon", "homunculus",
    "houseDrake", "imp", "jinkin", "lanternArchon", "leprechaun", "lyrakien",
    "nosoi", "nuglub", "pooka", "pseudodragon", "pugwampi", "quasit",
    "rhuChalik", "shikigami", "silvanshee", "soblokh", "spiritOni",
    "toothFairy", "tripurasura", "vexgit", "voidworm",
}

STEM_OVERRIDES = {
    "house_centipede": "centipede_house",
    "king_crab": "crab_king",
    "greensting_scorpion": "scorpion_greensting",
    "scarlet_spider": "spider_scarlet",
    "flying_squirrel": "squirrel_flying",
    "blue_ringed_octopus": "octopus_blue-ringed",
    "snapping_turtle": "turtle",
}

BOOK_SYNONYMS = {
    "bestiary1": "bestiary",
    "bestiary_1": "bestiary",
    "bestiary2": "bestiary_2",
    "bestiary3": "bestiary_3",
    "bestiary4": "bestiary_4",
    "bestiary5": "bestiary_5",
    "bestiary6": "bestiary_6",
    "pathfinder_rpg_bestiary": "bestiary",
    "pathfinder_rpg_bestiary_1": "bestiary",
    "pathfinder_rpg_bestiary_2": "bestiary_2",
    "pathfinder_rpg_bestiary_3": "bestiary_3",
    "pathfinder_rpg_bestiary_4": "bestiary_4",
    "apg": "advanced_players_guide",
    "arg": "advanced_race_guide",
    "crb": "core_rulebook",
    "gmg": "game_mastery_guide",
    "gamemasteryguide": "game_mastery_guide",
    "ma": "mythic_adventures",
    "uc": "ultimate_combat",
    "ue": "ultimate_equipment",
    "um": "ultimate_magic",
    "uw": "ultimate_wilderness",
    "ff": "familiar_folio",
}
CYR_TO_LAT_LOOKALIKES = str.maketrans("аеорсухАЕОРСУХ", "aeopcyxAEOPCYX")

def safe_path(path: str) -> str:
    full_path = os.path.abspath(path)
    if os.name == "nt" and not full_path.startswith("\\\\?\\"):
        return "\\\\?\\" + full_path
    return full_path

def split_camel_and_digits(text: str) -> str:
    s = re.sub(r"([a-zа-яё])([A-ZА-ЯЁ])", r"\1_\2", text)
    s = re.sub(r"([A-ZА-ЯЁ]+)([A-ZА-ЯЁ][a-zа-яё])", r"\1_\2", s)
    s = re.sub(r"([a-zA-Zа-яА-ЯёЁ])(\d)", r"\1_\2", s)
    s = re.sub(r"(\d)([a-zA-Zа-яА-ЯёЁ])", r"\1_\2", s)
    return s

def slugify(text: str, fallback: str = "creature") -> str:
    s = html.unescape(str(text or "")).strip()
    s = s.replace("’", "").replace("'", "")
    s = split_camel_and_digits(s).lower()
    s = re.sub(r"[^a-z0-9а-яё]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s or fallback

def normalize_book_slug(raw_book: str) -> str:
    fixed = str(raw_book or "").translate(CYR_TO_LAT_LOOKALIKES)
    slug = slugify(fixed, fallback="other_sources")
    slug = re.sub(r"^pathfinder_rpg_", "", slug)
    return BOOK_SYNONYMS.get(slug, slug)

def clean_html(raw) -> str:
    if raw is None:
        return ""
    text = str(raw).strip()
    if not text:
        return ""
    text = re.sub(r"<a\b[^>]*>(.*?)</a>", r"\1", text, flags=re.IGNORECASE | re.DOTALL)
    return text.strip()

def fmt_signed(val) -> str:
    if val is None or val == "":
        return ""
    s = str(val).strip()
    if s.startswith(("+", "-")):
        return s
    try:
        num = int(s)
        return f"+{num}" if num >= 0 else str(num)
    except ValueError:
        return s

def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))
def extract_book_info(row: dict) -> tuple[str, str]:
    src = row.get("source") or row.get("book") or row.get("sourceBook") or row.get("sources")
    if isinstance(src, list) and src:
        src = src[0]
    if isinstance(src, dict):
        eng_title = str(src.get("engName") or src.get("alias") or src.get("name") or "").strip()
        display = str(src.get("engName") or src.get("name") or eng_title).strip()
    else:
        eng_title = str(src or "").strip()
        display = eng_title
    if not eng_title:
        return "other_sources", "Other Sources"
    return normalize_book_slug(eng_title), display

def looks_like_familiar(entry: dict, from_dedicated_endpoint: bool) -> bool:
    if from_dedicated_endpoint:
        return True
    alias = str(entry.get("alias") or "").strip()
    if alias in FAMILIAR_ALIASES:
        return True
    if entry.get("isFamiliar") or entry.get("familiar") or entry.get("familiarBonus") or entry.get("masterBonus"):
        return True
    blob = " ".join(
        str(entry.get(k) or "")
        for k in ("alias", "subtype", "creatureSubtype", "fullCreatureType", "category", "type", "tags")
    ).lower()
    return "familiar" in blob or "фамильяр" in blob

def build_ac(api: dict) -> str:
    if api.get("acString"):
        return clean_html(api["acString"])
    dex = api.get("dexterity")
    dex_mod = (int(dex) - 10) // 2 if isinstance(dex, int) else 0
    if isinstance(api.get("maxAcDexterity"), int):
        dex_mod = min(dex_mod, api["maxAcDexterity"])
    parts = [f"{fmt_signed(dex_mod)} Лвк"] if dex_mod else []
    total_bonus = dex_mod
    for key, label in (
        ("acArmor", "броня"),
        ("acShield", "щит"),
        ("acNatural", "естественная"),
        ("acDodge", "уклонение"),
        ("acDeflection", "отклонение"),
        ("acInsight", "проницательность"),
        ("acWisdom", "Мдр"),
        ("acProfane", "скверна"),
        ("acMonk", "монах"),
        ("acRage", "ярость"),
    ):
        val = api.get(key)
        if isinstance(val, int) and val != 0:
            total_bonus += val
            parts.append(f"{fmt_signed(val)} {label}")
    if not parts and not api.get("acDescription"):
        return ""
    total = 10 + total_bonus
    touch = 10 + dex_mod + sum(
        api.get(k) or 0
        for k in ("acDodge", "acDeflection", "acInsight", "acWisdom", "acProfane", "acMonk")
    )
    flat = total - max(dex_mod, 0) - max(api.get("acDodge") or 0, 0)
    details = f" ({', '.join(parts)})" if parts else ""
    extra = f"; {clean_html(api['acDescription'])}" if api.get("acDescription") else ""
    return f"{total}, касание {touch}, врасплох {flat}{details}{extra}"

def parse_special_abilities(html_text: str) -> list[dict]:
    cleaned = clean_html(html_text)
    if not cleaned:
        return []
    blocks = re.findall(r"<p\b[^>]*>(.*?)</p>", cleaned, flags=re.IGNORECASE | re.DOTALL)
    parsed: list[tuple[str, str]] = []
    for block in blocks:
        m = re.match(
            r"^\s*<b\b[^>]*>(.*?)</b>\s*(.*)$",
            block.strip(),
            flags=re.IGNORECASE | re.DOTALL,
        )
        if m:
            title = re.sub(r"<[^>]+>", "", m.group(1)).strip().rstrip(":").strip()
            parsed.append((title, m.group(2).strip()))
        elif parsed:
            prev_t, prev_b = parsed[-1]
            parsed[-1] = (prev_t, f"{prev_b} <p>{block.strip()}</p>".strip())
    return [{"type": "ability", "name": t, "body": b} for t, b in parsed]
def build_familiar_json(
    api: dict,
    book_display: str,
    alias: str,
    existing_doc: dict | None = None,
) -> tuple[dict, list[str]]:
    senses = []
    if api.get("senses"):
        senses.append(clean_html(api["senses"]))
    if api.get("perception") is not None:
        perc = f"Внимание {fmt_signed(api['perception'])}"
        if api.get("perceptionComment"):
            perc += f" ({clean_html(api['perceptionComment'])})"
        senses.append(perc)

    hp = ""
    if api.get("hitPoints") is not None:
        hp = str(api["hitPoints"])
        if api.get("hitPointsDescription"):
            hp += f" ({clean_html(api['hitPointsDescription'])})"
        if api.get("hitPointsComment"):
            hp += f" {clean_html(api['hitPointsComment'])}"
        if api.get("fastHealing"):
            hp += f"; быстрое исцеление {clean_html(api['fastHealing'])}"
        if api.get("regeneration"):
            hp += f"; регенерация {clean_html(api['regeneration'])}"

    will_val = fmt_signed(api.get("will"))
    if will_val and api.get("willComment"):
        will_val += f" ({clean_html(api['willComment'])})"

    cmb_val = fmt_signed(api.get("combatManeuverBonus"))
    if cmb_val and api.get("combatManeuverBonusComment"):
        cmb_val += f" ({clean_html(api['combatManeuverBonusComment'])})"

    cmd_val = str(api.get("combatManeuverDefense") or "").strip()
    if cmd_val and api.get("combatManeuverDefenseComment"):
        cmd_val += f" ({clean_html(api['combatManeuverDefenseComment'])})"

    desc_html = clean_html(
        api.get("fullDescription")
        or api.get("rootPageDescription")
        or api.get("description")
    )
    if desc_html and not desc_html.lstrip().startswith("<p"):
        desc_html = f"<p>{desc_html}</p>"

    sections = []
    if desc_html:
        sections.append(
            {
                "body": desc_html,
                "source": book_display,
                "type": "section",
            }
        )
    elif existing_doc and isinstance(existing_doc.get("sections"), list):
        sections.extend(existing_doc["sections"])

    abilities = parse_special_abilities(api.get("specialAbilities") or "")
    if abilities:
        sections.append(
            {
                "type": "section",
                "name": "Особые способности",
                "sections": abilities,
            }
        )

    size_name = api["sizeType"].get("name", "") if isinstance(api.get("sizeType"), dict) else ""
    ctype_name = (
        api["creatureType"].get("name", "") if isinstance(api.get("creatureType"), dict) else ""
    )

    doc = {
        "dexterity": "" if api.get("dexterity") is None else str(api["dexterity"]),
        "ac": build_ac(api),
        "intelligence": "" if api.get("intelligence") is None else str(api["intelligence"]),
        "melee": clean_html(api.get("meleeAttacks")),
        "url": (existing_doc or {}).get("url") or f"{BASE_URL}/bestiary/beast/{alias}",
        "cr": "" if api.get("cr") is None else str(api["cr"]),
        "xp": "" if api.get("exp") is None else str(api["exp"]),
        "speed": clean_html(api.get("speed")),
        "alignment": str(api.get("alignment") or "").strip(),
        "size": str(size_name).strip(),
        "strength": "" if api.get("strength") is None else str(api["strength"]),
        "constitution": "" if api.get("constitution") is None else str(api["constitution"]),
        "space": clean_html(api.get("space")),
        "treasure": clean_html(api.get("treasure")),
        "init": fmt_signed(api.get("initiative")),
        "environment": clean_html(api.get("environment")),
        "source": (existing_doc or {}).get("source") or book_display,
        "charisma": "" if api.get("charisma") is None else str(api["charisma"]),
        "fortitude": fmt_signed(api.get("fortitude")),
        "type": "creature",
        "feats": clean_html(api.get("feats")),
        "senses": "; ".join(senses),
        "sections": sections,
        "hp": hp,
        "reach": clean_html(api.get("reach")),
        "wisdom": "" if api.get("wisdom") is None else str(api["wisdom"]),
        "creature_type": str(ctype_name).strip(),
        "name": str(api.get("name") or "").strip(),
        "base_attack": fmt_signed(api.get("baseAttack")),
        "skills": clean_html(api.get("skills")),
        "reflex": fmt_signed(api.get("reflex")),
        "cmd": cmd_val,
        "cmb": cmb_val,
        "will": will_val,
        "subtype": "familiar",
        "organization": clean_html(api.get("organization")),
    }

    if api.get("engName"):
        doc["engName"] = str(api["engName"]).strip()

    helpers = api.get("helpers")
    if isinstance(helpers, list) and helpers:
        ordered = sorted(
            (h for h in helpers if isinstance(h, dict) and str(h.get("name") or "").strip()),
            key=lambda h: (0 if h.get("isMain") else 1),
        )
        names = [str(h["name"]).strip() for h in ordered]
        if names:
            doc["translator"] = ", ".join(names)

    return doc, []
def load_catalog() -> tuple[list[dict], bool]:
    for url in LIST_ENDPOINTS:
        is_dedicated = "familiar" in url.lower()
        try:
            payload = fetch_json(url)
            if isinstance(payload, list) and payload:
                print(f"Каталог загружен из {url}: записей={len(payload)}", flush=True)
                return payload, is_dedicated
            if isinstance(payload, dict):
                for key in ("items", "data", "familiars", "beasts", "results", "list"):
                    val = payload.get(key)
                    if isinstance(val, list) and val:
                        print(f"Каталог загружен из {url} ({key}): записей={len(val)}", flush=True)
                        return val, is_dedicated
        except Exception as exc:
            print(f"Пропуск {url}: {exc}", flush=True)
    return [], False

def fetch_familiar_info(alias: str) -> dict | None:
    encoded = urllib.parse.quote(alias)
    for prefix in INFO_ENDPOINTS:
        try:
            data = fetch_json(prefix + encoded)
            if isinstance(data, dict) and (data.get("id") or data.get("name")):
                return data
        except Exception:
            continue
    return None

def collect_local_familiar_files(*roots: str) -> dict[str, list[str]]:
    by_filename: dict[str, list[str]] = {}
    for root in roots:
        if not os.path.isdir(safe_path(root)):
            continue
        for cur_root, _, files in os.walk(safe_path(root)):
            norm = cur_root.replace("\\", "/").lower()
            if not (norm.endswith("/familiar") or "/familiar/" in norm):
                continue
            for fname in files:
                low = fname.lower()
                if low.startswith("familiar_") and low.endswith(".json"):
                    full = os.path.join(cur_root, fname).removeprefix("\\\\?\\")
                    by_filename.setdefault(low, []).append(full)
    return by_filename

def main() -> None:
    catalog, is_dedicated = load_catalog()
    if not catalog:
        print("Список фамильяров не получен — проверь URL эндпоинта.", flush=True)
        return

    updated = 0
    skipped_not_familiar = 0
    skipped_exists = 0
    errors = 0
    matched_filenames: set[str] = set()
    report: list[str] = []

    for idx, entry in enumerate(catalog, 1):
        if not isinstance(entry, dict):
            continue
        alias = str(entry.get("alias") or entry.get("slug") or "").strip()
        if not alias:
            continue

        if not looks_like_familiar(entry, is_dedicated):
            skipped_not_familiar += 1
            continue

        api = fetch_familiar_info(alias)
        time.sleep(REQUEST_DELAY)
        if not api:
            errors += 1
            report.append(f"[ERR] {alias}")
            continue

        if api.get("cr") is None and api.get("childs"):
            skipped_not_familiar += 1
            continue

        book_slug, book_display = extract_book_info(entry)
        if book_slug == "other_sources":
            book_slug, book_display = extract_book_info(api)

        stem = slugify(api.get("engName") or alias, fallback=slugify(alias))
        stem = re.sub(r"^familiar_", "", stem)
        stem = STEM_OVERRIDES.get(stem, stem)
        out_path = os.path.join(RU_DIR, book_slug, "creature", "familiar", f"familiar_{stem}.json")
        matched_filenames.add(f"familiar_{stem}.json".lower())

        existing_doc = None
        if os.path.exists(safe_path(out_path)):
            if not OVERWRITE_EXISTING:
                skipped_exists += 1
                continue
            try:
                with open(safe_path(out_path), "r", encoding="utf-8") as f:
                    existing_doc = json.load(f)
            except Exception:
                existing_doc = None

        doc, _ = build_familiar_json(api, book_display, alias, existing_doc)

        if not DRY_RUN:
            os.makedirs(safe_path(os.path.dirname(out_path)), exist_ok=True)
            with open(safe_path(out_path), "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, indent=4)
                f.write("\n")

        updated += 1
        mode = "DRY" if DRY_RUN else "OK"
        report.append(f"[{mode}] {out_path} ({doc['name']})")
        if updated % 20 == 0:
            print(f"Прогресс {idx}/{len(catalog)}, обновлено={updated}", flush=True)

    local_familiars = collect_local_familiar_files(ENG_DIR, RU_DIR)
    missing_local = sorted(
        fname for fname in local_familiars.keys() if fname not in matched_filenames
    )

    report.append("")
    report.append(f"=== Не найдены в API локальные familiar_*.json ({len(missing_local)}) ===")
    for fname in missing_local:
        paths_note = " | ".join(local_familiars[fname])
        line = f"[MISS_LOCAL] {fname} -> {paths_note}"
        report.append(line)
        print(line, flush=True)

    summary = (
        f"Готово (DRY_RUN={DRY_RUN}): записей={updated}, пропущено не-фамильяров={skipped_not_familiar}, "
        f"уже существовало={skipped_exists}, ошибок={errors}"
    )
    report.append("")
    report.append(summary)
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(report))
    print(summary, flush=True)

if __name__ == "__main__":
    main()
