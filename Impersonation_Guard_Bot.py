# © VEGA — Intellectual Property Rights

# Respect for Copyright and Content Protection

# In this project, we are committed to respecting community laws, protecting intellectual property rights, and appreciating the efforts of all creators and content owners.

# "All rights are reserved to their original owners, and this project does not constitute a waiver of any intellectual property rights belonging to other parties.

# © VEGA — All rights related to this project are reserved to their owners."

# Supporting Creators is a Responsibility

# - Creativity is the fruit of effort that deserves appreciation and respect.
# - Protecting copyright contributes to building a more just digital community.
# - Usage licenses and redistribution terms must be respected.
# - We reject unauthorized use of any content protected by copyright.

# Responsible Use Pledge

# By using this project, you pledge to respect intellectual property rights and not to copy or redistribute any protected content without obtaining the necessary permission or license.

# Be a partner in protecting creativity, and do not be a cause of rights violations.

# © VEGA | By: @TopVeGa All Rights Reserved



import os
import re
import html
import sqlite3
import logging
import asyncio
import hashlib
from difflib import SequenceMatcher
from datetime import datetime

from dotenv import load_dotenv
from pyrogram import Client, filters
from pyrogram.enums import ChatMemberStatus, ParseMode, ChatType
from pyrogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ChatMemberUpdated,
    ChatPermissions
)

load_dotenv()

API_ID = int(os.getenv("API_ID", "............."))
API_HASH = os.getenv("API_HASH", "................")
BOT_TOKEN = os.getenv("BOT_TOKEN", "...................")
DEFAULT_THRESHOLD = int(os.getenv("SIMILARITY_THRESHOLD", "60"))
DB_PATH = os.getenv("DATABASE_PATH", "data.sqlite3")

OWNER_ID = [481322119]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)
logger = logging.getLogger("ImpersonationGuard")
LOGGER = logger
logging.getLogger("pyrogram.session.session").setLevel(logging.WARNING)

app = Client(
    "impersonation_guard",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN
)

user_states = {}
group_members_cache = {}
loading_chats = set()

restrict_user = {}
mute_user = {}
ban_user_list = {}
banned_users_bot = set()

contact_settings = {"enabled": False}

def _add(db, chat_id, user_id):
    if chat_id not in db: db[chat_id] = []
    if user_id not in db[chat_id]: db[chat_id].append(user_id)

def _remove(db, chat_id, user_id):
    if chat_id in db and user_id in db[chat_id]: db[chat_id].remove(user_id)

def _has(db, chat_id, user_id):
    return chat_id in db and user_id in db[chat_id]

def _get_list(db, chat_id):
    return db.get(chat_id, [])

def _clear(db, chat_id):
    if chat_id in db: db[chat_id] = []

def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db

def initialize_database():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS originals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                first_name TEXT NOT NULL,
                last_name TEXT DEFAULT '',
                username TEXT DEFAULT '',
                bio TEXT DEFAULT '',
                photo_hash TEXT DEFAULT '',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(owner_id, user_id)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                owner_id INTEGER PRIMARY KEY,
                threshold INTEGER NOT NULL DEFAULT 60
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                suspected_id INTEGER NOT NULL,
                original_id INTEGER NOT NULL,
                score INTEGER NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS bot_chats (
                chat_id INTEGER PRIMARY KEY,
                chat_title TEXT DEFAULT ''
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS backup_users (
                user_id INTEGER PRIMARY KEY
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS bot_bans (
                user_id INTEGER PRIMARY KEY
            )
        """)

def add_bot_chat(chat_id, title=""):
    with connect() as db:
        db.execute("INSERT OR IGNORE INTO bot_chats (chat_id, chat_title) VALUES (?, ?)", (chat_id, title))

def get_bot_chats():
    with connect() as db:
        return db.execute("SELECT chat_id, chat_title FROM bot_chats").fetchall()

def get_threshold(owner_id):
    with connect() as db:
        row = db.execute("SELECT threshold FROM settings WHERE owner_id = ?", (owner_id,)).fetchone()
    return row["threshold"] if row else DEFAULT_THRESHOLD

def get_originals(owner_id):
    with connect() as db:
        return db.execute("SELECT * FROM originals WHERE owner_id = ?", (owner_id,)).fetchall()

def get_all_originals():
    with connect() as db:
        return db.execute("SELECT * FROM originals").fetchall()

def clean(value):
    value = (value or "").casefold()
    value = re.sub(r"[\W_]+", "", value, flags=re.UNICODE)
    return value

def similarity(a, b):
    a, b = clean(a), clean(b)
    if not a or not b: return 0
    return round(SequenceMatcher(None, a, b).ratio() * 100)

def display_name(user):
    return " ".join(part for part in [user.first_name, user.last_name] if part).strip()

def user_link(user_id, name):
    safe_name = html.escape(name or "مستخدم")
    return f'<a href="tg://user?id={user_id}">{safe_name}</a>'

async def get_photo_hash(user_id):
    try:
        photos = await app.get_profile_photos(user_id, limit=1)
        if photos: return hashlib.md5(photos[0].file_id.encode()).hexdigest()
    except Exception: pass
    return ""

async def save_original(owner_id, user):
    with connect() as db:
        existing = db.execute("SELECT id FROM originals WHERE owner_id = ? AND user_id = ?", (owner_id, user.id)).fetchone()
        if existing: return False
        photo_hash = await get_photo_hash(user.id)
        db.execute("""
            INSERT INTO originals (owner_id, user_id, first_name, last_name, username, bio, photo_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (owner_id, user.id, user.first_name or "", user.last_name or "", user.username or "", user.bio or "", photo_hash))
    return True

def compare_user(new_user, original, new_bio="", new_photo_hash=""):
    new_name = clean(display_name(new_user))
    old_name = clean(" ".join(part for part in [original["first_name"], original["last_name"]] if part))
    
    if not new_name or not old_name: name_score = 0
    else: name_score = round(SequenceMatcher(None, new_name, old_name).ratio() * 100)
    if new_name in old_name or old_name in new_name: name_score = max(name_score, 85)

    new_username, old_username = new_user.username or "", original["username"] or ""
    username_score = similarity(new_username, old_username)
    bio_score = similarity(new_bio, original["bio"] or "")
    photo_score = 100 if (new_photo_hash and new_photo_hash == original["photo_hash"]) else 0

    if new_username and old_username:
        score = round(name_score * 0.50 + username_score * 0.30 + bio_score * 0.10 + photo_score * 0.10)
    else:
        score = round(name_score * 0.70 + bio_score * 0.20 + photo_score * 0.10)

    if new_username and old_username and clean(new_username) == clean(old_username):
        score = max(score, 95)
    return score, name_score, username_score, bio_score, photo_score

async def send_alerts(owner_id, suspected_user, original, scores, chat_id=None):
    score, name_score, username_score, bio_score, photo_score = scores
    new_name = display_name(suspected_user) or "غير متوفر"
    old_name = " ".join(part for part in [original["first_name"], original["last_name"]] if part) or "غير متوفر"
    new_username = f"@{suspected_user.username}" if suspected_user.username else "غير متوفر"
    old_username = f"@{original['username']}" if original["username"] else "غير متوفر"

    alert_text = (
        "<b>تنبيه: حساب مشتبه بانتحاله شخصية</b>\n\n"
        "<b>الحساب المشتبه به:</b>\n"
        f"الاسم: {user_link(suspected_user.id, new_name)}\n"
        f"المعرف: <code>{html.escape(new_username)}</code>\n"
        f"الايدي: <code>{suspected_user.id}</code>\n\n"
        "━━━━━━━━━━━━━━\n"
        "<b>الحساب الأصلي المسجل:</b>\n"
        f"الاسم: {html.escape(old_name)}\n"
        f"المعرف: <code>{html.escape(old_username)}</code>\n"
        f"الايدي: <code>{original['user_id']}</code>\n\n"
        "━━━━━━━━━━━━━━\n"
        f"<b>نسبة التشابه الكلية: {score}%</b>\n"
        f"<i>الاسم: {name_score}% | المعرف: {username_score}% | البايو: {bio_score}% | الصورة: {photo_score}%</i>\n\n"
        "هذه النسبة مؤشر آلي وليست إثباتاً. يرجى المراجعة يدوياً."
    )

    try: await app.send_message(owner_id, alert_text, parse_mode=ParseMode.HTML)
    except Exception as e: LOGGER.error(f"Failed to send PM to {owner_id}: {e}")

    if chat_id:
        try: await app.send_message(chat_id, alert_text, parse_mode=ParseMode.HTML)
        except Exception as e: LOGGER.error(f"Failed to send alert to chat {chat_id}: {e}")

    with connect() as db:
        db.execute("INSERT INTO alerts (owner_id, chat_id, suspected_id, original_id, score) VALUES (?, ?, ?, ?, ?)", (owner_id, chat_id or 0, suspected_user.id, original["user_id"], score))

def get_sender_user_from_forward(message: Message):
    try:
        if message.forward_origin and hasattr(message.forward_origin, "sender_user"):
            return message.forward_origin.sender_user
    except Exception: pass
    return None

async def is_admin(client, chat_id, user_id):
    try:
        member = await client.get_chat_member(chat_id, user_id)
        return member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR)
    except Exception: return False

def main_menu_keyboard(user_id=None):
    buttons = [
        [InlineKeyboardButton("تسجيل بصمة (حسابي)", callback_data="add_fingerprint")],
        [InlineKeyboardButton("فحص شامل عن منتحلين", callback_data="search_menu")],
        [InlineKeyboardButton("حذف بصمة", callback_data="delete_fingerprint_menu")],
        [InlineKeyboardButton("ضبط حد التشابه", callback_data="menu_threshold")],
    ]
    if user_id in OWNER_ID:
        buttons.append([InlineKeyboardButton("⚙️ إعدادات البوت (المطور)", callback_data="owner_panel")])
    return InlineKeyboardMarkup(buttons)

def owner_panel_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📥 جلب نسخة المستخدمين", callback_data="owner_get_users"),
         InlineKeyboardButton("📤 رفع نسخة المستخدمين", callback_data="owner_upload_users")],
        [InlineKeyboardButton("📢 إذاعة للمستخدمين", callback_data="owner_broadcast_users"),
         InlineKeyboardButton("📨 إذاعة بالتوجيه للمستخدمين", callback_data="owner_fwd_users")],
        [InlineKeyboardButton("📥 جلب نسخة القروبات", callback_data="owner_get_groups"),
         InlineKeyboardButton("📤 رفع نسخة القروبات", callback_data="owner_upload_groups")],
        [InlineKeyboardButton("📢 إذاعة للقروبات", callback_data="owner_broadcast_groups"),
         InlineKeyboardButton("📨 إذاعة بالتوجيه للقروبات", callback_data="owner_fwd_groups")],
        [InlineKeyboardButton("🟢 تفعيل التواصل", callback_data="owner_contact_on"),
         InlineKeyboardButton("🔴 تعطيل التواصل", callback_data="owner_contact_off")],
        [InlineKeyboardButton("🚫 حظر مستخدم", callback_data="owner_ban_user"),
         InlineKeyboardButton("✅ إلغاء حظر مستخدم", callback_data="owner_unban_user")],
        [InlineKeyboardButton("📋 قائمة المحظورين", callback_data="owner_list_bans")],
        [InlineKeyboardButton("➕ إضافة بصمة انتحال", callback_data="owner_add_fp"),
         InlineKeyboardButton("➖ حذف بصمة انتحال", callback_data="owner_del_fp")],
        [InlineKeyboardButton("📜 عرض بصمات الانتحال المسجلة", callback_data="owner_list_fp")],
        [InlineKeyboardButton("🔙 رجوع للقائمة الرئيسية", callback_data="menu_back")],
    ])

def search_menu_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("بحث عن حسابي", callback_data="search_my_account")],
        [InlineKeyboardButton("بحث عن حساب آخر", callback_data="search_other_account")],
        [InlineKeyboardButton("رجوع", callback_data="menu_back")],
    ])

def back_keyboard(user_id=None):
    return InlineKeyboardMarkup([[InlineKeyboardButton("رجوع للقائمة", callback_data="menu_back")]])

def owner_back_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("رجوع للوحة المطور", callback_data="owner_panel")]])

@app.on_message(filters.command("start") & filters.private)
async def start_command(client, message: Message):
    user_id = message.from_user.id
    user_states.pop(user_id, None)
    
    text = (
        "<b>مرحباً بك في بوت مكافحة انتحال الشخصيات</b>\n\n"
        "هذا البوت يقوم بفحص شامل (الاسم، المعرف، البايو، الصورة).\n\n"
        "<b>للبحث في المجموعات، يجب أن يكون البوت مشرفاً فيها.</b>\n\n"
        "اختر من الأزرار\nتم تطويري بواسطه: @TopVeGa:"
    )
    await message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=main_menu_keyboard(user_id))

@app.on_message(filters.private & (filters.text | filters.forwarded) & ~filters.user(OWNER_ID), group=20)
async def handle_user_input(client, message: Message):
    user_id = message.from_user.id
    
    if user_id in banned_users_bot:
        return await message.reply_text("أنت محظور من استخدام هذا البوت.")

    if user_id not in user_states: return

    state = user_states[user_id]
    del user_states[user_id]

    if state == "waiting_fingerprint":
        await process_add_fingerprint(message, user_id)
    elif state == "waiting_search":
        target = None
        forwarded = get_sender_user_from_forward(message)
        if forwarded: target = str(forwarded.id)
        elif message.text: target = message.text.strip()

        if target:
            msg = await message.reply_text("جاري الفحص الشامل... (قد يستغرق وقتاً)")
            await search_for_user_in_all_chats(user_id, target, msg)
        else:
            await message.reply_text("لم يتم التعرف على الآيدي.", reply_markup=back_keyboard(user_id))

@app.on_message(filters.private & filters.user(OWNER_ID) & (filters.text | filters.forwarded), group=19)
async def handle_owner_input(client, message: Message):
    user_id = message.from_user.id

    if user_id not in user_states: return

    state = user_states[user_id]
    del user_states[user_id]

    if state == "owner_waiting_ban":
        target_id = None
        if message.text and message.text.isdigit():
            target_id = int(message.text)
        elif message.forward_origin and hasattr(message.forward_origin, "sender_user"):
            target_id = message.forward_origin.sender_user.id
        
        if target_id:
            banned_users_bot.add(target_id)
            with connect() as db:
                db.execute("INSERT OR IGNORE INTO bot_bans (user_id) VALUES (?)", (target_id,))
            await message.reply_text(f"تم حظر المستخدم <code>{target_id}</code> من استخدام البوت.", parse_mode=ParseMode.HTML, reply_markup=owner_back_keyboard())
        else:
            await message.reply_text("لم يتم التعرف على الآيدي. أرسل الآيدي أو قم بتحويل رسالة.", reply_markup=owner_back_keyboard())
    
    elif state == "owner_waiting_unban":
        target_id = None
        if message.text and message.text.isdigit():
            target_id = int(message.text)
        elif message.forward_origin and hasattr(message.forward_origin, "sender_user"):
            target_id = message.forward_origin.sender_user.id

        if target_id:
            banned_users_bot.discard(target_id)
            with connect() as db:
                db.execute("DELETE FROM bot_bans WHERE user_id = ?", (target_id,))
            await message.reply_text(f"تم إلغاء حظر المستخدم <code>{target_id}</code> من البوت.", parse_mode=ParseMode.HTML, reply_markup=owner_back_keyboard())
        else:
            await message.reply_text("لم يتم التعرف على الآيدي. أرسل الآيدي أو قم بتحويل رسالة.", reply_markup=owner_back_keyboard())
    
    elif state == "owner_waiting_add_fp":
        target_user = None
        if message.forward_origin and hasattr(message.forward_origin, "sender_user"):
            target_user = message.forward_origin.sender_user
        elif message.text:
            text = message.text.strip()
            try:
                if text.startswith("@"): target_user = await app.get_users(text)
                elif text.isdigit(): target_user = await app.get_users(int(text))
            except Exception:
                return await message.reply_text("لم يتم العثور على الحساب.", reply_markup=owner_back_keyboard())
        
        if target_user:
            success = await save_original(user_id, target_user)
            if success:
                await message.reply_text(
                    f"تم إضافة بصمة انتحال جديدة:\nالاسم: {html.escape(display_name(target_user))}\nالآيدي: <code>{target_user.id}</code>",
                    parse_mode=ParseMode.HTML, reply_markup=owner_back_keyboard()
                )
            else:
                await message.reply_text("هذه البصمة مسجلة بالفعل!", reply_markup=owner_back_keyboard())
        else:
            await message.reply_text("لم يتم التعرف على المستخدم.", reply_markup=owner_back_keyboard())

    elif state == "owner_waiting_del_fp":
        target_id = None
        if message.text and message.text.isdigit():
            target_id = int(message.text)
        elif message.forward_origin and hasattr(message.forward_origin, "sender_user"):
            target_id = message.forward_origin.sender_user.id

        if target_id:
            with connect() as db:
                db.execute("DELETE FROM originals WHERE owner_id = ? AND user_id = ?", (user_id, target_id))
            await message.reply_text(f"تم حذف البصمة الخاصة بـ <code>{target_id}</code>.", parse_mode=ParseMode.HTML, reply_markup=owner_back_keyboard())
        else:
            await message.reply_text("لم يتم التعرف على الآيدي.", reply_markup=owner_back_keyboard())

@app.on_callback_query()
async def handle_buttons(client, callback: CallbackQuery):
    data = callback.data
    user_id = callback.from_user.id

    if data == "menu_back":
        user_states.pop(user_id, None)
        await callback.message.edit_text(
            "<b>القائمة الرئيسية</b>\n\nاختر من الأزرار أدناه:",
            parse_mode=ParseMode.HTML,
            reply_markup=main_menu_keyboard(user_id)
        )
        await callback.answer()
    
    elif data == "owner_panel":
        if user_id not in OWNER_ID:
            return await callback.answer("هذا الزر للمطور فقط.", show_alert=True)
        user_states.pop(user_id, None)
        await callback.message.edit_text(
            "<b>⚙️ إعدادات البوت (لوحة المطور)</b>\n\nاختر ما تريد:",
            parse_mode=ParseMode.HTML,
            reply_markup=owner_panel_keyboard()
        )
        await callback.answer()

    elif data.startswith("owner_"):
        if user_id not in OWNER_ID: return await callback.answer("هذا الزر للمطور فقط.", show_alert=True)
        
        if data == "owner_get_users":
            await callback.answer()
            with connect() as db:
                users = db.execute("SELECT user_id FROM backup_users").fetchall()
            if not users: return await callback.message.edit_text("لا يوجد مستخدمين لجلبهم", reply_markup=owner_back_keyboard())
            file_path = "users.txt"
            with open(file_path, "w", encoding="utf-8") as f:
                f.write("\n".join(str(u["user_id"]) for u in users))
            await callback.message.reply_document(document=file_path, caption=f"تم جلب {len(users)} مستخدم")
            try: os.remove(file_path)
            except Exception: pass
        
        elif data == "owner_upload_users":
            user_states[user_id] = "owner_waiting_upload_users"
            try: ask = await app.ask(callback.message.chat.id, "ارسل الملف المراد رفعه الآن:", timeout=300)
            except Exception: return await callback.message.edit_text("تم الغاء العملية", reply_markup=owner_back_keyboard())
            user_states.pop(user_id, None)
            if not ask or not ask.document: return await ask.reply("يجب أن يكون الملف بصيغة نصية (.txt)", reply_markup=owner_back_keyboard())
            file_path = await ask.download()
            added = 0
            try:
                with open(file_path, "r", encoding="utf-8") as file:
                    for line in file:
                        uid = line.strip()
                        if not uid: continue
                        try: uid_int = int(uid)
                        except ValueError: continue
                        with connect() as db: db.execute("INSERT OR IGNORE INTO backup_users (user_id) VALUES (?)", (uid_int,))
                        added += 1
                with connect() as db: total = db.execute("SELECT COUNT(*) as c FROM backup_users").fetchone()["c"]
                await app.send_message(callback.message.chat.id, f"تم رفع نسخة للمستخدمين\nالمضاف: {added}\nالإجمالي: {total}", reply_markup=owner_back_keyboard())
            finally:
                try: os.remove(file_path)
                except Exception: pass
        
        elif data == "owner_broadcast_users":
            try: ask = await app.ask(callback.message.chat.id, "أرسل النص الي تبغى تنشره:", timeout=300)
            except Exception: return await callback.message.edit_text("تم الغاء العملية", reply_markup=owner_back_keyboard())
            text = ask.text
            with connect() as db: users = db.execute("SELECT user_id FROM backup_users").fetchall()
            if not users: return await callback.message.edit_text("لا يوجد مستخدمين للإرسال إليهم", reply_markup=owner_back_keyboard())
            success = fail = 0
            progress = await callback.message.reply("جاري إرسال الاذاعة...")
            for u in users:
                try:
                    await app.send_message(int(u["user_id"]), text)
                    success += 1
                    await asyncio.sleep(0.3)
                except Exception: fail += 1
            await progress.delete()
            await callback.message.reply(f"تم الإرسال لـ {success} مستخدم\nفشل لـ {fail}", reply_markup=owner_back_keyboard())
        
        elif data == "owner_fwd_users":
            try: ask = await app.ask(callback.message.chat.id, "أرسل الرسالة الي تبغى توجيهها:", timeout=300)
            except Exception: return await callback.message.edit_text("تم الغاء العملية", reply_markup=owner_back_keyboard())
            with connect() as db: users = db.execute("SELECT user_id FROM backup_users").fetchall()
            if not users: return await callback.message.edit_text("لا يوجد مستخدمين", reply_markup=owner_back_keyboard())
            success = fail = 0
            progress = await callback.message.reply("جاري إرسال الاذاعة...")
            for u in users:
                try:
                    await ask.forward(int(u["user_id"]))
                    success += 1
                    await asyncio.sleep(0.3)
                except Exception: fail += 1
            await progress.delete()
            await callback.message.reply(f"تم الإرسال لـ {success} مستخدم\nفشل لـ {fail}", reply_markup=owner_back_keyboard())

        elif data == "owner_get_groups":
            await callback.answer()
            groups = get_bot_chats()
            if not groups: return await callback.message.edit_text("لا يوجد جروبات", reply_markup=owner_back_keyboard())
            file_path = "groups_backup.txt"
            with open(file_path, "w", encoding="utf-8") as f: f.write("\n".join(str(c["chat_id"]) for c in groups))
            await callback.message.reply_document(file_path, caption=f"عدد الجروبات: {len(groups)}", reply_markup=owner_back_keyboard())
            try: os.remove(file_path)
            except Exception: pass

        elif data == "owner_upload_groups":
            try: ask = await app.ask(callback.message.chat.id, "ارسل ملف الجروبات:", timeout=300)
            except Exception: return await callback.message.edit_text("تم الغاء العملية", reply_markup=owner_back_keyboard())
            if not ask.document: return await ask.reply("يجب إرسال ملف نصي (.txt)", reply_markup=owner_back_keyboard())
            file_path = await ask.download()
            added = 0
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    for line in f:
                        s = line.strip()
                        if not s: continue
                        try: cid = int(s)
                        except ValueError: continue
                        add_bot_chat(cid); added += 1
                await callback.message.reply(f"تم رفع {added} جروب", reply_markup=owner_back_keyboard())
            finally:
                try: os.remove(file_path)
                except Exception: pass

        elif data == "owner_broadcast_groups":
            try: ask = await app.ask(callback.message.chat.id, "ارسل النص:", timeout=300)
            except Exception: return await callback.message.edit_text("تم الغاء العملية", reply_markup=owner_back_keyboard())
            text = ask.text
            groups = get_bot_chats()
            if not groups: return await callback.message.edit_text("لا يوجد جروبات", reply_markup=owner_back_keyboard())
            sent = fail = 0
            for g in groups:
                try:
                    await app.send_message(int(g["chat_id"]), text)
                    sent += 1
                    await asyncio.sleep(0.3)
                except Exception: fail += 1
            await callback.message.reply(f"نجح: {sent}\nفشل: {fail}", reply_markup=owner_back_keyboard())

        elif data == "owner_fwd_groups":
            try: ask = await app.ask(callback.message.chat.id, "ارسل الرسالة:", timeout=300)
            except Exception: return await callback.message.edit_text("تم الغاء العملية", reply_markup=owner_back_keyboard())
            groups = get_bot_chats()
            if not groups: return await callback.message.edit_text("لا يوجد جروبات", reply_markup=owner_back_keyboard())
            sent = fail = 0
            for g in groups:
                try:
                    await ask.forward(int(g["chat_id"]))
                    sent += 1
                    await asyncio.sleep(0.3)
                except Exception: fail += 1
            await callback.message.reply(f"نجح: {sent}\nفشل: {fail}", reply_markup=owner_back_keyboard())

        elif data == "owner_contact_on":
            contact_settings["enabled"] = True
            await callback.message.edit_text("تم تفعيل التواصل", reply_markup=owner_back_keyboard())
            await callback.answer()
        
        elif data == "owner_contact_off":
            contact_settings["enabled"] = False
            await callback.message.edit_text("تم تعطيل التواصل", reply_markup=owner_back_keyboard())
            await callback.answer()

        elif data == "owner_ban_user":
            user_states[user_id] = "owner_waiting_ban"
            await callback.message.edit_text("أرسل الآيدي أو قم بتحويل رسالة من المستخدم لحظره من البوت:", reply_markup=owner_back_keyboard())
            await callback.answer()

        elif data == "owner_unban_user":
            user_states[user_id] = "owner_waiting_unban"
            await callback.message.edit_text("أرسل الآيدي أو قم بتحويل رسالة من المستخدم لإلغاء حظره:", reply_markup=owner_back_keyboard())
            await callback.answer()

        elif data == "owner_list_bans":
            await callback.answer()
            with connect() as db:
                bans = db.execute("SELECT user_id FROM bot_bans").fetchall()
            if not bans: return await callback.message.edit_text("لا يوجد محظورين من البوت.", reply_markup=owner_back_keyboard())
            txt = "<b>المحظورين من البوت:</b>\n\n"
            for b in bans:
                txt += f"<code>{b['user_id']}</code>\n"
            await callback.message.edit_text(txt, parse_mode=ParseMode.HTML, reply_markup=owner_back_keyboard())

        elif data == "owner_add_fp":
            user_states[user_id] = "owner_waiting_add_fp"
            await callback.message.edit_text("أرسل الآيدي أو اليوزر أو قم بتحويل رسالة من المستخدم لإضافة بصمته كـ (منتحل):", reply_markup=owner_back_keyboard())
            await callback.answer()

        elif data == "owner_del_fp":
            user_states[user_id] = "owner_waiting_del_fp"
            await callback.message.edit_text("أرسل الآيدي أو قم بتحويل رسالة من المستخدم لحذف بصمته (المنتحل):", reply_markup=owner_back_keyboard())
            await callback.answer()

        elif data == "owner_list_fp":
            await callback.answer()
            originals = get_originals(user_id)
            if not originals: return await callback.message.edit_text("لا توجد بصمات مسجلة.", reply_markup=owner_back_keyboard())
            txt = "<b>بصمات الانتحال المسجلة:</b>\n\n"
            for o in originals:
                name = " ".join(p for p in [o["first_name"], o["last_name"]] if p)
                txt += f"{html.escape(name)} | <code>{o['user_id']}</code>\n"
            await callback.message.edit_text(txt, parse_mode=ParseMode.HTML, reply_markup=owner_back_keyboard())

    elif data == "add_fingerprint":
        user_states.pop(user_id, None)
        await callback.answer("جاري التسجيل...")
        try:
            target_user = await app.get_users(user_id)
            success = await save_original(user_id, target_user)
            if success:
                await callback.message.edit_text(
                    "<b>تم تسجيل البصمة بنجاح!</b>\n\n"
                    f"الاسم: {html.escape(display_name(target_user))}\n"
                    f"المعرف: @{html.escape(target_user.username) if target_user.username else 'غير متوفر'}\n"
                    f"الايدي: <code>{target_user.id}</code>",
                    parse_mode=ParseMode.HTML, reply_markup=back_keyboard(user_id)
                )
            else:
                await callback.message.edit_text("<b>لديك بصمة مسجلة بالفعل لهذا الحساب!</b>", parse_mode=ParseMode.HTML, reply_markup=back_keyboard(user_id))
        except Exception as e:
            await callback.message.edit_text(f"حدث خطأ أثناء تسجيل البصمة: {e}", reply_markup=back_keyboard(user_id))

    elif data == "search_menu":
        user_states.pop(user_id, None)
        await callback.message.edit_text("<b>البحث عن منتحلين</b>\n\nهل تريد البحث عن حسابك أم عن حساب آخر؟", parse_mode=ParseMode.HTML, reply_markup=search_menu_keyboard())
        await callback.answer()

    elif data == "search_my_account":
        user_states.pop(user_id, None)
        originals = get_originals(user_id)
        if not originals:
            await callback.message.edit_text("ليس لديك بصمة مسجلة! سجل بصمتك أولاً.", reply_markup=back_keyboard(user_id))
            return await callback.answer()
        await callback.message.edit_text("جاري فحص جميع المجموعات بحثاً عن انتحال لبصمتك...")
        await callback.answer()
        found_any = await search_my_account_in_chats(user_id, originals)
        if not found_any: await callback.message.edit_text("لم يتم العثور على أي منتحلين.", reply_markup=back_keyboard(user_id))
        else: await callback.message.edit_text("تم الانتهاء. تم إرسال التنبيهات.", reply_markup=back_keyboard(user_id))

    elif data == "search_other_account":
        user_states[user_id] = "waiting_search"
        await callback.message.edit_text("<b>البحث عن حساب آخر:</b>\n\nأرسل لي الآن الآيدي أو المعرف (يوزر) للحساب الذي تريد البحث عنه، أو قم بتحويل رسالة منه:", reply_markup=back_keyboard(user_id))
        await callback.answer()

    elif data == "delete_fingerprint_menu":
        user_states.pop(user_id, None)
        originals = get_originals(user_id)
        if not originals:
            await callback.message.edit_text("لا توجد بصمات مسجلة لحذفها.", reply_markup=back_keyboard(user_id))
            return await callback.answer()
        buttons = []
        for item in originals:
            name = " ".join(p for p in [item["first_name"], item["last_name"]] if p)
            buttons.append([InlineKeyboardButton(f"{name} ({item['user_id']})", callback_data=f"del_{item['user_id']}")])
        buttons.append([InlineKeyboardButton("رجوع", callback_data="menu_back")])
        await callback.message.edit_text("<b>اختر البصمة التي تريد حذفها:</b>", parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(buttons))
        await callback.answer()

    elif data.startswith("del_"):
        target_id = int(data.split("_")[1])
        with connect() as db:
            db.execute("DELETE FROM originals WHERE owner_id = ? AND user_id = ?", (user_id, target_id))
        await callback.message.edit_text(f"تم حذف البصمة الخاصة بـ <code>{target_id}</code>.", parse_mode=ParseMode.HTML, reply_markup=back_keyboard(user_id))
        await callback.answer("تم الحذف")

    elif data == "menu_threshold":
        user_states.pop(user_id, None)
        current = get_threshold(user_id)
        buttons = []
        row = []
        for value in [40, 50, 60, 70, 80, 90, 100]:
            label = f"{value}%" if value != current else f"{value}% *"
            row.append(InlineKeyboardButton(label, callback_data=f"th_{value}"))
            if len(row) == 3:
                buttons.append(row)
                row = []
        if row: buttons.append(row)
        buttons.append([InlineKeyboardButton("رجوع", callback_data="menu_back")])
        await callback.message.edit_text(f"<b>حد التشابه الحالي: {current}%</b>\n\nاختر النسبة الجديدة:", parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(buttons))
        await callback.answer()

    elif data.startswith("th_"):
        value = int(data.split("_")[1])
        with connect() as db:
            db.execute("INSERT OR REPLACE INTO settings (owner_id, threshold) VALUES (?, ?)", (user_id, value))
        await callback.message.edit_text(f"تم ضبط حد التنبيه على <b>{value}%</b>.", parse_mode=ParseMode.HTML, reply_markup=back_keyboard(user_id))
        await callback.answer(f"تم التحديث إلى {value}%")

async def process_add_fingerprint(message: Message, owner_id):
    target_user = None
    forwarded = get_sender_user_from_forward(message)
    if forwarded: target_user = forwarded
    elif message.text:
        text = message.text.strip()
        try:
            if text.startswith("@"): target_user = await app.get_users(text)
            elif text.isdigit(): target_user = await app.get_users(int(text))
        except Exception:
            await message.reply_text("لم يتم العثور على الحساب.", reply_markup=back_keyboard(owner_id))
            return
    else:
        await message.reply_text("لم يتم التعرف على المستخدم.", reply_markup=back_keyboard(owner_id))
        return

    if target_user:
        success = await save_original(owner_id, target_user)
        if success:
            await message.reply_text(
                "<b>تم تسجيل البصمة بنجاح!</b>\n\n"
                f"الاسم: {html.escape(display_name(target_user))}\n"
                f"المعرف: @{html.escape(target_user.username) if target_user.username else 'غير متوفر'}\n"
                f"الايدي: <code>{target_user.id}</code>",
                parse_mode=ParseMode.HTML, reply_markup=back_keyboard(owner_id)
            )
        else:
            await message.reply_text("<b>لديك بصمة مسجلة بالفعل لهذا الحساب!</b>", parse_mode=ParseMode.HTML, reply_markup=back_keyboard(owner_id))

async def search_my_account_in_chats(owner_id, originals):
    found_any = False
    chats = get_bot_chats()
    for chat_row in chats:
        chat_id = chat_row["chat_id"]
        try:
            bot_member = await app.get_chat_member(chat_id, "me")
            if bot_member.status not in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR): continue
        except Exception: continue

        logger.info(f"بدء الفحص الفعلي في: {chat_row['chat_title']} ({chat_id})")
        try:
            count = 0
            async for m in app.get_chat_members(chat_id):
                if m.user.is_bot: continue
                count += 1
                if count % 100 == 0: logger.info(f"تم فحص {count} عضو في {chat_row['chat_title']}...")
                
                for orig in originals:
                    if m.user.id == orig["user_id"]: continue
                    new_photo = await get_photo_hash(m.user.id) if orig["photo_hash"] else ""
                    scores = compare_user(m.user, orig, m.user.bio or "", new_photo)
                    if scores[0] >= get_threshold(owner_id):
                        await send_alerts(owner_id, m.user, orig, scores, chat_id)
                        found_any = True
            logger.info(f"انتهى الفحص في {chat_row['chat_title']}. إجمالي: {count}")
        except Exception as e:
            logger.error(f"خطأ في {chat_row['chat_title']}: {e}")
    return found_any

async def search_for_user_in_all_chats(owner_id, target_str, reply_message: Message):
    try:
        if target_str.isdigit(): target_user = await app.get_users(int(target_str))
        else: target_user = await app.get_users("@" + target_str.replace("@", ""))
    except Exception as e:
        await reply_message.edit_text(f"لم يتم العثور على المستخدم: {e}", reply_markup=back_keyboard(owner_id))
        return

    fake_orig = {
        "first_name": target_user.first_name, "last_name": target_user.last_name or "",
        "username": target_user.username or "", "bio": target_user.bio or "",
        "photo_hash": await get_photo_hash(target_user.id), "user_id": target_user.id
    }

    found_any = False
    for chat_row in get_bot_chats():
        chat_id = chat_row["chat_id"]
        try:
            bot_member = await app.get_chat_member(chat_id, "me")
            if bot_member.status not in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR): continue
        except Exception: continue

        try:
            async for m in app.get_chat_members(chat_id):
                if m.user.is_bot or m.user.id == target_user.id: continue
                new_photo = await get_photo_hash(m.user.id) if fake_orig["photo_hash"] else ""
                scores = compare_user(m.user, fake_orig, m.user.bio or "", new_photo)
                if scores[0] >= get_threshold(owner_id):
                    await send_alerts(owner_id, m.user, fake_orig, scores, chat_id)
                    found_any = True
        except Exception as e: logger.error(f"فشل السحب من {chat_id}: {e}")

    if not found_any: await reply_message.edit_text("لم يتم العثور على أي منتحلين.", reply_markup=back_keyboard(owner_id))
    else: await reply_message.edit_text("تم الانتهاء. تم إرسال التنبيهات.", reply_markup=back_keyboard(owner_id))

async def load_all_members(chat_id, chat_title=""):
    if chat_id in loading_chats: return
    loading_chats.add(chat_id)
    members = {}
    try:
        async for m in app.get_chat_members(chat_id):
            if not m.user.is_bot: members[m.user.id] = m.user
        group_members_cache[chat_id] = members
        add_bot_chat(chat_id, chat_title)
    except Exception as e: logger.error(f"فشل تحميل {chat_id}: {e}")
    finally: loading_chats.remove(chat_id)

@app.on_message(filters.new_chat_members, group=10)
async def welcome_new_members(_, message: Message):
    try:
        bot = await app.get_me()
        bot_added = any(m.id == bot.id for m in message.new_chat_members)
        if not bot_added or message.chat.type == ChatType.PRIVATE: return

        add_bot_chat(message.chat.id, message.chat.title or "")
        welcome_text = (
            f"<b>مرحباً بك في {html.escape(message.chat.title)}</b>\n\n"
            "أنا بوت مكافحة انتحال الشخصيات.\n"
            "<b>تأكد من أنني مشرف لأتمكن من العمل.</b>\n\n"
            f"تحكم بي عبر الخاص: @{(await app.get_me()).username}"
        )
        await message.reply_text(welcome_text, parse_mode=ParseMode.HTML)
        asyncio.create_task(load_all_members(message.chat.id, message.chat.title or ""))
    except Exception as e: logger.error(f"Error welcome: {e}")

@app.on_chat_member_updated(group=815)
async def monitor_member_changes(client, update: ChatMemberUpdated):
    new, old, chat_id = update.new_chat_member, update.old_chat_member, update.chat.id
    if update.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP): add_bot_chat(chat_id, update.chat.title or "")
    if new and new.status == ChatMemberStatus.MEMBER and (not old or old.status == ChatMemberStatus.LEFT):
        if chat_id in group_members_cache: group_members_cache[chat_id][new.user.id] = new.user
    elif old and old.status == ChatMemberStatus.MEMBER and (not new or new.status in (ChatMemberStatus.LEFT, ChatMemberStatus.BANNED)):
        if chat_id in group_members_cache: group_members_cache[chat_id].pop(old.user.id, None)

@app.on_message(filters.group, group=70)
async def register_chat(client, message: Message):
    add_bot_chat(message.chat.id, message.chat.title or "")
    if message.chat.id not in group_members_cache and message.chat.id not in loading_chats:
        asyncio.create_task(load_all_members(message.chat.id, message.chat.title or ""))

@app.on_message(filters.group & filters.text & filters.regex(r"^فحص$"))
async def group_scan_command(client, message: Message):
    if not message.from_user: return
    if not await is_admin(client, message.chat.id, message.from_user.id):
        return await message.reply_text("عذراً، هذا الأمر متاح للمشرفين فقط.")

    status_msg = await message.reply_text("جاري فحص جميع أعضاء المجموعة، يرجى الانتظار...")
    all_originals = get_all_originals()
    if not all_originals: return await status_msg.edit_text("لا توجد أي بصمات مسجلة في البوت حتى الآن.")

    chat_id, found_count, scanned_count = message.chat.id, 0, 0
    try:
        async for m in client.get_chat_members(chat_id):
            if m.user.is_bot: continue
            scanned_count += 1
            for orig in all_originals:
                if m.user.id == orig["user_id"]: continue
                new_photo = await get_photo_hash(m.user.id) if orig["photo_hash"] else ""
                scores = compare_user(m.user, orig, m.user.bio or "", new_photo)
                if scores[0] >= get_threshold(orig["owner_id"]):
                    await send_alerts(orig["owner_id"], m.user, orig, scores, chat_id)
                    found_count += 1
                    break
    except Exception as e:
        return await status_msg.edit_text(f"حدث خطأ أثناء الفحص: {e}")

    if found_count > 0:
        await status_msg.edit_text(f"<b>تم الانتهاء من الفحص!</b>\n\nتم فحص <b>{scanned_count}</b> عضو.\nتم اكتشاف <b>{found_count}</b> حساب مشتبه به وإرسال التنبيهات.", parse_mode=ParseMode.HTML)
    else:
        await status_msg.edit_text(f"<b>تم الانتهاء من الفحص!</b>\n\nتم فحص <b>{scanned_count}</b> عضو.\nلم يتم العثور على أي حسابات مشتبه بها في هذه المجموعة.", parse_mode=ParseMode.HTML)

@app.on_message(filters.private & ~filters.command(["start"]) & ~filters.user(OWNER_ID), group=20)
async def twasl(client, msg):
    if msg.from_user.id in banned_users_bot: return
    if msg.from_user.id in OWNER_ID: return
    if not contact_settings.get("enabled", False): return
    try: await msg.forward(OWNER_ID[0])
    except Exception as e: LOGGER.error(f"[twasl] forward: {e}")

@app.on_message(filters.private & filters.user(OWNER_ID), group=21)
async def owner_reply(client, msg):
    if msg.reply_to_message and msg.reply_to_message.forward_from:
        try:
            await msg.copy(msg.reply_to_message.forward_from.id)
            await msg.reply(f"تم الارسال الى {msg.reply_to_message.forward_from.first_name}")
        except Exception as e: await msg.reply(f"خطأ: {e}")

unmute_permissions = ChatPermissions(can_send_messages=True, can_send_media_messages=True, can_send_polls=True, can_change_info=False, can_invite_users=True, can_pin_messages=False)
mute_permission = ChatPermissions(can_send_messages=False, can_send_media_messages=False, can_send_polls=False, can_add_web_page_previews=False, can_change_info=False, can_pin_messages=False, can_invite_users=True)

@app.on_message(filters.command(["تقيد"], "") & filters.group, group=22)
async def restrict_user_cmd(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    if message.reply_to_message and message.reply_to_message.from_user: user = message.reply_to_message.from_user
    else:
        parts = message.text.split() if message.text else []
        if len(parts) < 2: return await message.reply_text("يجب الرد على المستخدم أو ذكر اسمه")
        try: user = await client.get_users(int(parts[1].strip("@")) if parts[1].strip("@").isdigit() else parts[1].strip("@"))
        except Exception: return await message.reply_text("لا يمكن العثور على المستخدم")

    user_id = str(user.id)
    if user.is_bot: return await message.reply_text("مايمديك تقيد البوت يعٍمرٍي!")
    if user.id == message.from_user.id: return await message.reply_text("هييه مايمديك تقيد نفسك يعٍمرٍي!")
    if user.id in OWNER_ID: return await message.reply_text("هييه مايمديك تقيد مطور يعٍمرٍي!")

    try:
        member = await message.chat.get_member(user.id)
        if member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR):
            return await message.reply_text("هييه مايمديك تقيد المالك أو المشرف يعٍمرٍي!!")
    except Exception: return await message.reply_text("يعٍمرٍي ترى مو موجود بالقروب نقيده")

    if _has(restrict_user, message.chat.id, user_id): return await message.reply_text(f"「 {user.mention} 」\nيعٍمرٍي! مقيد منشوي", parse_mode=ParseMode.HTML)

    try: await app.restrict_chat_member(chat_id=message.chat.id, user_id=user.id, permissions=mute_permission)
    except Exception: return await message.reply_text("فشل التقييد، تأكد من صلاحيات البوت.")
    
    _add(restrict_user, message.chat.id, user_id)
    await message.reply_text(f"「 {user.mention} 」\nيعٍمرٍي! قيدته", parse_mode=ParseMode.HTML)

@app.on_message(filters.command(["الغاء تقيد", "الغاء التقيد"], "") & filters.group, group=23)
async def unrestrict_user_cmd(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    if message.reply_to_message and message.reply_to_message.from_user: user = message.reply_to_message.from_user
    else:
        text = message.text
        for cmd in ["الغاء التقيد", "الغاء تقيد"]:
            if text.startswith(cmd): text = text.replace(cmd, "", 1).strip(); break
        if not text: return await message.reply_text("يجب الرد على المستخدم أو ذكر اسمه")
        try: user = await client.get_users(int(text.split()[0].strip("@")) if text.split()[0].strip("@").isdigit() else text.split()[0].strip("@"))
        except Exception: return await message.reply_text("لا يمكن العثور على المستخدم")

    user_id = str(user.id)
    if not _has(restrict_user, message.chat.id, user_id): return await message.reply_text(f"「 {user.mention} 」\nيعٍمرٍي مو مقيّد", parse_mode=ParseMode.HTML)

    try: await app.restrict_chat_member(chat_id=message.chat.id, user_id=user.id, permissions=unmute_permissions)
    except Exception: pass
    
    _remove(restrict_user, message.chat.id, user_id)
    await message.reply_text(f"「 {user.mention} 」\nابشر الغيت تقيدته", parse_mode=ParseMode.HTML)

@app.on_message(filters.command(["المقيدين"], "") & filters.group, group=24)
async def list_restricted(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    lst = _get_list(restrict_user, message.chat.id)
    if not lst: return await message.reply_text("لا يوجد مستخدمين مقيدين حالياً")
    response = "<u>قائمة المقيدين:</u>\n\n"
    for i, uid in enumerate(lst, start=1):
        try: response += f"{i} {(await client.get_users(int(uid))).mention}\n"
        except Exception: response += f"{i} <code>{uid}</code>\n"
    await message.reply_text(response, parse_mode=ParseMode.HTML)

@app.on_message(filters.command(["مسح المقيدين"], "") & filters.group, group=25)
async def clear_restricted(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    lst = _get_list(restrict_user, message.chat.id)
    if not lst: return await message.reply_text("مافيه مقيدين")
    count = failed = 0
    for uid in list(lst):
        try: await app.restrict_chat_member(chat_id=message.chat.id, user_id=int(uid), permissions=unmute_permissions); count += 1
        except Exception: failed += 1
        _remove(restrict_user, message.chat.id, uid)
    await message.reply_text(f"مسحت {count} من المقيدين")
    if failed: await message.reply_text(f"فشل في مسح {failed}\nمن المقيدين")

@app.on_message(filters.command(["كتم"], "") & filters.group, group=26)
async def mute_user_cmd(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    if message.reply_to_message and message.reply_to_message.from_user: user = message.reply_to_message.from_user
    else:
        parts = message.text.split() if message.text else []
        if len(parts) < 2: return await message.reply_text("يجب الرد على المستخدم أو ذكر اسمه")
        try: user = await client.get_users(int(parts[1].strip("@")) if parts[1].strip("@").isdigit() else parts[1].strip("@"))
        except Exception: return await message.reply_text("لا يمكن العثور على المستخدم")

    user_id = str(user.id)
    if user.is_bot: return await message.reply_text("مايمديك تكتم البوت يعٍمرٍي!")
    if user.id == message.from_user.id: return await message.reply_text("هييه مايمديك تكتم نفسك يعٍمرٍي!")
    if user.id in OWNER_ID: return await message.reply_text("هييه مايمديك تكتم مطور يعٍمرٍي!")

    try:
        member = await message.chat.get_member(user.id)
        if member.status == ChatMemberStatus.OWNER: return await message.reply_text("هييه مايمديك تكتم المالك يعٍمرٍي!!")
    except Exception: return await message.reply_text("يعٍمرٍي ترى مو موجود بالقروب نكتمه!")

    if _has(mute_user, message.chat.id, user_id): return await message.reply_text(f"「 {user.mention} 」\nيعٍمرٍي مكتوم قبل", parse_mode=ParseMode.HTML)

    _add(mute_user, message.chat.id, user_id)
    await message.reply_text(f"「 {user.mention} 」\nيعٍمرٍي كتمته", parse_mode=ParseMode.HTML)

@app.on_message(filters.group & ~filters.service, group=50)
async def delete_muted_messages(client: Client, message: Message):
    if not message.from_user: return
    lst = _get_list(mute_user, message.chat.id)
    if not lst or str(message.from_user.id) not in lst: return
    try: await message.delete()
    except Exception: pass

@app.on_message(filters.command(["الغاء الكتم", "الغاء كتم"], "") & filters.group, group=27)
async def unmute_user_cmd(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    if message.reply_to_message and message.reply_to_message.from_user: user = message.reply_to_message.from_user
    else:
        text = message.text
        for cmd in ["الغاء الكتم", "الغاء كتم"]:
            if text.startswith(cmd): text = text.replace(cmd, "", 1).strip(); break
        if not text: return await message.reply_text("يجب الرد على المستخدم أو ذكر اسمه")
        try: user = await client.get_users(int(text.split()[0].strip("@")) if text.split()[0].strip("@").isdigit() else text.split()[0].strip("@"))
        except Exception: return await message.reply_text("لا يمكن العثور على المستخدم")

    user_id = str(user.id)
    if not _has(mute_user, message.chat.id, user_id): return await message.reply_text(f"「 {user.mention} 」\nولك مو مكتوم", parse_mode=ParseMode.HTML)

    _remove(mute_user, message.chat.id, user_id)
    await message.reply_text(f"「 {user.mention} 」\nابشر الغيت كتمه", parse_mode=ParseMode.HTML)

@app.on_message(filters.command(["المكتومين"], "") & filters.group, group=28)
async def list_muted(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    lst = _get_list(mute_user, message.chat.id)
    if not lst: return await message.reply_text("لا يوجد مستخدمين مكتومين حالياً")
    response = f"<u>قائمة المكتومين وعددهم:</u> {len(lst)}\n"
    for i, uid in enumerate(lst, start=1):
        try: response += f"{i} {(await client.get_users(int(uid))).mention}\n"
        except Exception: response += f"{i} <code>{uid}</code>\n"
    await message.reply_text(response, parse_mode=ParseMode.HTML)

@app.on_message(filters.command(["مسح المكتومين"], "") & filters.group, group=29)
async def clear_muted(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    lst = _get_list(mute_user, message.chat.id)
    if not lst: return await message.reply_text("مافيه مكتومين")
    count = len(lst)
    _clear(mute_user, message.chat.id)
    await message.reply_text(f"مسحت {count} من المكتومين")

@app.on_message(filters.command(["حظر"], "") & filters.group, group=30)
async def ban_user_cmd(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    if message.reply_to_message and message.reply_to_message.from_user: user = message.reply_to_message.from_user
    else:
        parts = message.text.split() if message.text else []
        if len(parts) < 2: return await message.reply_text("يجب الرد على المستخدم أو ذكر اسمه")
        try: user = await client.get_users(int(parts[1].strip("@")) if parts[1].strip("@").isdigit() else parts[1].strip("@"))
        except Exception: return await message.reply_text("لا يمكن العثور على المستخدم")

    user_id = str(user.id)
    if user.is_bot: return await message.reply_text("مايمديك تحظر البوت يعٍمرٍي!")
    if user.id == message.from_user.id: return await message.reply_text("هييه مايمديك تحظر نفسك يعٍمرٍي!")
    if user.id in OWNER_ID: return await message.reply_text("هييه مايمديك تحظر مطور يعٍمرٍي!")

    try:
        member = await message.chat.get_member(user.id)
        if member.status in (ChatMemberStatus.OWNER, ChatMemberStatus.ADMINISTRATOR):
            return await message.reply_text("هييه مايمديك تحظر المالك أو المشرف يعٍمرٍي!!")
    except Exception: return await message.reply_text("يعٍمرٍي ترى مو موجود بالقروب نحظره!")

    if _has(ban_user_list, message.chat.id, user_id): return await message.reply_text(f"「 {user.mention} 」\nمحظور من قبل", parse_mode=ParseMode.HTML)

    try: await client.ban_chat_member(chat_id=message.chat.id, user_id=user.id)
    except Exception: return await message.reply_text("فشل الحظر، تأكد من صلاحيات البوت.")

    _add(ban_user_list, message.chat.id, user_id)
    await message.reply_text(f"「 {user.mention} 」\nحظرته", parse_mode=ParseMode.HTML)

@app.on_message(filters.command(["الغاء الحظر", "الغاء حظر"], "") & filters.group, group=31)
async def unban_user_cmd(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    if message.reply_to_message and message.reply_to_message.from_user: user = message.reply_to_message.from_user
    else:
        text = message.text
        for cmd in ["الغاء الحظر", "الغاء حظر"]:
            if text.startswith(cmd): text = text.replace(cmd, "", 1).strip(); break
        if not text: return await message.reply_text("يجب الرد على المستخدم أو ذكر اسمه")
        try: user = await client.get_users(int(text.split()[0].strip("@")) if text.split()[0].strip("@").isdigit() else text.split()[0].strip("@"))
        except Exception: return await message.reply_text("لا يمكن العثور على المستخدم")

    user_id = str(user.id)
    if not _has(ban_user_list, message.chat.id, user_id): return await message.reply_text(f"「 {user.mention} 」\nولك مو محظور", parse_mode=ParseMode.HTML)

    try: await app.unban_chat_member(message.chat.id, user.id)
    except Exception: pass
    
    _remove(ban_user_list, message.chat.id, user_id)
    await message.reply_text(f"「 {user.mention} 」\nابشر الغيت حظره", parse_mode=ParseMode.HTML)

@app.on_message(filters.command(["المحظورين"], "") & filters.group, group=32)
async def list_banned(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    lst = _get_list(ban_user_list, message.chat.id)
    if not lst: return await message.reply_text("لا يوجد مستخدمين محظورين حالياً")
    response = "<u>قائمة المحظورين وعددهم:</u>\n"
    for i, uid in enumerate(lst, start=1):
        try: response += f"{i} {(await client.get_users(int(uid))).mention}\n"
        except Exception: response += f"{i} <code>{uid}</code>\n"
    await message.reply_text(response, parse_mode=ParseMode.HTML)

@app.on_message(filters.command(["مسح المحظورين"], "") & filters.group, group=33)
async def clear_banned(client: Client, message: Message):
    if not await is_admin(client, message.chat.id, message.from_user.id): return
    lst = _get_list(ban_user_list, message.chat.id)
    if not lst: return await message.reply_text("مافيه محظورين")
    count = failed = 0
    for uid in list(lst):
        try: await client.unban_chat_member(message.chat.id, int(uid)); count += 1
        except Exception: failed += 1
        _remove(ban_user_list, message.chat.id, uid)
    await message.reply_text(f"مسحت {count} من المحظورين")
    if failed: await message.reply_text(f"فشل في مسح {failed}\nمن المحظورين")

if __name__ == "__main__":
    initialize_database()

    @app.on_start()
    async def on_startup(client):
        me = await client.get_me()
        logger.info(f"البوت {me.first_name} بدأ العمل!")
        
        with connect() as db:
            bans = db.execute("SELECT user_id FROM bot_bans").fetchall()
            for b in bans:
                banned_users_bot.add(b["user_id"])
                
        for chat in get_bot_chats():
            asyncio.create_task(load_all_members(chat["chat_id"], chat["chat_title"]))

    app.run()