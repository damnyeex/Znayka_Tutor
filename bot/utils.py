import random
import string

from database.db import cursor, conn


def async_save_file_placeholder():
    pass


async def save_file(message):
    if message.content_type == "photo":
        file_id = message.photo[-1].file_id
        file = await message.bot.get_file(file_id)
        path = f"files/{file_id}.jpg"
        await message.bot.download_file(file.file_path, path)
    else:
        file_id = message.document.file_id
        file = await message.bot.get_file(file_id)
        path = f"files/{message.document.file_name}"
        await message.bot.download_file(file.file_path, path)

    return path


def _generate_parent_code(length: int = 6) -> str:
    alphabet = string.ascii_uppercase + string.digits

    while True:
        code = "".join(random.choices(alphabet, k=length))
        cursor.execute(
            "SELECT 1 FROM user_profiles WHERE parent_code = ?",
            (code,)
        )
        if cursor.fetchone() is None:
            return code


def ensure_student_profile(child_id):
    child_id = str(child_id)

    cursor.execute(
        "SELECT * FROM user_profiles WHERE child_id = ?",
        (child_id,)
    )
    row = cursor.fetchone()

    if row is None:
        parent_code = _generate_parent_code()
        cursor.execute(
            """
            INSERT INTO user_profiles (child_id, grade, preferred_subjects, parent_code, parent_vk_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (child_id, 2, None, parent_code, None)
        )
        conn.commit()

        cursor.execute(
            "SELECT * FROM user_profiles WHERE child_id = ?",
            (child_id,)
        )
        return cursor.fetchone()

    if not row["parent_code"]:
        parent_code = _generate_parent_code()
        cursor.execute(
            "UPDATE user_profiles SET parent_code = ? WHERE child_id = ?",
            (parent_code, child_id)
        )
        conn.commit()

        cursor.execute(
            "SELECT * FROM user_profiles WHERE child_id = ?",
            (child_id,)
        )
        row = cursor.fetchone()

    return row


def get_student_parent_code(child_id):
    profile = ensure_student_profile(child_id)
    return profile["parent_code"] if profile else None


def update_student_grade(child_id, grade):
    child_id = str(child_id)
    ensure_student_profile(child_id)

    cursor.execute(
        "UPDATE user_profiles SET grade = ? WHERE child_id = ?",
        (int(grade), child_id)
    )
    conn.commit()


def bind_parent_code_to_vk(parent_code, parent_vk_id):
    parent_code = (parent_code or "").strip().upper()
    parent_vk_id = str(parent_vk_id)

    if not parent_code:
        return None

    cursor.execute(
        "SELECT child_id, parent_vk_id FROM user_profiles WHERE parent_code = ?",
        (parent_code,)
    )
    row = cursor.fetchone()

    if row is None:
        return None

    existing_parent_vk_id = row["parent_vk_id"]
    if existing_parent_vk_id and str(existing_parent_vk_id) != parent_vk_id:
        return False

    cursor.execute(
        "UPDATE user_profiles SET parent_vk_id = NULL WHERE parent_vk_id = ? AND parent_code <> ?",
        (parent_vk_id, parent_code)
    )

    cursor.execute(
        "UPDATE user_profiles SET parent_vk_id = ? WHERE parent_code = ?",
        (parent_vk_id, parent_code)
    )
    conn.commit()

    return row["child_id"]


def get_child_id_by_parent_vk(parent_vk_id):
    cursor.execute(
        "SELECT child_id FROM user_profiles WHERE parent_vk_id = ?",
        (str(parent_vk_id),)
    )
    row = cursor.fetchone()
    return row["child_id"] if row else None


def unbind_parent_vk(parent_vk_id):
    cursor.execute(
        "UPDATE user_profiles SET parent_vk_id = NULL WHERE parent_vk_id = ?",
        (str(parent_vk_id),)
    )
    conn.commit()


def save_task(
    child_id,
    task_text=None,
    subject=None,
    topic=None,
    key_thoughts=None,
    explanation=None,
    file_path=None
):
    if task_text and task_text.startswith("/"):
        task_text = None
        explanation = None

    cursor.execute(
        """
        INSERT INTO tasks
        (child_id, subject, topic, task_text, file_path, key_thoughts, full_explanation)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            child_id,
            subject,
            topic,
            task_text,
            file_path,
            key_thoughts,
            explanation
        )
    )

    conn.commit()
    return cursor.lastrowid


def save_turn(task_id, sender, message_text):
    cursor.execute(
        """
        INSERT INTO task_turns (task_id, sender, message_text)
        VALUES (?, ?, ?)
        """,
        (task_id, sender, message_text)
    )
    conn.commit()
    return cursor.lastrowid


def mark_task_solved(task_id):
    cursor.execute(
        """
        UPDATE tasks
        SET solved = 1,
            solved_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (task_id,)
    )
    conn.commit()


def clear_user_history(child_id):
    cursor.execute(
        "SELECT id FROM tasks WHERE child_id = ?",
        (str(child_id),)
    )
    task_ids = [row["id"] for row in cursor.fetchall()]

    if task_ids:
        cursor.executemany(
            "DELETE FROM task_turns WHERE task_id = ?",
            [(task_id,) for task_id in task_ids]
        )

    cursor.execute(
        "DELETE FROM tasks WHERE child_id = ?",
        (str(child_id),)
    )
    conn.commit()