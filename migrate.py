import sqlite3
import os

# Путь к базе данных
db_path = "taxi_bot.db"

if os.path.exists(db_path):
    print("Обновление базы данных...")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # Проверяем, существует ли колонка driver_percentage
        cursor.execute("PRAGMA table_info(shifts)")
        columns = [col[1] for col in cursor.fetchall()]
        
        if 'driver_percentage' not in columns:
            print("Добавление колонки driver_percentage...")
            
            # Получаем процент по умолчанию из настроек
            cursor.execute("SELECT driver_percentage FROM settings LIMIT 1")
            result = cursor.fetchone()
            default_percentage = result[0] if result else 25.0
            
            # Добавляем колонку
            cursor.execute(f"ALTER TABLE shifts ADD COLUMN driver_percentage REAL DEFAULT {default_percentage}")
            
            # Обновляем существующие записи
            cursor.execute(f"UPDATE shifts SET driver_percentage = {default_percentage} WHERE driver_percentage IS NULL")
            
            conn.commit()
            print(f"✅ Колонка driver_percentage добавлена (значение по умолчанию: {default_percentage}%)")
        else:
            print("✅ База данных уже обновлена")
    
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        conn.rollback()
    finally:
        conn.close()
else:
    print("База данных не найдена. Она будет создана при первом запуске бота.")
