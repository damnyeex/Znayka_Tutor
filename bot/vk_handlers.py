from vk_api.keyboard import VkKeyboard, VkKeyboardColor
import re
from html import unescape
from typing import Any



from bot.dialog_memory import (
    add_message,
    clear_history as clear_dialog_history
)

from bot.lim import (
    get_step_by_step_explanation,
    get_follow_up_response,
    get_correct_answer,
    check_child_answer,
    is_correct,
    is_intermediate_step
)

from bot.state_manager import state_manager
from bot.utils import (
    save_task,
    save_turn,
    clear_user_history,
    ensure_student_profile,
    get_student_parent_code,
    update_student_grade,
    bind_parent_code_to_vk,
    get_child_id_by_parent_vk,
    unbind_parent_vk,
    mark_task_solved
)
from reports.report_generator import generate_report_html, generate_parent_report_text


STANDARD_SUBJECTS = [
    "Математика",
    "Русский язык",
    "Литературное чтение",
    "Окружающий мир",
    "Труд (технология)",
    "Финансовая грамотность",
    "Логопедия",
    "Развитие мышления"
]

SUBJECT_ALIASES = {
    "Русский": "Русский язык",
    "Русский язык": "Русский язык",
    "Литературное чтение": "Литературное чтение",
    "Окружающий мир": "Окружающий мир",
    "Труд": "Труд (технология)",
    "Труд (технология)": "Труд (технология)",
    "Финансовая грамотность": "Финансовая грамотность",
    "Логопедия": "Логопедия",
    "Развитие мышления": "Развитие мышления",
    "Математика": "Математика",
}

DIALOG_MODE_TASK = "task"
DIALOG_MODE_FOLLOWUP = "followup"

MATH_SYMBOLS_PATTERN = (
    r"[0-9a-zA-Zа-яА-Я"
    r"\+\-\*/=()\[\]\{\}"
    r"\^√<>≤≥±%"
    r"÷×.,:;!?"
    r"\s]+"
)

_UNSET = object()


def canonical_subject(text: str) -> str:
    return SUBJECT_ALIASES.get(text.strip(), text.strip())


def looks_like_followup(text: str) -> bool:
    t = text.lower().strip()

    if len(t) < 4:
        return False

    FOLLOWUP_PATTERNS = [
        r"подробнее",
        r"объясни",
        r"объясни пожалуйста",
        r"объясни,",
        r"почему",
        r"как это",
        r"что значит",
        r"что означает",
        r"интересный факт",
        r"интересным фактом",
        r"факт про",
        r"расскажи",
        r"расскажи про",
        r"не понял",
        r"дополни",
        r"дополни пожалуйста",
        r"уточни",
        r"уточняющий вопрос",
        r"про прошлой задаче",
        r"по прошлой задаче",
        r"ещё",
        r"еще",
        r"спасибо",
        r"понял",
        r"ясно"
    ]

    for pattern in FOLLOWUP_PATTERNS:
        if re.search(pattern, t):
            return True

    if t.endswith("?"):
        return True

    return False


def looks_like_task(text: str) -> bool:
    text = text.lower().strip()

    if len(text) < 3:
        return False

    blacklist = [
        "привет",
        "ку",
        "лол",
        "ахах",
        "как дела",
        "пон",
        "ясно",
        "ок",
        "окей",
        "спасибо",
        "хаха",
        "тест",
        "set_grade",
        "subject",
        "new_task",
        "clear_history",
        "report_today",
        "report_week",
        "parent_login",
        "parent_logout",
        "parent_report_today",
        "parent_report_week",
        "parent_code",
        "help",
        "start",
        "/set_grade",
        "/subject",
        "/new_task",
        "/clear_history",
        "/report_today",
        "/report_week",
        "/parent_login",
        "/parent_logout",
        "/parent_report_today",
        "/parent_report_week",
        "/parent_code",
        "/help",
        "/start"
    ]

    if text in blacklist:
        return False

    if re.fullmatch(MATH_SYMBOLS_PATTERN, text):
        return bool(re.search(r"\d+\s*[\+\-\*/=]\s*\d+", text))

    if re.search(r"[\d\)\]]\s*[\+\-\*/\^=÷×]\s*[\d\(\[]", text):
        return True

    if re.search(r"\d+\s*\^\s*\d+", text):
        return True

    if re.search(r"\d+\s*[\*/+-]\s*\d+", text):
        return True

    task_patterns = [
        r"сколько",
        r"чему равно",
        r"реши",
        r"вычисли",
        r"найди",
        r"пример",
        r"у\s+\w+\s+было",
        r"осталось",
        r"купили",
        r"стоит",
        r"подчеркни",
        r"вставь",
        r"напиши",
        r"разбери",
        r"какая\s+буква",
        r"объясни",
        r"как\s+решить",
        r"помоги\s+решить"
    ]

    matches = 0
    for pattern in task_patterns:
        if re.search(pattern, text):
            matches += 1

    if matches >= 2:
        return True

    if matches >= 1 and len(text.split()) >= 3:
        return True

    return False


def is_valid_custom_subject(text: str) -> bool:
    text = text.strip()

    if len(text) < 3 or len(text) > 40:
        return False

    if re.search(r"\d", text):
        return False

    if not re.fullmatch(r"[A-Za-zА-Яа-яЁё\s\-]+", text):
        return False

    low = text.lower().strip()

    allowed_single = {
        "математика",
        "русский",
        "язык",
        "чтение",
        "литература",
        "окружающий",
        "мир",
        "логопедия",
        "мышление",
        "технология",
        "финансы",
        "грамотность",
        "английский",
        "химия",
        "физика",
        "биология",
        "история",
        "география",
        "информатика",
        "музыка",
        "изо"
    }

    if len(low.split()) >= 2:
        return True

    return low in allowed_single


def detect_subject(text: str) -> str:
    text = text.lower()

    subject_patterns = {
        "Математика": [
            r"\d+\s*[\+\-\*/=]\s*\d+",
            r"сколько",
            r"вычисли",
            r"реши",
            r"уравнение",
            r"сумма",
            r"разность",
            r"произведен",
            r"дроб",
            r"процент",
            r"пример"
        ],
        "Русский язык": [
            r"ударени",
            r"падеж",
            r"существитель",
            r"глагол",
            r"прилагатель",
            r"разбор",
            r"орфограф",
            r"букв",
            r"слово",
            r"предложен"
        ],
        "Литературное чтение": [
            r"главн",
            r"геро",
            r"рассказ",
            r"сказк",
            r"автор",
            r"чему\s+учит",
            r"текст"
        ],
        "Окружающий мир": [
            r"природ",
            r"животн",
            r"растен",
            r"погод",
            r"времена\s+года",
            r"планет",
            r"материк"
        ],
        "Труд (технология)": [
            r"поделк",
            r"издел",
            r"инструмент",
            r"аппликац",
            r"технолог"
        ],
        "Финансовая грамотность": [
            r"деньг",
            r"рубл",
            r"монет",
            r"бюджет",
            r"покупк",
            r"цен"
        ],
        "Логопедия": [
            r"звук",
            r"слог",
            r"речь",
            r"произнош",
            r"логопед"
        ],
        "Развитие мышления": [
            r"логик",
            r"закономерн",
            r"последовательност",
            r"лишн",
            r"наход"
        ]
    }

    for subject, patterns in subject_patterns.items():
        for pattern in patterns:
            if re.search(pattern, text):
                return subject

    return "Другой"


def subject_keyboard():
    keyboard = VkKeyboard(one_time=True)

    keyboard.add_button("Математика", color=VkKeyboardColor.PRIMARY)
    keyboard.add_button("Русский язык", color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()

    keyboard.add_button("Литературное чтение", color=VkKeyboardColor.SECONDARY)
    keyboard.add_button("Окружающий мир", color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()

    keyboard.add_button("Труд (технология)", color=VkKeyboardColor.SECONDARY)
    keyboard.add_button("Финансовая грамотность", color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()

    keyboard.add_button("Логопедия", color=VkKeyboardColor.SECONDARY)
    keyboard.add_button("Развитие мышления", color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()

    keyboard.add_button("Другой", color=VkKeyboardColor.NEGATIVE)

    return keyboard.get_keyboard()


def grade_keyboard():
    keyboard = VkKeyboard(one_time=True)

    keyboard.add_button("1 класс", color=VkKeyboardColor.PRIMARY)
    keyboard.add_button("2 класс", color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()

    keyboard.add_button("3 класс", color=VkKeyboardColor.PRIMARY)
    keyboard.add_button("4 класс", color=VkKeyboardColor.PRIMARY)

    return keyboard.get_keyboard()


def report_keyboard():
    keyboard = VkKeyboard(one_time=True)

    keyboard.add_button("Все", color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()

    keyboard.add_button("Математика", color=VkKeyboardColor.PRIMARY)
    keyboard.add_button("Русский язык", color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()

    keyboard.add_button("Литературное чтение", color=VkKeyboardColor.SECONDARY)
    keyboard.add_button("Окружающий мир", color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()

    keyboard.add_button("Труд (технология)", color=VkKeyboardColor.SECONDARY)
    keyboard.add_button("Финансовая грамотность", color=VkKeyboardColor.SECONDARY)
    keyboard.add_line()

    keyboard.add_button("Логопедия", color=VkKeyboardColor.SECONDARY)
    keyboard.add_button("Развитие мышления", color=VkKeyboardColor.SECONDARY)

    return keyboard.get_keyboard()


def html_to_text(html_text: str) -> str:
    text = html_text.replace("<br>", "\n").replace("<br/>", "\n")
    text = re.sub(r"<[^>]+>", "", text)
    text = unescape(text)
    return text.strip()


def split_report_blocks(text: str, limit: int = 3500) -> list[str]:
    sections = text.split("🟦🟦🟦 TASK_DIVIDER 🟦🟦🟦")

    chunks = []
    current = ""

    for section in sections:
        section = section.strip()

        if not section:
            continue

        if len(current) + len(section) + 2 > limit:
            if current:
                chunks.append(current.strip())
            current = section
        else:
            current += "\n\n" + section

    if current:
        chunks.append(current.strip())

    return chunks


def _set_state(
    user_id: int,
    *,
    subject: Any = _UNSET,
    grade: Any = _UNSET,
    current_task: Any = _UNSET,
    current_task_id: Any = _UNSET,
    correct_answer: Any = _UNSET,
    waiting_grade: Any = _UNSET,
    waiting_subject: Any = _UNSET,
    waiting_report: Any = _UNSET,
    waiting_parent_report: Any = _UNSET,
    dialog_mode: Any = _UNSET,
    last_task: Any = _UNSET,
    last_task_id: Any = _UNSET,
    last_correct_answer: Any = _UNSET,
    last_subject: Any = _UNSET,
    last_grade: Any = _UNSET,
    last_explanation: Any = _UNSET,
):
    state = state_manager.get(user_id) or {}

    updates = {
        "subject": subject,
        "grade": grade,
        "current_task": current_task,
        "current_task_id": current_task_id,
        "correct_answer": correct_answer,
        "waiting_grade": waiting_grade,
        "waiting_subject": waiting_subject,
        "waiting_report": waiting_report,
        "waiting_parent_report": waiting_parent_report,
        "dialog_mode": dialog_mode,
        "last_task": last_task,
        "last_task_id": last_task_id,
        "last_correct_answer": last_correct_answer,
        "last_subject": last_subject,
        "last_grade": last_grade,
        "last_explanation": last_explanation,
    }

    for key, value in updates.items():
        if value is _UNSET:
            continue
        if value is None:
            state.pop(key, None)
        else:
            state[key] = value

    state_manager.set(user_id, state)
    return state


def _student_start_text(parent_code: str) -> str:
    return (
        "Привет! Я Znayka Tutor 🤓\n\n"
        "Для начала выбери свой класс 👇\n\n"
        f"Код для родителя: {parent_code}\n"
        "Передай его родителю, чтобы он мог получать отчёты."
    )


def _student_help_text() -> str:
    return (
        "Доступные команды:\n\n"
        "/start — запуск бота\n"
        "/help — помощь\n"
        "/subject — выбрать предмет\n"
        "/set_grade — указать класс (1-4)\n"
        "/clear_history — очистить историю задач\n"
        "/new_task — начать новую задачу (сброс текущей)\n"
        "/parent_code — показать код для родителя\n"
        "/report_today — отчёт за сегодня\n"
        "/report_week — отчёт за неделю\n\n"
        "Также можно просто отправить задачу текстом.\n"
        "Родитель подключается отдельно через /parent_login <код>."
    )


def _parent_start_text() -> str:
    return (
        "Привет! Ты вошёл как родитель 👨‍👩‍👧‍👦\n\n"
        "Доступные команды:\n"
        "/parent_report_today — отчёт за сегодня\n"
        "/parent_report_week — отчёт за неделю\n"
        "/parent_logout — отвязать родительский доступ\n"
        "/help — помощь"
    )


def _parent_help_text() -> str:
    return (
        "Команды родителя:\n\n"
        "/parent_login <код> — привязать доступ к ученику\n"
        "/parent_report_today — отчёт за сегодня\n"
        "/parent_report_week — отчёт за неделю\n"
        "/parent_logout — отвязать родительский доступ\n"
        "После команды отчёта выбери предмет из кнопок.\n"
        "/help — помощь"
    )


def handle_vk_message(user_id, text):
    text = (text or "").strip()

    # ✅ Если после распознавания речи пришла пустая строка – просим повторить
    if not text:
        return {
            "message": "Я не расслышал, попробуй сказать ещё раз 🎤",
            "keyboard": None
        }

    bound_child_id = get_child_id_by_parent_vk(user_id)
    is_parent = bound_child_id is not None

    if text in {"/parent_report_today", "/parent_report_week"} and not is_parent:
        return {
            "message":
                "Сначала привяжи родительский доступ через /parent_login <код>.\n"
                "Код для родителя можно посмотреть командой /parent_code.",
            "keyboard": None
        }

    if text.startswith("/parent_login"):
        parts = text.split(maxsplit=1)
        if len(parts) < 2:
            return {
                "message": "Введите код так: /parent_login ABC123",
                "keyboard": None
            }

        code = parts[1].strip().upper()
        child_id = bind_parent_code_to_vk(code, user_id)

        if child_id is None:
            return {
                "message": "Код не найден. Проверь код и попробуй ещё раз.",
                "keyboard": None
            }

        if child_id is False:
            return {
                "message": "Этот код уже привязан к другому родителю.",
                "keyboard": None
            }

        state_manager.clear(user_id)

        return {
            "message":
                "✅ Родительский доступ подключён.\n\n"
                "Теперь доступны команды:\n"
                "/parent_report_today\n"
                "/parent_report_week\n"
                "/parent_logout",
            "keyboard": None
        }

    if text == "/parent_logout":
        if not is_parent:
            return {
                "message": "Родительский доступ ещё не подключён.",
                "keyboard": None
            }

        unbind_parent_vk(user_id)
        return {
            "message": "Родительский доступ отключён.",
            "keyboard": None
        }

    if is_parent:
        state = state_manager.get(user_id) or {}
        waiting_parent_report = state.get("waiting_parent_report", None)

        if text == "/start":
            return {
                "message": _parent_start_text(),
                "keyboard": None
            }

        if text == "/help":
            return {
                "message": _parent_help_text(),
                "keyboard": None
            }

        if text == "/parent_report_today":
            _set_state(
                user_id,
                waiting_parent_report="day",
                waiting_report=None
            )
            return {
                "message": "Выберите предмет для отчёта за сегодня:",
                "keyboard": report_keyboard()
            }

        if text == "/parent_report_week":
            _set_state(
                user_id,
                waiting_parent_report="week",
                waiting_report=None
            )
            return {
                "message": "Выберите предмет для отчёта за неделю:",
                "keyboard": report_keyboard()
            }

        if waiting_parent_report:
            if text == "Все":
                subject_filter = None
            else:
                subject_filter = canonical_subject(text)

            allowed_report_subjects = set(STANDARD_SUBJECTS)
            allowed_report_subjects.add("Все")

            if text != "Все" and subject_filter not in allowed_report_subjects:
                return {
                    "message":
                        "Выберите предмет отчёта ещё раз 👇",
                    "keyboard": report_keyboard()
                }

            report_text = generate_parent_report_text(
                bound_child_id,
                timeframe=waiting_parent_report,
                subject_filter=subject_filter
            )

            _set_state(
                user_id,
                waiting_parent_report=None
            )

            if not report_text or not report_text.strip():
                return {
                    "message": "Отчёт пустой или не удалось его сформировать.",
                    "keyboard": None
                }

            chunks = split_report_blocks(report_text)

            if len(chunks) == 1:
                return {
                    "message": chunks[0],
                    "keyboard": None
                }

            return {
                "messages": chunks,
                "keyboard": None
            }

        return {
            "message":
                "Ты вошёл как родитель.\n\n"
                "Для отчётов используй:\n"
                "/parent_report_today\n"
                "/parent_report_week\n"
                "/parent_logout",
            "keyboard": None
        }

    state = state_manager.get(user_id) or {}

    subject = state.get("subject", "Другой")
    grade = state.get("grade", 2)
    current_task = state.get("current_task")
    correct_answer = state.get("correct_answer")

    waiting_grade = state.get("waiting_grade", False)
    waiting_subject = state.get("waiting_subject", False)
    waiting_report = state.get("waiting_report", None)
    dialog_mode = state.get("dialog_mode")

    last_task = state.get("last_task")
    last_task_id = state.get("last_task_id")
    last_correct_answer = state.get("last_correct_answer")
    last_subject = state.get("last_subject", subject)
    last_grade = state.get("last_grade", grade)
    last_explanation = state.get("last_explanation", "")

    if text == "/start":
        profile = ensure_student_profile(user_id)
        parent_code = profile["parent_code"] if profile else ""

        state_manager.clear(user_id)
        clear_dialog_history(user_id)
        state_manager.set(user_id, {
            "waiting_grade": True,
            "waiting_subject": False,
            "waiting_report": None,
            "dialog_mode": None
        })

        return {
            "message": _student_start_text(parent_code),
            "keyboard": grade_keyboard()
        }

    if text == "/help":
        return {
            "message": _student_help_text(),
            "keyboard": None
        }

    if text == "/parent_code":
        profile = ensure_student_profile(user_id)
        parent_code = profile["parent_code"] if profile else None

        if not parent_code:
            return {
                "message": "Не удалось получить код для родителя.",
                "keyboard": None
            }

        return {
            "message":
                f"Код для родителя: {parent_code}\n\n"
                "Передай его родителю, чтобы он мог получать отчёты.",
            "keyboard": None
        }

    if text == "/clear_history":
        state_manager.clear(user_id)
        clear_user_history(str(user_id))
        clear_dialog_history(user_id)
        state_manager.set(user_id, {
            "waiting_grade": True,
            "waiting_subject": False,
            "waiting_report": None,
            "dialog_mode": None
        })
        return {
            "message":
                "🧹 История очищена!\n\n"
                "Теперь выбери класс 👇",
            "keyboard": grade_keyboard()
        }

    if text == "/new_task":
        _set_state(
            user_id,
            subject=subject,
            grade=grade,
            current_task=None,
            current_task_id=None,
            correct_answer=None,
            waiting_grade=False,
            waiting_subject=False,
            waiting_report=None,
            dialog_mode=None,
            last_task=None,
            last_task_id=None,
            last_correct_answer=None,
            last_subject=None,
            last_grade=None,
            last_explanation=None,
        )
        return {
            "message":
                "Текущая задача сброшена.\n"
                "Отправляй новую!",
            "keyboard": None
        }

    if text == "/subject":
        if waiting_grade:
            return {
                "message": "Сначала выбери класс 👇",
                "keyboard": grade_keyboard()
            }

        _set_state(
            user_id,
            waiting_subject=True,
            waiting_report=None,
            dialog_mode=None
        )
        return {
            "message": "Выберите предмет:",
            "keyboard": subject_keyboard()
        }

    if text == "/set_grade":
        _set_state(
            user_id,
            waiting_grade=True,
            waiting_subject=False,
            waiting_report=None,
            dialog_mode=None
        )
        return {
            "message": "Выберите класс:",
            "keyboard": grade_keyboard()
        }

    if text == "/report_today":
        if waiting_grade:
            return {
                "message": "Сначала выбери класс 👇",
                "keyboard": grade_keyboard()
            }

        _set_state(
            user_id,
            waiting_report="day",
            waiting_parent_report=None,
            dialog_mode=None
        )
        return {
            "message": "Выберите предмет для отчёта за сегодня:",
            "keyboard": report_keyboard()
        }

    if text == "/report_week":
        if waiting_grade:
            return {
                "message": "Сначала выбери класс 👇",
                "keyboard": grade_keyboard()
            }

        _set_state(
            user_id,
            waiting_report="week",
            waiting_parent_report=None,
            dialog_mode=None
        )
        return {
            "message": "Выберите предмет для отчёта за неделю:",
            "keyboard": report_keyboard()
        }

    grade_map = {
        "1 класс": 1,
        "2 класс": 2,
        "3 класс": 3,
        "4 класс": 4
    }

    if text in grade_map:
        chosen_grade = grade_map[text]
        ensure_student_profile(user_id)
        update_student_grade(user_id, chosen_grade)

        _set_state(
            user_id,
            grade=chosen_grade,
            waiting_grade=False,
            waiting_subject=True,
            waiting_report=None,
            dialog_mode=None
        )
        return {
            "message":
                f"✅ Класс установлен: {chosen_grade}\n\n"
                "Теперь выбери предмет 👇",
            "keyboard": subject_keyboard()
        }

    if waiting_report:
        if text == "Все":
            subject_filter = None
        else:
            subject_filter = canonical_subject(text)

        allowed_report_subjects = set(STANDARD_SUBJECTS)
        allowed_report_subjects.add("Все")

        if text != "Все" and subject_filter not in allowed_report_subjects:
            return {
                "message":
                    "Выберите предмет отчёта ещё раз 👇",
                "keyboard": report_keyboard()
            }

        html_report = generate_report_html(
            child_id=str(user_id),
            timeframe=waiting_report,
            subject_filter=subject_filter
        )

        report_text = html_to_text(html_report)

        _set_state(
            user_id,
            waiting_report=None
        )

        if not report_text:
            return {
                "message":
                    "Отчёт пустой или не удалось его сформировать.",
                "keyboard": None
            }

        chunks = split_report_blocks(report_text)

        if len(chunks) == 1:
            return {
                "message": chunks[0],
                "keyboard": None
            }

        return {
            "messages": chunks,
            "keyboard": None
        }

    if text in STANDARD_SUBJECTS or text in SUBJECT_ALIASES:
        chosen_subject = canonical_subject(text)
        _set_state(
            user_id,
            subject=chosen_subject,
            waiting_subject=False,
            waiting_report=None,
            dialog_mode=None
        )
        return {
            "message":
                f"📚 Предмет выбран: {chosen_subject}\n\n"
                "Теперь отправь задачу ✨",
            "keyboard": None
        }

    if text == "Другой":
        _set_state(
            user_id,
            waiting_subject=True,
            waiting_report=None,
            dialog_mode=None
        )
        return {
            "message": "Введите название предмета:",
            "keyboard": subject_keyboard()
        }

    if waiting_subject:
        if looks_like_task(text):
            detected_subject = detect_subject(text)

            if detected_subject == "Другой":
                return {
                    "message":
                        "Я не смог определить предмет задачи 🤔\n\n"
                        "Пожалуйста, выбери предмет ещё раз 👇",
                    "keyboard": subject_keyboard()
                }

            _set_state(
                user_id,
                subject=detected_subject,
                waiting_subject=False,
                dialog_mode=None
            )
            subject = detected_subject
        else:
            if is_valid_custom_subject(text):
                _set_state(
                    user_id,
                    subject=text,
                    waiting_subject=False,
                    dialog_mode=None
                )
                return {
                    "message":
                        f"✅ Предмет установлен: {text}\n\n"
                        "Теперь отправь задачу ✨",
                    "keyboard": None
                }

            return {
                "message":
                    "Название предмета должно быть осмысленным.\n"
                    "Например: Английский язык, Химия, История.\n\n"
                    "Выбери предмет ещё раз 👇",
                "keyboard": subject_keyboard()
            }

    if not current_task:
        if waiting_grade:
            return {
                "message":
                    "Сначала выбери класс 👇",
                "keyboard": grade_keyboard()
            }

        if dialog_mode == DIALOG_MODE_FOLLOWUP and last_task:
            if not looks_like_task(text):
                reply = get_follow_up_response(
                    user_id=user_id,
                    task_text=last_task,
                    child_question=text,
                    subject=last_subject,
                    grade=last_grade,
                    correct_answer=last_correct_answer or ""
                )

                add_message(user_id, "user", text)
                add_message(user_id, "assistant", reply)

                if last_task_id is not None:
                    save_turn(last_task_id, "user", text)
                    save_turn(last_task_id, "bot", reply)

                return {
                    "message": reply,
                    "keyboard": None
                }

        if not looks_like_task(text):
            return {
                "message":
                    "Я не совсем понял 🤔\n\n"
                    "Ты хочешь:\n"
                    "• выбрать предмет\n"
                    "• выбрать класс\n"
                    "• решить задачу\n"
                    "• задать уточняющий вопрос по прошлой задаче\n\n"
                    "Используй команды:\n"
                    "/subject\n"
                    "/set_grade\n"
                    "/report_today\n"
                    "/report_week\n"
                    "/help",
                "keyboard": None
            }

        ensure_student_profile(user_id)

        detected_subject = detect_subject(text)
        task_subject = detected_subject if detected_subject != "Другой" else subject

        if task_subject == "Другой":
            return {
                "message":
                    "Я не смог определить предмет задачи 🤔\n\n"
                    "Пожалуйста, выбери предмет 👇",
                "keyboard": subject_keyboard()
            }

        explanation = get_step_by_step_explanation(
            text,
            task_subject,
            grade
        )
        correct_answer = get_correct_answer(text)

        task_id = save_task(
            child_id=user_id,
            task_text=text,
            subject=task_subject,
            explanation=explanation
        )

        save_turn(task_id, "user", text)
        save_turn(task_id, "bot", explanation)
        add_message(user_id, "user", text)
        add_message(user_id, "assistant", explanation)

        _set_state(
            user_id,
            current_task=text,
            current_task_id=task_id,
            correct_answer=correct_answer,
            subject=task_subject,
            grade=grade,
            waiting_grade=False,
            waiting_subject=False,
            waiting_report=None,
            dialog_mode=DIALOG_MODE_TASK,
            last_task=text,
            last_task_id=task_id,
            last_correct_answer=correct_answer,
            last_subject=task_subject,
            last_grade=grade,
            last_explanation=explanation
        )

        return {
            "message":
                f"📚 Задача принята!\n"
                f"Предмет: {task_subject}\n"
                f"Класс: {grade}\n\n"
                f"{explanation}",
            "keyboard": None
        }

    current_task_id = state.get("current_task_id")

    if current_task_id is not None:
        save_turn(current_task_id, "user", text)

    explanation = check_child_answer(
        current_task,
        text,
        correct_answer,
        grade
    )

    if current_task_id is not None:
        save_turn(current_task_id, "bot", explanation)

    if is_correct(text, correct_answer):
        final_message = "🎉 Молодец! Задача решена!"
        if current_task_id is not None:
            save_turn(current_task_id, "bot", final_message)
            mark_task_solved(current_task_id)

        _set_state(
            user_id,
            current_task=None,
            current_task_id=None,
            correct_answer=None,
            waiting_grade=False,
            waiting_subject=False,
            waiting_report=None,
            dialog_mode=DIALOG_MODE_FOLLOWUP,
            last_task=current_task,
            last_task_id=current_task_id,
            last_correct_answer=correct_answer,
            last_subject=subject,
            last_grade=grade,
            last_explanation=state.get("last_explanation", "")
        )

        return {
            "message":
                f"{explanation}\n\n"
                f"{final_message}",
            "keyboard": None
        }

    elif is_intermediate_step(text, current_task):

        response = (
            "👍 Отлично! Этот шаг правильный.\n\n"
            "Теперь продолжай дальше 😊"
        )

        add_message(user_id, "user", text)
        add_message(user_id, "assistant", response)

        return {
            "message": response,
            "keyboard": None
        }

    return {
        "message": explanation,
        "keyboard": None
    }