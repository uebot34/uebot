import os
import logging
from datetime import datetime
from dotenv import load_dotenv
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    filters,
    ContextTypes
)
from database import Database
from ocr_processor import YandexProOCR
# Импорт обработчиков и состояний смены (день/ночь/сутки)
from day_shift_handlers import (
    day_shift_mileage_start, day_shift_mileage_end, day_shift_screenshot,
    day_shift_screenshot_manual, day_shift_bort, day_shift_wash,
    day_shift_fuel, day_shift_water, day_shift_extra_expenses,
    day_shift_extra_expenses_comment, day_shift_start_cash,
    night_today_screenshot, night_today_manual, night_yesterday_total_screenshot,
    night_yesterday_total_manual, night_yesterday_base_screenshot, night_yesterday_base_manual,
    DAY_SHIFT_MILEAGE_START, DAY_SHIFT_MILEAGE_END, DAY_SHIFT_SCREENSHOT,
    DAY_SHIFT_SCREENSHOT_MANUAL, DAY_SHIFT_BORT, DAY_SHIFT_WASH,
    DAY_SHIFT_FUEL, DAY_SHIFT_WATER, DAY_SHIFT_EXTRA_EXPENSES,
    DAY_SHIFT_EXTRA_EXPENSES_COMMENT, DAY_SHIFT_START_CASH,
    NIGHT_TODAY_SCREENSHOT, NIGHT_TODAY_MANUAL, NIGHT_YESTERDAY_TOTAL_SCREENSHOT,
    NIGHT_YESTERDAY_TOTAL_MANUAL, NIGHT_YESTERDAY_BASE_SCREENSHOT, NIGHT_YESTERDAY_BASE_MANUAL
)

# Загрузка переменных окружения
load_dotenv()
BOT_TOKEN = os.getenv('BOT_TOKEN')

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# Инициализация базы данных
db = Database()

# Состояния для ConversationHandler
CASH_REGISTER, TIPS, EXTRA_INCOME, COMMENT = range(4)
SETTINGS_DRIVER_PERCENTAGE = 100
SETTINGS_BORT_PERCENTAGE = 101

# Главное меню
def get_main_menu():
    keyboard = [
        [KeyboardButton("📝 Внести смену")],
        [KeyboardButton("📊 Статистика"), KeyboardButton("⚙️ Настройки")],
    ]
    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    user = update.effective_user
    await update.message.reply_text(
        f"👋 Привет, {user.first_name}!\n\n"
        "Я помогу тебе вести учёт заработка в такси.\n\n"
        "Используй кнопки меню для управления:",
        reply_markup=get_main_menu()
    )


async def add_shift_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбор типа смены"""
    keyboard = [
        [KeyboardButton("🌞 Дневная"), KeyboardButton("🌙 Ночная")],
        [KeyboardButton("🔄 Сутки"), KeyboardButton("⚙️ Произвольная")],
        [KeyboardButton("❌ Отмена")]
    ]
    await update.message.reply_text(
        "📝 Выбери тип смены:",
        reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    )
    return CASH_REGISTER  # Используем как состояние выбора типа


def _normalize_shift_type(text: str):
    t = (text or '').strip().casefold()
    # Учитываем варианты ввода без эмодзи: "день", "дневная", "ночь", "ночная", "сутки"
    if any(k in t for k in ["🌞", "днев", "день", "day"]):
        return 'day'
    if any(k in t for k in ["🌙", "ноч", "night"]):
        return 'night'
    if any(k in t for k in ["🔄", "сут", "сутки", "daily", "24"]):
        return 'daily'
    return None


async def add_shift_cash(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка выбора типа смены и запуск нужного флоу"""
    text = update.message.text

    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END

    # Выбор типа смены (поддержка свободного ввода)
    shift_type = _normalize_shift_type(text)
    if shift_type in ('day', 'night', 'daily'):
        context.user_data['shift_type'] = shift_type
        context.user_data['shift_type_name'] = text

        # Для всех типов (включая ночную) сначала собираем пробег
        await update.message.reply_text(
            "📍 Введи начальный пробег:",
            reply_markup=ReplyKeyboardMarkup([[KeyboardButton("❌ Отмена")]], resize_keyboard=True)
        )
        return DAY_SHIFT_MILEAGE_START

    # Произвольная — как дневная, но все вводится вручную (без фото)
    if text == "⚙️ Произвольная" or text.strip().casefold() in ("произвольная", "custom"):
        context.user_data['shift_type'] = 'custom'
        context.user_data['manual_only'] = True
        await update.message.reply_text(
            "📍 Введи начальный пробег:",
            reply_markup=ReplyKeyboardMarkup([[KeyboardButton("❌ Отмена")]], resize_keyboard=True)
        )
        return DAY_SHIFT_MILEAGE_START

    # Непонятный ввод — попросим выбрать тип ещё раз
    keyboard = [
        [KeyboardButton("🌞 Дневная"), KeyboardButton("🌙 Ночная")],
        [KeyboardButton("🔄 Сутки"), KeyboardButton("⚙️ Произвольная")],
        [KeyboardButton("❌ Отмена")]
    ]
    await update.message.reply_text(
        "⚠️ Не понял. Выбери тип смены кнопкой или напиши: день/ночь/сутки.",
        reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    )
    return CASH_REGISTER


async def add_shift_tips(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение суммы чаевых"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    try:
        tips = float(text)
        if tips < 0:
            raise ValueError
        context.user_data['tips'] = tips
        await update.message.reply_text("💸 Введи дополнительный заработок:")
        return EXTRA_INCOME
    except ValueError:
        await update.message.reply_text("⚠️ Введи корректное число:")
        return TIPS


async def add_shift_extra(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение дополнительного заработка"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    try:
        extra_income = float(text)
        if extra_income < 0:
            raise ValueError
        context.user_data['extra_income'] = extra_income
        
        keyboard = [[KeyboardButton("⏭ Пропустить")], [KeyboardButton("❌ Отмена")]]
        await update.message.reply_text(
            "💬 Добавь комментарий к смене (необязательно):",
            reply_markup=ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        )
        return COMMENT
    except ValueError:
        await update.message.reply_text("⚠️ Введи корректное число:")
        return EXTRA_INCOME


async def add_shift_comment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получение комментария и сохранение смены"""
    text = update.message.text
    user_id = update.effective_user.id
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    comment = None if text == "⏭ Пропустить" else text
    
    # Получение процента водителя
    driver_percentage = db.get_driver_percentage(user_id)
    
    # Сохранение смены
    clean_earnings = db.add_shift(
        user_id,
        context.user_data['cash_register'],
        context.user_data['tips'],
        context.user_data['extra_income'],
        driver_percentage,
        comment
    )
    
    cash_profit = context.user_data['cash_register'] * driver_percentage / 100
    
    await update.message.reply_text(
        f"✅ Смена добавлена!\n\n"
        f"💰 Касса: {context.user_data['cash_register']:.2f}\n"
        f"💵 Чаевые: {context.user_data['tips']:.2f}\n"
        f"💸 Доп. заработок: {context.user_data['extra_income']:.2f}\n"
        f"📈 Твой % ({driver_percentage}%) от кассы: {cash_profit:.2f}\n"
        f"{'💬 Комментарий: ' + comment if comment else ''}\n\n"
        f"🎯 Чистый заработок: {clean_earnings:.2f}",
        reply_markup=get_main_menu()
    )
    
    return ConversationHandler.END


async def settings_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало настроек"""
    user_id = update.effective_user.id
    current_driver = db.get_driver_percentage(user_id)
    current_bort = db.get_bort_percentage(user_id)
    
    keyboard = ReplyKeyboardMarkup([[KeyboardButton("⏭ Пропустить")],[KeyboardButton("❌ Отмена")]], resize_keyboard=True)
    await update.message.reply_text(
        f"⚙️ Настройки\n\n"
        f"Процент водителя: {current_driver}%\n"
        f"Процент от борта: {current_bort}%\n\n"
        f"Введи НОВЫЙ процент водителя (0-100) или нажми 'Пропустить':",
        reply_markup=keyboard
    )
    return SETTINGS_DRIVER_PERCENTAGE


async def settings_driver_percentage(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сохранение процента водителя, затем запрос процента борта"""
    text = update.message.text
    user_id = update.effective_user.id
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    if text == "⏭ Пропустить":
        pass
    else:
        try:
            percentage = float(text)
            if percentage < 0 or percentage > 100:
                raise ValueError
            db.set_driver_percentage(user_id, percentage)
        except ValueError:
            await update.message.reply_text("⚠️ Введи корректное число от 0 до 100 или нажми 'Пропустить':")
            return SETTINGS_DRIVER_PERCENTAGE
    
    # Спрашиваем процент борта
    current_bort = db.get_bort_percentage(user_id)
    keyboard = ReplyKeyboardMarkup([[KeyboardButton("⏭ Пропустить")],[KeyboardButton("❌ Отмена")]], resize_keyboard=True)
    await update.message.reply_text(
        f"Введи НОВЫЙ процент от борта (0-100) или нажми 'Пропустить' (сейчас {current_bort}%):",
        reply_markup=keyboard
    )
    return SETTINGS_BORT_PERCENTAGE


async def settings_bort_percentage(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сохранение процента борта и завершение"""
    text = update.message.text
    user_id = update.effective_user.id
    
    if text == "❌ Отмена":
        await update.message.reply_text("Отменено.", reply_markup=get_main_menu())
        return ConversationHandler.END
    
    if text != "⏭ Пропустить":
        try:
            percentage = float(text)
            if percentage < 0 or percentage > 100:
                raise ValueError
            db.set_bort_percentage(user_id, percentage)
        except ValueError:
            await update.message.reply_text("⚠️ Введи корректное число от 0 до 100 или нажми 'Пропустить':")
            return SETTINGS_BORT_PERCENTAGE
    
    driver = db.get_driver_percentage(user_id)
    bort = db.get_bort_percentage(user_id)
    await update.message.reply_text(
        f"✅ Сохранено.\nПроцент водителя: {driver}%\nПроцент от борта: {bort}%",
        reply_markup=get_main_menu()
    )
    return ConversationHandler.END


async def statistics_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Меню статистики"""
    keyboard = [
        [InlineKeyboardButton("📊 Общая статистика", callback_data="statsmenu_general")],
        [InlineKeyboardButton("💵 Только касса", callback_data="statsmenu_cash")],
        [InlineKeyboardButton("💵 Только чаевые", callback_data="statsmenu_tips")],
        [InlineKeyboardButton("💸 Только доп. заработок", callback_data="statsmenu_extra")],
        [InlineKeyboardButton("🏆 Топ смен", callback_data="statsmenu_top")],
    ]
    
    await update.message.reply_text(
        "📊 Выбери тип статистики:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def statistics_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка callback-кнопок: статистика и показ отчёта смены"""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id

    # Показ отчёта по смене
    if query.data.startswith("show_shift_report_"):
        shift_id = int(query.data.split("_")[-1])
        shift = db.get_shift_for_user(user_id, shift_id)
        if not shift:
            await query.message.reply_text("Смена не найдена.")
            return

        # Формируем отчёт
        shift_type_names = {'day': 'день', 'night': 'ночь', 'daily': 'сутки'}
        date_str = datetime.now().strftime('%d.%m.%y')
        shift_name = shift_type_names.get(shift.get('shift_type','day'), shift.get('shift_type','day'))
        mileage = (shift.get('mileage_end') or 0) - (shift.get('mileage_start') or 0)
        yandex_cash = shift.get('yandex_cash') or 0
        yandex_cashless = shift.get('yandex_cashless') or 0
        tips_amount = shift.get('tips_amount') or 0
        cashless_with_tips = yandex_cashless + tips_amount
        yandex_revenue = yandex_cash + yandex_cashless
        bort = shift.get('bort') or 0
        wash = shift.get('wash') or 0
        fuel = shift.get('fuel') or 0
        water = shift.get('water') or 0
        extra_expenses = shift.get('extra_expenses') or 0
        start_cash = shift.get('start_cash') or 0
        total_revenue = yandex_revenue + bort
        total_cash = start_cash + yandex_cash + bort - wash - fuel - (water or 0) - (extra_expenses or 0)

        report = (
            f"✅ Смена добавлена!\n\n"
            f"Дата: {date_str} {shift_name}\n\n"
            f"Пробег за смену: {mileage}\n"
            f"Начало: {shift.get('mileage_start') or 0}\n"
            f"Конец: {shift.get('mileage_end') or 0}\n\n"
            f"Выручка яша🚕: {yandex_revenue:.0f}\n"
            f"Нал💸 {yandex_cash:.0f}\n"
            f"Безнал💳 {cashless_with_tips:.0f}\n"
            f"Борт: {bort:.0f}\n"
            f"Итог за смену💰: {total_revenue:.0f}\n\n"
        )
        if wash:
            report += f"Мойка🚿: {wash:.0f}\n"
        if fuel:
            report += f"Заправка⛽️: {fuel:.0f}\n"
        if water:
            report += f"Вода💧: {water:.0f}\n"
        if extra_expenses:
            comment = shift.get('extra_expenses_comment') or ''
            comment = f" ({comment})" if comment else ''
            report += f"Доп. траты: {extra_expenses:.0f}{comment}\n"
        report += f"СТАРТ нал: {start_cash:.0f}\n"
        report += f"Общий нал: {total_cash:.0f}"

        await query.message.reply_text(report, reply_markup=get_main_menu())
        return
    
    # Выбор типа статистики
    if query.data.startswith("statsmenu_"):
        stat_type = query.data.split("_")[1]
        context.user_data['stat_type'] = stat_type
        
        keyboard = [
            [InlineKeyboardButton("7 дней", callback_data=f"statsperiod_7")],
            [InlineKeyboardButton("15 дней", callback_data=f"statsperiod_15")],
            [InlineKeyboardButton("30 дней", callback_data=f"statsperiod_30")],
            [InlineKeyboardButton("Год (365 дней)", callback_data=f"statsperiod_365")],
            [InlineKeyboardButton("⬅️ Назад", callback_data="stats_back")],
        ]
        
        type_names = {
            'general': 'Общая статистика',
            'cash': 'Статистика по кассе',
            'tips': 'Статистика по чаевым',
            'extra': 'Статистика по доп. заработку',
            'top': 'Топ смен'
        }
        
        await query.edit_message_text(
            f"📊 {type_names[stat_type]}\nВыбери период:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    
    # Отображение статистики за период
    elif query.data.startswith("statsperiod_"):
        days = int(query.data.split("_")[1])
        stat_type = context.user_data.get('stat_type', 'general')
        
        period_name = {
            7: "7 дней",
            15: "15 дней",
            30: "30 дней",
            365: "год"
        }[days]
        
        if stat_type == 'general':
            stats = db.get_statistics(user_id, days)
            driver_percentage = db.get_driver_percentage(user_id)
            
            message = (
                f"📊 Общая статистика за {period_name}\n"
                f"────────────────────\n"
                f"🎯 Общий заработок: {stats['total_earnings']:.2f}\n"
                f"────────────────────\n"
                f"💰 Касса (всего): {stats['total_cash_register']:.2f}\n"
                f"📈 Твоя прибыль с кассы: {stats['total_cash_profit']:.2f}\n"
                f"💵 Чаевые: {stats['total_tips']:.2f}\n"
                f"💸 Доп. заработок: {stats['total_extra']:.2f}\n"
                f"────────────────────\n"
                f"📅 Смен: {stats['shift_count']}"
            )
            
            if stats['shift_count'] > 0:
                avg_earnings = stats['total_earnings'] / stats['shift_count']
                avg_cash = stats['total_cash_register'] / stats['shift_count']
                message += f"\n📊 Средняя смена: {avg_earnings:.2f}\n"
                message += f"💰 Средняя касса: {avg_cash:.2f}"
        
        elif stat_type in ['cash', 'tips', 'extra']:
            stats = db.get_statistics_by_type(user_id, days, stat_type)
            
            type_names = {
                'cash': '💰 Касса',
                'tips': '💵 Чаевые',
                'extra': '💸 Доп. заработок'
            }
            
            message = (
                f"{type_names[stat_type]} за {period_name}\n"
                f"────────────────────\n"
            )
            
            if stat_type == 'cash':
                message += f"💰 Всего по кассе: {stats['total']:.2f}\n"
                message += f"📈 Твоя прибыль: {stats['total_profit']:.2f}\n\n"
            else:
                message += f"🎯 Всего: {stats['total']:.2f}\n\n"
            
            message += (
                f"📊 Среднее: {stats['avg']:.2f}\n"
                f"🔼 Максимум: {stats['max']:.2f}\n"
                f"🔽 Минимум: {stats['min']:.2f}\n"
                f"────────────────────\n"
                f"📅 Смен: {stats['count']}"
            )
        
        elif stat_type == 'top':
            shifts = db.get_top_shifts(user_id, days, limit=10)
            
            if not shifts:
                message = f"🎯 За {period_name} нет смен"
            else:
                message = f"🏆 Топ-{len(shifts)} смен за {period_name}\n"
                message += "────────────────────\n"
                
                for i, shift in enumerate(shifts, 1):
                    date_str = shift['date'].split()[0] if ' ' in shift['date'] else shift['date'][:10]
                    cash_profit = shift['cash_register'] * shift['driver_percentage'] / 100
                    
                    message += (
                        f"{i}. {date_str}\n"
                        f"   💰 {shift['clean_earnings']:.2f} "
                        f"(📈{cash_profit:.0f} + 💵{shift['tips']:.0f} + 💸{shift['extra_income']:.0f})\n"
                    )
                    if shift['comment']:
                        message += f"   💬 {shift['comment'][:30]}\n"
        
        keyboard = [[InlineKeyboardButton("⬅️ Назад", callback_data=f"statsmenu_{stat_type}")]]
        await query.edit_message_text(message, reply_markup=InlineKeyboardMarkup(keyboard))
    
    elif query.data == "stats_back":
        keyboard = [
            [InlineKeyboardButton("📊 Общая статистика", callback_data="statsmenu_general")],
            [InlineKeyboardButton("💵 Только касса", callback_data="statsmenu_cash")],
            [InlineKeyboardButton("💵 Только чаевые", callback_data="statsmenu_tips")],
            [InlineKeyboardButton("💸 Только доп. заработок", callback_data="statsmenu_extra")],
            [InlineKeyboardButton("🏆 Топ смен", callback_data="statsmenu_top")],
        ]
        await query.edit_message_text(
            "📊 Выбери тип статистики:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена операции"""
    await update.message.reply_text("Операция отменена.", reply_markup=get_main_menu())
    return ConversationHandler.END


def main():
    """Запуск бота"""
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Обработчик добавления смены
    add_shift_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^📝 Внести смену$"), add_shift_start)],
        states={
            CASH_REGISTER: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_shift_cash)],
            TIPS: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_shift_tips)],
            EXTRA_INCOME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_shift_extra)],
            COMMENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_shift_comment)],
            # Состояния для дневной/ночной/суточной смены
            DAY_SHIFT_MILEAGE_START: [MessageHandler(filters.TEXT & ~filters.COMMAND, day_shift_mileage_start)],
            DAY_SHIFT_MILEAGE_END: [MessageHandler(filters.TEXT & ~filters.COMMAND, day_shift_mileage_end)],
            DAY_SHIFT_SCREENSHOT: [MessageHandler((filters.PHOTO | filters.TEXT) & ~filters.COMMAND, day_shift_screenshot)],
            DAY_SHIFT_SCREENSHOT_MANUAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, day_shift_screenshot_manual)],
            NIGHT_TODAY_SCREENSHOT: [MessageHandler((filters.PHOTO | filters.TEXT) & ~filters.COMMAND, night_today_screenshot)],
            NIGHT_TODAY_MANUAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, night_today_manual)],
            NIGHT_YESTERDAY_TOTAL_SCREENSHOT: [MessageHandler((filters.PHOTO | filters.TEXT) & ~filters.COMMAND, night_yesterday_total_screenshot)],
            NIGHT_YESTERDAY_TOTAL_MANUAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, night_yesterday_total_manual)],
            NIGHT_YESTERDAY_BASE_SCREENSHOT: [MessageHandler((filters.PHOTO | filters.TEXT) & ~filters.COMMAND, night_yesterday_base_screenshot)],
            NIGHT_YESTERDAY_BASE_MANUAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, night_yesterday_base_manual)],
            DAY_SHIFT_BORT: [MessageHandler(filters.TEXT & ~filters.COMMAND, day_shift_bort)],
            DAY_SHIFT_WASH: [MessageHandler(filters.TEXT & ~filters.COMMAND, day_shift_wash)],
            DAY_SHIFT_FUEL: [MessageHandler((filters.PHOTO | filters.TEXT) & ~filters.COMMAND, day_shift_fuel)],
            DAY_SHIFT_WATER: [MessageHandler(filters.TEXT & ~filters.COMMAND, day_shift_water)],
            DAY_SHIFT_EXTRA_EXPENSES: [MessageHandler(filters.TEXT & ~filters.COMMAND, day_shift_extra_expenses)],
            DAY_SHIFT_EXTRA_EXPENSES_COMMENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, day_shift_extra_expenses_comment)],
            DAY_SHIFT_START_CASH: [MessageHandler(filters.TEXT & ~filters.COMMAND, day_shift_start_cash)],
        },
        fallbacks=[MessageHandler(filters.Regex("^❌ Отмена$"), cancel)],
        allow_reentry=True,
    )
    
    # Обработчик настроек
    settings_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex("^⚙️ Настройки$"), settings_start)],
        states={
            SETTINGS_DRIVER_PERCENTAGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, settings_driver_percentage)],
            SETTINGS_BORT_PERCENTAGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, settings_bort_percentage)],
        },
        fallbacks=[MessageHandler(filters.Regex("^❌ Отмена$"), cancel)],
    )
    
    # Добавление обработчиков
    application.add_handler(CommandHandler("start", start))
    application.add_handler(add_shift_conv)
    application.add_handler(settings_conv)
    application.add_handler(MessageHandler(filters.Regex("📊 Статистика$"), statistics_menu))
    application.add_handler(CallbackQueryHandler(statistics_callback))
    
    # Запуск бота
    print("🤖 Бот запущен!")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
