import html
import json
import os
import re

TARGET_DIR = "."
REPORT_FILE = "eng_in_body_report.txt"

EXCLUDED_BOOKS = {
    "monster_codex",
    "mythic_adventures",
    "technology_guide",
    "ultimate_magic",
}
EXCLUDED_SUBFOLDERS = {"npc", "familiar"}
IGNORED_WORDS = {"d", "x"}

CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
LATIN_WORD_RE = re.compile(r"[A-Za-z]+")
TAG_RE = re.compile(r"<[^>]+>")
DICE_RE = re.compile(r"\b\d+d\d+\b", flags=re.IGNORECASE)


def extract_latin_words(raw: str) -> list[str]:
    text = TAG_RE.sub(" ", raw)
    text = html.unescape(text)
    text = DICE_RE.sub(" ", text)
    return [
        w for w in LATIN_WORD_RE.findall(text)
        if w.lower() not in IGNORED_WORDS
    ]


def collect_body_hits(node, path: str, hits: list[tuple[str, list[str]]]) -> None:
    if isinstance(node, list):
        for idx, item in enumerate(node):
            collect_body_hits(item, f"{path}[{idx}]", hits)
        return

    if not isinstance(node, dict):
        return

    for key in ("body", "body_ru"):
        val = node.get(key)
        if isinstance(val, str) and val.strip():
            words = extract_latin_words(val)
            if words:
                hits.append((f"{path}.{key}".lstrip("."), words))

    for key, val in node.items():
        if key in ("body", "body_ru"):
            continue
        if isinstance(val, (dict, list)):
            collect_body_hits(val, f"{path}.{key}".lstrip("."), hits)


def main() -> None:
    lines: list[str] = []
    matched_files = 0

    for root, _, files in os.walk(TARGET_DIR):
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
            fpath = os.path.join(root, fname)
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)

            name = str(data.get("name") or "").strip()
            if not CYRILLIC_RE.search(name):
                continue

            hits: list[tuple[str, list[str]]] = []
            collect_body_hits(data, "", hits)
            if not hits:
                continue

            matched_files += 1
            rel = os.path.relpath(fpath, TARGET_DIR)
            lines.append(f"{rel} — {name}")
            for field_path, words in hits:
                sample = ", ".join(dict.fromkeys(words[:10]))
                lines.append(f"  {field_path}: {sample}")

    summary = f"Найдено файлов с кириллицей в name и латиницей в body: {matched_files}"
    lines.append("")
    lines.append(summary)

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(summary)
    print(f"Отчёт сохранён в {REPORT_FILE}")


if __name__ == "__main__":
    main()
