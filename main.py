import asyncio
import logging
import os
from aiogram import Bot, Dispatcher, Router
from aiogram.types import Message
from aiogram.filters import Command
import sqlite3

# === Настройка ===
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise ValueError("Токен бота не задан! Укажите BOT_TOKEN в переменных окружения.")

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
router = Router()

# === База данных (в памяти или файл) ===
DB_PATH = "/var/data/repost_bot.db" if os.path.exists("/var/data") else "repost_bot.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id INTEGER PRIMARY KEY,
            target_chat TEXT NOT NULL,
            sources TEXT NOT NULL  -- через запятую
        )
    ''')
    conn.commit()
    conn.close()

def save_settings(user_id, target_chat, sources):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('''
        INSERT OR REPLACE INTO user_settings (user_id, target_chat, sources)
        VALUES (?, ?, ?)
    ''', (user_id, target_chat, sources))
    conn.commit()
    conn.close()

def get_settings(user_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('SELECT target_chat, sources FROM user_settings WHERE user_id = ?', (user_id,))
    row = cur.fetchone()
    conn.close()
    return row  # (target, sources) или None

# === Команды ===
@router.message(Command("start"))
async def start(message: Message):
    await message.answer(
        "👋 Привет! Я бот-репостер.\n\n"
        "1. Отправь список каналов для отслеживания:\n"
        "   <code>/sources @channel1, @channel2</code>\n\n"
        "2. Укажи свой канал для репостов:\n"
        "   <code>/target @my_digest</code>\n\n"
        "После этого я начну пересылать посты!",
        parse_mode="HTML"
    )

@router.message(Command("sources"))
async def set_sources(message: Message):
    text = message.text.replace("/sources", "").strip()
    if not text:
        await message.answer("Укажи каналы через запятую: /sources @news, @crypto")
        return
    save_settings(message.from_user.id, "", text)
    await message.answer(f"✅ Отслеживаю: {text}")

@router.message(Command("target"))
async def set_target(message: Message):
    text = message.text.replace("/target", "").strip()
    if not text:
        await message.answer("Укажи свой канал: /target @my_news")
        return
    # Проверка: может ли бот писать туда?
    try:
        await bot.send_message(text, "✅ Бот подключён к репостеру. Это тест — можно удалить.")
    except Exception as e:
        await message.answer(f"❌ Ошибка: не могу писать в {text}. Добавьте меня как админа!")
        return
    # Сохраняем
    settings = get_settings(message.from_user.id)
    sources = settings[1] if settings else ""
    save_settings(message.from_user.id, text, sources)
    await message.answer(f"✅ Репосты будут в: {text}")

# === Репост новых постов ===
@router.channel_post()
async def repost_handler(message):
    # Получаем всех пользователей
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT target_chat, sources FROM user_settings")
    for target_chat, sources_str in cur.fetchall():
        sources = [s.strip() for s in sources_str.split(",")]
        chat_username = getattr(message.chat, 'username', None)
        chat_id_str = str(message.chat.id)

        # Проверяем совпадение
        match = False
        for src in sources:
            if src.startswith("@"):
                if chat_username and src[1:].lower() == chat_username.lower():
                    match = True
                    break
            else:
                if src == chat_id_str:
                    match = True
                    break

        if match and target_chat:
            try:
                await bot.forward_message(
                    chat_id=target_chat,
                    from_chat_id=message.chat.id,
                    message_id=message.message_id
                )
            except Exception as e:
                logging.error(f"Не удалось отправить в {target_chat}: {e}")
    conn.close()

# === Запуск ===
async def main():
    init_db()
    dp.include_router(router)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())