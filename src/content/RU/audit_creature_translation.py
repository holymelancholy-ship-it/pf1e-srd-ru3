import html
import json
import os
import re
from collections import Counter, defaultdict

RU_DIR = "."
ENG_DIR = os.path.normpath(os.path.join("..", "ENG"))
REPORT_FILE = "translation_audit_report.txt"

EXCLUDED_BOOKS = {
    "monster_codex",
    "mythic_adventures",
    "technology_guide",
    "ultimate_magic",
}
EXCLUDED_SUBFOLDERS = {"npc", "familiar"}

SKIP_KEYS = {
    "type",
    "url",
    "source",
    "subtype",
    "cr",
    "mr",
    "strength",
    "dexterity",
    "constitution",
    "intelligence",
    "wisdom",
    "charisma",
    "base_attack",
    "cmb",
    "cmd",
    "init",
    "fortitude",
    "reflex",
    "will",
    "xp",
}
IGNORED_WORDS = {"d", "x", "ft", "lb", "lbs", "gp", "sp", "cp", "dc", "cl", "hd", "hp", "ac"}

CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
LATIN_WORD_RE = re.compile(r"[A-Za-z]+")
TAG_RE = re.compile(r"<[^>]+>")
DICE_RE = re.compile(r"\b\d+d\d+\b", flags=re.IGNORECASE)

def safe_path(path: str) -> str:
    full_path = os.path.abspath(path)
    if os.name == "nt" and not full_path.startswith("\\\\?\\"):
        return "\\\\?\\" + full_path
    return full_path

def remaining_latin_words(raw: str) -> list[str]:
    text = TAG_RE.sub(" ", raw)
    text = html.unescape(text)
    text = DICE_RE.sub(" ", text)
    return [w for w in LATIN_WORD_RE.findall(text) if w.lower() not in IGNORED_WORDS]

def collect_untranslated(ru_node, eng_node, path: str, out: list[tuple[str, str]]) -> None:
    if isinstance(ru_node, dict) and isinstance(eng_node, dict):
        for k, ru_val in ru_node.items():
            if k in SKIP_KEYS or k not in eng_node:
                continue
            next_path = f"{path}.{k}".lstrip(".")
            collect_untranslated(ru_val, eng_node[k], next_path, out)
    elif isinstance(ru_node, list) and isinstance(eng_node, list):
        for idx, (ru_item, eng_item) in enumerate(zip(ru_node, eng_node)):
            collect_untranslated(ru_item, eng_item, f"{path}[{idx}]", out)
    elif isinstance(ru_node, str) and isinstance(eng_node, str):
        words = remaining_latin_words(ru_node)
        if words:
            sample = " ".join(dict.fromkeys(words[:6]))
            out.append((path, sample))

def norm_field_path(path: str) -> str:
    return re.sub(r"\[\d+\]", "[]", path)

def main() -> None:
    by_book = defaultdict(lambda: {"full": 0, "partial": 0, "none": 0})
    field_counter: Counter[str] = Counter()
    not_translated_files: list[str] = []
    partial_files: list[str] = []

    for root, _, files in os.walk(RU_DIR):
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
            ru_path = os.path.join(root, fname)
            rel = os.path.relpath(ru_path, RU_DIR)
            eng_path = os.path.join(ENG_DIR, rel)
            if not os.path.exists(safe_path(eng_path)):
                continue

            with open(safe_path(ru_path), "r", encoding="utf-8") as f:
                ru_data = json.load(f)
            with open(safe_path(eng_path), "r", encoding="utf-8") as f:
                eng_data = json.load(f)

            ru_name = str(ru_data.get("name") or "")
            eng_name = str(eng_data.get("name") or "")
            if not CYRILLIC_RE.search(ru_name):
                by_book[book]["none"] += 1
                not_translated_files.append(f"{rel} ({eng_name})")
                continue

            leftovers: list[tuple[str, str]] = []
            collect_untranslated(ru_data, eng_data, "", leftovers)
            if not leftovers:
                by_book[book]["full"] += 1
            else:
                by_book[book]["partial"] += 1
                seen_norm = set()
                for fpath_key, _ in leftovers:
                    nk = norm_field_path(fpath_key)
                    if nk not in seen_norm:
                        seen_norm.add(nk)
                        field_counter[nk] += 1
                preview = ", ".join(f"{p} ({s})" for p, s in leftovers[:5])
                partial_files.append(f"{rel} — {ru_name}: {preview}")

    total_full = sum(v["full"] for v in by_book.values())
    total_partial = sum(v["partial"] for v in by_book.values())
    total_none = sum(v["none"] for v in by_book.values())

    lines = [
        f"Итого: полностью={total_full}, частично={total_partial}, не переведено={total_none}",
        "",
        "По книгам:",
    ]
    for book in sorted(by_book):
        s = by_book[book]
        line = (
            f"  {book}: полностью={s['full']}, "
            f"частично={s['partial']}, не переведено={s['none']}"
        )
        lines.append(line)
        print(line, flush=True)

    print(lines[0], flush=True)
    lines.append("")
    lines.append("Топ полей с оставшейся латиницей:")
    for key_path, cnt in field_counter.most_common(25):
        lines.append(f"  {key_path}: {cnt}")

    lines.append("")
    lines.append(f"Не переведено ({len(not_translated_files)}):")
    lines.extend(f"  {item}" for item in not_translated_files)

    lines.append("")
    lines.append(f"Частично переведено ({len(partial_files)}):")
    lines.extend(f"  {item}" for item in partial_files)

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"Полный отчёт сохранён в {REPORT_FILE}", flush=True)

if __name__ == "__main__":
    main()
