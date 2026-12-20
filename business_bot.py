"""
Бот через Telegram Business («Автоматизация чатов»).

Вы подключаете бота в Настройки → Telegram Business → Чат-боты,
и Telegram сам присылает ему ваши личные переписки, правки и удаления.
Вход в ваш аккаунт не нужен: нужен только токен бота от @BotFather.

Запуск:  python business_bot.py
"""
import asyncio
import html
import logging
import os
import sqlite3
import time
from datetime import datetime
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.types import (BufferedInputFile, BusinessConnection,
                           BusinessMessagesDeleted, CallbackQuery,
                           InlineKeyboardButton, InlineKeyboardMarkup,
                           LabeledPrice, Message, PreCheckoutQuery)
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.environ["BOT_TOKEN"]
DATA_DIR = os.getenv("DATA_DIR", "data")
# Ваш Telegram ID. Новые пользователи приходят вам заявкой «Принять/Отклонить».
# Если не задан — бот открыт для всех (не рекомендуется).
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
# Оплата через Telegram Stars. PRICE_STARS=0 — бот бесплатный.
PRICE_STARS = int(os.getenv("PRICE_STARS", "0") or 0)
TRIAL_DAYS = int(os.getenv("TRIAL_DAYS", "7") or 0)
SUPPORT_CONTACT = os.getenv("SUPPORT_CONTACT", "")  # например @my_username
SUB_SECONDS = 30 * 86400        # Telegram Stars поддерживает только 30 дней
RENEW_GRACE = 6 * 3600          # запас на автопродление подписки
APP_DIR = os.path.dirname(os.path.abspath(__file__))
UPDATE_UNIT = os.getenv("UPDATE_UNIT", "tg-anti-delete-update.service")
NOTIFY_OWN = os.getenv("NOTIFY_OWN", "false").lower() in ("1", "true", "yes")
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "30"))
LANGUAGE = os.getenv("LANGUAGE", "ru").lower()  # ru или uz
# Если удалено столько сообщений сразу (например, весь чат) — одно уведомление
# со всей перепиской файлом вместо уведомления на каждое сообщение.
BULK_THRESHOLD = int(os.getenv("BULK_THRESHOLD", "5"))
BULK_MEDIA_LIMIT = int(os.getenv("BULK_MEDIA_LIMIT", "10"))  # сколько медиа переслать
DELETE_WAIT_SEC = 3  # Telegram присылает большое удаление частями — ждём все
MAX_TEXT = 3000

TEXTS = {
    "ru": {
        "edited": "изменил(а) сообщение",
        "deleted": "удалил(а) сообщение",
        "old": "Старый текст",
        "chat_deleted": "🗑 Удалена переписка с {name}\n"
                        "Сообщений: {n} (от собеседника: {k}, ваших: {m})\n\n"
                        "Вся удалённая переписка — в файле ниже.",
        "history_title": "Удалённая переписка с {name}",
        "you": "Вы",
        "file_name": "udalennaya_perepiska",
        "new": "Новый текст",
        "no_text": "(без текста)",
        "attachment": "📎 Вложение из удалённого сообщения",
        "connected": "✅ Бот подключён. Теперь я пришлю вам сообщения, которые "
                     "собеседник изменит или удалит.",
        "disabled": "⛔️ Бот отключён.",
        "start": "👋 Я сохраняю ваши личные переписки и присылаю сообщения, которые "
                 "собеседник изменил или удалил.\n\n<b>Как подключить:</b>\n"
                 "1. Настройки → Telegram Business → Чат-боты\n"
                 "2. Введите @{bot}\n"
                 "3. Разрешите доступ ко всем личным чатам.",
        "request_sent": "📨 Заявка отправлена администратору. Как только её "
                        "одобрят, я начну работать.",
        "request_pending": "⏳ Ваша заявка уже на рассмотрении.",
        "access_denied": "⛔️ Доступ закрыт администратором.",
        "approved": "✅ Доступ открыт! Теперь я пришлю вам сообщения, которые "
                    "собеседник изменит или удалит.\n\nЕсли бот ещё не подключён: "
                    "Настройки → Telegram Business → Чат-боты → @{bot}",
        "rejected_user": "❌ Администратор отклонил заявку.",
        "revoked": "⛔️ Администратор отключил вам доступ. Сохранённые сообщения удалены.",
        "admin_new": "🔔 <b>Новая заявка</b>\n👤 {user}\n🆔 <code>{id}</code>",
        "admin_user": "👤 {user}\n🆔 <code>{id}</code> · {status}",
        "btn_approve": "✅ Принять",
        "btn_reject": "❌ Отклонить",
        "btn_revoke": "🚫 Отключить",
        "admin_done": {"approved": "✅ Принят", "rejected": "❌ Отклонён",
                       "revoked": "🚫 Отключён", "gift": "🎁 +30 дней"},
        "status": {"pending": "⏳ ждёт", "approved": "✅ принят",
                   "rejected": "❌ отклонён"},
        "admin_users_title": "👥 <b>Пользователи: {n}</b>",
        "admin_users_empty": "Пока никто не подавал заявок.",
        "admin_hint": "\n\n👑 Вы администратор. /admin — панель управления.",
        "admin_panel": "👑 <b>Панель администратора</b>\nВерсия: <code>{version}</code>",
        "btn_users": "👥 Пользователи",
        "btn_update": "🔄 Обновить бота",
        "update_checking": "🔄 Проверяю обновления на GitHub…",
        "update_none": "✅ Обновлений нет. Текущая версия: <code>{version}</code>",
        "update_failed": "❌ Не удалось обновить:\n<code>{err}</code>",
        "update_busy": "⏳ Обновление уже идёт…",
        "update_no_git": "Автообновление не настроено: папка бота не связана с GitHub "
                         "(см. GITHUB.md).",
        "cmd_admin": "Панель администратора",
        "cmd_users": "Пользователи и заявки",
        "cmd_update": "Обновить бота с GitHub",
        "cmd_give": "Выдать дни: /give ID ДНИ",
        "not_admin": "Только для администратора.",
        "trial_info": "\n\n🎁 Пробный период: {days} дн., до {date}.\n"
                      "Потом подписка — {price} ⭐ в месяц.",
        "pay_offer": "⏳ <b>Ваш доступ закончился.</b>\n\n"
                     "Подписка: <b>{price} ⭐ Telegram Stars в месяц</b>. Оплата "
                     "списывается автоматически раз в 30 дней, отменить можно в "
                     "любой момент в настройках Telegram.\n\n"
                     "Пока подписки нет, я не сохраняю ваши сообщения.",
        "pay_button": "⭐ Оплатить {price} Stars / месяц",
        "invoice_title": "Подписка на 30 дней",
        "invoice_desc": "Сохранение изменённых и удалённых сообщений",
        "trial_warning": "⏰ Пробный период закончится {date}. Чтобы бот продолжил "
                         "работать, оформите подписку — {price} ⭐ в месяц.",
        "paid_ok": "✅ Оплата получена! Подписка активна до {date}.",
        "renewed_ok": "✅ Подписка продлена до {date}.",
        "admin_paid": "💰 {user} оплатил(а) {price} ⭐{renew}\nДо {date}",
        "admin_renew": " (продление)",
        "gifted": "🎁 Администратор выдал вам доступ на {days} дн. — до {date}.",
        "btn_gift": "🎁 +30 дней",
        "btn_days": "📅 Выдать дни",
        "ask_days": "📅 На сколько дней выдать доступ {user}?\n\n"
                    "Нажмите кнопку или отправьте число дней сообщением.",
        "days_btn": "+{n} дн.",
        "btn_cancel": "Отмена",
        "cancelled": "Отменено.",
        "granted_admin": "✅ {user}: выдано {days} дн., доступ до {date}",
        "give_usage": "Использование: <code>/give ID ДНИ</code>\n"
                      "Например: <code>/give 123456789 30</code>",
        "user_not_found": "Пользователь не найден. Он должен сначала написать боту /start.",
        "sent_at": "🕒 Отправлено: {date}",
        "edited_at": "✏️ Изменено: {date}",
        "deleted_at": "🗑 Удалено: {date}",
        "updated": "🔄 <b>Обновление бота</b>\n{note}",
        "st_admin": "👑 Вы администратор — без ограничений.",
        "st_trial": "🎁 Пробный период до {date}.",
        "st_paid": "⭐ Подписка активна до {date}.",
        "st_free": "✅ Доступ открыт.",
        "until": "до {date}",
        "paysupport": "По вопросам оплаты и возврата пишите: {contact}",
        "cmd_start": "Начало и инструкция",
        "cmd_status": "Мой доступ и подписка",
        "cmd_paysupport": "Помощь с оплатой",
        "media": {"animation": "GIF", "photo": "фото", "video": "видео",
                  "voice": "голосовое", "video_note": "кружок", "audio": "аудио",
                  "sticker": "стикер", "document": "файл"},
    },
    "uz": {
        "edited": "xabarni tahrirladi",
        "deleted": "xabarni o‘chirdi",
        "old": "Oldingi matn",
        "chat_deleted": "🗑 {name} bilan yozishma o‘chirildi\n"
                        "Xabarlar: {n} (suhbatdoshdan: {k}, sizdan: {m})\n\n"
                        "O‘chirilgan yozishma quyidagi faylda.",
        "history_title": "{name} bilan o‘chirilgan yozishma",
        "you": "Siz",
        "file_name": "ochirilgan_yozishma",
        "new": "Yangi matn",
        "no_text": "(matnsiz)",
        "attachment": "📎 O‘chirilgan xabardagi fayl",
        "connected": "✅ Bot ulandi. Endi suhbatdosh tahrirlagan yoki o‘chirgan "
                     "xabarlarni sizga yuboraman.",
        "disabled": "⛔️ Bot uzildi.",
        "start": "👋 Men shaxsiy yozishmalaringizni saqlayman va suhbatdosh "
                 "tahrirlagan yoki o‘chirgan xabarlarni yuboraman.\n\n"
                 "<b>Qanday ulash mumkin:</b>\n"
                 "1. Sozlamalar → Telegram Business → Chat-botlar\n"
                 "2. @{bot} ni kiriting\n"
                 "3. Barcha shaxsiy chatlarga ruxsat bering.",
        "request_sent": "📨 So‘rov administratorga yuborildi. U tasdiqlashi "
                        "bilan ishlay boshlayman.",
        "request_pending": "⏳ So‘rovingiz ko‘rib chiqilmoqda.",
        "access_denied": "⛔️ Administrator kirishni yopgan.",
        "approved": "✅ Ruxsat berildi! Endi suhbatdosh tahrirlagan yoki o‘chirgan "
                    "xabarlarni sizga yuboraman.\n\nAgar bot hali ulanmagan bo‘lsa: "
                    "Sozlamalar → Telegram Business → Chat-botlar → @{bot}",
        "rejected_user": "❌ Administrator so‘rovni rad etdi.",
        "revoked": "⛔️ Administrator sizga kirishni o‘chirdi. Saqlangan xabarlar "
                   "o‘chirildi.",
        "admin_new": "🔔 <b>Yangi so‘rov</b>\n👤 {user}\n🆔 <code>{id}</code>",
        "admin_user": "👤 {user}\n🆔 <code>{id}</code> · {status}",
        "btn_approve": "✅ Qabul qilish",
        "btn_reject": "❌ Rad etish",
        "btn_revoke": "🚫 O‘chirish",
        "admin_done": {"approved": "✅ Qabul qilindi", "rejected": "❌ Rad etildi",
                       "revoked": "🚫 O‘chirildi", "gift": "🎁 +30 kun"},
        "status": {"pending": "⏳ kutmoqda", "approved": "✅ qabul qilingan",
                   "rejected": "❌ rad etilgan"},
        "admin_users_title": "👥 <b>Foydalanuvchilar: {n}</b>",
        "admin_users_empty": "Hozircha hech kim so‘rov yubormagan.",
        "admin_hint": "\n\n👑 Siz administratorsiz. /admin — boshqaruv paneli.",
        "admin_panel": "👑 <b>Administrator paneli</b>\nVersiya: <code>{version}</code>",
        "btn_users": "👥 Foydalanuvchilar",
        "btn_update": "🔄 Botni yangilash",
        "update_checking": "🔄 GitHub’da yangilanishlar tekshirilmoqda…",
        "update_none": "✅ Yangilanish yo‘q. Joriy versiya: <code>{version}</code>",
        "update_failed": "❌ Yangilab bo‘lmadi:\n<code>{err}</code>",
        "update_busy": "⏳ Yangilanish allaqachon ketmoqda…",
        "update_no_git": "Avtoyangilanish sozlanmagan: bot papkasi GitHub bilan "
                         "bog‘lanmagan (GITHUB.md ga qarang).",
        "cmd_admin": "Administrator paneli",
        "cmd_users": "Foydalanuvchilar va so‘rovlar",
        "cmd_update": "Botni GitHub’dan yangilash",
        "cmd_give": "Kun berish: /give ID KUN",
        "not_admin": "Faqat administrator uchun.",
        "trial_info": "\n\n🎁 Sinov muddati: {days} kun, {date} gacha.\n"
                      "Keyin obuna — oyiga {price} ⭐.",
        "pay_offer": "⏳ <b>Kirish muddatingiz tugadi.</b>\n\n"
                     "Obuna: <b>oyiga {price} ⭐ Telegram Stars</b>. To‘lov har 30 "
                     "kunda avtomatik yechiladi, istalgan vaqtda Telegram "
                     "sozlamalarida bekor qilish mumkin.\n\n"
                     "Obuna bo‘lmaguncha xabarlaringizni saqlamayman.",
        "pay_button": "⭐ {price} Stars / oy to‘lash",
        "invoice_title": "30 kunlik obuna",
        "invoice_desc": "Tahrirlangan va o‘chirilgan xabarlarni saqlash",
        "trial_warning": "⏰ Sinov muddati {date} da tugaydi. Bot ishlashda davom "
                         "etishi uchun obuna bo‘ling — oyiga {price} ⭐.",
        "paid_ok": "✅ To‘lov qabul qilindi! Obuna {date} gacha faol.",
        "renewed_ok": "✅ Obuna {date} gacha uzaytirildi.",
        "admin_paid": "💰 {user} {price} ⭐ to‘ladi{renew}\n{date} gacha",
        "admin_renew": " (uzaytirish)",
        "gifted": "🎁 Administrator sizga {days} kunlik kirish berdi — {date} gacha.",
        "btn_gift": "🎁 +30 kun",
        "btn_days": "📅 Kun berish",
        "ask_days": "📅 {user} ga necha kunlik kirish berilsin?\n\n"
                    "Tugmani bosing yoki kunlar sonini xabar qilib yuboring.",
        "days_btn": "+{n} kun",
        "btn_cancel": "Bekor qilish",
        "cancelled": "Bekor qilindi.",
        "granted_admin": "✅ {user}: {days} kun berildi, {date} gacha",
        "give_usage": "Foydalanish: <code>/give ID KUN</code>\n"
                      "Masalan: <code>/give 123456789 30</code>",
        "user_not_found": "Foydalanuvchi topilmadi. U avval botga /start yozishi kerak.",
        "sent_at": "🕒 Yuborilgan: {date}",
        "edited_at": "✏️ Tahrirlangan: {date}",
        "deleted_at": "🗑 O‘chirilgan: {date}",
        "updated": "🔄 <b>Bot yangilanishi</b>\n{note}",
        "st_admin": "👑 Siz administratorsiz — cheklovsiz.",
        "st_trial": "🎁 Sinov muddati {date} gacha.",
        "st_paid": "⭐ Obuna {date} gacha faol.",
        "st_free": "✅ Kirish ochiq.",
        "until": "{date} gacha",
        "paysupport": "To‘lov va pulni qaytarish bo‘yicha yozing: {contact}",
        "cmd_start": "Boshlash va yo‘riqnoma",
        "cmd_status": "Kirish va obuna holati",
        "cmd_paysupport": "To‘lov bo‘yicha yordam",
        "media": {"animation": "GIF", "photo": "rasm", "video": "video",
                  "voice": "ovozli xabar", "video_note": "dumaloq video",
                  "audio": "audio", "sticker": "stiker", "document": "fayl"},
    },
}
T = TEXTS.get(LANGUAGE, TEXTS["ru"])

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
log = logging.getLogger("business-bot")

SCHEMA = """
CREATE TABLE IF NOT EXISTS connections (
    id       TEXT PRIMARY KEY,   -- business_connection_id
    owner_id INTEGER NOT NULL,   -- владелец аккаунта (вы)
    chat_id  INTEGER NOT NULL,   -- личный чат владельца с ботом (куда слать)
    enabled  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    conn_id     TEXT NOT NULL,
    chat_id     INTEGER NOT NULL,  -- собеседник
    msg_id      INTEGER NOT NULL,
    from_id     INTEGER,
    from_name   TEXT,
    chat_name   TEXT,
    date        INTEGER NOT NULL,
    text        TEXT,
    media_type  TEXT,
    file_id     TEXT,
    deleted     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (conn_id, chat_id, msg_id)
);
CREATE INDEX IF NOT EXISTS idx_msg_date ON messages(date);
CREATE TABLE IF NOT EXISTS users (
    user_id      INTEGER PRIMARY KEY,
    name         TEXT,
    username     TEXT,
    status       TEXT NOT NULL,      -- pending / approved / rejected
    requested_at INTEGER NOT NULL
);
"""

# Тип медиа -> (метод отправки, поддерживает ли подпись)
MEDIA = {
    "animation": ("send_animation", True),
    "photo": ("send_photo", True),
    "video": ("send_video", True),
    "voice": ("send_voice", True),
    "video_note": ("send_video_note", False),
    "audio": ("send_audio", True),
    "sticker": ("send_sticker", False),
    "document": ("send_document", True),
}


class DB:
    def __init__(self, path: str):
        self.c = sqlite3.connect(path)
        self.c.row_factory = sqlite3.Row
        self.c.executescript(SCHEMA)
        # Колонки оплаты (добавляются к старой базе без потери данных)
        for col in ("trial_until INTEGER", "paid_until INTEGER", "charge_id TEXT",
                    "warned_for INTEGER", "expired_for INTEGER"):
            try:
                self.c.execute(f"ALTER TABLE users ADD COLUMN {col}")
            except sqlite3.OperationalError:
                pass  # уже есть
        self.c.commit()

    def save_connection(self, bc: BusinessConnection):
        self.c.execute(
            "INSERT OR REPLACE INTO connections VALUES (?,?,?,?)",
            (bc.id, bc.user.id, bc.user_chat_id, int(bc.is_enabled)),
        )
        self.c.commit()

    def connection(self, conn_id: str) -> Optional[sqlite3.Row]:
        return self.c.execute("SELECT * FROM connections WHERE id=?", (conn_id,)).fetchone()

    def save_message(self, row: dict):
        self.c.execute(
            "INSERT OR REPLACE INTO messages (conn_id, chat_id, msg_id, from_id, from_name,"
            " chat_name, date, text, media_type, file_id) VALUES"
            " (:conn_id,:chat_id,:msg_id,:from_id,:from_name,:chat_name,:date,:text,"
            ":media_type,:file_id)",
            row,
        )
        self.c.commit()

    def get(self, conn_id: str, chat_id: int, msg_id: int) -> Optional[sqlite3.Row]:
        return self.c.execute(
            "SELECT * FROM messages WHERE conn_id=? AND chat_id=? AND msg_id=?",
            (conn_id, chat_id, msg_id),
        ).fetchone()

    def update_text(self, conn_id, chat_id, msg_id, text):
        self.c.execute(
            "UPDATE messages SET text=? WHERE conn_id=? AND chat_id=? AND msg_id=?",
            (text, conn_id, chat_id, msg_id),
        )
        self.c.commit()

    def mark_deleted(self, conn_id, chat_id, msg_id):
        self.c.execute(
            "UPDATE messages SET deleted=1 WHERE conn_id=? AND chat_id=? AND msg_id=?",
            (conn_id, chat_id, msg_id),
        )
        self.c.commit()

    # --- пользователи и заявки ---

    def user(self, user_id: int) -> Optional[sqlite3.Row]:
        return self.c.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()

    def add_request(self, user, status: str = "pending") -> None:
        self.c.execute(
            "INSERT OR IGNORE INTO users (user_id, name, username, status, requested_at)"
            " VALUES (?,?,?,?,?)",
            (user.id, user.full_name, user.username, status, int(time.time())),
        )
        self.c.commit()

    def start_trial(self, user_id: int) -> None:
        """Пробный период даётся один раз."""
        self.c.execute(
            "UPDATE users SET trial_until=? WHERE user_id=? AND trial_until IS NULL",
            (int(time.time()) + TRIAL_DAYS * 86400, user_id),
        )
        self.c.commit()

    def set_paid(self, user_id: int, until: int, charge_id: Optional[str]) -> None:
        self.c.execute(
            "UPDATE users SET paid_until=?, charge_id=COALESCE(?, charge_id) WHERE user_id=?",
            (until, charge_id, user_id),
        )
        self.c.commit()

    def set_field(self, user_id: int, field: str, value) -> None:
        assert field in ("warned_for", "expired_for")
        self.c.execute(f"UPDATE users SET {field}=? WHERE user_id=?", (value, user_id))
        self.c.commit()

    def approved_users(self):
        return self.c.execute("SELECT * FROM users WHERE status='approved'").fetchall()

    def set_status(self, user_id: int, status: str) -> None:
        self.c.execute("UPDATE users SET status=? WHERE user_id=?", (status, user_id))
        self.c.commit()

    def users(self, limit: int = 50):
        return self.c.execute(
            "SELECT * FROM users ORDER BY CASE status WHEN 'pending' THEN 0 "
            "WHEN 'approved' THEN 1 ELSE 2 END, requested_at DESC LIMIT ?",
            (limit,),
        ).fetchall()

    def delete_user_data(self, user_id: int) -> None:
        self.c.execute(
            "DELETE FROM messages WHERE conn_id IN "
            "(SELECT id FROM connections WHERE owner_id=?)",
            (user_id,),
        )
        self.c.commit()

    def purge(self, before_ts: int):
        self.c.execute("DELETE FROM messages WHERE date < ?", (before_ts,))
        self.c.commit()


def extract_media(m: Message):
    for kind in MEDIA:
        obj = getattr(m, kind, None)
        if obj:
            if kind == "photo":
                obj = obj[-1]  # самый большой размер
            return kind, obj.file_id
    return None, None


def name_of(user) -> str:
    if user is None:
        return "?"
    return user.full_name or (f"@{user.username}" if user.username else str(user.id))


def link(user_id: int, name: str) -> str:
    return f'<a href="tg://user?id={user_id}">{html.escape(name)}</a>'


def quote(text: str) -> str:
    if not text:
        return f"<i>{T['no_text']}</i>"
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + "…"
    return f"<blockquote>{html.escape(text)}</blockquote>"


def fmt_time(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M")


class BusinessAntiDelete:
    def __init__(self, bot: Bot, db: DB, username: str = ""):
        self.bot = bot
        self.db = db
        self.username = username
        self.signature = f"\n\n@{username}" if username else ""
        self.pending: dict = {}  # (conn_id, chat_id) -> set(message_ids)
        self.pending_time: dict = {}  # (conn_id, chat_id) -> когда узнали об удалении
        self.awaiting_days: Optional[int] = None  # кому админ сейчас вводит дни

    async def owner_of(self, conn_id: str) -> Optional[sqlite3.Row]:
        row = self.db.connection(conn_id)
        if row is None:  # например, бот перезапускался с пустой базой
            try:
                bc = await self.bot.get_business_connection(conn_id)
                self.db.save_connection(bc)
                row = self.db.connection(conn_id)
            except Exception as e:
                log.warning("Не удалось получить подключение %s: %s", conn_id, e)
        return row

    @staticmethod
    def access_until(u) -> int:
        """До какого момента у пользователя есть доступ (пробный или оплаченный)."""
        paid = (u["paid_until"] + RENEW_GRACE) if u["paid_until"] else 0
        return max(u["trial_until"] or 0, paid)

    @staticmethod
    def shown_until(u) -> int:
        """Дата окончания для показа (без технического запаса)."""
        return max(u["trial_until"] or 0, u["paid_until"] or 0)

    def allowed(self, user_id: int) -> bool:
        if ADMIN_ID and user_id == ADMIN_ID:
            return True
        if ADMIN_ID == 0 and PRICE_STARS == 0:
            return True  # бот открыт для всех и бесплатный
        u = self.db.user(user_id)
        if u is None or u["status"] != "approved":
            return False
        return PRICE_STARS == 0 or time.time() < self.access_until(u)

    async def allowed_conn(self, conn_id: str) -> Optional[sqlite3.Row]:
        """Подключение, если его владелец допущен; иначе None (ничего не храним)."""
        conn = await self.owner_of(conn_id)
        if conn is None or not self.allowed(conn["owner_id"]):
            return None
        return conn

    async def safe_send(self, chat_id: int, text: str, **kw):
        try:
            await self.bot.send_message(chat_id, text, **kw)
        except Exception as e:
            log.warning("Не удалось отправить сообщение %s: %s", chat_id, e)

    def user_label(self, user_id: int, name: str, username: Optional[str]) -> str:
        label = link(user_id, name or str(user_id))
        return f"{label} (@{html.escape(username)})" if username else label

    def admin_keyboard(self, user_id: int, status: str) -> InlineKeyboardMarkup:
        if status == "pending":
            row = [InlineKeyboardButton(text=T["btn_approve"], callback_data=f"adm:approve:{user_id}"),
                   InlineKeyboardButton(text=T["btn_reject"], callback_data=f"adm:reject:{user_id}")]
        elif status == "approved":
            row = [InlineKeyboardButton(text=T["btn_revoke"], callback_data=f"adm:revoke:{user_id}")]
        else:
            row = [InlineKeyboardButton(text=T["btn_approve"], callback_data=f"adm:approve:{user_id}")]
        rows = [row]
        if PRICE_STARS:
            rows.append([InlineKeyboardButton(text=T["btn_days"],
                                              callback_data=f"adm:days:{user_id}")])
        return InlineKeyboardMarkup(inline_keyboard=rows)

    async def grant_days(self, uid: int, days: int) -> Optional[int]:
        """Выдать доступ на N дней (продлевает от текущего окончания). Возвращает дату."""
        u = self.db.user(uid)
        if u is None:
            return None
        if u["status"] != "approved":
            self.db.set_status(uid, "approved")
        until = max(int(time.time()), self.shown_until(u)) + days * 86400
        self.db.set_paid(uid, until, None)
        await self.safe_send(uid, T["gifted"].format(days=days, date=fmt_time(until)))
        return until

    async def finish_grant(self, uid: int, days: int, reply):
        until = await self.grant_days(uid, days)
        if until is None:
            await reply(T["user_not_found"])
            return
        u = self.db.user(uid)
        await reply(T["granted_admin"].format(
            user=self.user_label(uid, u["name"], u["username"]), days=days,
            date=fmt_time(until)))

    async def on_days_text(self, m: Message):
        """Админ прислал число после кнопки «Выдать дни»."""
        uid, self.awaiting_days = self.awaiting_days, None
        days = int(m.text)
        if uid is None or not 1 <= days <= 3650:
            return
        await self.finish_grant(uid, days, m.answer)

    async def on_give_cmd(self, m: Message):
        """/give ID ДНИ"""
        if m.from_user.id != ADMIN_ID:
            await m.answer(T["not_admin"])
            return
        parts = (m.text or "").split()
        if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit() \
                or not 1 <= int(parts[2]) <= 3650:
            await m.answer(T["give_usage"])
            return
        await self.finish_grant(int(parts[1]), int(parts[2]), m.answer)

    async def request_access(self, user, chat_id: int):
        """Пользователь без доступа: создаём заявку и сообщаем админу."""
        u = self.db.user(user.id)
        if u is None and ADMIN_ID == 0:  # без админа — принимаем сразу
            self.db.add_request(user, "approved")
            self.db.start_trial(user.id)
            await self.safe_send(chat_id, T["connected"] + self.trial_text(user.id))
        elif u is None:
            self.db.add_request(user)
            await self.safe_send(chat_id, T["request_sent"])
            await self.safe_send(
                ADMIN_ID,
                T["admin_new"].format(user=self.user_label(user.id, user.full_name, user.username),
                                      id=user.id),
                reply_markup=self.admin_keyboard(user.id, "pending"),
            )
        elif u["status"] == "pending":
            await self.safe_send(chat_id, T["request_pending"])
        elif u["status"] == "approved":  # одобрен, но доступ истёк
            await self.send_pay_offer(user.id)
        else:
            await self.safe_send(chat_id, T["access_denied"])

    # ---------- оплата (Telegram Stars) ----------

    def trial_text(self, user_id: int) -> str:
        u = self.db.user(user_id)
        if PRICE_STARS == 0 or u is None or (u["trial_until"] or 0) <= time.time():
            return ""
        return T["trial_info"].format(days=TRIAL_DAYS, date=fmt_time(u["trial_until"]),
                                      price=PRICE_STARS)

    async def send_pay_offer(self, user_id: int):
        try:
            url = await self.bot.create_invoice_link(
                title=T["invoice_title"],
                description=T["invoice_desc"],
                payload=f"sub:{user_id}",
                currency="XTR",
                prices=[LabeledPrice(label=T["invoice_title"], amount=PRICE_STARS)],
                subscription_period=SUB_SECONDS,
            )
        except Exception as e:
            log.warning("Не удалось создать счёт: %s", e)
            return
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=T["pay_button"].format(price=PRICE_STARS), url=url)]])
        await self.safe_send(user_id, T["pay_offer"].format(price=PRICE_STARS),
                             reply_markup=kb)

    async def on_pre_checkout(self, q: PreCheckoutQuery):
        ok = q.invoice_payload == f"sub:{q.from_user.id}" and q.currency == "XTR"
        await q.answer(ok=ok, error_message=None if ok else "Invalid invoice")

    async def on_paid(self, m: Message):
        sp = m.successful_payment
        uid = m.from_user.id
        u = self.db.user(uid)
        if u is None:
            self.db.add_request(m.from_user, "approved")
            u = self.db.user(uid)
        elif u["status"] != "approved":
            self.db.set_status(uid, "approved")
        until = sp.subscription_expiration_date or (
            max(int(time.time()), u["paid_until"] or 0) + SUB_SECONDS)
        self.db.set_paid(uid, until, sp.telegram_payment_charge_id)
        renew = bool(sp.is_recurring and not sp.is_first_recurring)
        await self.safe_send(uid, (T["renewed_ok"] if renew else T["paid_ok"]).format(
            date=fmt_time(until)))
        if ADMIN_ID and uid != ADMIN_ID:
            await self.safe_send(ADMIN_ID, T["admin_paid"].format(
                user=self.user_label(uid, m.from_user.full_name, m.from_user.username),
                price=sp.total_amount, renew=T["admin_renew"] if renew else "",
                date=fmt_time(until)))

    async def on_status(self, m: Message):
        uid = m.from_user.id
        u = self.db.user(uid)
        if ADMIN_ID and uid == ADMIN_ID:
            await m.answer(T["st_admin"])
        elif not self.allowed(uid):
            await self.request_access(m.from_user, m.chat.id)
        elif PRICE_STARS == 0 or u is None:
            await m.answer(T["st_free"])
        elif (u["paid_until"] or 0) >= (u["trial_until"] or 0):
            await m.answer(T["st_paid"].format(date=fmt_time(u["paid_until"])))
        else:
            await m.answer(T["st_trial"].format(date=fmt_time(u["trial_until"])))

    async def on_paysupport(self, m: Message):
        contact = SUPPORT_CONTACT or (link(ADMIN_ID, "admin") if ADMIN_ID else "—")
        await m.answer(T["paysupport"].format(contact=contact))

    async def expiry_loop(self):
        """Напоминание за сутки до конца пробного периода и сообщение об окончании."""
        while PRICE_STARS > 0:
            now = int(time.time())
            for u in self.db.approved_users():
                uid = u["user_id"]
                if ADMIN_ID and uid == ADMIN_ID:
                    continue
                until = self.access_until(u)
                if not until:
                    continue
                on_trial = (u["trial_until"] or 0) >= (u["paid_until"] or 0)
                if on_trial and now < until <= now + 86400 and u["warned_for"] != until:
                    self.db.set_field(uid, "warned_for", until)
                    await self.safe_send(uid, T["trial_warning"].format(
                        date=fmt_time(until), price=PRICE_STARS))
                elif now >= until and u["expired_for"] != until:
                    self.db.set_field(uid, "expired_for", until)
                    await self.send_pay_offer(uid)
            await asyncio.sleep(1800)

    # ---------- админ ----------

    async def on_admin_button(self, cb: CallbackQuery):
        if cb.from_user.id != ADMIN_ID:
            await cb.answer(T["not_admin"], show_alert=True)
            return
        parts = cb.data.split(":")
        action, uid = parts[1], int(parts[2])
        if action == "panel_users":
            await cb.answer()
            await self.send_users_list(cb.message.answer)
            return
        if action == "update":
            await cb.answer()
            await self.run_update(cb.message.answer)
            return
        if action == "days":  # спросить, сколько дней выдать
            u = self.db.user(uid)
            if u is None:
                await cb.answer(T["user_not_found"], show_alert=True)
                return
            self.awaiting_days = uid
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=T["days_btn"].format(n=n),
                                      callback_data=f"adm:give:{uid}:{n}")
                 for n in (7, 30, 90, 365)],
                [InlineKeyboardButton(text=T["btn_cancel"], callback_data=f"adm:cancel:{uid}")],
            ])
            await cb.message.answer(T["ask_days"].format(
                user=self.user_label(uid, u["name"], u["username"])), reply_markup=kb)
            await cb.answer()
            return
        if action in ("give", "cancel"):
            self.awaiting_days = None
            if action == "give":
                await self.finish_grant(uid, int(parts[3]), cb.message.answer)
                done = T["days_btn"].format(n=parts[3])
            else:
                done = T["cancelled"]
            try:
                await cb.message.edit_text(f"{cb.message.html_text}\n\n<b>{done}</b>")
            except Exception:
                pass
            await cb.answer(done)
            return
        if action == "gift":  # старая кнопка «+30 дней» из прежних сообщений
            await self.finish_grant(uid, 30, cb.message.answer)
            await cb.answer(T["admin_done"]["gift"])
            return
        if action == "approve":
            self.db.set_status(uid, "approved")
            if PRICE_STARS:
                self.db.start_trial(uid)
            await self.safe_send(uid, T["approved"].format(bot=self.username)
                                 + self.trial_text(uid))
            done = T["admin_done"]["approved"]
            u = self.db.user(uid)
            if PRICE_STARS and u and time.time() >= self.access_until(u):
                await self.send_pay_offer(uid)  # пробный уже был использован
        else:  # reject / revoke
            u = self.db.user(uid)
            was_approved = u is not None and u["status"] == "approved"
            if u is not None and u["charge_id"]:
                try:  # отменяем автосписание Stars
                    await self.bot.edit_user_star_subscription(
                        user_id=uid, telegram_payment_charge_id=u["charge_id"],
                        is_canceled=True)
                except Exception as e:
                    log.warning("Не удалось отменить подписку %s: %s", uid, e)
            self.db.set_status(uid, "rejected")
            self.db.delete_user_data(uid)
            if u is not None and u["paid_until"]:
                self.db.set_paid(uid, 0, None)  # доступ заканчивается сразу
            await self.safe_send(uid, T["revoked"] if was_approved else T["rejected_user"])
            done = T["admin_done"]["revoked" if was_approved else "rejected"]
        try:
            await cb.message.edit_text(f"{cb.message.html_text}\n\n<b>{done}</b>")
        except Exception:
            pass
        await cb.answer(done)

    # ---------- панель админа и обновление ----------

    @staticmethod
    async def run_cmd(*args, timeout: float = 30) -> tuple:
        """Запустить команду, вернуть (код, вывод)."""
        try:
            proc = await asyncio.create_subprocess_exec(
                *args, cwd=APP_DIR, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT)
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
            return proc.returncode, out.decode(errors="replace").strip()
        except Exception as e:
            return -1, str(e)

    async def version(self) -> str:
        code, out = await self.run_cmd("git", "log", "-1", "--format=%h · %cd",
                                       "--date=format:%d.%m.%Y %H:%M")
        return out if code == 0 and out else "—"

    async def send_admin_panel(self, chat_id: int):
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=T["btn_users"], callback_data="adm:panel_users:0"),
            InlineKeyboardButton(text=T["btn_update"], callback_data="adm:update:0"),
        ]])
        await self.safe_send(chat_id, T["admin_panel"].format(
            version=html.escape(await self.version())), reply_markup=kb)

    async def on_admin_cmd(self, m: Message):
        if m.from_user.id != ADMIN_ID:
            await m.answer(T["not_admin"])
            return
        await self.send_admin_panel(m.chat.id)

    async def on_update_cmd(self, m: Message):
        if m.from_user.id != ADMIN_ID:
            await m.answer(T["not_admin"])
            return
        await self.run_update(m.answer)

    async def run_update(self, reply):
        """Запускает update.sh через отдельную systemd-службу, чтобы перезапуск
        бота не оборвал само обновление. Если обновление было — бот перезапустится
        и сообщит о нём (announce_update); иначе ответим, что обновлений нет."""
        if not os.path.isdir(os.path.join(APP_DIR, ".git")):
            await reply(T["update_no_git"])
            return
        _, state = await self.run_cmd("systemctl", "is-active", UPDATE_UNIT)
        if state in ("activating", "active"):
            await reply(T["update_busy"])
            return
        await reply(T["update_checking"])
        code, out = await self.run_cmd("sudo", "-n", "systemctl", "start", "--no-block",
                                       UPDATE_UNIT)
        if code != 0:
            await reply(T["update_failed"].format(err=html.escape(out[-800:])))
            return
        state = "activating"
        for _ in range(90):  # до 3 минут
            await asyncio.sleep(2)
            _, state = await self.run_cmd("systemctl", "is-active", UPDATE_UNIT)
            if state not in ("activating", "active"):
                break
        # Если обновление установилось, сюда мы уже не дойдём: бот перезапущен.
        if state == "failed":
            _, log_tail = await self.run_cmd("sudo", "-n", "journalctl", "-u", UPDATE_UNIT,
                                             "-n", "8", "--no-pager", "-o", "cat")
            await reply(T["update_failed"].format(err=html.escape(log_tail[-800:])))
        else:
            await reply(T["update_none"].format(version=html.escape(await self.version())))

    async def on_users_cmd(self, m: Message):
        if m.from_user.id != ADMIN_ID:
            await m.answer(T["not_admin"])
            return
        await self.send_users_list(m.answer)

    async def send_users_list(self, answer):
        users = self.db.users()
        if not users:
            await answer(T["admin_users_empty"])
            return
        await answer(T["admin_users_title"].format(n=len(users)))
        for u in users:
            status = T["status"][u["status"]]
            if PRICE_STARS and u["status"] == "approved":
                until = self.shown_until(u)
                status += " · " + (T["until"].format(date=fmt_time(until)) if until
                                   else "—")
            await answer(
                T["admin_user"].format(user=self.user_label(u["user_id"], u["name"], u["username"]),
                                       id=u["user_id"], status=status),
                reply_markup=self.admin_keyboard(u["user_id"], u["status"]),
            )
            await asyncio.sleep(0.05)

    async def on_start(self, m: Message):
        text = T["start"].format(bot=self.username)
        if m.from_user.id == ADMIN_ID:
            text += T["admin_hint"]
        await m.answer(text)
        if not self.allowed(m.from_user.id):
            await self.request_access(m.from_user, m.chat.id)

    async def resend_media(self, chat_id: int, kind: str, file_id: str, caption: str):
        method, has_caption = MEDIA[kind]
        kwargs = {"caption": caption} if has_caption else {}
        try:
            await getattr(self.bot, method)(chat_id, file_id, **kwargs)
        except Exception as e:
            log.warning("Не удалось переслать %s: %s", kind, e)

    # ---------- обработчики ----------

    async def on_connection(self, bc: BusinessConnection):
        self.db.save_connection(bc)
        if not bc.is_enabled:
            await self.safe_send(bc.user_chat_id, T["disabled"])
        elif self.allowed(bc.user.id):
            await self.safe_send(bc.user_chat_id, T["connected"])
        else:
            await self.request_access(bc.user, bc.user_chat_id)

    async def on_message(self, m: Message):
        if await self.allowed_conn(m.business_connection_id) is None:
            return
        kind, file_id = extract_media(m)
        self.db.save_message({
            "conn_id": m.business_connection_id,
            "chat_id": m.chat.id,
            "msg_id": m.message_id,
            "from_id": m.from_user.id if m.from_user else None,
            "from_name": name_of(m.from_user),
            "chat_name": m.chat.full_name or str(m.chat.id),
            "date": int(m.date.timestamp()),
            "text": m.text or m.caption or "",
            "media_type": kind,
            "file_id": file_id,
        })

    async def on_edit(self, m: Message):
        conn = await self.allowed_conn(m.business_connection_id)
        if conn is None:
            return
        old = self.db.get(m.business_connection_id, m.chat.id, m.message_id)
        new_text = m.text or m.caption or ""
        if old is None:
            await self.on_message(m)
            return
        if (old["text"] or "") == new_text:
            return
        self.db.update_text(m.business_connection_id, m.chat.id, m.message_id, new_text)
        if old["from_id"] == conn["owner_id"] and not NOTIFY_OWN:
            return
        ed = m.edit_date  # в aiogram это unix-время (int), на всякий случай поддержим и datetime
        edited_ts = (int(ed.timestamp()) if hasattr(ed, "timestamp") else int(ed)) if ed \
            else int(time.time())
        await self.bot.send_message(
            conn["chat_id"],
            f"📭 {link(old['from_id'], old['from_name'])} {T['edited']}:\n\n"
            f"<b>{T['old']}:</b>\n{quote(old['text'])}\n"
            f"<b>{T['new']}:</b>\n{quote(new_text)}\n"
            f"{T['sent_at'].format(date=fmt_time(old['date']))}\n"
            f"{T['edited_at'].format(date=fmt_time(edited_ts))}"
            f"{self.signature}",
        )

    async def on_delete(self, ev: BusinessMessagesDeleted):
        # Копим id за несколько секунд: удаление чата приходит пачками.
        key = (ev.business_connection_id, ev.chat.id)
        first = key not in self.pending
        if first:
            # Telegram не сообщает время удаления — берём момент, когда узнали о нём
            self.pending_time[key] = int(time.time())
        self.pending.setdefault(key, set()).update(ev.message_ids)
        if first:
            await asyncio.sleep(DELETE_WAIT_SEC)
            await self.flush_deleted(key)

    async def flush_deleted(self, key):
        conn_id, chat_id = key
        ids = self.pending.pop(key, set())
        deleted_ts = self.pending_time.pop(key, int(time.time()))
        conn = await self.allowed_conn(conn_id)
        if conn is None:
            return
        rows = []
        for mid in sorted(ids):
            row = self.db.get(conn_id, chat_id, mid)
            if row is None or row["deleted"]:
                continue
            self.db.mark_deleted(conn_id, chat_id, mid)
            rows.append(row)
        if not rows:
            return
        owner = conn["owner_id"]
        theirs = [r for r in rows if r["from_id"] != owner]

        if len(rows) >= BULK_THRESHOLD:
            await self.send_bulk(conn, chat_id, rows, theirs, deleted_ts)
            return

        # Telegram не говорит, кто удалил. Считаем: если сообщение было
        # от собеседника — удалил собеседник (как и у похожих ботов).
        for row in rows if NOTIFY_OWN else theirs:
            media = f"📎 [{T['media'][row['media_type']]}]\n" if row["media_type"] else ""
            await self.bot.send_message(
                conn["chat_id"],
                f"🗑 {link(row['from_id'], row['from_name'])} {T['deleted']}:\n\n"
                f"{media}{quote(row['text'])}\n"
                f"{T['sent_at'].format(date=fmt_time(row['date']))}\n"
                f"{T['deleted_at'].format(date=fmt_time(deleted_ts))}"
                f"{self.signature}",
            )
            if row["file_id"]:
                await self.resend_media(conn["chat_id"], row["media_type"], row["file_id"],
                                        T["attachment"])
            await asyncio.sleep(0.05)  # не упираемся в лимиты Telegram

    async def send_bulk(self, conn, chat_id, rows, theirs, deleted_ts: int):
        """Удалено много сразу (например, весь чат): сводка + файл переписки."""
        name = rows[0]["chat_name"] or str(chat_id)
        owner = conn["owner_id"]
        lines = [T["history_title"].format(name=name),
                 T["deleted_at"].format(date=fmt_time(deleted_ts)), ""]
        for r in rows:
            author = T["you"] if r["from_id"] == owner else (r["from_name"] or name)
            media = f"[{T['media'][r['media_type']]}] " if r["media_type"] else ""
            lines.append(f"[{fmt_time(r['date'])}] {author}: {media}{r['text'] or ''}")
        data = "\n".join(lines).encode("utf-8")

        text = T["chat_deleted"].format(
            name=link(chat_id, name), n=len(rows), k=len(theirs), m=len(rows) - len(theirs)
        )
        text += "\n\n" + T["deleted_at"].format(date=fmt_time(deleted_ts))
        await self.bot.send_message(conn["chat_id"], text + self.signature)
        await self.bot.send_document(
            conn["chat_id"],
            BufferedInputFile(data, filename=f"{T['file_name']}_{chat_id}.txt"),
        )
        media_rows = [r for r in rows if r["file_id"]][:BULK_MEDIA_LIMIT]
        for r in media_rows:
            await self.resend_media(conn["chat_id"], r["media_type"], r["file_id"],
                                    f"📎 {fmt_time(r['date'])}")
            await asyncio.sleep(0.1)

    async def announce_update(self):
        """update.sh оставляет заметку об обновлении — сообщаем админу после рестарта."""
        path = os.path.join(DATA_DIR, "update_note.txt")
        if not (ADMIN_ID and os.path.exists(path)):
            return
        try:
            note = open(path, encoding="utf-8").read().strip()[:1500]
            os.remove(path)
            await self.safe_send(ADMIN_ID, T["updated"].format(note=html.escape(note)))
        except Exception as e:
            log.warning("Не удалось прочитать заметку об обновлении: %s", e)

    async def purge_loop(self):
        while RETENTION_DAYS > 0:
            self.db.purge(int(time.time()) - RETENTION_DAYS * 86400)
            await asyncio.sleep(6 * 3600)


async def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    username = (await bot.me()).username
    app = BusinessAntiDelete(bot, DB(os.path.join(DATA_DIR, "business.db")), username)
    dp = Dispatcher()

    dp.message.register(app.on_start, CommandStart())
    dp.message.register(app.on_users_cmd, Command("users"))
    dp.message.register(app.on_status, Command("status"))
    dp.message.register(app.on_give_cmd, Command("give"))
    dp.message.register(app.on_admin_cmd, Command("admin"))
    dp.message.register(app.on_update_cmd, Command("update"))
    if ADMIN_ID:
        dp.message.register(app.on_days_text, F.from_user.id == ADMIN_ID,
                            F.text.regexp(r"^\d{1,4}$"))
    dp.message.register(app.on_paysupport, Command("paysupport"))
    dp.message.register(app.on_paid, F.successful_payment)
    dp.pre_checkout_query.register(app.on_pre_checkout)
    dp.callback_query.register(app.on_admin_button, F.data.startswith("adm:"))
    dp.business_connection.register(app.on_connection)
    dp.business_message.register(app.on_message)
    dp.edited_business_message.register(app.on_edit)
    dp.deleted_business_messages.register(app.on_delete)

    asyncio.create_task(app.purge_loop())
    asyncio.create_task(app.expiry_loop())
    asyncio.create_task(app.announce_update())
    try:
        from aiogram.types import BotCommand
        await bot.set_my_commands([BotCommand(command=c, description=T[f"cmd_{c}"])
                                   for c in ("start", "status", "paysupport")])
        if ADMIN_ID:  # у админа в меню свои команды
            from aiogram.types import BotCommandScopeChat
            await bot.set_my_commands(
                [BotCommand(command=c, description=T[f"cmd_{c}"])
                 for c in ("admin", "users", "update", "give", "status")],
                scope=BotCommandScopeChat(chat_id=ADMIN_ID))
    except Exception as e:
        log.warning("Не удалось установить меню команд: %s", e)
    if ADMIN_ID == 0:
        log.warning("ADMIN_ID не задан — бот открыт для всех! Впишите ADMIN_ID в .env")
    log.info("Бот запущен")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
