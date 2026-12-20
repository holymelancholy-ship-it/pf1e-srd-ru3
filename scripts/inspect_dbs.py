from pathlib import Path
import sqlite3

PSRD_DIR = Path(__file__).resolve().parent.parent / "data" / "psrd"

for db_path in sorted(PSRD_DIR.glob("*.db")):
    with open(db_path, "rb") as f:
        if not f.read(16).startswith(b"SQLite format 3\x00"):
            print(f"\n=== {db_path.name} [НЕ SQLite] ===")
            continue

    with sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True) as conn:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
        ]
        print(f"\n=== {db_path.name} ({db_path.stat().st_size:,} байт) ===")
        for table in tables:
            count = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            if count > 0:
                print(f"  {table}: {count}")

        if "sections" in tables:
            types = conn.execute(
                "SELECT COALESCE(NULLIF(type, ''), '(пусто)'), COUNT(*) "
                "FROM sections GROUP BY type ORDER BY COUNT(*) DESC"
            ).fetchall()
            print("  -- sections.type --")
            for t_name, t_count in types:
                print(f"    {t_name}: {t_count}")
