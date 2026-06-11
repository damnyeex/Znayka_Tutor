from gigachat import GigaChat
import os
import re
import math
from dotenv import load_dotenv
from bot.dialog_memory import get_history


load_dotenv()

GIGACHAT_KEY = os.getenv("GIGACHAT_API_KEY")

BASE_TUTOR_STYLE = """
Ты добрый AI-репетитор для ученика начальной школы.

Главные правила общения:

1. Пиши естественно и разнообразно.

2. Не повторяй одинаковые шаблоны объяснений.

3. НЕ используй:
$, **, ###, ```, LaTeX-команды,
\\times, \\div, \\cdot, \\frac,
и любые технические символы форматирования.

4. Используй только обычный текст.

5. Математические примеры пиши так:
2 * 3
10 / 2
4 ^ 2

6. Иногда можно использовать подходящие эмодзи:
😊 📚 ✨ 👍 🎉 🤔

Но только к месту.

7. Никогда не придумывай неправильные математические объяснения.

8. Если ответ ученика уже проверен системой как правильный —
не спорь с ним и не исправляй его.

9. Не называй себя моделью, AI или ботом.

10. Не используй фразы:
- "Вот как можно"
- "Вот какой разговор"
- "Давай разберёмся подробнее"

11. Главная цель —
помочь ребёнку самому прийти к ответу.

12. НЕЛЬЗЯ:
- писать финальный ответ;
- писать "Ответ:";
- завершать вычисление до конца;
- выдавать итог задачи;
- писать в третьем лице сообщения в диалоге с учеником (НЕ УПОМИНАЙ СТАТУС ЗАДАЧИ В СЛУХ).

13. Вместо этого:
- объясняй следующий шаг;
- задавай наводящий вопрос;
- оставляй последнее действие ученику.

14. Если задача математическая —
обязательно соблюдай порядок действий.
"""

def build_chat_context(user_id):
    history = get_history(user_id)

    if not history:
        return ""

    result = []

    for msg in history:
        role = "Ученик" if msg["role"] == "user" else "Репетитор"

        result.append(
            f"{role}: {msg['content']}"
        )

    return "\n".join(result)

def is_intermediate_step(child_answer: str, task_text: str) -> bool:
    numbers = re.findall(r"\d+", child_answer)

    if not numbers:
        return False

    try:
        expr = task_text.replace("^", "**")

        if "**" in expr:
            power_match = re.search(r"(\d+)\s*\*\*\s*(\d+)", expr)

            if power_match:
                base = int(power_match.group(1))
                power = int(power_match.group(2))

                partial = base ** power

                if str(partial) in child_answer:
                    return True

    except:
        pass

    return False

def try_solve_math_expression(task_text: str):
    """
    Извлекает из текста чистое математическое выражение
    (цифры, операторы, скобки, ^) и вычисляет его.
    """
    # 1. Выделяем подстроку, похожую на выражение
    match = re.search(r'[\d\s\+\-\*/().\^]+', task_text)
    if not match:
        return None

    expr = match.group().strip()

    # 2. Приводим к Python-синтаксису
    expr = expr.replace("^", "**")
    expr = expr.replace("×", "*")
    expr = expr.replace("÷", "/")

    # 3. Проверяем, что остались только допустимые символы
    allowed = re.fullmatch(
        r"[0-9\+\-\*/().\s\*\^]+",
        expr
    )
    if not allowed:
        return None

    # 4. Безопасное вычисление
    try:
        result = eval(
            expr,
            {"__builtins__": None},
            {"math": math}
        )

        if isinstance(result, float):
            if result.is_integer():
                result = int(result)

        return str(result)

    except Exception:
        return None

def extract_number(text: str):
    match = re.search(r"-?\d+\.?\d*", text)
    if match:
        return match.group()
    return text.strip()


def extract_all_numbers(text: str):
    """Извлекает все числа из текста."""
    return re.findall(r"-?\d+\.?\d*", text)


def normalize_voice_answer(child_answer: str) -> str | None:
    """
    Пытается извлечь числовой ответ из фразы, полученной
    после распознавания речи.

    Примеры:
    - "Приложение чисел 2 и 4 получилось 6" -> "6"
    - "будет 6" -> "6"
    - "ответ 6" -> "6"
    - "шесть" -> не обрабатывается здесь, но extract_number вернёт "шесть"
    - "6" -> "6"
    - "2+2*2=6" -> "6" (через try_solve_math_expression)
    """
    if not child_answer or not isinstance(child_answer, str):
        return None

    text = child_answer.strip()

    # Паттерны, указывающие на финальный ответ
    answer_patterns = [
        r'(?:получилось|получится|получается|будет|равно|ответ|выходит|итого|всего)\s+(?:число\s+)?(\d+)',
        r'(\d+)\s*(?:получилось|получится|получается|будет|выходит)$',
    ]

    for pattern in answer_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1)

    # Если нет явных маркеров, но в тексте ровно одно число — берём его
    numbers = extract_all_numbers(text)
    if len(numbers) == 1:
        return numbers[0]

    # Если чисел несколько, попробуем взять последнее (часто ответ в конце)
    if len(numbers) >= 2:
        # Проверим, не похоже ли это на перечисление промежуточных шагов
        # Например: "числа 2 и 4 получилось 6" — последнее число 6
        return numbers[-1]

    return None


def is_correct(child_answer: str, correct_answer: str) -> bool:
    if not correct_answer:
        return False

    # 1. Пытаемся вычислить ответ ученика как математическое выражение
    # Это покрывает случаи: "6", "2+2*2=6", "=6" и т.д.
    try:
        computed = try_solve_math_expression(child_answer)
        if computed is not None and computed == correct_answer:
            return True
    except Exception:
        pass

    # 2. Пытаемся нормализовать голосовой ответ
    normalized = normalize_voice_answer(child_answer)
    if normalized is not None and normalized == correct_answer:
        return True

    # 3. Запасной вариант — простое извлечение числа
    return extract_number(child_answer) == extract_number(correct_answer)


def clean_ai_text(text: str) -> str:
    text = text.strip()

    garbage_patterns = [
        r"^Вот как.*?\n+",
        r"^Вот какой.*?\n+",
        r"^###\s*",
    ]

    for pattern in garbage_patterns:
        text = re.sub(
            pattern,
            "",
            text,
            flags=re.IGNORECASE | re.DOTALL
        )

    replacements = {
        "$": "",
        "**": "",
        "```": "",
        "###": "",
        "\\times": "*",
        "\\div": "/",
        "\\cdot": "*",
        "×": "*",
        "÷": "/",
        "−": "-",
        "  ": " "
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    text = re.sub(r"\\[a-zA-Z]+", "", text)

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def get_step_by_step_explanation(task_text: str, subject: str, grade: int) -> str:
    prompt = f"""
{BASE_TUTOR_STYLE}

Ты объясняешь задачу ученику {grade} класса.

Очень важно:
- НЕ придумывай сказочные аналогии, если они ухудшают математическую точность.
- НЕ решай задачу полностью.
- НЕ пиши финальный ответ.
- Последнее вычисление должен сделать ученик.
- Для математических выражений объясняй именно действия, а не историю.
- НЕ используй LaTeX.
- НЕ используй символы:
\\times
\\div
\\cdot

Если задача математическая:
- сначала объясни порядок действий;
- затем помоги выполнить первый шаг;
- остановись ДО финального ответа.

Хороший формат ответа:
1. Подробное понятное объяснение.
2. Один или два шага решения.
3. Вопрос ребёнку в конце.

Плохой формат:
- полный решённый пример;
- "Ответ: ...";
- завершённое вычисление.

Задача:
{task_text}

Предмет:
{subject}
"""

    try:
        with GigaChat(
            credentials=GIGACHAT_KEY,
            verify_ssl_certs=False
        ) as giga:

            response = giga.chat(prompt)

            content = response.choices[0].message.content

            content = clean_ai_text(content)

            content = remove_final_answer(
                content,
                task_text
            )

            return content

    except Exception as e:
        return f"Ошибка GigaChat: {str(e)}"


def remove_final_answer(text: str, task_text: str) -> str:
    lines = text.splitlines()

    blocked_patterns = [
        r"ответ\s*[:\-]",
        r"правильный ответ",
        r"получается",
        r"итого",
        r"равно\s+\d+$",
        r"=\s*\d+\s*$"
    ]

    cleaned = []

    for line in lines:
        lower = line.lower().strip()

        should_skip = False

        for pattern in blocked_patterns:
            if re.search(pattern, lower):
                should_skip = True
                break

        if not should_skip:
            cleaned.append(line)

    result = "\n".join(cleaned).strip()

    if result:
        result += "\n\n🤔 А какое число получится дальше?"

    return result


def get_follow_up_response(
    user_id: int,
    task_text: str,
    child_question: str,
    subject: str,
    grade: int,
    previous_reply: str = "",
    correct_answer: str = ""
) -> str:

    history_context = build_chat_context(user_id)

    prompt = f"""
{BASE_TUTOR_STYLE}

Ты продолжаешь ТЕКУЩИЙ диалог с ребёнком.

ВАЖНО:
- НЕ начинай решение заново;
- НЕ повторяй уже сказанное;
- НЕ игнорируй предыдущие сообщения;
- учитывай ВСЮ историю разговора;
- если ученик дал правильный промежуточный шаг —
подтверди это;
- если ученик дал финальный правильный ответ —
похвали;
- НЕ спорь с уже правильными вычислениями.

История диалога:
{history_context}

Исходная задача:
{task_text}

Правильный ответ:
{correct_answer}

Новое сообщение ученика:
{child_question}

Предмет:
{subject}

Класс:
{grade}

Отвечай естественно и кратко.
"""

    try:
        with GigaChat(
            credentials=GIGACHAT_KEY,
            verify_ssl_certs=False
        ) as giga:

            response = giga.chat(prompt)

            content = response.choices[0].message.content

            content = clean_ai_text(content)

            return content

    except Exception as e:
        return f"Ошибка GigaChat: {str(e)}"


def get_correct_answer(task_text: str) -> str:
    math_result = try_solve_math_expression(task_text)

    if math_result is not None:
        return math_result

    prompt = f"""
Реши задачу и напиши только короткий ответ.

Без объяснений.

Задача:
{task_text}
"""

    try:
        with GigaChat(
            credentials=GIGACHAT_KEY,
            verify_ssl_certs=False
        ) as giga:
            response = giga.chat(prompt)

            return extract_number(
                response.choices[0].message.content.strip()
            )

    except Exception:
        return ""


def check_child_answer(task_text: str, child_answer: str, correct_answer: str, grade: int) -> str:
    if is_correct(child_answer, correct_answer):
        prompt = f"""
        {BASE_TUTOR_STYLE}

        Ответ ученика УЖЕ ПРОВЕРЕН системой и является ПРАВИЛЬНЫМ.

        Тебе нельзя:
        - исправлять ученика;
        - сомневаться;
        - пересчитывать ответ.

        Нужно:
        - похвалить;
        - кратко объяснить решение;
        - добавить интересный факт ИЛИ мини-пример;
        - ответ должен быть разнообразным.

        Задача:
        {task_text}

        Ответ ученика:
        {child_answer}
        """
    else:
        prompt = f"""
        {BASE_TUTOR_STYLE}

        Ответ ученика уже проверен системой и является НЕПРАВИЛЬНЫМ.

        Нельзя:
        - говорить правильный ответ;
        - решать задачу полностью.

        Нужно:
        - мягко подсказать;
        - указать направление;
        - задать наводящий вопрос.

        Задача:
        {task_text}

        Ответ ученика:
        {child_answer}

        Правильный ответ:
        {correct_answer}
        """
    try:
        with GigaChat(credentials=GIGACHAT_KEY, verify_ssl_certs=False) as giga:
            response = giga.chat(prompt)
            content = response.choices[0].message.content.strip()
            if not content:
                return "Мне пока сложно понять задачу 🤔\n\nПопробуй написать её подробнее."
            return clean_ai_text(content)
    except Exception as e:
        return f"Ошибка GigaChat: {str(e)}"