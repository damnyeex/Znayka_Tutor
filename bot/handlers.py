from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext

from bot.utils import save_task, save_file, clear_user_history
from bot.state_manager import state_manager

from bot.lim import (
    get_step_by_step_explanation,
    get_correct_answer,
    check_child_answer,
    extract_number,
    is_correct
)

router = Router()


# --------------------------------------------------
# FSM состояния
# --------------------------------------------------

class TutorState(StatesGroup):
    waiting_for_subject_name = State()
    solving_task = State()          # активное решение задачи


# --------------------------------------------------
# /start
# --------------------------------------------------

@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):

    child_id = str(message.from_user.id)

    state_manager.clear(child_id)
    await state.clear()

    await message.answer(
        "Привет! Я Znayka Tutor 🤓\n\n"
        "Отправь мне задачу, и я помогу тебе её понять.\n\n"
        "Команды:\n"
        "/help — список команд\n"
        "/subject — выбрать предмет\n"
        "/set_grade — выбрать класс (1-4)\n"
        "/new_task — начать новую задачу\n"
        "/report_today — отчёт за сегодня\n"
        "/report_week — отчёт за неделю"
    )


# --------------------------------------------------
# /help
# --------------------------------------------------

@router.message(Command("help"))
async def cmd_help(message: Message):

    await message.answer(
        "Доступные команды:\n\n"
        "/start — запуск бота\n"
        "/help — помощь\n"
        "/subject — выбрать предмет\n"
        "/set_grade — указать класс (1-4)\n"
        "/clear_history — очистить историю задач\n"
        "/new_task — начать новую задачу (сброс текущей)\n"
        "/report_today — отчёт за сегодня\n"
        "/report_week — отчёт за неделю\n\n"
        "Также можно просто отправить задачу текстом."
    )


# --------------------------------------------------
# /clear_history
# --------------------------------------------------

@router.message(Command("clear_history"))
async def cmd_clear_history(message: Message, state: FSMContext):

    child_id = str(message.from_user.id)

    state_manager.clear(child_id)
    await state.clear()

    clear_user_history(child_id)

    await message.answer(
        "История задач очищена 🧹\n\n"
        "Теперь можно начать заново.\n"
        "Отправь новую задачу!"
    )


# --------------------------------------------------
# /new_task - принудительный сброс текущей задачи
# --------------------------------------------------

@router.message(Command("new_task"))
async def cmd_new_task(message: Message, state: FSMContext):
    child_id = str(message.from_user.id)

    state_manager.clear(child_id)
    await state.clear()

    await message.answer(
        "Текущая задача сброшена. Отправляй новую задачу! ✨"
    )


# --------------------------------------------------
# /subject - выбор предмета
# --------------------------------------------------

@router.message(Command("subject"))
async def cmd_subject(message: Message, state: FSMContext):

    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Математика"), KeyboardButton(text="Русский язык")],
            [KeyboardButton(text="Литературное чтение"), KeyboardButton(text="Окружающий мир")],
            [KeyboardButton(text="Труд (технология)"), KeyboardButton(text="Финансовая грамотность")],
            [KeyboardButton(text="Логопедия"), KeyboardButton(text="Развитие мышления")],
            [KeyboardButton(text="Другой")]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )

    await message.answer("Выберите предмет:", reply_markup=keyboard)


# --------------------------------------------------
# стандартные предметы (расширенный список)
# --------------------------------------------------

STANDARD_SUBJECTS = [
    "Математика", "Русский язык", "Литературное чтение",
    "Окружающий мир", "Труд (технология)", "Финансовая грамотность",
    "Логопедия", "Развитие мышления"
]

@router.message(lambda m: m.text in STANDARD_SUBJECTS)
async def handle_standard_subject(message: Message):

    child_id = str(message.from_user.id)
    subject = message.text

    data = state_manager.get(child_id) or {}
    data["subject"] = subject

    state_manager.set(child_id, data)

    await message.answer(
        f"Предмет выбран: {subject}\n"
        "Теперь отправьте задачу."
    )


# --------------------------------------------------
# другой предмет
# --------------------------------------------------

@router.message(lambda m: m.text == "Другой")
async def handle_other_subject(message: Message, state: FSMContext):

    await state.set_state(TutorState.waiting_for_subject_name)

    await message.answer("Введите название предмета:")


@router.message(TutorState.waiting_for_subject_name)
async def handle_custom_subject(message: Message, state: FSMContext):

    child_id = str(message.from_user.id)
    subject = message.text

    data = state_manager.get(child_id) or {}
    data["subject"] = subject

    state_manager.set(child_id, data)

    await state.clear()

    await message.answer(
        f"Предмет установлен: {subject}\n"
        "Теперь отправьте задачу."
    )


# --------------------------------------------------
# /set_grade - выбор класса начальной школы
# --------------------------------------------------

@router.message(Command("set_grade"))
async def cmd_set_grade(message: Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="1 класс", callback_data="grade_1")],
        [InlineKeyboardButton(text="2 класс", callback_data="grade_2")],
        [InlineKeyboardButton(text="3 класс", callback_data="grade_3")],
        [InlineKeyboardButton(text="4 класс", callback_data="grade_4")]
    ])
    await message.answer("Выбери свой класс:", reply_markup=keyboard)


@router.callback_query(lambda c: c.data and c.data.startswith("grade_"))
async def process_grade(callback: CallbackQuery):
    grade = int(callback.data.split("_")[1])
    child_id = str(callback.from_user.id)

    data = state_manager.get(child_id) or {}
    data["grade"] = grade
    state_manager.set(child_id, data)

    await callback.message.edit_text(f"✅ Класс установлен: {grade}")
    await callback.answer()


# --------------------------------------------------
# ОБРАБОТКА ТЕКСТА (основная логика)
# --------------------------------------------------

@router.message(lambda message: message.text and not message.text.startswith("/"))
async def handle_text(message: Message, state: FSMContext):

    child_id = str(message.from_user.id)
    user_text = message.text

    # Получаем состояние FSM и данные state_manager
    current_state = await state.get_state()
    data = state_manager.get(child_id) or {}

    subject = data.get("subject", "Другой")
    grade = data.get("grade", 2)  # по умолчанию 2 класс
    current_task = data.get("current_task")
    correct_answer = data.get("correct_answer")

    # --------------------------------------------------
    # Если нет активной задачи или состояние не solving_task -> новая задача
    # --------------------------------------------------
    if current_state != TutorState.solving_task or not current_task:

        task_text = user_text

        # Генерация объяснения с учётом класса
        explanation = get_step_by_step_explanation(task_text, subject, grade)
        correct_answer = get_correct_answer(task_text)

        # Сохраняем задачу в state_manager и переходим в состояние решения
        state_manager.set(child_id, {
            "current_task": task_text,
            "correct_answer": correct_answer,
            "subject": subject,
            "grade": grade
        })
        await state.set_state(TutorState.solving_task)

        save_task(
            child_id=child_id,
            task_text=task_text,
            subject=subject,
            explanation=explanation
        )

        await message.answer(f"📚 Задача принята! Предмет: {subject}, класс: {grade}")
        await message.answer(explanation)

        return

    # --------------------------------------------------
    # Активная задача: проверка ответа ребёнка
    # --------------------------------------------------
    explanation = check_child_answer(
        current_task,
        user_text,
        correct_answer,
        grade
    )

    await message.answer(explanation)

    # --------------------------------------------------
    # Проверка правильности ответа (точное сравнение чисел)
    # --------------------------------------------------
    if is_correct(user_text, correct_answer):
        # Ответ верный — завершаем задачу
        state_manager.clear(child_id)
        await state.clear()

        # Кнопка для удобства начала новой задачи
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✨ Новая задача", callback_data="new_task")]
        ])
        await message.answer(
            "🎉 Молодец! Задача решена верно!\n\n"
            "Можешь отправить новую задачу или нажать кнопку ниже.",
            reply_markup=keyboard
        )


# --------------------------------------------------
# Обработка кнопки "Новая задача" (инлайн)
# --------------------------------------------------
@router.callback_query(lambda c: c.data == "new_task")
async def new_task_callback(callback: CallbackQuery, state: FSMContext):
    child_id = str(callback.from_user.id)
    state_manager.clear(child_id)
    await state.clear()

    await callback.message.edit_text("✨ Готов к новой задаче! Отправляй.")
    await callback.answer()


# --------------------------------------------------
# ФАЙЛЫ (фото, документы)
# --------------------------------------------------

@router.message(lambda message: message.photo or message.document)
async def handle_files(message: Message):

    child_id = str(message.from_user.id)

    file_path = await save_file(message)

    save_task(
        child_id=child_id,
        task_text=f"Файл: {file_path}",
        file_path=file_path
    )

    await message.answer(f"Файл сохранён: {file_path}")