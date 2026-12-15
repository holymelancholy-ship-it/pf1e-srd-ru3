import json
import os
from collections import Counter

TARGET_DIR = "."  # Запускать в src\content (проверит и ENG, и RU)

def main():
    values_counter = Counter()
    total_files = 0

    for root, _, files in os.walk(TARGET_DIR):
        parts = os.path.normpath(root).split(os.sep)
        if "affliction" in parts:
            for filename in files:
                if not filename.endswith(".json"):
                    continue
                total_files += 1
                file_path = os.path.join(root, filename)
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    val = data.get("contracted")
                    if isinstance(val, str) and val.strip():
                        values_counter[val.strip()] += 1
                except Exception as e:
                    print(f"Ошибка чтения {file_path}: {e}")

    print(f"Проверено файлов недугов: {total_files}")
    print(f"Уникальных значений поля 'contracted': {len(values_counter)}\n")
    print("=== СПИСОК ДЛЯ ПЕРЕВОДА ===")
    for val, count in sorted(values_counter.items()):
        print(f'"{val}": "",  # встречается {count} раз(а)')

if __name__ == "__main__":
    main()
