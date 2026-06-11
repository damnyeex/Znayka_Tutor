# report_generator.py
from jinja2 import Template
from database.db import cursor
import re


def generate_report_html(child_id, timeframe="day", subject_filter=None):
    query = """
        SELECT subject, topic, task_text, key_thoughts, full_explanation, timestamp
        FROM tasks
        WHERE child_id=?
    """
    params = [child_id]

    title = "📊 Отчёт"

    if timeframe == "day":
        query += " AND DATE(timestamp)=DATE('now')"
        title = "📊 Отчёт за сегодня"
    elif timeframe == "week":
        query += " AND timestamp >= datetime('now','-7 days')"
        title = "📊 Отчёт за неделю"

    if subject_filter:
        query += " AND subject=?"
        params.append(subject_filter)

    query += " ORDER BY timestamp DESC"

    cursor.execute(query, tuple(params))
    tasks = cursor.fetchall()

    template = Template("""
<b>{{title}}</b>
{% if subject_filter %}<br>Фильтр по предмету: {{subject_filter}}{% endif %}

{% if tasks|length == 0 %}
Нет задач за выбранный период.
{% endif %}

{% for task in tasks %}

<b>📌 Задача:</b>
{{task[2]}}

<b>📚 Предмет:</b>
{{task[0]}}

<b>🧠 Объяснение:</b>
{{task[4]}}

🕒 {{task[5]}}

-----------------------

{% endfor %}
""")
    return template.render(tasks=tasks, title=title, subject_filter=subject_filter)


def _normalize_block_text(text: str) -> str:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return ""

    lines = []
    previous_blank = False

    for line in text.split("\n"):
        stripped = line.strip()

        if not stripped:
            if not previous_blank:
                lines.append("")
            previous_blank = True
        else:
            lines.append(stripped)
            previous_blank = False

    return "\n".join(lines).strip()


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


def _get_profile(child_id):
    cursor.execute(
        "SELECT child_id, grade FROM user_profiles WHERE child_id = ?",
        (str(child_id),)
    )
    return cursor.fetchone()


def _get_turns(task_id):
    cursor.execute(
        """
        SELECT sender, message_text, timestamp
        FROM task_turns
        WHERE task_id = ?
        ORDER BY id ASC
        """,
        (task_id,)
    )
    return cursor.fetchall()


def _find_solution_cutoff(turns):
    for index, turn in enumerate(turns):
        if turn["sender"] != "bot":
            continue

        text = (turn["message_text"] or "").lower()
        if "задача решена" in text or "молодец" in text:
            return index + 1

    return None


def _get_solving_turns(turns):
    cutoff = _find_solution_cutoff(turns)
    if cutoff is None:
        return turns
    return turns[:cutoff]


def _is_task_solved(turns):
    return _find_solution_cutoff(turns) is not None


def _engagement_percent(student_turns: int, bot_turns: int) -> int:
    total = student_turns + bot_turns
    if total == 0:
        return 0
    return round((student_turns / total) * 100)


def _render_dialog(turns) -> str:
    lines = []

    for turn in turns:
        speaker = "🧒 Ученик" if turn["sender"] == "user" else "🤖 Знайка"
        message_text = _normalize_block_text(turn["message_text"])

        if not message_text:
            continue

        lines.append(
            f"{speaker}:\n"
            f"{message_text}"
        )

    return "\n\n".join(lines).strip() if lines else "Диалог пустой."


def generate_parent_report_text(child_id, timeframe="day", subject_filter=None):
    profile = _get_profile(child_id)
    grade = profile["grade"] if profile and profile["grade"] is not None else 2

    query = """
        SELECT id, subject, topic, task_text, key_thoughts, full_explanation, timestamp
        FROM tasks
        WHERE child_id=?
          AND task_text IS NOT NULL
          AND task_text != ''
          AND task_text NOT LIKE '/%'
    """
    params = [str(child_id)]

    title = "📊 Отчёт для родителя"

    if timeframe == "day":
        query += " AND DATE(timestamp)=DATE('now')"
        title = "📊 Отчёт для родителя за сегодня"
    elif timeframe == "week":
        query += " AND timestamp >= datetime('now','-7 days')"
        title = "📊 Отчёт для родителя за неделю"

    if subject_filter:
        query += " AND subject=?"
        params.append(subject_filter)
        title += f" по предмету: {subject_filter}"

    query += " ORDER BY timestamp DESC"

    cursor.execute(query, tuple(params))
    tasks = cursor.fetchall()

    if not tasks:
        header = [
            title,
            "",
            f"Ученик: {child_id}",
            f"Класс: {grade}",
            ""
        ]
        if subject_filter:
            header.append(f"Фильтр по предмету: {subject_filter}")
            header.append("")
        header.append("За выбранный период задач нет.")
        return "\n".join(header).strip()

    total_tasks = len(tasks)
    solved_tasks = 0
    quick_solved_tasks = 0
    total_messages = 0
    total_engagement = 0

    blocks = []

    for index, task in enumerate(tasks, start=1):
        all_turns = _get_turns(task["id"])
        solving_turns = _get_solving_turns(all_turns)

        turn_count = len(solving_turns)
        student_turns = sum(1 for turn in solving_turns if turn["sender"] == "user")
        bot_turns = sum(1 for turn in solving_turns if turn["sender"] == "bot")

        solved = _is_task_solved(solving_turns)
        if solved:
            solved_tasks += 1

        if solved and bot_turns <= 3:
            quick_solved_tasks += 1

        engagement = _engagement_percent(student_turns, bot_turns)
        total_messages += turn_count
        total_engagement += engagement

        status_text = "Решена вместе с репетитором" if solved else "В процессе"

        dialog_text = _render_dialog(all_turns)
        full_dialog_count = len(all_turns)

        blocks.append(
            "\n".join([
                "🟦🟦🟦 TASK_DIVIDER 🟦🟦🟦",
                "",
                f"📘 ЗАДАЧА #{index}",
                "━━━━━━━━━━━━━━━━━━",
                "",
                "📌 Условие:",
                _normalize_block_text(task["task_text"]),
                "",
                f"📚 Предмет: {task['subject'] or 'Не указан'}",
                f"✅ Статус: {status_text}",
                "",
                "📊 АКТИВНОСТЬ",
                f"• Сообщений в решении: {turn_count}",
                f"• Сообщений в полном диалоге: {full_dialog_count}",
                f"• Ученик: {student_turns}",
                f"• Репетитор: {bot_turns}",
                f"• Вовлечённость: {engagement}%",
                "",
                "💬 ПОЛНЫЙ ДИАЛОГ",
                "━━━━━━━━━━━━━━━━━━",
                "",
                dialog_text,
                "",
                "━━━━━━━━━━━━━━━━━━",
            ])
        )

    solved_rate = round((solved_tasks / total_tasks) * 100) if total_tasks else 0
    average_messages = round(total_messages / total_tasks, 1) if total_tasks else 0
    average_engagement = round(total_engagement / total_tasks) if total_tasks else 0
    efficiency_rate = round((quick_solved_tasks / solved_tasks) * 100) if solved_tasks else 0

    header = [
        f"📊 ОТЧЁТ ДЛЯ РОДИТЕЛЯ ({'НЕДЕЛЯ' if timeframe == 'week' else 'ДЕНЬ'})",
        "",
        "━━━━━━━━━━━━━━━━━━",
        f"👤 Ученик: {child_id}",
        f"🏫 Класс: {grade}",
        "━━━━━━━━━━━━━━━━━━",
        "",
        "📈 ОБЩАЯ СТАТИСТИКА",
        "",
        f"📚 Всего задач: {total_tasks}",
        f"✅ Решено: {solved_tasks} ({solved_rate}%)",
        f"💬 Среднее число сообщений: {average_messages}",
        f"🔥 Средняя вовлечённость: {average_engagement}%",
        f"⚡ Эффективность: {efficiency_rate}%",
        "",
        "━━━━━━━━━━━━━━━━━━",
        "",
        "📖 ПОДРОБНОСТИ ПО ЗАДАЧАМ",
        ""
    ]

    return "\n".join(header + blocks).strip()