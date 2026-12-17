import json
import os

ENG_DIR = r"C:\Soft\Git\pf1e-srd-ru3\src\content\ENG"
RU_DIR = r"C:\Soft\Git\pf1e-srd-ru3\src\content\RU"

SUBPATH = r""
IGNORE_KEYS = {
    "engName", "eng_name", "translator", "translator_ru", "helpers",
    "feat_types", "target", "area", "effect", "effects", "subschool_text",
    "spell_resistance", "casting_time", "duration", "range",
    "saving_throw", "component_text", "trait_type", "trait_parent_type",
    "attribute_ru", "is_base", "companion_category", "body", "description",
}
REPORT_FILE = "schema_diff_report.txt"


def safe_path(path: str) -> str:
    full = os.path.abspath(path)
    if os.name == "nt" and not full.startswith("\\\\?\\"):
        return "\\\\?\\" + full
    return full


def extract_paths(node, prefix: str = "") -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    if isinstance(node, dict):
        for k, v in node.items():
            if k in IGNORE_KEYS:
                continue
            p = f"{prefix}.{k}" if prefix else k
            out.setdefault(p, set()).add(type(v).__name__)
            if isinstance(v, (dict, list)):
                for sub_p, types in extract_paths(v, p).items():
                    out.setdefault(sub_p, set()).update(types)
    elif isinstance(node, list):
        p = f"{prefix}[]"
        for item in node:
            out.setdefault(p, set()).add(type(item).__name__)
            if isinstance(item, (dict, list)):
                for sub_p, types in extract_paths(item, p).items():
                    out.setdefault(sub_p, set()).update(types)
    return out


def main() -> None:
    scan_root = os.path.join(RU_DIR, SUBPATH) if SUBPATH else RU_DIR
    diffs: list[str] = []
    checked = 0
    no_eng = 0

    for cur_root, _, files in os.walk(safe_path(scan_root)):
        for fname in files:
            if not fname.lower().endswith(".json"):
                continue
            ru_abs = os.path.join(cur_root, fname)
            rel = os.path.relpath(ru_abs, safe_path(RU_DIR))
            eng_abs = safe_path(os.path.join(ENG_DIR, rel))
            if not os.path.isfile(eng_abs):
                no_eng += 1
                continue

            checked += 1
            with open(ru_abs, "r", encoding="utf-8") as f:
                ru_schema = extract_paths(json.load(f))
            with open(eng_abs, "r", encoding="utf-8") as f:
                eng_schema = extract_paths(json.load(f))

            missing = sorted(set(eng_schema) - set(ru_schema))
            if missing:
                diffs.append(f"[MISS] {rel} | нет в RU: {', '.join(missing)}")

    summary = f"Проверено пар: {checked}, с реальными пропусками: {len(diffs)}, без пары в ENG: {no_eng}"
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(diffs + ["", summary]))
    print(summary)
    for line in diffs[:30]:
        print(line)


if __name__ == "__main__":
    main()
