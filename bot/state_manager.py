class StateManager:

    def __init__(self):
        self.states = {}

    def get(self, user_id):
        return self.states.get(user_id)

    def set(self, user_id, data):
        self.states[user_id] = data

    def update(self, user_id, key, value):
        if user_id not in self.states:
            self.states[user_id] = {}

        self.states[user_id][key] = value

    def clear(self, user_id):
        if user_id in self.states:
            del self.states[user_id]


state_manager = StateManager()