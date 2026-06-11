from collections import defaultdict

MAX_HISTORY = 20

dialog_history = defaultdict(list)


def add_message(user_id, role, content):
    dialog_history[user_id].append({
        "role": role,
        "content": content
    })

    if len(dialog_history[user_id]) > MAX_HISTORY:
        dialog_history[user_id] = dialog_history[user_id][-MAX_HISTORY:]


def get_history(user_id):
    return dialog_history[user_id]


def clear_history(user_id):
    dialog_history[user_id] = []