import os
from datetime import datetime
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ContextTypes, ConversationHandler
from ocr_processor import YandexProOCR, FuelReceiptOCR


def get_main_menu():
    """Главное меню"""
    keyboard = [
        [KeyboardButton("📝 Внести смену")],
        [KeyboardButton("📊 Статистика"), KeyboardButton("⚙️ Настройки")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)

# Состояния для дневной/ночной смены
DAY_SHIFT_MILEAGE_START, DAY_SHIFT_MILEAGE_END, DAY_SHIFT_SCREENSHOT, DAY_SHIFT_SCREENSHOT_MANUAL, \
DAY_SHIFT_BORT, DAY_SHIFT_WASH, DAY_SHIFT_FUEL, DAY_SHIFT_WATER, DAY_SHIFT_EXTRA_EXPENSES, \
DAY_SHIFT_EXTRA_EXPENSES_COMMENT, DAY_SHIFT_START_CASH, \
NIGHT_TODAY_SCREENSHOT, NIGHT_TODAY_MANUAL, NIGHT_YESTERDAY_TOTAL_SCREENSHOT, NIGHT_YESTERDAY_TOTAL_MANUAL, \
NIGHT_YESTERDAY_BASE_SCREENSHOT, NIGHT_YESTERDAY_BASE_MANUAL = range(17)


def get_cancel_keyboard():
    """Клавиатура с кнопкой отмены"""
    return ReplyKeyboardMarkup([[KeyboardButton("❌ Отмена")]], resize_keyboard=True)


def get_skip_keyboard():
    """Клавиатура с кнопками пропустить и отмены"""
    return ReplyKeyboardMarkup([
        [KeyboardButton("⏭ Пропустить")],
        [KeyboardButton("❌ Отмена")]
    ], resize_keyboard=True)




async def day_shift_mileage_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение начального пробега или переключение на ночной флоу"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    # Если вдруг выбрали тип смены прямо на этом шаге — корректно обработаем
    def _normalize_shift_type(text: str):
        t = (text or '').strip().casefold()
        if any(k in t for k in ["🌞", "днев", "день", "day"]):
            return 'day'
        if any(k in t for k in ["🌙", "ноч", "night"]):
            return 'night'
        if any(k in t for k in ["🔄", "сут", "сутки", "daily", "24"]):
            return 'daily'
        return None

    st = _normalize_shift_type(text)
    if st:
        context.user_data['shift_type'] = st
        # Всегда сначала собираем пробег, даже для ночной
        await update.message.reply_text(
            "📍 Введи начальный пробег:",
            reply_markup=get_cancel_keyboard()
        )
        return DAY_SHIFT_MILEAGE_START
    
    try:
        mileage_start = int(text)
        if mileage_start < 0:
            raise ValueError
        context.user_data['mileage_start'] = mileage_start
        await update.message.reply_text(
            "📍 Введи конечный пробег:",
            reply_markup=get_cancel_keyboard()
        )
        return DAY_SHIFT_MILEAGE_END
    except ValueError:
        await update.message.reply_text("⚠️ Введи корректное число (например: 351384):")
        return DAY_SHIFT_MILEAGE_START


async def day_shift_mileage_end(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение конечного пробега или переключение на ночной флоу"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    st = None
    tnorm = (text or '').strip().casefold()
    if any(k in tnorm for k in ["🌞", "днев", "день", "day"]):
        st = 'day'
    elif any(k in tnorm for k in ["🌙", "ноч", "night"]):
        st = 'night'
    elif any(k in tnorm for k in ["🔄", "сут", "сутки", "daily", "24"]):
        st = 'daily'
    if st:
        context.user_data['shift_type'] = st
        # На шаге конечного пробега — продолжаем ожидать число
        await update.message.reply_text(
            "📍 Введи конечный пробег:",
            reply_markup=get_cancel_keyboard()
        )
        return DAY_SHIFT_MILEAGE_END
    
    try:
        mileage_end = int(text)
        if mileage_end < context.user_data['mileage_start']:
            await update.message.reply_text("⚠️ Конечный пробег не может быть меньше начального!")
            return DAY_SHIFT_MILEAGE_END
        
        context.user_data['mileage_end'] = mileage_end
        if context.user_data.get('shift_type') == 'night':
            await update.message.reply_text(
                "🌙 Ночная смена.\n"
                "1) Пришли УТРЕННИЙ скрин за СЕГОДНЯ (после 00:00).\n"
                "Должны быть видны: Наличными, Безналичными, Чаевые",
                reply_markup=get_cancel_keyboard()
            )
            return NIGHT_TODAY_SCREENSHOT
        else:
            # Если выбран ручной режим (произвольная смена) — сразу просим ввод вручную
            if context.user_data.get('manual_only'):
                await update.message.reply_text(
                    "📝 Введи суммы вручную в формате:\n"
                    "Наличные Безнал Чаевые\n\n"
                    "Например: 76 417 0",
                    reply_markup=get_cancel_keyboard()
                )
                return DAY_SHIFT_SCREENSHOT_MANUAL
            await update.message.reply_text(
                "📸 Пришли скриншот из Яндекс Про с суммами:\n"
                "• Наличными\n"
                "• Безналичными\n"
                "• Чаевые (если есть)",
                reply_markup=get_cancel_keyboard()
            )
            return DAY_SHIFT_SCREENSHOT
    except ValueError:
        await update.message.reply_text("⚠️ Введи корректное число:")
        return DAY_SHIFT_MILEAGE_END


async def day_shift_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение и обработка скриншота (для дневной/суточной смены)"""
    if update.message.text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    if not update.message.photo:
        await update.message.reply_text("⚠️ Пожалуйста, пришли фото скриншота:")
        return DAY_SHIFT_SCREENSHOT
    
    # Получаем файл
    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    
    # Сохраняем временно
    temp_path = f"temp_{update.effective_user.id}_{datetime.now().timestamp()}.jpg"
    await file.download_to_drive(temp_path)
    
    # Обрабатываем OCR
    ocr = YandexProOCR()
    data = ocr.extract_data_from_screenshot(temp_path)
    
    # Удаляем временный файл
    try:
        os.remove(temp_path)
    except:
        pass
    
    # Проверяем, удалось ли распознать
    if data['cash'] == 0 and data['cashless'] == 0:
        await update.message.reply_text(
            "⚠️ Не удалось автоматически распознать данные.\n\n"
            "Введи данные вручную в формате:\n"
            "Наличные Безнал Чаевые\n\n"
            "Например: 76 417 0",
            reply_markup=get_cancel_keyboard()
        )
        return DAY_SHIFT_SCREENSHOT_MANUAL
    
    # Сохраняем распознанные данные
    context.user_data['yandex_cash'] = data['cash']
    context.user_data['yandex_cashless'] = data['cashless']
    context.user_data['tips_amount'] = data['tips']
    
    await update.message.reply_text(
        f"✅ Распознано:\n"
        f"💸 Наличные: {data['cash']:.2f}\n"
        f"💳 Безнал: {data['cashless']:.2f}\n"
        f"💵 Чаевые: {data['tips']:.2f}\n\n"
        f"💰 Введи сумму борта (или 0):",
reply_markup=get_skip_keyboard()
    )
    return DAY_SHIFT_BORT


async def day_shift_screenshot_manual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ручной ввод данных со скриншота (для дневной/суточной смены)"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    try:
        parts = text.split()
        if len(parts) < 2:
            raise ValueError
        
        cash = float(parts[0])
        cashless = float(parts[1])
        tips = float(parts[2]) if len(parts) > 2 else 0
        
        context.user_data['yandex_cash'] = cash
        context.user_data['yandex_cashless'] = cashless
        context.user_data['tips_amount'] = tips
        
        await update.message.reply_text(
            f"✅ Данные сохранены:\n"
            f"💸 Наличные: {cash:.2f}\n"
            f"💳 Безнал: {cashless:.2f}\n"
            f"💵 Чаевые: {tips:.2f}\n\n"
            f"💰 Введи сумму борта (или 0):",
            reply_markup=get_skip_zero_keyboard()
        )
        return DAY_SHIFT_BORT
    except (ValueError, IndexError):
        await update.message.reply_text(
            "⚠️ Неверный формат. Введи данные в формате:\n"
            "Наличные Безнал Чаевые\n\n"
            "Например: 76 417 0"
        )
        return DAY_SHIFT_SCREENSHOT_MANUAL


# ---- НОЧНАЯ СМЕНА: скриншоты ----
async def night_today_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получаем утренний (сегодняшний) скрин для ночной смены"""
    if update.message.text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END

    if not update.message.photo:
        await update.message.reply_text("⚠️ Пришли фото скриншота (сегодняшний утренний):")
        return NIGHT_TODAY_SCREENSHOT

    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    temp_path = f"temp_night_today_{update.effective_user.id}_{datetime.now().timestamp()}.jpg"
    await file.download_to_drive(temp_path)

    ocr = YandexProOCR()
    data = ocr.extract_data_from_screenshot(temp_path)
    try:
        os.remove(temp_path)
    except:
        pass

    if data['cash'] == 0 and data['cashless'] == 0:
        await update.message.reply_text(
            "⚠️ Не удалось распознать. Введи вручную в формате: Безнал Нал Чаевые",
            reply_markup=get_cancel_keyboard()
        )
        return NIGHT_TODAY_MANUAL

    context.user_data['night_today'] = data
    await update.message.reply_text(
        f"✅ Принято (сегодня): Нал {data['cash']:.2f}, Безнал {data['cashless']:.2f}, Чаевые {data['tips']:.2f}.\n"
        "Теперь пришли ВЧЕРАШНИЙ скрин (итог дня вчера):",
        reply_markup=get_cancel_keyboard()
    )
    return NIGHT_YESTERDAY_TOTAL_SCREENSHOT


async def night_today_manual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    try:
        parts = text.replace(',', ' ').split()
        cashless = float(parts[0]); cash = float(parts[1]); tips = float(parts[2]) if len(parts) > 2 else 0.0
        context.user_data['night_today'] = {'cash': cash, 'cashless': cashless, 'tips': tips}
        await update.message.reply_text(
            "✅ Сохранено. Пришли ВЧЕРАШНИЙ скрин (итог дня вчера):",
            reply_markup=get_cancel_keyboard()
        )
        return NIGHT_YESTERDAY_TOTAL_SCREENSHOT
    except Exception:
        await update.message.reply_text("⚠️ Формат: Безнал Нал Чаевые")
        return NIGHT_TODAY_MANUAL


async def night_yesterday_total_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    if not update.message.photo:
        await update.message.reply_text("⚠️ Пришли фото вчершнего итога дня:")
        return NIGHT_YESTERDAY_TOTAL_SCREENSHOT

    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    temp_path = f"temp_night_yest_total_{update.effective_user.id}_{datetime.now().timestamp()}.jpg"
    await file.download_to_drive(temp_path)
    ocr = YandexProOCR()
    data = ocr.extract_data_from_screenshot(temp_path)
    try:
        os.remove(temp_path)
    except:
        pass

    if data['cash'] == 0 and data['cashless'] == 0:
        await update.message.reply_text(
            "⚠️ Не удалось распознать. Введи вручную: Безнал Нал Чаевые",
            reply_markup=get_cancel_keyboard()
        )
        return NIGHT_YESTERDAY_TOTAL_MANUAL

    context.user_data['night_yesterday_total'] = data
    await update.message.reply_text(
        f"✅ Принято (вчера итого): Нал {data['cash']:.2f}, Безнал {data['cashless']:.2f}, Чаевые {data['tips']:.2f}.\n"
        "Теперь пришли ВЧЕРАШНИЙ скрин НА МОМЕНТ НАЧАЛА смены (мы вычтем его):",
        reply_markup=get_cancel_keyboard()
    )
    return NIGHT_YESTERDAY_BASE_SCREENSHOT


async def night_yesterday_total_manual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    try:
        parts = text.replace(',', ' ').split()
        cashless = float(parts[0]); cash = float(parts[1]); tips = float(parts[2]) if len(parts) > 2 else 0.0
        context.user_data['night_yesterday_total'] = {'cash': cash, 'cashless': cashless, 'tips': tips}
        await update.message.reply_text(
            "✅ Сохранено. Пришли ВЧЕРАШНИЙ скрин НА МОМЕНТ НАЧАЛА смены:",
            reply_markup=get_cancel_keyboard()
        )
        return NIGHT_YESTERDAY_BASE_SCREENSHOT
    except Exception:
        await update.message.reply_text("⚠️ Формат: Безнал Нал Чаевые")
        return NIGHT_YESTERDAY_TOTAL_MANUAL


async def night_yesterday_base_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    if not update.message.photo:
        await update.message.reply_text("⚠️ Пришли фото вчерашнего скрина на момент начала смены:")
        return NIGHT_YESTERDAY_BASE_SCREENSHOT

    photo = update.message.photo[-1]
    file = await context.bot.get_file(photo.file_id)
    temp_path = f"temp_night_yest_base_{update.effective_user.id}_{datetime.now().timestamp()}.jpg"
    await file.download_to_drive(temp_path)
    ocr = YandexProOCR()
    data = ocr.extract_data_from_screenshot(temp_path)
    try:
        os.remove(temp_path)
    except:
        pass

    if data['cash'] == 0 and data['cashless'] == 0:
        await update.message.reply_text(
            "⚠️ Не удалось распознать. Введи вручную: Безнал Нал Чаевые",
            reply_markup=get_cancel_keyboard()
        )
        return NIGHT_YESTERDAY_BASE_MANUAL

    context.user_data['night_yesterday_base'] = data

    # Комбинируем данные: (сегодня утром + вчера итог) - вчера на момент старта
    t = context.user_data.get('night_today', {'cash':0,'cashless':0,'tips':0})
    yt = context.user_data.get('night_yesterday_total', {'cash':0,'cashless':0,'tips':0})
    yb = context.user_data.get('night_yesterday_base', {'cash':0,'cashless':0,'tips':0})

    cash = max(0.0, (t['cash'] + yt['cash'] - yb['cash']))
    cashless = max(0.0, (t['cashless'] + yt['cashless'] - yb['cashless']))
    tips = max(0.0, (t['tips'] + yt['tips'] - yb['tips']))

    context.user_data['yandex_cash'] = cash
    context.user_data['yandex_cashless'] = cashless
    context.user_data['tips_amount'] = tips

    await update.message.reply_text(
        f"✅ Итоги по Яше (ночь):\n"
        f"Нал: {cash:.2f}\n"
        f"Безнал: {cashless:.2f}\n"
        f"Чаевые: {tips:.2f}\n\n"
        f"💰 Введи сумму борта (или 0):",
        reply_markup=get_skip_zero_keyboard()
    )
    return DAY_SHIFT_BORT


async def night_yesterday_base_manual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    try:
        parts = text.replace(',', ' ').split()
        cashless = float(parts[0]); cash = float(parts[1]); tips = float(parts[2]) if len(parts) > 2 else 0.0
        context.user_data['night_yesterday_base'] = {'cash': cash, 'cashless': cashless, 'tips': tips}

        # Комбинируем
        t = context.user_data.get('night_today', {'cash':0,'cashless':0,'tips':0})
        yt = context.user_data.get('night_yesterday_total', {'cash':0,'cashless':0,'tips':0})
        yb = context.user_data.get('night_yesterday_base', {'cash':0,'cashless':0,'tips':0})
        cash = max(0.0, (t['cash'] + yt['cash'] - yb['cash']))
        cashless = max(0.0, (t['cashless'] + yt['cashless'] - yb['cashless']))
        tips = max(0.0, (t['tips'] + yt['tips'] - yb['tips']))
        context.user_data['yandex_cash'] = cash
        context.user_data['yandex_cashless'] = cashless
        context.user_data['tips_amount'] = tips

        await update.message.reply_text(
            f"✅ Итоги по Яше (ночь):\nНал: {cash:.2f}\nБезнал: {cashless:.2f}\nЧаевые: {tips:.2f}\n\n💰 Введи сумму борта (или 0):",
            reply_markup=get_skip_zero_keyboard()
        )
        return DAY_SHIFT_BORT
    except Exception:
        await update.message.reply_text("⚠️ Формат: Безнал Нал Чаевые")
        return NIGHT_YESTERDAY_BASE_MANUAL


# ---- Общие шаги дальше ----
async def day_shift_bort(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение суммы борта"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    if text == "⏭ Пропустить":
        context.user_data['bort'] = 0
    else:
        try:
            bort = float(text)
            if bort < 0:
                raise ValueError
            context.user_data['bort'] = bort
        except ValueError:
            await update.message.reply_text("⚠️ Введи корректное число:")
            return DAY_SHIFT_BORT
    
    await update.message.reply_text(
        "🚿 Введи сумму мойки (или 0):",
        reply_markup=get_skip_zero_keyboard()
    )
    return DAY_SHIFT_WASH


async def day_shift_wash(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение суммы мойки"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    if text == "⏭ Пропустить":
        context.user_data['wash'] = 0
    else:
        try:
            wash = float(text)
            if wash < 0:
                raise ValueError
            context.user_data['wash'] = wash
        except ValueError:
            await update.message.reply_text("⚠️ Введи корректное число:")
            return DAY_SHIFT_WASH
    
    # Инициализируем накопитель чеков
    context.user_data['fuel'] = context.user_data.get('fuel', 0)
    context.user_data['fuel_receipts_sum'] = context.user_data.get('fuel_receipts_sum', 0.0)
    await update.message.reply_text(
        FuelReceiptOCR.prompt(),
        reply_markup=get_skip_zero_keyboard()
    )
    return DAY_SHIFT_FUEL


async def day_shift_fuel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение суммы заправки: поддерживает фото чеков и ручной ввод. Можно несколько чеков."""
    if update.message.text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END

    # Пропуск означает завершение ввода чеков/сумм
    if update.message.text == "⏭ Пропустить":
        # По новой логике: пропуск = 0
        context.user_data['fuel_receipts_sum'] = 0.0
        context.user_data['fuel'] = 0.0
        await update.message.reply_text(
            "💧 Введи сумму воды (или 0):",
            reply_markup=get_skip_keyboard()
        )
        return DAY_SHIFT_WATER

    # Если пришло фото — пробуем OCR и накапливаем
    if update.message.photo:
        photo = update.message.photo[-1]
        file = await context.bot.get_file(photo.file_id)
        temp_path = f"temp_fuel_{update.effective_user.id}_{datetime.now().timestamp()}.jpg"
        await file.download_to_drive(temp_path)
        try:
            info = FuelReceiptOCR.extract_total_info(temp_path)
            amount = info.get('amount', 0.0)
            multiple = info.get('multiple', False)
        finally:
            try:
                os.remove(temp_path)
            except:
                pass

        if multiple:
            await update.message.reply_text(
                "⚠️ На фото найдено несколько сумм. Пожалуйста, присылай один чек на одной фотографии или введи сумму вручную.",
                reply_markup=get_skip_zero_keyboard()
            )
            return DAY_SHIFT_FUEL

        if amount and amount > 0:
            context.user_data['fuel_receipts_sum'] = context.user_data.get('fuel_receipts_sum', 0.0) + amount
            total = context.user_data['fuel_receipts_sum']
            await update.message.reply_text(
                FuelReceiptOCR.added_ok(amount, total) + "\n" + FuelReceiptOCR.next_hint(),
                reply_markup=get_skip_zero_keyboard()
            )
        else:
            await update.message.reply_text(
                FuelReceiptOCR.fail() + "\n" + FuelReceiptOCR.manual_prompt(),
                reply_markup=get_skip_zero_keyboard()
            )
        return DAY_SHIFT_FUEL

    # Иначе ожидаем число вручную
    text = update.message.text
    try:
        fuel = float(text.replace(',', '.'))
        if fuel < 0:
            raise ValueError
        # Если ранее уже добавили чеки — суммируем с ручным вводом
        context.user_data['fuel_receipts_sum'] = context.user_data.get('fuel_receipts_sum', 0.0) + fuel
        await update.message.reply_text(
            FuelReceiptOCR.added_ok(fuel, context.user_data['fuel_receipts_sum']) + "\n" + FuelReceiptOCR.next_hint(),
            reply_markup=get_skip_zero_keyboard()
        )
        return DAY_SHIFT_FUEL
    except ValueError:
        await update.message.reply_text("⚠️ Введи корректное число или пришли фото чека:")
        return DAY_SHIFT_FUEL

async def day_shift_water(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение суммы воды"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    if text == "⏭ Пропустить":
        context.user_data['water'] = 0
    else:
        try:
            water = float(text)
            if water < 0:
                raise ValueError
            context.user_data['water'] = water
        except ValueError:
            await update.message.reply_text("⚠️ Введи корректное число:")
            return DAY_SHIFT_WATER
    
    await update.message.reply_text(
        "💸 Введи сумму доп. трат (или 0):",
        reply_markup=get_skip_zero_keyboard()
    )
    return DAY_SHIFT_EXTRA_EXPENSES


async def day_shift_extra_expenses(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение суммы дополнительных трат"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    if text == "⏭ Пропустить":
        context.user_data['extra_expenses'] = 0
        context.user_data['extra_expenses_comment'] = ""
        
        await update.message.reply_text(
            "💵 Введи СТАРТ нал (сколько было наличных в начале смены):",
            reply_markup=get_cancel_keyboard()
        )
        return DAY_SHIFT_START_CASH
    else:
        try:
            extra_expenses = float(text)
            if extra_expenses < 0:
                raise ValueError
            context.user_data['extra_expenses'] = extra_expenses
            
            if extra_expenses > 0:
                await update.message.reply_text(
                    "💬 Введи комментарий к доп. тратам (например: 'очиститель салона'):",
                    reply_markup=get_skip_keyboard()
                )
                return DAY_SHIFT_EXTRA_EXPENSES_COMMENT
            else:
                context.user_data['extra_expenses_comment'] = ""
                await update.message.reply_text(
                    "💵 Введи СТАРТ нал (сколько было наличных в начале смены):",
                    reply_markup=get_cancel_keyboard()
                )
                return DAY_SHIFT_START_CASH
        except ValueError:
            await update.message.reply_text("⚠️ Введи корректное число:")
            return DAY_SHIFT_EXTRA_EXPENSES


async def day_shift_extra_expenses_comment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение комментария к доп. тратам"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    if text == "⏭ Пропустить":
        context.user_data['extra_expenses_comment'] = ""
    else:
        context.user_data['extra_expenses_comment'] = text
    
    await update.message.reply_text(
        "💵 Введи СТАРТ нал (сколько было наличных в начале смены):",
        reply_markup=get_cancel_keyboard()
    )
    return DAY_SHIFT_START_CASH


async def day_shift_start_cash(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение начальной суммы наличных и сохранение смены"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    try:
        start_cash = float(text)
        if start_cash < 0:
            raise ValueError
        context.user_data['start_cash'] = start_cash
        
        # Сохраняем смену в БД
        from database import Database
        
        db = Database()
        user_id = update.effective_user.id
        
        shift_type = context.user_data.get('shift_type', 'day')
        # Безопасно берём пробег: для ночной может отсутствовать — используем 0
        mileage_start = int(context.user_data.get('mileage_start', 0) or 0)
        mileage_end = int(context.user_data.get('mileage_end', 0) or 0)
        # Безопасно берём суммы Яндекс
        yandex_cash = float(context.user_data.get('yandex_cash', 0.0) or 0.0)
        yandex_cashless = float(context.user_data.get('yandex_cashless', 0.0) or 0.0)
        tips_amount = float(context.user_data.get('tips_amount', 0.0) or 0.0)

        result = db.add_day_shift(
            user_id=user_id,
            shift_type=shift_type,
            mileage_start=mileage_start,
            mileage_end=mileage_end,
            yandex_cash=yandex_cash,
            yandex_cashless=yandex_cashless,
            tips_amount=tips_amount,
            bort=context.user_data.get('bort', 0),
            wash=context.user_data.get('wash', 0),
            fuel=context.user_data.get('fuel', 0),
            water=context.user_data.get('water', 0),
            extra_expenses=context.user_data.get('extra_expenses', 0),
            extra_expenses_comment=context.user_data.get('extra_expenses_comment', ''),
            start_cash=start_cash
        )

        # Считаем заработок по процентам
        from database import Database
        driver_pct = db.get_driver_percentage(user_id) or 25.0
        bort_pct = db.get_bort_percentage(user_id) or 40.0
        yasha_income = result['yandex_revenue'] * driver_pct / 100
        bort_income = context.user_data.get('bort', 0) * bort_pct / 100
        earning_total = yasha_income + bort_income

        # Отправляем сообщение с заработком и кнопкой отчёта
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("Показать отчёт", callback_data=f"show_shift_report_{result['shift_id']}")]
        ])
        await update.message.reply_text(
            f"🎯 Заработок за смену: {earning_total:.0f}\n"
            f"📈 От Яши ({driver_pct:.0f}%): {yasha_income:.0f}\n"
            f"🚗 От борта ({bort_pct:.0f}%): {bort_income:.0f}",
            reply_markup=keyboard
        )

        return ConversationHandler.END
        
    except ValueError:
        await update.message.reply_text("⚠️ Введи корректное число:")
        return DAY_SHIFT_START_CASH
