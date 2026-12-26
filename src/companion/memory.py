import sqlite3
from pathlib import Path


class Memory:
    """Saved chats. `chat_id` is the one currently open."""

    def __init__(self, path: Path | str):
        self.db = sqlite3.connect(path, check_same_thread=False)
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS chats "
                            "(id INTEGER PRIMARY KEY, title TEXT)")
            self.db.execute("CREATE TABLE IF NOT EXISTS messages "
                            "(id INTEGER PRIMARY KEY, role TEXT, text TEXT)")
            columns = [c[1] for c in self.db.execute("PRAGMA table_info(messages)")]
            if "chat_id" not in columns:  # keep history from the older version
                self.db.execute("ALTER TABLE messages ADD COLUMN chat_id INTEGER DEFAULT 1")
                if self.db.execute("SELECT 1 FROM messages").fetchone():
                    self.db.execute("INSERT INTO chats VALUES (1, 'Earlier chat')")
        chats = self.chats()
        self.chat_id = chats[0][0] if chats else self.new_chat()

    def chats(self) -> list[tuple[int, str]]:
        return self.db.execute("SELECT id, title FROM chats ORDER BY id DESC").fetchall()

    def new_chat(self) -> int:
        with self.db:
            self.chat_id = self.db.execute(
                "INSERT INTO chats (title) VALUES ('New chat')").lastrowid
        return self.chat_id

    def add(self, role: str, text: str) -> None:
        with self.db:
            if role == "user":  # first message names the chat
                self.db.execute("UPDATE chats SET title=? WHERE id=? AND title='New chat'",
                                (text[:30], self.chat_id))
            self.db.execute("INSERT INTO messages (role, text, chat_id) VALUES (?, ?, ?)",
                            (role, text, self.chat_id))

    def recent(self, limit: int = 20) -> list[tuple[str, str]]:
        rows = self.db.execute(
            "SELECT role, text FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?",
            (self.chat_id, limit)).fetchall()
        return rows[::-1]

    def clear(self) -> None:
        with self.db:
            self.db.execute("DELETE FROM messages WHERE chat_id=?", (self.chat_id,))
            self.db.execute("UPDATE chats SET title='New chat' WHERE id=?", (self.chat_id,))

    def delete_chat(self) -> None:
        self.clear()
        with self.db:
            self.db.execute("DELETE FROM chats WHERE id=?", (self.chat_id,))
        chats = self.chats()
        self.chat_id = chats[0][0] if chats else self.new_chat()
