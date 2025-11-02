# 🚀 Быстрый старт

## 1️⃣ Установка Tesseract OCR

### macOS
```bash
brew install tesseract tesseract-lang
```

### Linux
```bash
sudo apt-get update
sudo apt-get install tesseract-ocr tesseract-ocr-rus
```

## 2️⃣ Установка Python зависимостей
```bash
pip install -r requirements.txt
```

## 3️⃣ Миграция базы данных (если БД уже существует)
```bash
python migrate_new_fields.py
```

## 4️⃣ Запуск бота
```bash
python main.py
```

## ✅ Готово!

Теперь в боте доступны новые типы смен:
- 🌞 Дневная
- 🌙 Ночная  
- 🔄 Сутки
- ⚙️ Произвольная (старый формат)

## 📖 Подробная документация
Смотрите файл `INSTALL_DAY_SHIFT.md` для детальной информации.
