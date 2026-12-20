"""SQLite-хранилище сообщений и истории правок."""
import sqlite3
import time
from dataclasses import dataclass
from typing import List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    chat_id     INTEGER NOT NULL,
    msg_id      INTEGER NOT NULL,
    is_channel  INTEGER NOT NULL,   -- 1 = супергруппа/канал (свой счётчик id)
    sender_id   INTEGER,
    sender_name TEXT,
    chat_title  TEXT,
    outgoing    INTEGER NOT NULL,
    date        INTEGER NOT NULL,
    text        TEXT,
    media_path  TEXT,
    media_type  TEXT,
    deleted_at  INTEGER,
    PRIMARY KEY (chat_id, msg_id)
);
-- В личках и обычных группах id сообщений уникальны в пределах аккаунта,
-- а Telegram при удалении присылает только id без чата.
CREATE INDEX IF NOT EXISTS idx_private_msg_id ON messages(msg_id) WHERE is_channel = 0;
CREATE INDEX IF NOT EXISTS idx_date ON messages(date);

CREATE TABLE IF NOT EXISTS edits (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id   INTEGER NOT NULL,
    msg_id    INTEGER NOT NULL,
    old_text  TEXT,
    new_text  TEXT,
    edited_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_edits_msg ON edits(chat_id, msg_id);
"""

COLUMNS = ("chat_id, msg_id, is_channel, sender_id, sender_name, chat_title, "
           "outgoing, date, text, media_path, media_type, deleted_at")


@dataclass
class StoredMessage:
    chat_id: int
    msg_id: int
    is_channel: bool
    sender_id: Optional[int]
    sender_name: str
    chat_title: str
    outgoing: bool
    date: int
    text: str
    media_path: Optional[str] = None
    media_type: Optional[str] = None
    deleted_at: Optional[int] = None


class Storage:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.db.commit()

    @staticmethod
    def _row(r) -> Optional[StoredMessage]:
        if r is None:
            return None
        return StoredMessage(
            chat_id=r[0], msg_id=r[1], is_channel=bool(r[2]), sender_id=r[3],
            sender_name=r[4] or "", chat_title=r[5] or "", outgoing=bool(r[6]),
            date=r[7], text=r[8] or "", media_path=r[9], media_type=r[10],
            deleted_at=r[11],
        )

    def save(self, m: StoredMessage, overwrite: bool = True) -> None:
        verb = "INSERT OR REPLACE" if overwrite else "INSERT OR IGNORE"
        self.db.execute(
            f"{verb} INTO messages ({COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (m.chat_id, m.msg_id, int(m.is_channel), m.sender_id, m.sender_name,
             m.chat_title, int(m.outgoing), m.date, m.text, m.media_path,
             m.media_type, m.deleted_at),
        )
        self.db.commit()

    def set_media(self, chat_id: int, msg_id: int, path: str) -> None:
        self.db.execute(
            "UPDATE messages SET media_path=? WHERE chat_id=? AND msg_id=?",
            (path, chat_id, msg_id),
        )
        self.db.commit()

    def get(self, chat_id: int, msg_id: int) -> Optional[StoredMessage]:
        cur = self.db.execute(
            f"SELECT {COLUMNS} FROM messages WHERE chat_id=? AND msg_id=?",
            (chat_id, msg_id),
        )
        return self._row(cur.fetchone())

    def find_non_channel(self, msg_id: int) -> Optional[StoredMessage]:
        """Поиск по id среди личек и обычных групп (чат при удалении неизвестен)."""
        cur = self.db.execute(
            f"SELECT {COLUMNS} FROM messages WHERE msg_id=? AND is_channel=0 "
            "ORDER BY date DESC LIMIT 1",
            (msg_id,),
        )
        return self._row(cur.fetchone())

    def record_edit(self, chat_id: int, msg_id: int, old: str, new: str) -> None:
        now = int(time.time())
        self.db.execute(
            "INSERT INTO edits (chat_id, msg_id, old_text, new_text, edited_at) "
            "VALUES (?,?,?,?,?)",
            (chat_id, msg_id, old, new, now),
        )
        self.db.execute(
            "UPDATE messages SET text=? WHERE chat_id=? AND msg_id=?",
            (new, chat_id, msg_id),
        )
        self.db.commit()

    def edit_history(self, chat_id: int, msg_id: int) -> List[str]:
        """Все прошлые версии текста, от самой ранней."""
        cur = self.db.execute(
            "SELECT old_text FROM edits WHERE chat_id=? AND msg_id=? ORDER BY id",
            (chat_id, msg_id),
        )
        return [r[0] or "" for r in cur.fetchall()]

    def mark_deleted(self, chat_id: int, msg_id: int) -> None:
        self.db.execute(
            "UPDATE messages SET deleted_at=? WHERE chat_id=? AND msg_id=?",
            (int(time.time()), chat_id, msg_id),
        )
        self.db.commit()

    def purge_older_than(self, ts: int) -> List[str]:
        """Удаляет записи старше ts. Возвращает пути медиафайлов для удаления."""
        cur = self.db.execute(
            "SELECT media_path FROM messages WHERE date < ? AND media_path IS NOT NULL",
            (ts,),
        )
        paths = [r[0] for r in cur.fetchall()]
        self.db.execute(
            "DELETE FROM edits WHERE (chat_id, msg_id) IN "
            "(SELECT chat_id, msg_id FROM messages WHERE date < ?)",
            (ts,),
        )
        self.db.execute("DELETE FROM messages WHERE date < ?", (ts,))
        self.db.commit()
        return paths
