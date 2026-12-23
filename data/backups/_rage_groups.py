from datetime import datetime
from pathlib import Path
import re, shutil, sqlite3

db_fp = Path("data") / "translations.db"
bak_dir = Path("data") / "backups"
bak_dir.mkdir(parents=True, exist_ok=True)
bak_fp = bak_dir / f"translations_before_h5_rage_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
shutil.copy2(db_fp, bak_fp)
print("Backup:", bak_fp)

GROUPS = [
    ("blood", "Blood", "\u0422\u043e\u0442\u0435\u043c\u043d\u044b\u0435 \u0434\u0430\u0440\u044b \u2014 Blood"),
    ("elemental", "Elemental", "\u0422\u043e\u0442\u0435\u043c\u043d\u044b\u0435 \u0434\u0430\u0440\u044b \u2014 Elemental"),
    ("totem", "Totem", "\u0422\u043e\u0442\u0435\u043c\u043d\u044b\u0435 \u0434\u0430\u0440\u044b \u2014 Totem"),
    ("offensive", "Offensive", "\u0410\u0442\u0430\u043a\u0443\u044e\u0449\u0438\u0435 (Offensive)"),
    ("defensive", "Defensive", "\u0417\u0430\u0449\u0438\u0442\u043d\u044b\u0435 (Defensive)"),
    ("misc", "Misc", "\u041f\u0440\u043e\u0447\u0438\u0435 (Miscellaneous)"),
]
OFF = ("безрассуд", "быстр", "вдохновл", "внезапн", "метат", "могуч", "неожидан", "нокдаун", "отбрасыв", "сокруш", "свиреп", "натиск", "укус", "когт", "рог", "разрыв", "сбиван", "обезоруж", "раскол", "смертел", "устраш", "критическ")
DEF = ("безогляд", "обновлен", "восстанов", "оборонит", "ясный разум", "осторож", "уклон", "защит", "сопротив", "невосприим", "живуч", "исцел", "снижение урона", "стойк", "железн", "призрач", "отражен", "поглощ", "непоколеб", "суевер", "пожирател", "разрушител")
MISC = ("ночное зрение", "нюх", "бешеный верхолаз", "бешеный пловец", "бешеный прыгун", "благоприятный знак", "скорост", "вынослив")

def classify(name: str, body: str) -> str:
    tl = re.sub(r"<[^>]+>", "", name or "").lower()
    bl = re.sub(r"<[^>]+>", " ", body or "").lower()
    if "тотем" in tl or "totem" in tl:
        if "кров" in tl or "blood" in tl:
            return "blood"
        if "стихи" in tl or "элемент" in tl or "elemental" in tl:
            return "elemental"
        return "totem"
    if any(k in tl for k in MISC):
        return "misc"
    if any(k in tl for k in DEF):
        return "defensive"
    if any(k in tl for k in OFF) or any(k in bl for k in ("броскам атаки", "броскам урона", "внеочередн")):
        return "offensive"
    if any(k in bl for k in ("уклонени", "спасброс", "снижение урона")):
        return "defensive"
    return "misc"
