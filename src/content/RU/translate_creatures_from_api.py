import html
import json
import os
import re
import shutil
import time
import urllib.parse
import urllib.request

BASE_URL = "https://pathfinder.family"
BEAST_INFO_URL = BASE_URL + "/api/beastInfo?alias="
AFFLICTIONS_URL = BASE_URL + "/api/afflictions"
TRAPS_URL = BASE_URL + "/api/traps"
RU_DIR = "."
ENG_DIR = os.path.normpath(os.path.join("..", "ENG"))

EXCLUDED_BOOKS = {"monster_codex", "mythic_adventures", "technology_guide", "ultimate_magic"}
EXCLUDED_SUBFOLDERS = {"npc", "familiar"}

MANUAL_ALIASES = {
    "hippopotamus": "hippopotamusV1",
    "megafauna_gylptodon": "glyptodon",
    "jellyfish_deaths_head": "deathHeadJellyfish",
    "vodyanoi": "vodyanoi",
    "wolf-in-sheeps-clothing": "wolfInSheepClothing",
}

ALIGNMENT_RU = {
    "LG": "ПД", "NG": "НД", "CG": "ХД",
    "LN": "ПН", "N": "Н", "CN": "ХН",
    "LE": "ПЗ", "NE": "НЗ", "CE": "ХЗ",
}

SEX_RU = {"female": "женский", "male": "мужской"}

CONTRACTED_RU = {
    "injury": "ранение",
    "contact": "контакт",
    "ingested": "проглатывание",
    "inhaled": "вдыхание",
}

AFFLICTION_KEYS = {
    "contracted", "save", "onset", "frequency",
    "effect", "initial_effect", "secondary_effect", "cure",
}
TRAP_KEYS = {"trap_type", "trigger", "reset", "disable_device", "perception"}

ABILITY_TYPE_RU = {"extraordinary": "Экс", "supernatural": "Св", "spell-like": "Пс"}

SUBTYPE_RU = {
    "native": "местный", "aquatic": "подводный", "extraplanar": "экстрапланарный",
    "good": "добрый", "evil": "злой", "lawful": "принципиальный", "chaotic": "хаотичный",
    "fire": "огненный", "cold": "холодный", "air": "воздушный", "earth": "земляной",
    "water": "водный", "shapechanger": "перевёртыш", "augmented": "усиленный",
    "swarm": "рой", "humanoid": "гуманоид", "giant": "великан", "goblinoid": "гоблиноид",
    "reptilian": "рептилоид", "elf": "эльф", "dwarf": "дварф", "gnome": "гном",
    "halfling": "полурослик", "orc": "орк", "angel": "ангел", "archon": "архон",
    "azata": "азата", "demon": "демон", "devil": "дьявол", "daemon": "даймон",
    "elemental": "элементаль", "incorporal": "бесплотный", "incorporeal": "бесплотный",
}

STATIC_LABELS_RU = {
    "special abilities": "Особые способности", "see also": "См. также",
    "normal speed": "Обычная скорость", "slow speed": "Медленная скорость",
    "darkvision": "Ночное зрение", "low-light vision": "Сумеречное зрение",
    "skilled": "Одарённость", "languages": "Языки",
    "spell-like ability": "Псевдозаклинание", "spell-like abilities": "Псевдозаклинания",
    "weapon familiarity": "Знакомство с оружием",
    "light sensitivity": "Светочувствительность", "light blindness": "Светобоязнь",
}

BLOCKED_BARE_SUBTYPES = {
    "giant", "ghost", "ogre", "dragon", "dog", "hag", "ray", "siren",
    "bat", "rat", "crab", "leech", "spider", "wasp", "bee", "centipede",
    "amoeba", "cockroach", "jellyfish", "tick", "snake", "swarm",
    "greater", "lesser", "dire", "elder", "young", "adult", "ancient",
}

STOP_WORDS = {"of", "the", "a", "an", "in"}
DRAGON_GROUP_WORDS = {"chromatic", "metallic", "primal", "imperial", "outer"}

DRY_RUN = False
REPORT_FILE = "inplace_diff_report.txt"
REQUEST_TIMEOUT = 15
REQUEST_DELAY = 0.03

def safe_path(path: str) -> str:
    full_path = os.path.abspath(path)
    if os.name == "nt" and not full_path.startswith("\\\\?\\"):
        return "\\\\?\\" + full_path
    return full_path

def schema_signature(node):
    if isinstance(node, dict):
        return {k: schema_signature(v) for k, v in node.items()}
    if isinstance(node, list):
        return [schema_signature(item) for item in node]
    return type(node).__name__

def norm_key(text: str) -> str:
    plain = re.sub(r"<[^>]+>", " ", str(text or ""))
    plain = html.unescape(plain).replace("\u00a0", " ").replace("’", "'")
    return re.sub(r"\s+", " ", plain).strip().rstrip(":").lower()

def clean_html(raw) -> str:
    if raw is None:
        return ""
    text = str(raw).strip()
    if not text:
        return ""
    text = re.sub(r"<a\b[^>]*>(.*?)</a>", r"\1", text, flags=re.IGNORECASE | re.DOTALL)
    return text.strip()
def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))

def build_eng_index(url: str) -> dict[str, dict]:
    index: dict[str, dict] = {}
    try:
        items = fetch_json(url)
    except Exception:
        return index
    if not isinstance(items, list):
        return index
    for row in items:
        if not isinstance(row, dict):
            continue
        key = norm_key(row.get("engName") or "")
        if key:
            index.setdefault(key, row)
    return index

def format_contracted(row: dict) -> str:
    sec = row.get("secondaryTypes")
    if isinstance(sec, list) and sec:
        names = [
            str(t.get("name") or "").strip().lower()
            for t in sec
            if isinstance(t, dict) and t.get("name")
        ]
        if names:
            return ", ".join(names)
    main_type = row.get("mainType")
    if isinstance(main_type, dict) and main_type.get("name"):
        return str(main_type["name"]).strip().lower()
    return ""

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

def translate_alignment(raw: str) -> str:
    return ALIGNMENT_RU.get((raw or "").strip().upper(), raw)

def translate_subtype(raw: str) -> str:
    parts = [p.strip() for p in (raw or "").split(",") if p.strip()]
    return ", ".join(" ".join(SUBTYPE_RU.get(w.lower(), w) for w in p.split()) for p in parts)

def norm_tokens(text: str) -> set[str]:
    clean = re.sub(r"\([^)]*\)", "", text or "")
    clean = re.sub(r"['’]s\b", "", clean, flags=re.IGNORECASE).lower()
    return {w for w in re.findall(r"[a-z0-9]+", clean) if w not in STOP_WORDS}

def is_valid_api_match(eng_title: str, stem: str, api: dict) -> bool:
    if stem.lower() in MANUAL_ALIASES:
        return True
    actual = norm_tokens(str(api.get("engName") or ""))
    if not actual:
        return False

    expected = norm_tokens(eng_title)
    if "dragon" in expected:
        expected -= DRAGON_GROUP_WORDS
    if expected and expected.issubset(actual):
        return True

    clean = re.sub(r"\([^)]*\)", "", eng_title or "").strip()
    if "," in clean:
        parts = [p.strip() for p in clean.split(",") if p.strip()]
        if len(parts) == 2:
            right = norm_tokens(parts[1])
            if right and not (len(right) == 1 and next(iter(right)) in BLOCKED_BARE_SUBTYPES):
                return right == actual
    return False

def _add_variants(candidates: list[str], phrase: str) -> None:
    cleaned = re.sub(r"['’]s\b", "", phrase or "", flags=re.IGNORECASE)
    for variant in (phrase or "", cleaned):
        words = re.findall(r"[A-Za-z0-9]+", variant)
        if not words:
            continue
        camel = words[0].lower() + "".join(w.capitalize() for w in words[1:])
        joined = "".join(w.lower() for w in words)
        snake = "_".join(w.lower() for w in words)
        for item in (camel, joined, snake):
            if item not in candidates:
                candidates.append(item)

def build_aliases(eng_title: str, stem: str) -> list[str]:
    candidates: list[str] = []
    if stem.lower() in MANUAL_ALIASES:
        candidates.append(MANUAL_ALIASES[stem.lower()])
    title_no_parens = re.sub(r"\([^)]*\)", "", eng_title or "").strip()
    stem_clean = stem.replace("_", " ").replace("-", " ").strip()
    _add_variants(candidates, title_no_parens)
    _add_variants(candidates, stem_clean)
    if "," in title_no_parens:
        parts = [p.strip() for p in title_no_parens.split(",") if p.strip()]
        if len(parts) == 2:
            a, b = parts
            _add_variants(candidates, f"{b} {a}")
            _add_variants(candidates, b)
        elif len(parts) == 3:
            a, b, c = parts
            _add_variants(candidates, f"{b} {a} {c}")
            _add_variants(candidates, f"{c} {b} {a}")
            _add_variants(candidates, f"{c} {a}")
            _add_variants(candidates, f"{b} {a}")
            _add_variants(candidates, f"{b} {c}")
            _add_variants(candidates, c)
        elif len(parts) >= 4:
            a, _, c = parts[0], parts[1], parts[2]
            rest = " ".join(parts[3:])
            _add_variants(candidates, f"{c} {a} {rest}")
            _add_variants(candidates, f"{rest} {c} {a}")
            _add_variants(candidates, f"{c} {a}")
            _add_variants(candidates, " ".join(parts[1:]))
    return candidates

def parse_special_abilities(html_text: str) -> list[tuple[str, str]]:
    cleaned = clean_html(html_text)
    if not cleaned:
        return []
    blocks = re.findall(r"<p\b[^>]*>(.*?)</p>", cleaned, flags=re.IGNORECASE | re.DOTALL)
    parsed: list[tuple[str, str]] = []
    for block in blocks:
        m = re.match(r"^\s*<b\b[^>]*>(.*?)</b>\s*(.*)$", block.strip(), flags=re.IGNORECASE | re.DOTALL)
        if m:
            title = re.sub(r"<[^>]+>", "", m.group(1)).strip().rstrip(":").strip()
            parsed.append((title, m.group(2).strip()))
        elif parsed:
            prev_t, prev_b = parsed[-1]
            parsed[-1] = (prev_t, f"{prev_b} <p>{block.strip()}</p>".strip())
    return parsed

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
        ("acArmor", "броня"), ("acShield", "щит"), ("acNatural", "естественная"),
        ("acDodge", "уклонение"), ("acDeflection", "отклонение"), ("acInsight", "проницательность"),
        ("acWisdom", "Мдр"), ("acProfane", "скверна"), ("acMonk", "монах"), ("acRage", "ярость"),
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
def replace_inplace(
    node: dict,
    api: dict | None,
    afflictions: dict[str, dict],
    traps: dict[str, dict],
    sub_stats: dict[str, int],
) -> int:
    changes = 0

    def set_if_str(obj: dict, key: str, new_val: str) -> None:
        nonlocal changes
        if not new_val:
            return
        if key in obj and isinstance(obj[key], str) and obj[key] != new_val:
            obj[key] = new_val
            changes += 1

    if isinstance(node.get("alignment"), str):
        set_if_str(node, "alignment", translate_alignment(node["alignment"]))
    if isinstance(node.get("creature_subtype"), str):
        set_if_str(node, "creature_subtype", translate_subtype(node["creature_subtype"]))
    if isinstance(node.get("sex"), str):
        set_if_str(node, "sex", SEX_RU.get(node["sex"].strip().lower(), node["sex"]))

    if api:
        set_if_str(node, "name", str(api.get("name") or "").strip())
        set_if_str(node, "description", clean_html(api.get("description")))
        set_if_str(node, "super_race", clean_html(api.get("fullCreatureType")))
        if api.get("exp") is not None:
            set_if_str(node, "xp", str(api["exp"]))
        if isinstance(api.get("sizeType"), dict):
            set_if_str(node, "size", str(api["sizeType"].get("name") or "").strip())
        if isinstance(api.get("creatureType"), dict):
            set_if_str(node, "creature_type", str(api["creatureType"].get("name") or "").strip())
        if api.get("initiative") is not None:
            set_if_str(node, "init", fmt_signed(api["initiative"]))

        senses = []
        if api.get("senses"):
            senses.append(clean_html(api["senses"]))
        if api.get("perception") is not None:
            perc = f"Внимание {fmt_signed(api['perception'])}"
            if api.get("perceptionComment"):
                perc += f" ({clean_html(api['perceptionComment'])})"
            senses.append(perc)
        set_if_str(node, "senses", "; ".join(senses))
        set_if_str(node, "aura", clean_html(api.get("aura")))
        set_if_str(node, "ac", build_ac(api))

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
            set_if_str(node, "hp", hp)

        if api.get("fortitude") is not None:
            set_if_str(node, "fortitude", fmt_signed(api["fortitude"]))
        if api.get("reflex") is not None:
            set_if_str(node, "reflex", fmt_signed(api["reflex"]))
        if api.get("will") is not None:
            will_val = fmt_signed(api["will"])
            if api.get("willComment"):
                will_val += f" ({clean_html(api['willComment'])})"
            set_if_str(node, "will", will_val)

        if api.get("baseAttack") is not None:
            set_if_str(node, "base_attack", fmt_signed(api["baseAttack"]))
        if api.get("combatManeuverBonus") is not None:
            cmb_val = fmt_signed(api["combatManeuverBonus"])
            if api.get("combatManeuverBonusComment"):
                cmb_val += f" ({clean_html(api['combatManeuverBonusComment'])})"
            set_if_str(node, "cmb", cmb_val)
        if api.get("combatManeuverDefense") is not None:
            cmd_val = str(api["combatManeuverDefense"]).strip()
            if api.get("combatManeuverDefenseComment"):
                cmd_val += f" ({clean_html(api['combatManeuverDefenseComment'])})"
            set_if_str(node, "cmd", cmd_val)

        for src, dst in (
            ("defensiveAbilities", "defensive_abilities"), ("damageResist", "dr"),
            ("immune", "immune"), ("resist", "resist"), ("spellResist", "sr"),
            ("weaknesses", "weaknesses"), ("speed", "speed"), ("meleeAttacks", "melee"),
            ("rangedAttacks", "ranged"), ("space", "space"), ("reach", "reach"),
            ("specialAttacks", "special_attacks"), ("feats", "feats"), ("skills", "skills"),
            ("skillsRacialModifiers", "racial_modifiers"), ("languages", "languages"),
            ("specialQualities", "special_qualities"), ("gear", "gear"),
            ("combatGear", "combat_gear"), ("otherGear", "other_gear"),
            ("environment", "environment"), ("organization", "organization"), ("treasure", "treasure"),
        ):
            set_if_str(node, dst, clean_html(api.get(src)))

        if isinstance(node.get("spells"), list):
            sla_html = clean_html(api.get("spellLikeAbilities"))
            prep_html = clean_html(api.get("spellsPrepared"))
            if prep_html and api.get("domains"):
                prep_html += f"\n<p><b>Сферы:</b> {clean_html(api['domains'])}</p>"
            known_html = clean_html(api.get("spellsKnown"))
            for spell_obj in node["spells"]:
                if isinstance(spell_obj, dict):
                    for sk in list(spell_obj.keys()):
                        sk_low = norm_key(sk)
                        if "spell-like" in sk_low and sla_html:
                            set_if_str(spell_obj, sk, sla_html)
                        elif "prepared" in sk_low and prep_html:
                            set_if_str(spell_obj, sk, prep_html)
                        elif "known" in sk_low and known_html:
                            set_if_str(spell_obj, sk, known_html)

    abilities_pool = parse_special_abilities(api.get("specialAbilities") or "") if api else []
    lore_raw = clean_html((api.get("fullDescription") or api.get("rootPageDescription") or "") if api else "")
    lore_paragraphs = [
        f"<p>{p.strip()}</p>"
        for p in re.findall(r"<p\b[^>]*>(.*?)</p>", lore_raw, flags=re.IGNORECASE | re.DOTALL)
        if p.strip()
    ]
    ability_cursor = 0
    lore_cursor = 0

    def walk_tree(cur) -> None:
        nonlocal ability_cursor, lore_cursor
        if isinstance(cur, list):
            for item in cur:
                walk_tree(item)
            return
        if not isinstance(cur, dict):
            return

        if isinstance(cur.get("ability_types"), dict):
            ab_type = cur["ability_types"].get("ability_type")
            if isinstance(ab_type, str):
                mapped = ABILITY_TYPE_RU.get(ab_type.strip().lower(), "")
                if mapped:
                    set_if_str(cur["ability_types"], "ability_type", mapped)

        raw_name = cur.get("name")
        lookup_name = norm_key(cur.get("engName") or raw_name or "")
        cur_keys = set(cur.keys())

        if isinstance(raw_name, str) and lookup_name in STATIC_LABELS_RU:
            set_if_str(cur, "name", STATIC_LABELS_RU[lookup_name])

        is_ability_node = (
            cur.get("type") == "ability"
            or isinstance(cur.get("ability_types"), dict)
        )
        if is_ability_node and ability_cursor < len(abilities_pool):
            ru_ab_name, ru_ab_body = abilities_pool[ability_cursor]
            ability_cursor += 1
            set_if_str(cur, "name", ru_ab_name)
            set_if_str(cur, "body", ru_ab_body)
        elif (
            cur.get("type") == "section"
            and not cur.get("name")
            and not cur.get("subtype")
            and not cur.get("sections")
            and isinstance(cur.get("body"), str)
            and lore_cursor < len(lore_paragraphs)
        ):
            set_if_str(cur, "body", lore_paragraphs[lore_cursor])
            lore_cursor += 1

        if lookup_name and (cur_keys & AFFLICTION_KEYS):
            row = afflictions.get(lookup_name)
            if row:
                sub_stats["afflictions"] += 1
                set_if_str(cur, "name", clean_html(row.get("name")))
                set_if_str(cur, "contracted", format_contracted(row))
                set_if_str(cur, "save", clean_html(row.get("save")))
                set_if_str(cur, "onset", clean_html(row.get("onset")))
                set_if_str(cur, "frequency", clean_html(row.get("frequency")))
                set_if_str(cur, "effect", clean_html(row.get("effect")))
                set_if_str(cur, "initial_effect", clean_html(row.get("initialEffect")))
                set_if_str(cur, "secondary_effect", clean_html(row.get("secondaryEffect")))
                set_if_str(cur, "cure", clean_html(row.get("cure")))
                set_if_str(cur, "body", clean_html(row.get("description")))

        if isinstance(cur.get("contracted"), str):
            mapped_c = CONTRACTED_RU.get(cur["contracted"].strip().lower(), "")
            if mapped_c:
                set_if_str(cur, "contracted", mapped_c)

        if lookup_name and (cur_keys & TRAP_KEYS):
            row = traps.get(lookup_name)
            if row:
                sub_stats["traps"] += 1
                set_if_str(cur, "name", clean_html(row.get("name")))
                set_if_str(cur, "trap_type", clean_html(row.get("type")))
                if row.get("dcPerception") is not None:
                    set_if_str(cur, "perception", f"СЛ {row['dcPerception']}")
                if row.get("dcDisableDevice") is not None:
                    set_if_str(cur, "disable_device", f"СЛ {row['dcDisableDevice']}")
                set_if_str(cur, "trigger", clean_html(row.get("trigger")))
                set_if_str(cur, "reset", clean_html(row.get("reset")))
                set_if_str(cur, "effect", clean_html(row.get("effect")))

        for val in cur.values():
            if isinstance(val, (dict, list)):
                walk_tree(val)

    if isinstance(node.get("sections"), list):
        walk_tree(node["sections"])

    return changes
def restore_from_eng() -> dict[str, list[str]]:
    by_book: dict[str, list[str]] = {}
    restored = 0

    for root, _, files in os.walk(ENG_DIR):
        parts = os.path.normpath(root).split(os.sep)
        lower_parts = [p.lower() for p in parts]
        if "creature" not in lower_parts:
            continue
        cr_idx = lower_parts.index("creature")
        if cr_idx < 1 or any(sub in EXCLUDED_SUBFOLDERS for sub in lower_parts[cr_idx + 1 :]):
            continue
        book = parts[cr_idx - 1]
        if book.lower() in EXCLUDED_BOOKS:
            continue

        for fname in sorted(files):
            if not fname.endswith(".json"):
                continue
            eng_path = os.path.join(root, fname)
            rel = os.path.relpath(eng_path, ENG_DIR)
            ru_path = os.path.join(RU_DIR, rel)
            os.makedirs(safe_path(os.path.dirname(ru_path)), exist_ok=True)
            shutil.copyfile(safe_path(eng_path), safe_path(ru_path))
            restored += 1
            by_book.setdefault(book, []).append(ru_path)

    print(f"Восстановлено из ENG в RU: {restored} файлов", flush=True)
    return by_book

def main() -> None:
    afflictions = build_eng_index(AFFLICTIONS_URL)
    traps = build_eng_index(TRAPS_URL)
    print(f"Справочники API: afflictions={len(afflictions)}, traps={len(traps)}", flush=True)

    by_book = restore_from_eng()
    total_files = sum(len(v) for v in by_book.values())
    print(f"Книг: {len(by_book)}, всего файлов creature: {total_files}", flush=True)

    cache: dict[str, dict | None] = {}
    sub_stats = {"afflictions": 0, "traps": 0}
    report: list[str] = []
    updated_files = 0
    skipped_schema = 0

    for book_idx, (book, files_list) in enumerate(sorted(by_book.items()), 1):
        started = time.time()
        book_updated = 0

        for fpath in files_list:
            rel = os.path.relpath(fpath, RU_DIR)
            with open(safe_path(fpath), "r", encoding="utf-8") as f:
                data = json.load(f)

            before_sig = schema_signature(data)
            eng_title = str(data.get("engName") or data.get("name") or "").strip()
            stem = os.path.splitext(os.path.basename(fpath))[0]

            matched_api = None
            for alias in build_aliases(eng_title, stem):
                if alias not in cache:
                    try:
                        res = fetch_json(BEAST_INFO_URL + urllib.parse.quote(alias))
                        cache[alias] = res if isinstance(res, dict) and res.get("id") else None
                    except Exception:
                        cache[alias] = None
                    time.sleep(REQUEST_DELAY)
                api = cache[alias]
                if api and is_valid_api_match(eng_title, stem, api):
                    matched_api = api
                    break

            changed = replace_inplace(data, matched_api, afflictions, traps, sub_stats)
            if changed == 0:
                continue

            if schema_signature(data) != before_sig:
                skipped_schema += 1
                report.append(f"[BLOCKED SCHEMA] {rel}")
                continue

            book_updated += 1
            updated_files += 1
            report.append(f"[OK] {rel}: заменено полей={changed}")
            if not DRY_RUN:
                with open(safe_path(fpath), "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)

        elapsed = time.time() - started
        print(
            f"[{book_idx}/{len(by_book)}] Обработал книгу {book}: "
            f"обновлено={book_updated}/{len(files_list)} ({elapsed:.1f} с)",
            flush=True,
        )
        with open(REPORT_FILE, "w", encoding="utf-8") as f:
            f.write("\n".join(report))

    summary = (
        f"Готово: обновлено файлов={updated_files}, "
        f"совпадений afflictions={sub_stats['afflictions']}, traps={sub_stats['traps']}, "
        f"заблокировано по схеме={skipped_schema}"
    )
    report.append(summary)
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(report))
    print(summary, flush=True)

if __name__ == "__main__":
    main()
