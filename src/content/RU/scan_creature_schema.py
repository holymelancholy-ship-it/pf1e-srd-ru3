import json
import os
from collections import defaultdict

ENG_DIR = os.path.normpath(os.path.join("..", "ENG"))
REPORT_FILE = "creature_schema_report.txt"

EXCLUDED_BOOKS = {
    "monster_codex",
    "mythic_adventures",
    "technology_guide",
    "ultimate_magic",
}
EXCLUDED_SUBFOLDERS = {"npc", "familiar"}


def safe_path(path: str) -> str:
    full_path = os.path.abspath(path)
    if os.name == "nt" and not full_path.startswith("\\\\?\\"):
        return "\\\\?\\" + full_path
    return full_path


def short_sample(val) -> str:
    if isinstance(val, str):
        s = " ".join(val.split())
        return s[:90] + ("..." if len(s) > 90 else "")
    if isinstance(val, (int, float, bool)) or val is None:
        return repr(val)
    return ""


def collect_paths(node, prefix: str, seen_in_file: set[str], stats: dict) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            # Внутри spells ключи — это динамические заголовки блоков заклинаний
            norm_k = "<spell_block>" if prefix == "spells[]" else k
            path = f"{prefix}.{norm_k}".lstrip(".")
            seen_in_file.add(path)
            entry = stats[path]
            entry["types"].add(type(v).__name__)
            if prefix == "spells[]":
                entry["dynamic_keys"].add(k)
            if not entry["sample"]:
                sample = short_sample(v)
                if sample:
                    entry["sample"] = sample
            collect_paths(v, path, seen_in_file, stats)
    elif isinstance(node, list):
        list_path = f"{prefix}[]"
        for item in node:
            collect_paths(item, list_path, seen_in_file, stats)


def main() -> None:
    stats = defaultdict(
        lambda: {"files": 0, "types": set(), "sample": "", "dynamic_keys": set()}
    )
    total_files = 0

    for root, _, files in os.walk(ENG_DIR):
        parts = os.path.normpath(root).split(os.sep)
        lower_parts = [p.lower() for p in parts]
        if "creature" not in lower_parts:
            continue
        cr_idx = lower_parts.index("creature")
        if cr_idx < 1 or any(sub in EXCLUDED_SUBFOLDERS for sub in lower_parts[cr_idx + 1 :]):
            continue
        if parts[cr_idx - 1].lower() in EXCLUDED_BOOKS:
            continue

        for fname in sorted(files):
            if not fname.endswith(".json"):
                continue
            total_files += 1
            seen_in_file: set[str] = set()
            with open(safe_path(os.path.join(root, fname)), "r", encoding="utf-8") as f:
                data = json.load(f)
            collect_paths(data, "", seen_in_file, stats)
            for p in seen_in_file:
                stats[p]["files"] += 1

    lines = [f"Просканировано ENG-файлов creature: {total_files}", ""]
    for path in sorted(stats.keys()):
        info = stats[path]
        types_str = "/".join(sorted(info["types"]))
        line = f"{path}  [файлов: {info['files']}, тип: {types_str}]"
        if info["sample"]:
            line += f"  пример: {info['sample']}"
        lines.append(line)
        if info["dynamic_keys"]:
            dyn = ", ".join(sorted(info["dynamic_keys"]))
            lines.append(f"    ключи spells: {dyn}")

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"Файлов: {total_files}, уникальных путей: {len(stats)}", flush=True)
    print(f"Отчёт сохранён в {REPORT_FILE}", flush=True)


if __name__ == "__main__":
    main()
