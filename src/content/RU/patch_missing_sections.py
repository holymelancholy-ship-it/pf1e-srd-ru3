import copy
import json
import os

ENG_DIR = r"C:\Soft\Git\pf1e-srd-ru3\src\content\ENG"
RU_DIR = r"C:\Soft\Git\pf1e-srd-ru3\src\content\RU"

DRY_RUN = False
REPORT_FILE = "sync_missing_report.txt"

IGNORE_KEYS = {
    "engName", "eng_name", "translator", "translator_ru", "helpers",
    "feat_types", "target", "area", "effect", "effects", "subschool_text",
    "spell_resistance", "casting_time", "duration", "range",
    "saving_throw", "component_text", "trait_type", "trait_parent_type",
    "attribute_ru", "is_base", "companion_category", "body", "description",
}


def safe_path(path: str) -> str:
    full = os.path.abspath(path)
    if os.name == "nt" and not full.startswith("\\\\?\\"):
        return "\\\\?\\" + full
    return full


def merge_missing(ru_node, eng_node, prefix: str, added: list[str]):
    if isinstance(eng_node, dict) and isinstance(ru_node, dict):
        out = copy.deepcopy(ru_node)
        for k, eng_val in eng_node.items():
            if k in IGNORE_KEYS:
                continue
            path_key = f"{prefix}.{k}" if prefix else k
            if k not in out:
                out[k] = copy.deepcopy(eng_val)
                added.append(path_key)
            else:
                out[k] = merge_missing(out[k], eng_val, path_key, added)
        return out

    if isinstance(eng_node, list) and isinstance(ru_node, list):
        out_list = copy.deepcopy(ru_node)
        for idx in range(min(len(out_list), len(eng_node))):
            out_list[idx] = merge_missing(
                out_list[idx],
                eng_node[idx],
                f"{prefix}[{idx}]",
                added,
            )
        return out_list

    return ru_node


def main() -> None:
    report: list[str] = []
    touched = 0

    for cur_root, _, files in os.walk(safe_path(RU_DIR)):
        for fname in files:
            if not fname.lower().endswith(".json"):
                continue
            ru_abs = os.path.join(cur_root, fname)
            rel = os.path.relpath(ru_abs, safe_path(RU_DIR))
            eng_abs = safe_path(os.path.join(ENG_DIR, rel))
            if not os.path.isfile(eng_abs):
                continue

            with open(ru_abs, "r", encoding="utf-8") as f:
                ru_doc = json.load(f)
            with open(eng_abs, "r", encoding="utf-8") as f:
                eng_doc = json.load(f)

            added: list[str] = []
            patched = merge_missing(ru_doc, eng_doc, "", added)
            if not added:
                continue

            if not DRY_RUN:
                with open(ru_abs, "w", encoding="utf-8") as f:
                    json.dump(patched, f, ensure_ascii=False, indent=4)
                    f.write("\n")

            touched += 1
            mode = "DRY" if DRY_RUN else "OK"
            tail = " ..." if len(added) > 12 else ""
            report.append(f"[{mode}] {rel}: +{', +'.join(added[:12])}{tail}")

    summary = f"Готово (DRY_RUN={DRY_RUN}): файлов обновлено={touched}"
    report.append("")
    report.append(summary)
    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(report))
    print(summary)
    for line in report[:20]:
        print(line)


if __name__ == "__main__":
    main()
