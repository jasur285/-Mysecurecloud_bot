
import os
import logging
import aiosqlite

from datetime import datetime
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ContextTypes, filters
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
OWNER_ID = int(os.environ["OWNER_ID"])
PASSWORD = os.environ["CLOUD_PASSWORD"]
DB = os.getenv("DB_PATH", "cloud.db")

AUTH = set()
WAITING_CHANNEL = set()

logging.basicConfig(level=logging.INFO)


async def init_db():
    async with aiosqlite.connect(DB) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id INTEGER,
                title TEXT,
                kind TEXT,
                folder TEXT,
                created_at TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS folders (
                name TEXT PRIMARY KEY
            )
        """)
        await db.execute(
            "INSERT OR IGNORE INTO folders(name) VALUES('Inbox')"
        )
        await db.execute("""
            INSERT OR IGNORE INTO settings(key,value)
            VALUES('active_folder','Inbox')
        """)
        await db.commit()


async def get_setting(key):
    async with aiosqlite.connect(DB) as db:
        async with db.execute(
            "SELECT value FROM settings WHERE key=?", (key,)
        ) as cursor:
            row = await cursor.fetchone()
            return row[0] if row else None


async def set_setting(key, value):
    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
            (key, str(value))
        )
        await db.commit()


def owner(update):
    return (
        update.effective_user
        and update.effective_user.id == OWNER_ID
    )


def allowed(update):
    return owner(update) and update.effective_user.id in AUTH


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not owner(update):
        return
    if update.effective_user.id in AUTH:
        await update.message.reply_text(
            "☁️ My Secure Cloud tayyor!\n/help — buyruqlar"
        )
    else:
        await update.message.reply_text(
            "🔐 Cloud parolingizni yuboring:"
        )


async def help_command(update, context):
    if not allowed(update):
        return
    await update.message.reply_text(
        "☁️ MY SECURE CLOUD\n\n"
        "/folder Nomi — yangi papka yaratish\n"
        "/folders — papkalar ro'yxati\n"
        "/use Nomi — papkani tanlash\n"
        "/search so'z — fayl qidirish\n"
        "/list — oxirgi fayllar\n"
        "/get ID — faylni olish\n"
        "/setchannel — saqlash kanalini ulash\n"
        "/logout — tizimdan chiqish\n\n"
        "Fayl yoki matn yuboring — avtomatik saqlanadi."
    )


async def set_channel(update, context):
    if not allowed(update):
        return
    WAITING_CHANNEL.add(update.effective_user.id)
    await update.message.reply_text(
        "📢 Endi My Secure Cloud kanalingizdagi "
        "biror xabarni menga Forward qiling."
    )


async def folder(update, context):
    if not allowed(update):
        return
    name = " ".join(context.args).strip()
    if not name:
        await update.message.reply_text(
            "Misol: /folder Rasmlar"
        )
        return

    async with aiosqlite.connect(DB) as db:
        await db.execute(
            "INSERT OR IGNORE INTO folders(name) VALUES(?)",
            (name,)
        )
        await db.execute(
            "UPDATE settings SET value=? WHERE key='active_folder'",
            (name,)
        )
        await db.commit()

    await update.message.reply_text(
        f"📁 {name} papkasi tanlandi."
    )


async def folders(update, context):
    if not allowed(update):
        return
    async with aiosqlite.connect(DB) as db:
        async with db.execute(
            "SELECT name FROM folders ORDER BY name"
        ) as cursor:
            rows = await cursor.fetchall()

    await update.message.reply_text(
        "📁 Papkalar:\n" +
        "\n".join("• " + r[0] for r in rows)
    )


async def use_folder(update, context):
    if not allowed(update):
        return
    name = " ".join(context.args).strip()
    async with aiosqlite.connect(DB) as db:
        async with db.execute(
            "SELECT name FROM folders WHERE name=?", (name,)
        ) as cursor:
            row = await cursor.fetchone()

    if not row:
        await update.message.reply_text(
            "Bunday papka yo'q. /folders ni tekshiring."
        )
        return

    await set_setting("active_folder", name)
    await update.message.reply_text(
        f"📂 Faol papka: {name}"
    )


async def search(update, context):
    if not allowed(update):
        return
    query = " ".join(context.args).strip()
    if not query:
        await update.message.reply_text(
            "Misol: /search passport"
        )
        return

    async with aiosqlite.connect(DB) as db:
        async with db.execute(
            """SELECT id,title,folder FROM files
               WHERE title LIKE ? ORDER BY id DESC LIMIT 20""",
            (f"%{query}%",)
        ) as cursor:
            rows = await cursor.fetchall()

    if not rows:
        await update.message.reply_text("🔎 Hech narsa topilmadi.")
        return

    result = ["🔎 Qidiruv natijalari:"]
    for item_id, title, folder_name in rows:
        result.append(
            f"#{item_id} | {title} | 📁 {folder_name}"
        )
    await update.message.reply_text("\n".join(result))


async def list_files(update, context):
    if not allowed(update):
        return
    async with aiosqlite.connect(DB) as db:
        async with db.execute(
            """SELECT id,title,folder FROM files
               ORDER BY id DESC LIMIT 20"""
        ) as cursor:
            rows = await cursor.fetchall()

    if not rows:
        await update.message.reply_text("Hozircha fayllar yo'q.")
        return

    result = ["☁️ Oxirgi fayllar:"]
    for item_id, title, folder_name in rows:
        result.append(
            f"#{item_id} | {title} | 📁 {folder_name}"
        )
    await update.message.reply_text("\n".join(result))


async def get_file(update, context):
    if not allowed(update):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Misol: /get 12")
        return

    async with aiosqlite.connect(DB) as db:
        async with db.execute(
            "SELECT message_id FROM files WHERE id=?",
            (int(context.args[0]),)
        ) as cursor:
            row = await cursor.fetchone()

    channel_id = await get_setting("channel_id")
    if not row or not channel_id:
        await update.message.reply_text("Fayl topilmadi.")
        return

    await context.bot.copy_message(
        chat_id=update.effective_chat.id,
        from_chat_id=int(channel_id),
        message_id=row[0]
    )


async def logout(update, context):
    if owner(update):
        AUTH.discard(update.effective_user.id)
        await update.message.reply_text("🔒 Tizimdan chiqdingiz.")


async def handle_message(update, context):
    if not owner(update):
        return

    user_id = update.effective_user.id
    message = update.message

    if user_id not in AUTH:
        if message.text and message.text == PASSWORD:
            AUTH.add(user_id)
            await message.reply_text(
                "✅ Parol to'g'ri!\n"
                "☁️ My Secure Cloud ishga tushdi.\n"
                "/help — buyruqlar"
            )
        else:
            await message.reply_text("❌ Parol noto'g'ri.")
        return

    if user_id in WAITING_CHANNEL:
        origin = message.forward_origin
        channel = getattr(origin, "chat", None) if origin else None
        if channel and channel.type == "channel":
            await set_setting("channel_id", channel.id)
            WAITING_CHANNEL.discard(user_id)
            await message.reply_text(
                f"✅ Kanal ulandi: {channel.title}"
            )
        else:
            await message.reply_text(
                "Iltimos, shaxsiy kanalingizdan xabar Forward qiling."
            )
        return

    channel_id = await get_setting("channel_id")
    if not channel_id:
        await message.reply_text(
            "Avval saqlash kanalini ulang: /setchannel"
        )
        return

    folder_name = await get_setting("active_folder") or "Inbox"

    if message.document:
        title = message.document.file_name or "Document"
        kind = "Document"
    elif message.photo:
        title, kind = "Photo", "Photo"
    elif message.video:
        title = message.video.file_name or "Video"
        kind = "Video"
    elif message.audio:
        title = message.audio.file_name or "Audio"
        kind = "Audio"
    elif message.voice:
        title, kind = "Voice message", "Voice"
    elif message.animation:
        title, kind = "GIF", "Animation"
    elif message.sticker:
        title, kind = "Sticker", "Sticker"
    elif message.text:
        title, kind = message.text[:200], "Text"
    else:
        title, kind = "Other media", "Other"

    if message.caption:
        title = message.caption[:200]

    try:
        copied = await context.bot.copy_message(
            chat_id=int(channel_id),
            from_chat_id=update.effective_chat.id,
            message_id=message.message_id
        )
    except Exception:
        logging.exception("Save failed")
        await message.reply_text(
            "❌ Saqlash amalga oshmadi. Kanal huquqlarini tekshiring."
        )
        return

    async with aiosqlite.connect(DB) as db:
        await db.execute(
            """INSERT INTO files
               (message_id,title,kind,folder,created_at)
               VALUES(?,?,?,?,?)""",
            (
                copied.message_id,
                title,
                kind,
                folder_name,
                datetime.now().isoformat(timespec="seconds")
            )
        )
        await db.commit()

        async with db.execute(
            "SELECT last_insert_rowid()"
        ) as cursor:
            row = await cursor.fetchone()

    await message.reply_text(
        f"✅ Saqlandi!\n"
        f"🆔 ID: {row[0]}\n"
        f"📁 Papka: {folder_name}\n"
        f"📦 Turi: {kind}"
    )


async def post_init(app):
    await init_db()


def main():
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("setchannel", set_channel))
    app.add_handler(CommandHandler("folder", folder))
    app.add_handler(CommandHandler("folders", folders))
    app.add_handler(CommandHandler("use", use_folder))
    app.add_handler(CommandHandler("search", search))
    app.add_handler(CommandHandler("list", list_files))
    app.add_handler(CommandHandler("get", get_file))
    app.add_handler(CommandHandler("logout", logout))
    app.add_handler(
        MessageHandler(
            filters.ALL & ~filters.COMMAND,
            handle_message
        )
    )

    app.run_polling()


if __name__ == "__main__":
    main()
