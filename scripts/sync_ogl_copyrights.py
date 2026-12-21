import json
from pathlib import Path
import re
import time
import urllib.parse
import urllib.request

BASE_DIR = Path(__file__).resolve().parent.parent
BOOKS_JSON = BASE_DIR / "data" / "books.json"
OUT_JSON = BASE_DIR / "data" / "ogl_copyrights.json"
API_URL = "https://pathfinderwiki.com" + "/w/api.php"
HDRS = {"User-Agent": "pf1e-srd-ru-ogl-sync/1.0"}

def fetch_wikitext(title: str) -> str:
    params = urllib.parse.urlencode(
        {
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "titles": title,
            "redirects": "1",
            "format": "json",
        }
    )
    req = urllib.request.Request(f"{API_URL}?{params}", headers=HDRS)
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    pages = (data.get("query") or {}).get("pages") or {}
    for page in pages.values():
        revs = page.get("revisions") or []
        if revs:
            return ((revs[0].get("slots") or {}).get("main") or {}).get("*", "")
    return ""

def parse_lead_authors(wt: str) -> tuple[str, list[str]]:
    clean = re.sub(r"<ref[^>]*>[\s\S]*?</ref>|<ref[^>]*/?>", "", wt or "", flags=re.I)
    clean = re.sub(r"\{\{[^{}]*\}\}", "", clean)
    lead = clean.split("\n==", 1)[0]
    ym = re.search(r"\breleased\b[^.\n]{0,40}\b(20\d{2})\b", lead, flags=re.I)
    year = ym.group(1) if ym else ""
    am = re.search(
        r"\b(?:featuring content by|written by|authored by|designed by|by)\s+([\s\S]*?)(?:,\s*was\b|\.\s|\n\n|$)",
        lead,
        flags=re.I,
    )
    if not am:
        return year, []
    names: list[str] = []
    for raw_link in re.findall(r"\[\[(?:[^|\]]+\|)?([^\]]+)\]\]", am.group(1)):
        nm = raw_link.strip()
        if nm and nm not in names and not re.match(r"^(Category|File|Image):", nm, re.I):
            names.append(nm)
    return year, names

def fetch_authors(title: str) -> tuple[str, list[str]]:
    wt = fetch_wikitext(title)
    if "{{Disambig" in wt or "{{disambig" in wt:
        wt_1e = fetch_wikitext(f"{title} (First Edition)")
        if wt_1e:
            wt = wt_1e
    if not wt:
        return "", []
    return parse_lead_authors(wt)

def main() -> None:
    cache: dict[str, dict] = {}
    if OUT_JSON.exists():
        try:
            cache = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        except Exception:
            cache = {}

    if not BOOKS_JSON.exists():
        return
    books = json.loads(BOOKS_JSON.read_text(encoding="utf-8")).get("books") or {}
    fetched = 0
    skipped = 0

    for slug, meta in sorted(books.items()):
        title = str(meta.get("engTitle") or meta.get("title") or slug).strip()
        if not title:
            continue
        tkey = title.lower()
        existing = cache.get(tkey)
        if isinstance(existing, dict) and existing.get("checked") and existing.get("v") == 2:
            skipped += 1
            continue

        year = str(meta.get("year") or meta.get("releaseYear") or (existing or {}).get("year") or "").strip()
        publisher = str(meta.get("publisher") or (existing or {}).get("publisher") or "Paizo Inc.").strip()
        authors = list(meta.get("authors") or [])

        if not authors:
            try:
                w_year, w_authors = fetch_authors(title)
                if not year and w_year:
                    year = w_year
                authors = w_authors
                fetched += 1
                time.sleep(0.05)
            except Exception:
                pass

        cache[tkey] = {
            "title": title,
            "year": year,
            "publisher": publisher,
            "authors": authors,
            "checked": True,
            "v": 2,
        }
        OUT_JSON.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"OGL copyrights: skipped={skipped}, fetched={fetched}, total={len(cache)}")

if __name__ == "__main__":
    main()
