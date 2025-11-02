import sqlite3

def migrate_database():
    """Добавляет новые поля в таблицу shifts для поддержки дневных смен"""
    conn = sqlite3.connect("taxi_bot.db")
    cursor = conn.cursor()
    
    # Список новых полей для добавления
    new_fields = [
        ("shift_type", "TEXT DEFAULT 'custom'"),
        ("mileage_start", "INTEGER"),
        ("mileage_end", "INTEGER"),
        ("yandex_cash", "REAL"),
        ("yandex_cashless", "REAL"),
        ("bort", "REAL"),
        ("wash", "REAL"),
        ("fuel", "REAL"),
        ("water", "REAL"),
        ("extra_expenses", "REAL"),
        ("extra_expenses_comment", "TEXT"),
        ("start_cash", "REAL"),
        ("tips_amount", "REAL"),
    ]
    
    # Проверяем существующие колонки
    cursor.execute("PRAGMA table_info(shifts)")
    existing_columns = {row[1] for row in cursor.fetchall()}
    
    # Добавляем только те поля, которых еще нет
    for field_name, field_type in new_fields:
        if field_name not in existing_columns:
            try:
                cursor.execute(f"ALTER TABLE shifts ADD COLUMN {field_name} {field_type}")
                print(f"✅ Добавлено поле: {field_name}")
            except sqlite3.Error as e:
                print(f"⚠️ Ошибка при добавлении поля {field_name}: {e}")
        else:
            print(f"⏭ Поле {field_name} уже существует")
    
    conn.commit()
    conn.close()
    print("\n✅ Миграция завершена!")

if __name__ == "__main__":
    print("🔄 Начинаем миграцию базы данных...")
    migrate_database()
