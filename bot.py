"""
Telegram userbot: сохраняет сообщения из личных чатов и присылает вам
оригинал, если собеседник изменил или удалил сообщение.

Запуск:  python bot.py
При первом запуске спросит номер телефона, код из Telegram и пароль 2FA.
"""
import asyncio
import html
import logging
import os
import time
from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional

from dotenv import load_dotenv
from telethon import TelegramClient, errors, events, utils
from telethon.tl.custom import Message

from storage import Storage, StoredMessage

load_dotenv()


def env_bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


API_ID = int(os.environ["API_ID"])
API_HASH = os.environ["API_HASH"]
SESSION_NAME = os.getenv("SESSION_NAME", "anti_delete")
DATA_DIR = os.getenv("DATA_DIR", "data")
NOTIFY_CHAT = os.getenv("NOTIFY_CHAT", "me")        # "me" = «Избранное»
MONITOR_GROUPS = env_bool("MONITOR_GROUPS", False)  # следить и за группами
NOTIFY_OWN = env_bool("NOTIFY_OWN", False)          # уведомлять о ваших сообщениях
IGNORE_BOTS = env_bool("IGNORE_BOTS", True)
SAVE_MEDIA = env_bool("SAVE_MEDIA", True)
MAX_MEDIA_MB = float(os.getenv("MAX_MEDIA_MB", "20"))
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "30"))  # 0 = хранить вечно
BACKFILL_DIALOGS = int(os.getenv("BACKFILL_DIALOGS", "0"))
BACKFILL_MESSAGES = int(os.getenv("BACKFILL_MESSAGES", "50"))

MEDIA_DIR = os.path.join(DATA_DIR, "media")
MAX_TEXT = 3000  # обрезка текста одного сообщения в уведомлении

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO
)
log = logging.getLogger("anti-delete")
logging.getLogger("telethon").setLevel(logging.WARNING)


def media_kind(msg: Message) -> Optional[str]:
    if not msg.media:
        return None
    checks = [
        ("voice", "голосовое"), ("video_note", "кружок"), ("sticker", "стикер"),
        ("gif", "GIF"), ("photo", "фото"), ("video", "видео"), ("audio", "аудио"),
        ("geo", "геолокация"), ("contact", "контакт"), ("poll", "опрос"),
        ("document", "файл"),
    ]
    for attr, name in checks:
        if getattr(msg, attr, None):
            return name
    return None  # например, превью ссылки — не считаем вложением


def fmt_time(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M")


def quote(text: str) -> str:
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + "…"
    return f"<blockquote>{html.escape(text)}</blockquote>"


def who(m: StoredMessage) -> str:
    if m.outgoing:
        return "<b>Вы</b>"
    name = html.escape(m.sender_name or str(m.sender_id))
    return f'<a href="tg://user?id={m.sender_id}">{name}</a>' if m.sender_id else name


def body(m: StoredMessage) -> str:
    parts = []
    if m.media_type:
        parts.append(f"📎 [{m.media_type}]")
    if m.text:
        parts.append(quote(m.text))
    if not parts:
        parts.append("<i>(пусто)</i>")
    return "\n".join(parts)


class AntiDeleteBot:
    def __init__(self):
        os.makedirs(MEDIA_DIR, exist_ok=True)
        self.store = Storage(os.path.join(DATA_DIR, "messages.db"))
        self.client = TelegramClient(
            os.path.join(DATA_DIR, SESSION_NAME), API_ID, API_HASH, catch_up=True
        )
        self.me = None
        self.notify_peer = None
        self.excluded: set = set()
        self.bg_tasks: set = set()

    # ---------- фильтры и преобразование ----------

    async def should_track(self, msg: Message) -> bool:
        if msg.chat_id in self.excluded:
            return False
        if msg.is_private:
            if IGNORE_BOTS:
                try:
                    chat = await msg.get_chat()
                except Exception:
                    chat = None
                if getattr(chat, "bot", False):
                    return False
            return True
        if MONITOR_GROUPS and msg.is_group:
            return True
        return False

    async def to_stored(self, msg: Message) -> StoredMessage:
        if msg.out:
            sender_id, sender_name = self.me.id, "Вы"
        else:
            sender_id = msg.sender_id
            try:
                sender = msg.sender or await msg.get_sender()
            except Exception:
                sender = None
            sender_name = utils.get_display_name(sender) if sender else str(sender_id)
        try:
            chat = msg.chat or await msg.get_chat()
            chat_title = utils.get_display_name(chat) if chat else ""
        except Exception:
            chat_title = ""
        return StoredMessage(
            chat_id=msg.chat_id,
            msg_id=msg.id,
            is_channel=bool(msg.is_channel),
            sender_id=sender_id,
            sender_name=sender_name,
            chat_title=chat_title,
            outgoing=bool(msg.out),
            date=int(msg.date.timestamp()),
            text=msg.message or "",
            media_type=media_kind(msg),
        )

    def spawn(self, coro):
        task = asyncio.create_task(coro)
        self.bg_tasks.add(task)
        task.add_done_callback(self.bg_tasks.discard)

    async def download(self, msg: Message) -> None:
        f = msg.file
        if f is None or (f.size and f.size > MAX_MEDIA_MB * 1024 * 1024):
            return
        try:
            target = os.path.join(MEDIA_DIR, f"{msg.chat_id}_{msg.id}")
            path = await msg.download_media(file=target)
            if path:
                self.store.set_media(msg.chat_id, msg.id, path)
        except Exception as e:
            log.warning("Не удалось скачать медиа %s/%s: %s", msg.chat_id, msg.id, e)

    # ---------- отправка уведомлений ----------

    async def send(self, text: str = None, file: str = None, media_type: str = None):
        for _ in range(3):
            try:
                if file:
                    await self.client.send_file(
                        self.notify_peer, file, caption=text, parse_mode="html",
                        voice_note=(media_type == "голосовое"),
                        video_note=(media_type == "кружок"),
                    )
                else:
                    await self.client.send_message(
                        self.notify_peer, text, parse_mode="html", link_preview=False
                    )
                return
            except errors.FloodWaitError as e:
                log.warning("FloodWait %s сек.", e.seconds)
                await asyncio.sleep(e.seconds + 1)
            except Exception:
                log.exception("Ошибка отправки уведомления")
                return

    async def send_chunks(self, header: str, entries: List[str]):
        """Склеивает записи в сообщения до ~4000 символов."""
        chunk = header
        for entry in entries:
            if len(chunk) + len(entry) + 2 > 4000:
                await self.send(chunk)
                chunk = header + " <i>(продолжение)</i>"
            chunk += "\n\n" + entry
        await self.send(chunk)

    # ---------- обработчики ----------

    async def on_new(self, event: events.NewMessage.Event):
        msg = event.message
        if not await self.should_track(msg):
            return
        self.store.save(await self.to_stored(msg))
        if SAVE_MEDIA and msg.media:
            self.spawn(self.download(msg))

    async def on_edit(self, event: events.MessageEdited.Event):
        msg = event.message
        if not await self.should_track(msg):
            return
        old = self.store.get(msg.chat_id, msg.id)
        new_text = msg.message or ""
        if old is None:  # прошлой версии нет — просто запоминаем
            self.store.save(await self.to_stored(msg))
            return
        if old.text == new_text:  # реакции, превью ссылок и т.п.
            return
        self.store.record_edit(msg.chat_id, msg.id, old.text, new_text)
        if old.outgoing and not NOTIFY_OWN:
            return

        chat_line = ""
        if old.chat_id < 0:
            chat_line = f"\n💬 {html.escape(old.chat_title)}"
        history = self.store.edit_history(msg.chat_id, msg.id)
        edits_note = f" (правка №{len(history)})" if len(history) > 1 else ""
        text = (
            f"✏️ <b>Сообщение изменено</b>{edits_note}\n"
            f"👤 {who(old)}{chat_line}\n🕒 {fmt_time(old.date)}\n\n"
            f"<b>Было:</b>\n{quote(old.text) if old.text else '<i>(пусто)</i>'}\n"
            f"<b>Стало:</b>\n{quote(new_text) if new_text else '<i>(пусто)</i>'}"
        )
        await self.send(text)

    async def on_delete(self, event: events.MessageDeleted.Event):
        found: List[StoredMessage] = []
        for mid in event.deleted_ids:
            if event.chat_id is None:  # личка или обычная группа
                m = self.store.find_non_channel(mid)
            else:  # супергруппа
                m = self.store.get(event.chat_id, mid)
            if m and m.deleted_at is None:
                self.store.mark_deleted(m.chat_id, m.msg_id)
                if NOTIFY_OWN or not m.outgoing:
                    found.append(m)
        if not found:
            return

        by_chat: Dict[int, List[StoredMessage]] = defaultdict(list)
        for m in found:
            by_chat[m.chat_id].append(m)

        for chat_id, msgs in by_chat.items():
            msgs.sort(key=lambda m: m.msg_id)
            first = msgs[0]
            is_private = chat_id > 0  # у пользователей id > 0, у групп < 0
            if len(msgs) == 1:
                header = "🗑 <b>Сообщение удалено</b>"
            else:
                header = f"🗑 <b>Удалено сообщений: {len(msgs)}</b>"
            if is_private:
                name = html.escape(first.chat_title or str(chat_id))
                header += f'\n👤 <a href="tg://user?id={chat_id}">{name}</a>'
            else:
                header += f"\n💬 {html.escape(first.chat_title)}"
            entries = []
            for m in msgs:
                line = f"🕒 {fmt_time(m.date)}"
                if not is_private or m.outgoing:
                    line += f" · {who(m)}"
                entries.append(f"{line}\n{body(m)}")
            await self.send_chunks(header, entries)

            for m in msgs:
                if m.media_path and os.path.exists(m.media_path):
                    caption = f"📎 Вложение из удалённого сообщения ({fmt_time(m.date)})"
                    await self.send(caption, file=m.media_path, media_type=m.media_type)

    # ---------- фоновые задачи ----------

    async def purge_loop(self):
        while RETENTION_DAYS > 0:
            cutoff = int(time.time()) - RETENTION_DAYS * 86400
            for path in self.store.purge_older_than(cutoff):
                try:
                    os.remove(path)
                except OSError:
                    pass
            await asyncio.sleep(6 * 3600)

    async def backfill(self):
        """Сохраняет последние сообщения из недавних личных чатов при старте."""
        if BACKFILL_DIALOGS <= 0:
            return
        n = 0
        async for dialog in self.client.iter_dialogs(limit=BACKFILL_DIALOGS * 3):
            if n >= BACKFILL_DIALOGS:
                break
            ent = dialog.entity
            if dialog.id in self.excluded:
                continue
            if dialog.is_user:
                if IGNORE_BOTS and getattr(ent, "bot", False):
                    continue
            elif not (MONITOR_GROUPS and dialog.is_group):
                continue
            n += 1
            async for msg in self.client.iter_messages(ent, limit=BACKFILL_MESSAGES):
                self.store.save(await self.to_stored(msg), overwrite=False)
        log.info("Предзагрузка: сохранены сообщения из %d чатов", n)

    # ---------- запуск ----------

    async def run(self):
        await self.client.start()
        self.me = await self.client.get_me()
        target = NOTIFY_CHAT
        if target.lstrip("-").isdigit():
            target = int(target)
        self.notify_peer = await self.client.get_input_entity(target)
        self.excluded = {self.me.id, utils.get_peer_id(self.notify_peer)}

        c = self.client
        c.add_event_handler(self.on_new, events.NewMessage())
        c.add_event_handler(self.on_edit, events.MessageEdited())
        c.add_event_handler(self.on_delete, events.MessageDeleted())

        log.info("Вошли как %s (id %s). Слежу за чатами…",
                 utils.get_display_name(self.me), self.me.id)
        self.spawn(self.purge_loop())
        self.spawn(self.backfill())
        await c.run_until_disconnected()


if __name__ == "__main__":
    try:
        asyncio.run(AntiDeleteBot().run())
    except KeyboardInterrupt:
        pass
