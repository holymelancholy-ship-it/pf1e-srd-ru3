import json
import os
import re
import time
import urllib.parse
import urllib.request

BASE_URL = "https://pathfinder.family"
BEAST_INFO_URL = BASE_URL + "/api/beastInfo?alias="
TARGET_DIR = "."  # Запускать внутри папки src\content\RU

DRY_RUN = True  # True — только отчёт без изменения файлов; False — записать переводы
PREVIEW_FILE = "creatures_preview.txt"
NOT_FOUND_FILE = "not_found_creatures.txt"
STRIP_LINKS = True


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def clean_html(raw) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if STRIP_LINKS:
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


def build_aliases(eng_title: str, stem: str) -> list[str]:
    candidates = []
    for source in (eng_title, stem.replace("_", " ").replace("-", " ")):
        words = re.findall(r"[A-Za-z0-9]+", source or "")
        if not words:
            continue
        camel = words[0].lower() + "".join(w.capitalize() for w in words[1:])
        lower_joined = "".join(w.lower() for w in words)
        snake = "_".join(w.lower() for w in words)
        for c in (camel, lower_joined, snake):
            if c and c not in candidates:
                candidates.append(c)
    return candidates


def build_ac(api: dict) -> str:
    if api.get("acString"):
        return clean_html(api["acString"])

    dex = api.get("dexterity")
    dex_mod = (int(dex) - 10) // 2 if isinstance(dex, int) else 0
    max_dex = api.get("maxAcDexterity")
    if isinstance(max_dex, int):
        dex_mod = min(dex_mod, max_dex)

    parts = []
    bonus_total = dex_mod
    if dex_mod:
        parts.append(f"{fmt_signed(dex_mod)} Лвк")

    fields = [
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
    ]
    for key, label in fields:
        val = api.get(key)
        if isinstance(val, int) and val != 0:
            bonus_total += val
            parts.append(f"{fmt_signed(val)} {label}")

    if not parts and not api.get("acDescription"):
        return ""

    total = 10 + bonus_total
    touch = 10 + dex_mod + sum(
        api.get(k) or 0
        for k in ("acDodge", "acDeflection", "acInsight", "acWisdom", "acProfane", "acMonk")
    )
    flat = total - max(dex_mod, 0) - max(api.get("acDodge") or 0, 0)
    details = f" ({', '.join(parts)})" if parts else ""
    extra = f"; {clean_html(api['acDescription'])}" if api.get("acDescription") else ""
    return f"{total}, касание {touch}, врасплох {flat}{details}{extra}"
def apply_api_data(data: dict, api: dict) -> None:
    if not data.get("engName") and data.get("name"):
        data["engName"] = data["name"]

    if api.get("name"):
        data["name"] = str(api["name"]).strip()
    if api.get("description"):
        data["description"] = clean_html(api["description"])
    if api.get("cr") is not None:
        data["cr"] = "1/2" if api["cr"] == 0.5 else ("1/3" if api["cr"] == 0.33 else ("1/4" if api["cr"] == 0.25 else str(api["cr"])))
    if api.get("exp") is not None:
        data["xp"] = str(api["exp"])

    if api.get("fullCreatureType"):
        data["super_race"] = clean_html(api["fullCreatureType"])
        data["alignment"] = ""
        data["creature_subtype"] = ""
    if isinstance(api.get("creatureType"), dict) and api["creatureType"].get("name"):
        data["creature_type_ru"] = str(api["creatureType"]["name"]).strip()
    if isinstance(api.get("sizeType"), dict) and api["sizeType"].get("name"):
        data["size"] = str(api["sizeType"]["name"]).strip()

    roles = [r.get("name").strip() for r in (api.get("roles") or []) if isinstance(r, dict) and r.get("name")]
    if roles:
        data["role"] = ", ".join(roles)

    childs = [c.get("name").strip() for c in (api.get("childs") or []) if isinstance(c, dict) and c.get("name")]
    if childs:
        data["other_members"] = ", ".join(childs)

    if api.get("initiative") is not None:
        data["init"] = fmt_signed(api["initiative"])

    senses_parts = []
    if api.get("senses"):
        senses_parts.append(clean_html(api["senses"]))
    if api.get("perception") is not None:
        perc = f"Внимание {fmt_signed(api['perception'])}"
        if api.get("perceptionComment"):
            perc += f" ({clean_html(api['perceptionComment'])})"
        senses_parts.append(perc)
    if senses_parts:
        data["senses"] = "; ".join(senses_parts)

    ac_line = build_ac(api)
    if ac_line:
        data["ac"] = ac_line

    if api.get("hitPoints") is not None:
        hp = str(api["hitPoints"])
        if api.get("hitPointsDescription"):
            hp += f" ({clean_html(api['hitPointsDescription'])})"
        if api.get("hitPointsComment"):
            hp += f" {clean_html(api['hitPointsComment'])}"
        data["hp"] = hp

    for src, dst in (("fortitude", "fortitude"), ("reflex", "reflex"), ("will", "will")):
        if api.get(src) is not None:
            data[dst] = fmt_signed(api[src])

    simple_map = [
        ("defensiveAbilities", "defensive_abilities"),
        ("damageResist", "dr"),
        ("immune", "immune"),
        ("resist", "resist"),
        ("spellResist", "sr"),
        ("weaknesses", "weaknesses"),
        ("speed", "speed"),
        ("meleeAttacks", "melee"),
        ("rangedAttacks", "ranged"),
        ("space", "space"),
        ("reach", "reach"),
        ("specialAttacks", "special_attacks"),
        ("feats", "feats"),
        ("skills", "skills"),
        ("skillsRacialModifiers", "racial_modifiers"),
        ("languages", "languages"),
        ("specialQualities", "special_qualities"),
        ("combatGear", "combat_gear"),
        ("otherGear", "other_gear"),
        ("environment", "environment"),
        ("organization", "organization"),
        ("treasure", "treasure"),
    ]
    for src, dst in simple_map:
        if api.get(src):
            data[dst] = clean_html(api[src])

    for src, dst in (
        ("baseAttack", "base_attack"),
        ("combatManeuverBonus", "cmb"),
        ("combatManeuverDefense", "cmd"),
    ):
        if api.get(src) is not None:
            data[dst] = str(api[src])

    if isinstance(api.get("terrain"), dict) and api["terrain"].get("name"):
        data["terrain"] = str(api["terrain"]["name"]).strip()
    if isinstance(api.get("climate"), dict) and api["climate"].get("name"):
        data["climate"] = str(api["climate"]["name"]).strip()

    spells_out = []
    if api.get("spellLikeAbilities"):
        spells_out.append({"spell-like abilities": clean_html(api["spellLikeAbilities"])})
    if api.get("spellsPrepared"):
        prep_html = clean_html(api["spellsPrepared"])
        if api.get("domains"):
            prep_html += f"\n<p><b>Сферы:</b> {clean_html(api['domains'])}</p>"
        spells_out.append({"spells prepared": prep_html})
    if api.get("spellsKnown"):
        spells_out.append({"spells known": clean_html(api["spellsKnown"])})
    if spells_out:
        data["spells"] = spells_out

    body_chunks = []
    if api.get("fullDescription"):
        body_chunks.append(clean_html(api["fullDescription"]))
    if api.get("specialAbilities"):
        body_chunks.append(clean_html(api["specialAbilities"]))
    if body_chunks:
        data["body"] = "\n".join(body_chunks)
        data["sections"] = []

    helpers = [h.get("name").strip() for h in (api.get("helpers") or []) if isinstance(h, dict) and h.get("name")]
    if helpers:
        data["translator"] = ", ".join(helpers)


def main():
    files_list = []
    for root, _, files in os.walk(TARGET_DIR):
        parts = [p.lower() for p in os.path.normpath(root).split(os.sep)]
        if "creature" not in parts:
            continue
        cr_idx = parts.index("creature")
        tail = parts[cr_idx + 1 :]
        if "npc" in tail:
            continue
        for fname in sorted(files):
            if fname.endswith(".json"):
                files_list.append(os.path.join(root, fname))

    cache: dict[str, dict | None] = {}
    preview = [f"Режим: {'DRY_RUN (без записи)' if DRY_RUN else 'ЗАПИСЬ В ФАЙЛЫ'}", ""]
    not_found = []
    ok = 0

    for fpath in files_list:
        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)

        eng_title = str(data.get("engName") or data.get("name") or "").strip()
        stem = os.path.splitext(os.path.basename(fpath))[0]
        rel = os.path.relpath(fpath, TARGET_DIR)

        matched_api = None
        used_alias = ""
        for alias in build_aliases(eng_title, stem):
            if alias not in cache:
                try:
                    res = fetch_json(BEAST_INFO_URL + urllib.parse.quote(alias))
                    cache[alias] = res if isinstance(res, dict) and res.get("id") else None
                except Exception:
                    cache[alias] = None
                time.sleep(0.08)
            if cache[alias]:
                matched_api = cache[alias]
                used_alias = alias
                break

        if not matched_api:
            not_found.append(f"{rel} ({eng_title})")
            continue

        ok += 1
        preview.append(f"[OK] {rel} -> {matched_api.get('name')} (alias={used_alias})")

        if not DRY_RUN:
            apply_api_data(data, matched_api)
            with open(fpath, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

    summary = f"Итого: найдено={ok}, не найдено={len(not_found)}, всего={len(files_list)}"
    preview.append("")
    preview.append(summary)
    with open(PREVIEW_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(preview))
    with open(NOT_FOUND_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(not_found))
    print(summary)


if __name__ == "__main__":
    main()
