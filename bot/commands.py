
from aiogram import Router, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


from reports.report_generator import generate_report_html

router = Router()


# -------------------------
# /report_today
# -------------------------
@router.message(Command("report_today"))
async def report_today(message: types.Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Все", callback_data="report_today_all")],
        [InlineKeyboardButton(text="Математика", callback_data="report_today_Математика")],
        [InlineKeyboardButton(text="Русский", callback_data="report_today_Русский")],
        [InlineKeyboardButton(text="Физика", callback_data="report_today_Физика")],
    ])
    await message.answer("Выберите предмет для отчёта за сегодня:", reply_markup=keyboard)




# -------------------------
# /report_week
# -------------------------
@router.message(Command("report_week"))
async def report_week(message: types.Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Все", callback_data="report_week_all")],
        [InlineKeyboardButton(text="Математика", callback_data="report_week_Математика")],
        [InlineKeyboardButton(text="Русский", callback_data="report_week_Русский")],
        [InlineKeyboardButton(text="Физика", callback_data="report_week_Физика")],
    ])
    await message.answer("Выберите предмет для отчёта за неделю:", reply_markup=keyboard)

# -------------------------
# callback
# -------------------------

@router.callback_query(lambda c: c.data.startswith("report_"))
async def handle_report_callback(callback_query: types.CallbackQuery):
    data = callback_query.data  # например: "report_today_Математика"

    # Определяем timeframe
    if data.startswith("report_today"):
        timeframe = "day"
    elif data.startswith("report_week"):
        timeframe = "week"
    else:
        timeframe = "day"

    # Определяем фильтр по предмету
    parts = data.split("_")
    subject_filter = None if parts[-1] == "all" else parts[-1]

    # Получаем child_id (например, телеграм ID пользователя)
    child_id = callback_query.from_user.id

    # Генерация отчёта
    html = generate_report_html(child_id=child_id, timeframe=timeframe, subject_filter=subject_filter)

    # Проверка на пустой отчёт
    if not html or not html.strip():
        await callback_query.message.answer("Отчёт пустой или не удалось его сформировать.")
        return

    # Заменяем <br> на перенос строки
    html = html.replace("<br>", "\n").replace("<br/>", "\n")

    # Ограничение длины сообщения Telegram
    MAX_LEN = 4096

    if len(html) > MAX_LEN:
        for i in range(0, len(html), MAX_LEN):
            part = html[i:i + MAX_LEN]
            await callback_query.message.answer(part, parse_mode="HTML")
    else:
        await callback_query.message.answer(html, parse_mode="HTML")