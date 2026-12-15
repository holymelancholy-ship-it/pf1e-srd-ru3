import json
import os

TARGET_DIR = "."  # Запускать в src\content (если запускаете внутри RU — поставьте ".")

TRANSLATION_MAP = {
    "Bite&mdash;injury": "укус, ранение",
    "Claw or quill&mdash;injury": "коготь или перо, ранение",
    "Claw&mdash;injury": "коготь, ранение",
    "Halberd&mdash;injury": "алебарда, ранение",
    "Nightmare or wind walk": "кошмар, путешествие с ветром",
    "contact": "контакт",
    "contact or inhaled": "контакт или дыхание",
    "contact, inhaled, or injury": "контакт, дыхание или ранение",
    "disease, injury": "болезнь, ранение",
    "gaze": "взгляд",
    "howl": "вой",
    "incorporeal touch": "бесплотное касание",
    "ingested": "пища",
    "ingested or inhaled": "пища или дыхание",
    "ingestion": "пища",
    "inhaled": "дыхание",
    "inhaled or ingested": "пища или дыхание",
    "inhaled or injury": "дыхание или ранение",
    "injury": "ранение",
    "injury or ingested": "ранение или пища",
    "injury or inhaled": "ранение или дыхание",
    "injury or spit&mdash;contact": "ранение или плевок, контакт",
    "injury, or skin&mdash;contact": "ранение или кожа, контакт",
    "spell": "заклинание",
    "spell, trap": "заклинание, ловушка",
    "variable": "различное",
    "ранение": "ранение",
}

def main():
    if not os.path.isdir(TARGET_DIR):
        print(f"Ошибка: директория '{TARGET_DIR}' не найдена.")
        return

    updated_files = 0
    total_affliction_files = 0

    for root, _, files in os.walk(TARGET_DIR):
        parts = os.path.normpath(root).split(os.sep)
        if "affliction" in parts:
            for filename in files:
                if not filename.endswith(".json"):
                    continue

                total_affliction_files += 1
                file_path = os.path.join(root, filename)

                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        data = json.load(f)

                    raw_val = data.get("contracted")
                    if isinstance(raw_val, str):
                        cleaned_val = raw_val.strip()
                        if cleaned_val in TRANSLATION_MAP:
                            new_val = TRANSLATION_MAP[cleaned_val]
                            if new_val != raw_val:
                                data["contracted"] = new_val
                                with open(file_path, "w", encoding="utf-8") as f:
                                    json.dump(data, f, ensure_ascii=False, indent=2)
                                updated_files += 1
                except Exception as e:
                    print(f"Ошибка при обработке {file_path}: {e}")

    print(f"Проверено файлов недугов в '{TARGET_DIR}': {total_affliction_files}")
    print(f"Обновлено файлов: {updated_files}")

if __name__ == "__main__":
    main()
