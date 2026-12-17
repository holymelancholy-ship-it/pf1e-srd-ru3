import json
import os
import re
import time
import urllib.parse
import urllib.request

BEAST_INFO_URL = "https://pathfinder.family"
RU_DIR = "."
ENG_DIR = os.path.normpath(os.path.join("..", "ENG"))
REVERTED_FILE = "reverted_creatures.txt"

STOP_WORDS = {"of", "the", "a", "an", "in"}


def fetch_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        return json.loads(resp.read().decode("utf-8"))


def norm_tokens(text: str) -> set[str]:
    clean = re.sub(r"\([^)]*\)", "", text or "").lower()
    words = re.findall(r"[a-z0-9]+", clean)
    return {w for w in words if w not in STOP_WORDS}


def build_candidates(eng_title: str, stem: str) -> list[str]:
    out: list[str] = []

    def add(phrase: str) -> None:
        words = re.findall(r"[A-Za-z0-9]+", phrase or "")
        if not words:
            return
        camel = words[0].lower() + "".join(w.capitalize() for w in words[1:])
        joined = "".join(w.lower() for w in words)
        snake = "_".join(w.lower() for w in words)
        for item in (camel, joined, snake):
            if item not in out:
                out.append(item)

    clean = re.sub(r"\([^)]*\)", "", eng_title or "").strip()
    if "," in clean:
        left, right = [p.strip() for p in clean.split(",", 1)]
        add(f"{right} {left}")
        add(f"{left} {right}")
    else:
        add(clean)

    parts = stem.replace("-", "_").split("_")
    if len(parts) >= 2:
        add(f"{' '.join(parts[1:])} {parts[0]}")
        add(" ".join(parts))

    return out


def is_valid_api_match(eng_title: str, api: dict) -> bool:
    expected = norm_tokens(eng_title)
    api_eng = str(api.get("engName") or "")
    actual = norm_tokens(api_eng)
    if not expected or not actual:
        return False
    return expected.issubset(actual)


def main() -> None:
    import translate_creatures_from_api as base

    if not os.path.exists(REVERTED_FILE):
        print(f"Файл {REVERTED_FILE} не найден.")
        return

    with open(REVERTED_FILE, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]

    cache: dict[str, dict | None] = {}
    ok = 0
    still_missing: list[str] = []

    for line in lines:
        m = re.match(r"^(.+?\.json)\s*\((.+)\)$", line)
        if not m:
            continue
        rel, eng_title = m.group(1).strip(), m.group(2).strip()
        ru_path = os.path.join(RU_DIR, rel)
        eng_path = os.path.join(ENG_DIR, rel)
        stem = os.path.splitext(os.path.basename(rel))[0]

        matched = None
        for alias in build_candidates(eng_title, stem):
            if alias not in cache:
                try:
                    res = fetch_json(BEAST_INFO_URL + urllib.parse.quote(alias))
                    cache[alias] = res if isinstance(res, dict) and res.get("id") else None
                except Exception:
                    cache[alias] = None
                time.sleep(0.03)
            api = cache[alias]
            if api and is_valid_api_match(eng_title, api):
                matched = api
                break

        if not matched:
            still_missing.append(line)
            print(f"[MISS] {rel} ({eng_title})", flush=True)
            continue

        src_path = eng_path if os.path.exists(eng_path) else ru_path
        with open(src_path, "r", encoding="utf-8") as f:
            fresh = json.load(f)

        base.apply_api_data(fresh, matched)
        with open(ru_path, "w", encoding="utf-8") as f:
            json.dump(fresh, f, ensure_ascii=False, indent=2)

        ok += 1
        print(f"[OK]   {rel} -> {matched.get('name')} ({matched.get('engName')})", flush=True)

    with open("still_missing_creatures.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(still_missing))

    print(f"Готово: переведено={ok}, не найдено на сайте={len(still_missing)}")


if __name__ == "__main__":
    main()
