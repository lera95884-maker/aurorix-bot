import asyncio
import random
import os
from datetime import datetime, timedelta

from dotenv import load_dotenv
from aiohttp import web
import aiohttp_cors

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
from aiogram.enums import ParseMode, ChatType
from aiogram.client.default import DefaultBotProperties

import aiosqlite

# =========================================================
# НАСТРОЙКИ
# =========================================================

load_dotenv()

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
DB_PATH = os.environ.get("DB_PATH", "bot.db")

BIRTH_DATE = datetime(2026, 10, 27)
MAX_BALANCE = 10**15
GIFT_CAPTION_MAX_LEN = 500
GIFT_CAPTION_MAX_LINES = 20
PET_COOLDOWN = timedelta(minutes=30)
AWARD_TITLE_MAX = 64
AWARD_DESC_MAX = 200

# =========================================================
# ПРЕМИУМ ЭМОДЗИ
# =========================================================

PREMIUM_EMOJIS = {
    "start_profile": "5386367538735104399",
    "nick_tag": "5418115271267197333",
    "statuses": "5231200819986047254",
    "status_item": "5418115271267197333",
    "social_rating": "5424972470023104089",
    "finance": "5350452584119279096",
    "crystal": "5309958691854754293",
    "snow": "5449449325434266744",
    "toys": "5449800250032143374",
    "money": "5287231198098117669",
    "passport": "5418115271267197333",
    "profile": "5361741454685256344",
    "balance": "5350452584119279096",
    "rating": "5449683594425410231",
    "awards": "5440539497383087970",
    "bonus": "5325547803936572038",
    "work": "5317051834639071081",
    "salary": "5233648710826626283",
    "farm": "5228981786477881645",
    "gender": "5429564911048992647",
    "marriage": "5402100905883488232",
}

def pe(key: str, fallback: str) -> str:
    emoji_id = PREMIUM_EMOJIS.get(key, "")
    if not emoji_id or not str(emoji_id).isdigit():
        return fallback
    return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'

# =========================================================
# ФОРМАТИРОВАНИЕ
# =========================================================

def fmt(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")

def fmt_date_ru(dt: datetime) -> str:
    months = ["января", "февраля", "марта", "апреля", "мая", "июня",
              "июля", "августа", "сентября", "октября", "ноября", "декабря"]
    return f"{dt.day} {months[dt.month-1]} {dt.year}"

def fmt_age(born_at: datetime) -> str:
    now = datetime.now()
    delta = now - born_at
    days = delta.days
    hours = delta.seconds // 3600
    return f"{days} дн. {hours} ч."

def fmt_duration(delta: timedelta) -> str:
    total = int(delta.total_seconds())
    if total <= 0: return "сейчас"
    days = total // 86400
    hours = (total % 86400) // 3600
    minutes = (total % 3600) // 60
    seconds = total % 60
    parts = []
    if days: parts.append(f"{days}д")
    if hours: parts.append(f"{hours}ч")
    if minutes: parts.append(f"{minutes}мин")
    if not parts: parts.append(f"{seconds}сек")
    return " ".join(parts[:2])

def quote(text: str) -> str:
    return f"<blockquote>{text}</blockquote>"

def escape_html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

# =========================================================
# СХЕМА БД
# =========================================================

SCHEMA = {
    "users": {
        "user_id": "INTEGER PRIMARY KEY",
        "username": "TEXT",
        "nickname": "TEXT",
        "balance": "INTEGER DEFAULT 100",
        "rating": "INTEGER DEFAULT 0",
        "vip": "INTEGER DEFAULT 0",
        "last_bonus": "TEXT",
        "last_farm": "TEXT",
        "bio": "TEXT DEFAULT '...'",
        "avatar_id": "TEXT",
        "ncoins": "INTEGER DEFAULT 0",
        "streak": "INTEGER DEFAULT 0",
        "casino_wins": "INTEGER DEFAULT 0",
        "casino_losses": "INTEGER DEFAULT 0",
        "total_earned": "INTEGER DEFAULT 0",
        "salary_due": "TEXT",
        "salary_blocked": "INTEGER DEFAULT 0",
        "salary_amount": "INTEGER DEFAULT 0",
        "biz_level": "INTEGER DEFAULT 1",
        "biz_last_salary": "TEXT",
        "biz_last_tax": "TEXT",
        "biz_tax_paid": "INTEGER DEFAULT 1",
        "gender": "TEXT",
        "partner_id": "INTEGER",
        "marriage_date": "TEXT",
        "last_child_attention": "TEXT",
        "food": "INTEGER DEFAULT 0",
        "drinks": "INTEGER DEFAULT 0",
        "snowflakes": "INTEGER DEFAULT 0",
        "toys": "INTEGER DEFAULT 0",
        "snowballs": "INTEGER DEFAULT 0",
        "red_nose": "INTEGER DEFAULT 0",
        "last_snowflakes": "TEXT",
        "last_snowball": "TEXT",
    },
    "pets": {
        "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
        "user_id": "INTEGER",
        "name": "TEXT",
        "kind": "TEXT",
        "love": "INTEGER DEFAULT 60",
        "trust": "INTEGER DEFAULT 60",
        "hunger": "INTEGER DEFAULT 100",
        "last_interact": "TEXT",
        "born_at": "TEXT",
    },
    "businesses": {
        "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
        "user_id": "INTEGER",
        "name": "TEXT",
        "income": "INTEGER DEFAULT 10",
    },
    "notes": {
        "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
        "user_id": "INTEGER",
        "text": "TEXT",
    },
    "gifts": {
        "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
        "user_id": "INTEGER",
        "sender_id": "INTEGER",
        "name": "TEXT",
        "caption": "TEXT",
        "created_at": "TEXT",
    },
    "awards": {
        "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
        "user_id": "INTEGER",
        "granted_by": "INTEGER",
        "title": "TEXT",
        "description": "TEXT",
        "created_at": "TEXT",
    },
    "children": {
        "id": "INTEGER PRIMARY KEY AUTOINCREMENT",
        "user_id": "INTEGER",
        "parent2_id": "INTEGER",
        "name": "TEXT",
        "gender": "TEXT",
        "hunger": "INTEGER DEFAULT 0",
        "thirst": "INTEGER DEFAULT 0",
        "born_at": "TEXT",
        "last_update": "TEXT",
    },
    "chat_settings": {
        "chat_id": "INTEGER PRIMARY KEY",
        "greeting_text": "TEXT",
    },
}

async def migrate_db():
    async with aiosqlite.connect(DB_PATH) as db:
        for table, columns in SCHEMA.items():
            cols_sql = ", ".join(f"{name} {typ}" for name, typ in columns.items())
            await db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({cols_sql})")
            cur = await db.execute(f"PRAGMA table_info({table})")
            existing = {row[1] for row in await cur.fetchall()}
            for name, typ in columns.items():
                if name in existing: continue
                if "PRIMARY" in typ.upper() or "AUTOINCREMENT" in typ.upper(): continue
                try: await db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")
                except Exception as e: print(f"[migrate] {table}.{name}: {e}")
        await db.execute("UPDATE children SET born_at = ? WHERE born_at IS NULL OR born_at = ''", (now_iso(),))
        await db.commit()

# =========================================================
# ХЕЛПЕРЫ
# =========================================================

async def get_user(user_id: int, username: str = ""):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            await db.execute("INSERT INTO users (user_id, username, nickname) VALUES (?, ?, ?)",
                             (user_id, username, username or f"user{user_id}"))
            await db.commit()
            cur = await db.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
            row = await cur.fetchone()
        return row

async def update_user(user_id: int, **fields):
    if not fields: return
    keys = ", ".join(f"{k}=?" for k in fields)
    vals = list(fields.values()) + [user_id]
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {keys} WHERE user_id=?", vals)
        await db.commit()

async def get_user_by_identifier(identifier: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if identifier.isdigit():
            cur = await db.execute("SELECT * FROM users WHERE user_id=?", (int(identifier),))
        else:
            target = identifier.lstrip("@")
            cur = await db.execute("SELECT * FROM users WHERE username=? OR nickname=?", (target, target))
        return await cur.fetchone()

def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID

def now_iso() -> str:
    return datetime.now().isoformat()

def parse_dt(s):
    if not s: return None
    try: return datetime.fromisoformat(s)
    except: return None

def cap_balance(value: int) -> int:
    return min(int(value), MAX_BALANCE)

def check_caption(caption: str):
    if not caption: return None
    if len(caption) > GIFT_CAPTION_MAX_LEN: return f"❌ Подпись слишком длинная (макс. {GIFT_CAPTION_MAX_LEN} символов)."
    if caption.count("\n") + 1 > GIFT_CAPTION_MAX_LINES: return f"❌ Подпись слишком длинная (макс. {GIFT_CAPTION_MAX_LINES} строк)."
    return None

# =========================================================
# ФОНОВЫЕ ЗАДАЧИ (АВТО-ДОХОД, НАЛОГИ И ДЕТИ)
# =========================================================

async def background_tasks():
    """Каждую минуту проверяет бизнесы, начисляет доход, списывает налоги и обновляет детей"""
    while True:
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM users")
                users = await cur.fetchall()
                
            now = datetime.now()
            
            for u in users:
                user_id = u["user_id"]
                level = u["biz_level"] or 1
                salary_per_hour = int(882 * (level ** 2))
                tax_amount = int(10.5 * (level ** 2))
                
                # 1. Начисление дохода
                if u["biz_tax_paid"]:
                    last_sal = parse_dt(u["biz_last_salary"])
                    if last_sal:
                        mins_passed = int((now - last_sal).total_seconds() / 60)
                        if mins_passed > 0:
                            earned = int((salary_per_hour / 60) * mins_passed)
                            new_balance = cap_balance(u["balance"] + earned)
                            await update_user(
                                user_id,
                                balance=new_balance,
                                total_earned=u["total_earned"] + earned,
                                biz_last_salary=now_iso()
                            )
                
                # 2. Списание налога (раз в 2 часа)
                last_tax = parse_dt(u["biz_last_tax"])
                if last_tax and now - last_tax > timedelta(hours=2):
                    if u["balance"] >= tax_amount:
                        await update_user(
                            user_id,
                            balance=u["balance"] - tax_amount,
                            biz_tax_paid=1,
                            biz_last_tax=now_iso()
                        )
                    else:
                        if u["biz_tax_paid"]:
                            await update_user(user_id, biz_tax_paid=0)
                            try:
                                await bot.send_message(user_id, "⚠️ <b>Внимание!</b> У тебя не хватает монет на оплату налога. Бизнес приостановлен.")
                            except: pass

            # 3. Обновление детей (реальное время)
            async with aiosqlite.connect(DB_PATH) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute("SELECT * FROM children")
                children = await cur.fetchall()

            for child in children:
                last_upd = parse_dt(child["last_update"])
                if not last_upd: continue
                mins_passed = int((now - last_upd).total_seconds() / 60)
                
                if mins_passed > 0:
                    h_add = 0
                    t_add = 0
                    for _ in range(mins_passed):
                        if random.random() < 0.1:
                            h_add += random.randint(1, 2)
                        if random.random() < 0.15: 
                            t_add += random.randint(1, 3)
                            
                    if h_add > 0 or t_add > 0:
                        new_h = min(100, child["hunger"] + h_add)
                        new_t = min(100, child["thirst"] + t_add)
                        await db.execute("UPDATE children SET hunger=?, thirst=?, last_update=? WHERE id=?", 
                                         (new_h, new_t, now_iso(), child["id"]))
            async with aiosqlite.connect(DB_PATH) as db:
                await db.commit()
                            
        except Exception as e:
            print(f"[Background Error] {e}")
            
        await asyncio.sleep(60)

# =========================================================
# СЕМЬЯ И ДЕТИ
# =========================================================

def build_child_full_text(child_row, p1_name: str, p2_name: str) -> str:
    h, t = child_row["hunger"], child_row["thirst"]
    born = parse_dt(child_row["born_at"])
    
    if not born:
        born = datetime.now()
        born_text = fmt_date_ru(born)
        age_text = "0 дн. 0 ч."
    else:
        born_text = fmt_date_ru(born)
        age_text = fmt_age(born)
        
    gender_icon = "♂️" if child_row["gender"] == "мужской" else "♀️"
    gender_text = "Мужской" if child_row["gender"] == "мужской" else "Женский"
    
    status = "😊 Счастлив и сыт."
    if h > 80 or t > 80: status = "😭 Плачет от голода и жажды!"
    elif h > 50 or t > 50: status = "😟 Голоден и хочет пить."
    
    return (
        f"👶 <b>Информация о ребёнке</b>\n\n"
        f"🍼 <b>Имя:</b> {escape_html(child_row['name'])}\n"
        f"📅 <b>Дата рождения:</b> {born_text}\n"
        f"⏳ <b>Возраст:</b> {age_text}\n"
        f"🚻 <b>Пол:</b> {gender_text} {gender_icon}\n"
        f"🍲 <b>Голод:</b> {h}%\n"
        f"💧 <b>Жажда:</b> {t}%\n"
        f"📊 <b>Статус:</b> {status}\n\n"
        f"👨‍👩‍👦 <b>Родители:</b>\n"
        f"1. {escape_html(p1_name)}\n"
        f"2. {escape_html(p2_name)}"
    )

def child_keyboard(child_id: int, show_back: bool = False):
    kb = [
        [
            InlineKeyboardButton(text="🍲 Покормить", callback_data=f"child:feed:{child_id}"),
            InlineKeyboardButton(text="💧 Напоить", callback_data=f"child:drink:{child_id}")
        ],
        [
            InlineKeyboardButton(text="🤗 Уделить внимание", callback_data=f"child:attention:{child_id}")
        ]
    ]
    if show_back:
        kb.append([InlineKeyboardButton(text="⬅️ К списку детей", callback_data="child:list")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

async def check_child_attention(user_id: int):
    u = await get_user(user_id)
    if not u["partner_id"]: return
    last_att = parse_dt(u["last_child_attention"])
    if not last_att:
        await update_user(user_id, last_child_attention=now_iso())
        return
    if datetime.now() - last_att > timedelta(hours=2):
        gender_text = "мама" if u["gender"] == "женский" else "папа"
        text = f"👶 <i>{gender_text}, мне не хватает вашего внимания, уделите его чуть чуть хотя бы.. мне одиноко без вас</i>"
        try: await bot.send_message(user_id, text)
        except: pass
        if u["partner_id"]:
            try: await bot.send_message(u["partner_id"], text)
            except: pass
        await update_user(user_id, last_child_attention=now_iso())
        await update_user(u["partner_id"], last_child_attention=now_iso())

# =========================================================
# НАГРАДЫ
# =========================================================

async def grant_award(granted_by: int, user_id: int, title: str, description: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO awards (user_id, granted_by, title, description, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, granted_by, title, description, now_iso()),
        )
        await db.commit()
        return cur.lastrowid

async def get_user_awards(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT a.*, COALESCE(u.nickname, u.username, 'неизвестно') AS granted_by_name "
            "FROM awards a LEFT JOIN users u ON u.user_id = a.granted_by "
            "WHERE a.user_id=? ORDER BY a.id DESC",
            (user_id,),
        )
        return await cur.fetchall()

async def delete_award(award_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM awards WHERE id=?", (award_id,))
        await db.commit()

def award_display(title: str, description: str, granted_by_name: str = "") -> str:
    line = f"🏅 <b>{escape_html(title)}</b>"
    if description: line += f" — {escape_html(description)}"
    if granted_by_name: line += f"\n   👤 от <b>{escape_html(granted_by_name)}</b>"
    return line

# =========================================================
# РАНГИ / ПОДАРКИ / ПИТОМЦЫ
# =========================================================

RANKS = [
    (0,     "🥉 Новичок",        100),
    (100,   "🥈 Любитель",       500),
    (500,   "🥇 Опытный",        1500),
    (1500,  "💠 Профи",          5000),
    (5000,  "🌟 Мастер",         15000),
    (15000, "👑 Легенда",        None),
]

def get_rank(rating: int):
    current = RANKS[0]
    for th, name, nxt in RANKS:
        if rating >= th: current = (th, name, nxt)
        else: break
    _, name, nxt = current
    if nxt is None: return name, 0
    return name, max(0, nxt - rating)

GIFTS = {
    "роза":       ("🌹", 500),
    "сердечко":   ("💗", 1000),
    "поцелуйчик": ("💋", 1500),
    "мишка":      ("🧸", 2500),
    "кольцо":     ("💍", 3500),
}

def gift_emoji(name: str) -> str:
    return GIFTS.get(name, ("🎁", 0))[0]

PET_KINDS = {
    "лиса":    ("🦊", "Лиса"),
    "собака":  ("🐶", "Собака"),
    "кот":     ("🐱", "Кот"),
    "дракон":  ("🐉", "Дракон"),
    "тигр":    ("🐯", "Тигр"),
    "ласка":   ("🦡", "Ласка"),
    "попугай": ("🦜", "Попугай"),
}

def pet_emoji(kind: str) -> str: return PET_KINDS.get(kind, ("🐾", kind))[0]
def pet_kind_name(kind: str) -> str: return PET_KINDS.get(kind, ("🐾", kind))[1]

def love_state(love: int) -> str:
    if love >= 90: return "💖 Обожает тебя"
    if love >= 75: return "😍 Очень любит"
    if love >= 50: return "😊 Хороший друг"
    if love >= 25: return "😐 Привыкает"
    return "😢 Грустит"

def hunger_state(hunger: int) -> str:
    if hunger >= 80: return "😊 Сыт"
    if hunger >= 50: return "🍽 Немного голоден"
    if hunger >= 20: return "😟 Голоден"
    return "😫 Очень голоден"

# =========================================================
# БИЗНЕС-ЛОГИКА
# =========================================================

BIZ_SALARY_INTERVAL = timedelta(hours=1)
BIZ_TAX_INTERVAL = timedelta(hours=2)

def biz_salary_per_hour(level: int) -> int: return int(882 * (level ** 2))
def biz_tax_amount(level: int) -> int: return int(10.5 * (level ** 2))
def biz_next_level_cost(level: int) -> int: return level * 500

BIZ_SHOP = {
    1: ("🏪 Ларёк",       100,   10),
    2: ("☕ Кофейня",      500,   30),
    3: ("🛒 Магазин",      1500,  70),
    4: ("🏬 Супермаркет",  5000,  150),
    5: ("🏭 Завод",        15000, 350),
    6: ("🏦 Банк",         50000, 800),
}

# =========================================================
# МАГАЗИН
# =========================================================

FOOD_SHOP = {
    "шаурма":    ("🌯", 150, 15),
    "пицца":     ("🍕", 300, 30),
    "бургер":    ("🍔", 200, 20),
    "суши":      ("🍣", 250, 25),
    "яблоко":    ("🍎", 50,  5),
}

DRINK_SHOP = {
    "вода":      ("💧", 20,  10),
    "кола":      ("🥤", 100, 20),
    "сок":       ("🧃", 80,  15),
    "кофе":      ("☕", 150, 25),
    "чай":       ("🍵", 60,  15),
}

# =========================================================
# API ДЛЯ САЙТА (WEBAPP)
# =========================================================

async def handle_get_profile(request):
    try:
        data = await request.json()
        user_id = int(data.get("user_id"))
    except:
        return web.json_response({"error": "No user_id"}, status=400)

    u = await get_user(user_id)
    if not u:
        return web.json_response({"error": "User not found"}, status=404)

    return web.json_response({
        "nickname": u["nickname"],
        "balance": u["balance"],
        "ncoins": u["ncoins"],
        "vip": bool(u["vip"])
    })

async def handle_buy_vip(request):
    try:
        data = await request.json()
        user_id = int(data.get("user_id"))
    except:
        return web.json_response({"error": "No user_id"}, status=400)

    u = await get_user(user_id)
    if not u:
        return web.json_response({"error": "User not found"}, status=404)

    if u["vip"]:
        return web.json_response({"error": "Уже есть VIP"}, status=400)

    price = 1000
    if u["ncoins"] < price:
        return web.json_response({"error": "Не хватает Аурокристов"}, status=400)

    await update_user(user_id, ncoins=u["ncoins"] - price, vip=1)
    
    try:
        await bot.send_message(user_id, "👑 Вы успешно купили VIP через сайт! Поздравляем!")
    except:
        pass

    return web.json_response({
        "success": True, 
        "ncoins": u["ncoins"] - price, 
        "vip": True
    })

async def start_web_server():
    app = web.Application()
    
    cors = aiohttp_cors.setup(app, defaults={
        "*": aiohttp_cors.ResourceOptions(
            allow_credentials=True,
            expose_headers="*",
            allow_headers="*",
            allow_methods="*"
        )
    })
    
    resource_profile = app.router.add_post("/api/profile", handle_get_profile)
    resource_vip = app.router.add_post("/api/buy_vip", handle_buy_vip)
    
    async def index_handler(request):
        return web.FileResponse('index.html')

    app.router.add_get('/', index_handler)

    cors.add(resource_profile)
    cors.add(resource_vip)

    runner = web.AppRunner(app)
    await runner.setup()
    
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    print(f"🌐 Веб-сервер запущен на порту {port}")

# =========================================================
# БОТ
# =========================================================

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# =========================================================
# МЕНЕДЖЕР
# =========================================================

@dp.message(Command("приветствие"))
async def set_greeting_cmd(message: Message):
    if message.chat.type == ChatType.PRIVATE:
        await message.answer("❌ Эту команду нужно использовать в группе, где ты хочешь изменить приветствие.")
        return
        
    member = await message.chat.get_member(message.from_user.id)
    if member.status not in ("creator", "administrator"):
        await message.answer("❌ Только администраторы могут менять приветствие.")
        return
        
    text = message.text[len("приветствие "):].strip()
    if not text:
        await message.answer("❌ Формат: <code>приветствие Ваш текст</code>\nИспользуйте <code>{name}</code>, чтобы вставить имя пользователя.")
        return
        
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO chat_settings (chat_id, greeting_text) VALUES (?, ?) ON CONFLICT(chat_id) DO UPDATE SET greeting_text=excluded.greeting_text",
            (message.chat.id, text)
        )
        await db.commit()
        
    await message.answer(f"✅ Приветствие обновлено!\n\nТекст: {escape_html(text)}")

@dp.message(F.new_chat_members)
async def new_member_greeting(message: Message):
    if message.new_chat_members[0].is_bot and message.new_chat_members[0].id == bot.id:
        return
        
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM chat_settings WHERE chat_id=?", (message.chat.id,))
        settings = await cur.fetchone()
        
    new_member = message.new_chat_members[0]
    name = new_member.full_name or "друг"
    mention = f"@{new_member.username}" if new_member.username else name
    
    if settings and settings["greeting_text"]:
        text = settings["greeting_text"].replace("{name}", mention)
    else:
        text = f"👋 Привет, {mention}! Добро пожаловать в <b>Aurorix</b>!"
        
    await message.answer(text)

# =========================================================
# СТАРТ И МЕНЮ
# =========================================================

@dp.message(CommandStart())
async def start_cmd(message: Message):
    u = await get_user(message.from_user.id, message.from_user.username or "")
    name = u["nickname"] or message.from_user.first_name
    
    p_passport = pe("passport", "📔")
    p_profile = pe("profile", "👤")
    p_balance = pe("balance", "🪙")
    p_rating = pe("rating", "⭐")
    p_awards = pe("awards", "🏅")
    p_bonus = pe("bonus", "🎁")
    p_work = pe("work", "⚒")
    p_salary = pe("salary", "💼")
    p_farm = pe("farm", "💎")
    p_gender = pe("gender", "🚻")
    p_marriage = pe("marriage", "💍")

    await message.answer(
        f"👋 Привет, <b>{name}</b>!\n\n"
        + quote(
            "📋 <b>КОМАНДЫ</b>\n\n"
            "🌀 <b>аурорикс</b> — меню\n"
            f"{p_passport} <b>паспорт ауро</b> — паспорт бота\n"
            f"{p_profile} <b>профиль</b> — профиль\n"
            f"{p_balance} <b>баланс</b> — баланс\n"
            f"{p_rating} <b>рейтинг</b> — рейтинг\n"
            f"{p_awards} <b>награды</b> — награды\n"
            f"{p_marriage} <b>брак</b> — посмотреть брак\n"
            "👶 <b>дети</b> — посмотреть детей\n"
            f"{p_gender} <b>мой пол</b> — выбрать пол\n"
            "🏅 <b>выдать награду Ник | Название | Описание</b>\n"
            f"{p_bonus} <b>бонус</b> — бонус\n"
            f"{p_work} <b>работа</b> — работа\n"
            f"{p_salary} <b>зарплата</b> — зарплата\n"
            f"{p_farm} <b>фарм</b> — фарм Аурокристов\n"
            "👑 <b>вип</b> — VIP\n"
            "🏢 <b>бизнес</b> — карточка бизнеса\n"
            "🐾 <b>мои питомцы</b> — список питомцев\n"
            "🎁 <b>подарки</b> — подарки\n"
            "🛒 <b>магазин</b> — еда и напитки\n"
            "🍲 <b>запас</b> — твои запасы\n"
            "❄️ <b>новогодний ивент</b> — зимние команды\n"
            "✏️ <b>ник НовыйНик</b> — сменить ник\n"
            "🖼 <b>аватарки</b> — аватарка (только в личке)\n"
            "💸 <b>перевод Ник Сумма</b>\n"
            "💸 <b>выдать Сумма</b> — выдать монеты\n"
            "🎰 <b>казино Сумма</b> / <b>казино все</b>\n"
            "🎲 <b>рулетка Сумма чёт/нечет</b>\n"
            "🏆 <b>топ</b> — топ\n"
            "🎂 <b>возраст</b> — о боте\n"
            "💡 Напиши <b>'ауро'</b> — и я отзовусь!"
        )
    )

@dp.message(F.text.lower().in_({"аурорикс", "ауро меню", "меню", "меню аурорикс", "команды", "помощь"}))
async def aurorix_menu(message: Message):
    p_passport = pe("passport", "📔")
    p_profile = pe("profile", "👤")
    p_balance = pe("balance", "🪙")
    p_rating = pe("rating", "⭐")
    p_awards = pe("awards", "🏅")
    p_bonus = pe("bonus", "🎁")
    p_work = pe("work", "⚒")
    p_salary = pe("salary", "💼")
    p_farm = pe("farm", "💎")
    p_gender = pe("gender", "🚻")
    p_marriage = pe("marriage", "💍")
    
    await message.answer(
        "🌀 <b>МЕНЮ АУРОРИКС</b>\n\n"
        + quote(
            "Просто пиши команду — без кнопок.\n\n"
            f"{p_passport} <b>паспорт ауро</b> — паспорт бота\n"
            f"{p_profile} <b>профиль</b> — вся статистика\n"
            f"{p_balance} <b>баланс</b> — монеты и Аурокристы\n"
            f"{p_rating} <b>рейтинг</b> — ранг\n"
            f"{p_awards} <b>награды</b> — награды\n\n"
            f"{p_bonus} <b>бонус</b> — ежедневный бонус\n"
            f"{p_work} <b>работа</b> — подработка\n"
            f"{p_salary} <b>зарплата</b> — зарплата\n"
            f"{p_farm} <b>фарм</b> — Аурокристы (раз в час)"
        )
        + "\n\n"
        + quote(
            f"{p_gender} <b>мой пол</b> — выбрать пол (мужской/женский)\n"
            f"{p_marriage} <b>брак</b> — посмотреть свой брак\n"
            "👶 <b>дети</b> — посмотреть детей и покормить\n"
            "💍 <b>брак+</b> (в ответ на сообщение) — предложить руку и сердце\n"
            "👶 <b>завести ребенка</b> — завести малыша в браке\n"
            "✏️ <b>имя ребенку Имя</b> — дать имя малышу\n"
            "🗑 <b>убрать ребенка Имя</b> — удалить ребенка\n"
            "💔 <b>развод</b> — расторгнуть брак"
        )
        + "\n\n"
        + quote(
            "🏅 <b>выдать награду Ник | Название | Описание</b>\n"
            "   — выдать награду любому игроку\n"
            "🏅 <b>снять награду ID</b> — снять награду по ID\n"
            "   (ID виден в <b>награды</b> / профиле)\n"
            "🏅 <b>награды Ник</b> — посмотреть чужие награды"
        )
        + "\n\n"
        + quote(
            "🏢 <b>бизнесы</b> — магазин бизнесов\n"
            "🏢 <b>мои бизнесы</b> — список купленных\n"
            "🏢 <b>бизнес</b> — карточка и прокачка"
        )
        + "\n\n"
        + quote(
            "🐾 <b>питомцы</b> — магазин питомцев (приют)\n"
            "🐾 <b>мои питомцы</b> — список твоих\n"
            "🐾 <b>питомец Имя</b> — посмотреть конкретного\n"
            "🍖 <b>покормить</b> / 🤚 <b>погладить</b> / 🎾 <b>поиграть</b>\n"
            "✏️ <b>назвать питомца НовоеИмя</b>"
        )
        + "\n\n"
        + quote(
            "🛒 <b>магазин</b> — общий магазин\n"
            "👑 <b>вип</b> — VIP\n"
            "🎁 <b>подарки</b> — магазин подарков\n"
            "🎁 <b>подарить @ник роза Подпись</b> — подарить\n"
            "🎁 <b>подарить себе роза Подпись</b> — себе\n"
            "💸 <b>продать подарок роза</b> — продать за 50%\n"
            "📬 <b>мои подарки</b> — полученные\n"
            "🖼 <b>аватарки</b> — своя аватарка (только в личке)"
        )
        + "\n\n"
        + quote(
            "✏️ <b>ник НовыйНик</b> — сменить ник\n"
            "💌 <b>записки</b> — твои записки\n"
            "💸 <b>перевод Ник Сумма</b> — перевести монеты\n"
            "💸 <b>выдать Сумма</b> — выдать монеты (себе или в ответ)\n"
            "💸 <b>выдать всем Сумма</b> — раздать всем игрокам\n"
            "🎰 <b>казино Сумма</b> / <b>казино все</b> — сыграть\n"
            "🎲 <b>рулетка Сумма чёт/нечет</b> — рулетка"
        )
        + "\n\n"
        + quote(
            "🏆 <b>топ</b> — топ игроков\n"
            "🎂 <b>возраст</b> — о боте\n"
            "💡 <b>ауро</b> — позвать бота"
        )
    )

@dp.message(F.text.lower().in_({"паспорт ауро", "паспорт", "паспорт аурорикс"}))
async def passport_cmd(message: Message):
    p_passport = pe("passport", "📔")
    await message.answer(
        f"{p_passport} <b>ПАСПОРТ АУРО</b>\n\n"
        + quote(
            "🪪 <b>Имя:</b> Аурорикс\n"
            "🔤 <b>Сокращённое имя:</b> Ауро\n"
            "👑 <b>Владелец-разработчик:</b> @cypobbIu_kotenok"
        )
        + "\n\n"
        + quote(
            "💬 <b>О себе:</b>\n"
            "Привет, меня зовут Ауро, буду вам помогать в том, в чем попросите, "
            "и также никогда не подводить вас."
        )
        + "\n\n"
        + quote(
            f"🎂 <b>Дата рождения:</b> {fmt_date_ru(BIRTH_DATE)}\n"
            "📞 <b>Отклик:</b> <code>ауро</code>"
        )
    )

# =========================================================
# НОВОГОДНИЙ ИВЕНТ
# =========================================================

@dp.message(F.text.lower().in_({"новогодний ивент", "новый год", "зимний ивент", "снежный ивент"}))
async def winter_event_cmd(message: Message):
    await message.answer(
        "🎄 <b>НОВОГОДНИЙ ИВЕНТ В АУРОРИКС</b> 🎄\n\n"
        + quote(
            "❄️ <b>найти снежинки</b> — собрать снежинки (раз в 10 мин)\n"
            "🎁 <b>найти игрушки</b> — найти новогодние игрушки\n"
            "🎄 <b>украсить елку</b> — украсить елку (1 игрушка + 5 снежинок)\n\n"
            "⛄ <b>слепить снежок</b> — слепить (2 снежинки, раз в 15 мин)\n"
            "✋ <b>кинуть снежок</b> (реплаем) — кинуть снежок в друга\n\n"
            "💡 <b>Твои запасы:</b> <code>запас</code>"
        )
        + "\n\n"
        "🎅 <i>Собирай снежинки, игрушки, украшай ёлку и веселись с друзьями!</i>"
    )

@dp.message(F.text.lower() == "найти снежинки")
async def find_snowflakes_cmd(message: Message):
    u = await get_user(message.from_user.id)
    now = datetime.now()
    
    if u["last_snowflakes"]:
        last = parse_dt(u["last_snowflakes"])
        if last and now - last < timedelta(minutes=10):
            left = timedelta(minutes=10) - (now - last)
            await message.answer(f"⏳ Ты недавно искал снежинки. Приходи через {fmt_duration(left)}.")
            return
            
    amount = random.randint(1, 5)
    await update_user(
        message.from_user.id, 
        snowflakes=u["snowflakes"] + amount,
        last_snowflakes=now_iso()
    )
    await message.answer(f"❄️ Ты нашел <b>{amount}</b> снежинок! Теперь у тебя их <b>{u['snowflakes'] + amount}</b>.")

@dp.message(F.text.lower() == "найти игрушки")
async def find_toys_cmd(message: Message):
    u = await get_user(message.from_user.id)
    amount = random.randint(1, 3)
    await update_user(message.from_user.id, toys=u["toys"] + amount)
    await message.answer(f"🎄 Ты нашел <b>{amount}</b> новогодних игрушек! Теперь у тебя их <b>{u['toys'] + amount}</b>.")

@dp.message(F.text.lower() == "украсить елку")
async def decorate_tree_cmd(message: Message):
    u = await get_user(message.from_user.id)
    
    if u["toys"] < 1:
        await message.answer("❌ У тебя нет игрушек! Найди их командой <code>найти игрушки</code>.")
        return
        
    if u["snowflakes"] < 5:
        await message.answer("❌ Тебе нужно хотя бы 5 снежинок, чтобы украсить елку! Ищи их командой <code>найти снежинки</code>.")
        return
    
    await update_user(message.from_user.id, toys=u["toys"] - 1, snowflakes=u["snowflakes"] - 5)
    
    tree = (
        "🎄 <b>ТВОЯ НОВОГОДНЯЯ ЁЛКА</b> 🎄\n\n"
        "       ✨\n"
        "       ⭐\n"
        "      🎄🎄\n"
        "     🎄🎄🎄\n"
        "    🎄🎁🎄🎄\n"
        "   🎄🎄🎄🎄🎄\n"
        "  🎄🧸🎄🎁🎄🎄\n"
        " 🎄🎄🎄🎄🎄🎄🎄\n"
        "🎄❄️🎄🎁🎄🧸🎄🎄\n"
        "       🪵\n"
        "       🪵\n\n"
        f"❄️ Снежинки: <b>{u['snowflakes'] - 5}</b> | 🎁 Игрушки: <b>{u['toys'] - 1}</b>"
    )
    await message.answer(tree)

@dp.message(F.text.lower() == "слепить снежок")
async def make_snowball_cmd(message: Message):
    u = await get_user(message.from_user.id)
    now = datetime.now()
    
    if u["last_snowball"]:
        last = parse_dt(u["last_snowball"])
        if last and now - last < timedelta(minutes=15):
            left = timedelta(minutes=15) - (now - last)
            await message.answer(f"⏳ Снег еще не липкий. Приходи через {fmt_duration(left)}.")
            return

    if u["snowflakes"] < 2:
        await message.answer("❌ Тебе нужно хотя бы 2 снежинки, чтобы слепить снежок! Ищи их командой <code>найти снежинки</code>.")
        return

    await update_user(
        message.from_user.id, 
        snowballs=u["snowballs"] + 1,
        snowflakes=u["snowflakes"] - 2,
        last_snowball=now_iso()
    )
    await message.answer(
        f"⛄ Ты слепил снежок! Теперь у тебя их <b>{u['snowballs'] + 1}</b>.\n"
        f"❄️ Снежинки: <b>{u['snowflakes'] - 2}</b>\n"
        f"Чтобы кинуть, ответь на сообщение командой: <code>кинуть снежок</code>"
    )

@dp.message(F.text.lower() == "кинуть снежок")
async def throw_snowball_cmd(message: Message):
    if not message.reply_to_message:
        await message.answer("❌ Чтобы кинуть снежок, ответь на сообщение человека командой <code>кинуть снежок</code>.")
        return
        
    target_id = message.reply_to_message.from_user.id
    if target_id == message.from_user.id:
        await message.answer("❌ Нельзя кинуть снежок самому себе.")
        return
        
    u_me = await get_user(message.from_user.id)
    if u_me["snowballs"] <= 0:
        await message.answer("❌ У тебя нет снежков! Слепи их командой <code>слепить снежок</code>.")
        return
        
    await update_user(message.from_user.id, snowballs=u_me["snowballs"] - 1)
    
    hit = random.choice([True, False])
    if hit:
        u_target = await get_user(target_id)
        await update_user(target_id, red_nose=1)
        await message.answer(f"🎯 Ого! Да ты меткий! Теперь у <b>{escape_html(u_target['nickname'])}</b> красный нос! 🍎")
    else:
        await message.answer("❄️ Хаха! Ты кинул снежок, но промахнулся! Попробуй еще раз! 😂")

# =========================================================
# ПОЛ И БРАК
# =========================================================

@dp.message(F.text.lower() == "мой пол")
async def my_gender_cmd(message: Message):
    u = await get_user(message.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👦 Мужской", callback_data="gender:мужской")],
        [InlineKeyboardButton(text="👧 Женский", callback_data="gender:женский")]
    ])
    await message.answer(
        f"🚻 Твой текущий пол: <b>{u['gender'] or 'не указан'}</b>\n\nВыбери пол:",
        reply_markup=kb
    )

@dp.callback_query(F.data.startswith("gender:"))
async def gender_callback(callback: CallbackQuery):
    gender = callback.data.split(":")[1]
    await update_user(callback.from_user.id, gender=gender)
    await callback.message.edit_text(f"✅ Отлично! Твой пол: <b>{gender}</b>.")
    await callback.answer()

@dp.message(F.text.lower() == "брак")
async def my_marriage_cmd(message: Message):
    u = await get_user(message.from_user.id)
    if not u["partner_id"]:
        await message.answer("💔 Ты пока не в браке.\n\nЧтобы сделать предложение, ответь на сообщение человека командой: <code>брак+</code>")
        return
    
    partner = await get_user(u["partner_id"])
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM children WHERE user_id=? OR parent2_id=?", (message.from_user.id, message.from_user.id))
        kids = (await cur.fetchone())[0]

    m_date = parse_dt(u["marriage_date"])
    date_text = ""
    if m_date:
        duration = datetime.now() - m_date
        date_text = f"\n📅 <b>Вместе уже:</b> {fmt_duration(duration)} (с {fmt_date_ru(m_date)})"

    await message.answer(
        f"💍 <b>Твой брак</b>\n\n"
        f"❤️ Партнер: <b>{escape_html(partner['nickname'])}</b>{date_text}\n"
        f"👶 Детей: <b>{kids}</b>"
    )

@dp.message(F.text.lower() == "брак+")
async def propose_marriage_cmd(message: Message):
    if not message.reply_to_message:
        await message.answer("❌ Чтобы сделать предложение, ответь на сообщение человека командой <code>брак+</code>.")
        return
    
    target_id = message.reply_to_message.from_user.id
    if target_id == message.from_user.id:
        await message.answer("❌ Нельзя жениться на самом себе.")
        return
        
    u_me = await get_user(message.from_user.id)
    u_target = await get_user(target_id)
    
    if u_me["partner_id"]:
        await message.answer("❌ Ты уже в браке!")
        return
    if u_target["partner_id"]:
        await message.answer("❌ Этот человек уже в браке!")
        return
    if not u_me["gender"] or not u_target["gender"]:
        await message.answer("❌ У вас обоих должен быть указан пол! Напишите <code>мой пол</code>.")
        return

    await update_user(message.from_user.id, partner_id=target_id, marriage_date=now_iso())
    await update_user(target_id, partner_id=message.from_user.id, marriage_date=now_iso())

    await message.answer(
        f"🎉 <b>Свадьба!</b>\n\n"
        f"💍 <b>{escape_html(u_me['nickname'])}</b> и <b>{escape_html(u_target['nickname'])}</b> теперь официально в браке!\n"
        f"👶 Завести ребенка: <code>завести ребенка</code>"
    )

@dp.message(F.text.lower() == "развод")
async def divorce_cmd(message: Message):
    u = await get_user(message.from_user.id)
    if not u["partner_id"]:
        await message.answer("❌ Ты и так не в браке.")
        return
    
    partner_id = u["partner_id"]
    await update_user(message.from_user.id, partner_id=None, marriage_date=None)
    await update_user(partner_id, partner_id=None, marriage_date=None)
    
    await message.answer("💔 Вы развелись. Теперь вы свободные люди.")
    try: await bot.send_message(partner_id, "💔 Ваш партнер подал на развод. Вы снова свободны.")
    except: pass

# =========================================================
# ДЕТИ
# =========================================================

@dp.message(F.text.lower() == "дети")
async def my_children_cmd(message: Message):
    u = await get_user(message.from_user.id)
    if not u["partner_id"]:
        await message.answer("❌ Сначала нужно вступить в брак.")
        return
        
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM children WHERE user_id=? OR parent2_id=?", (message.from_user.id, message.from_user.id))
        children = await cur.fetchall()
        
    if not children:
        await message.answer("👶 У вас пока нет детей.\nНапишите <code>завести ребенка</code>.")
        return
        
    lines = ["👶 <b>СПИСОК ВАШИХ ДЕТЕЙ</b>"]
    for child in children:
        lines.append(
            f"\n👶 <b>{escape_html(child['name'])}</b>\n"
            f"   🍲 Голод: {child['hunger']}% | 💧 Жажда: {child['thirst']}%"
        )
        
    kb_buttons = []
    for child in children:
        kb_buttons.append([InlineKeyboardButton(text=f"📋 Карточка {child['name']}", callback_data=f"child:view:{child['id']}")])
        
    kb = InlineKeyboardMarkup(inline_keyboard=kb_buttons)
    await message.answer("\n".join(lines), reply_markup=kb)

@dp.message(F.text.lower().startswith("ребенок ") & ~F.text.lower().startswith("ребенок и"))
async def view_child_by_name_cmd(message: Message):
    child_name = message.text[len("ребенок "):].strip()
    if not child_name: return

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM children WHERE (user_id=? OR parent2_id=?) AND name=?", (message.from_user.id, message.from_user.id, child_name))
        child = await cur.fetchone()
        
    if not child:
        await message.answer(f"❌ Ребенок с именем <b>{escape_html(child_name)}</b> не найден.")
        return
        
    p1 = await get_user(child["user_id"])
    p2 = await get_user(child["parent2_id"]) if child["parent2_id"] else None
    p2_name = p2["nickname"] if p2 else "Неизвестно"

    text = build_child_full_text(child, p1["nickname"], p2_name)
    await message.answer(text, reply_markup=child_keyboard(child["id"], show_back=True))

@dp.callback_query(F.data.startswith("child:view:"))
async def child_view_callback(callback: CallbackQuery):
    child_id = int(callback.data.split(":")[2])
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM children WHERE id=?", (child_id,))
        child = await cur.fetchone()
        
    if not child:
        await callback.answer("Ребенок не найден.", show_alert=True)
        return

    p1 = await get_user(child["user_id"])
    p2 = await get_user(child["parent2_id"]) if child["parent2_id"] else None
    p2_name = p2["nickname"] if p2 else "Неизвестно"

    text = build_child_full_text(child, p1["nickname"], p2_name)
    try:
        await callback.message.edit_text(text, reply_markup=child_keyboard(child["id"], show_back=True))
    except:
        await callback.message.answer(text, reply_markup=child_keyboard(child["id"], show_back=True))
    await callback.answer()

@dp.message(F.text.lower() == "завести ребенка")
async def have_child_cmd(message: Message):
    u = await get_user(message.from_user.id)
    if not u["partner_id"]:
        await message.answer("❌ Сначала нужно вступить в брак.")
        return
        
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM children WHERE user_id=?", (message.from_user.id,))
        count = (await cur.fetchone())[0]
        if count >= 3:
            await message.answer("👶 У вас уже максимум детей (3).")
            return
            
        await db.execute(
            "INSERT INTO children (user_id, parent2_id, name, gender, born_at, last_update) VALUES (?, ?, ?, ?, ?, ?)",
            (message.from_user.id, u["partner_id"], "Ребенок", "мужской", now_iso(), now_iso())
        )
        await db.commit()
        
    await message.answer("🎉 Отлично! Вы завели ребенка!\nДайте ему имя: <code>имя ребенку Имя</code>\nУкажите пол: <code>пол ребенка мужской</code> или <code>пол ребенка женский</code>")

@dp.message(F.text.lower().startswith("имя ребенку "))
async def name_child_cmd(message: Message):
    new_name = message.text[len("имя ребенку "):].strip()
    if not new_name: return
        
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT id FROM children WHERE user_id=? ORDER BY id DESC LIMIT 1", (message.from_user.id,))
        r = await cur.fetchone()
        if not r:
            await message.answer("❌ У вас нет детей.")
            return
        await db.execute("UPDATE children SET name=? WHERE id=?", (new_name, r["id"]))
        await db.commit()
    await message.answer(f"✅ Ребенок теперь зовется <b>{escape_html(new_name)}</b>!")

@dp.message(F.text.lower().startswith("пол ребенка "))
async def gender_child_cmd(message: Message):
    gender = message.text[len("пол ребенка "):].strip().lower()
    if gender not in ("мужской", "женский"):
        await message.answer("❌ Формат: <code>пол ребенка мужской</code> или <code>пол ребенка женский</code>")
        return
        
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT id FROM children WHERE user_id=? ORDER BY id DESC LIMIT 1", (message.from_user.id,))
        r = await cur.fetchone()
        if not r:
            await message.answer("❌ У вас нет детей.")
            return
        await db.execute("UPDATE children SET gender=? WHERE id=?", (gender, r["id"]))
        await db.commit()
    await message.answer(f"✅ Пол ребенка изменен на <b>{gender}</b>!")

@dp.message(F.text.lower().startswith("убрать ребенка "))
async def remove_child_cmd(message: Message):
    child_name = message.text[len("убрать ребенка "):].strip()
    if not child_name:
        await message.answer("❌ Формат: <code>убрать ребенка Имя</code>")
        return
        
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT id FROM children WHERE user_id=? AND name=?", (message.from_user.id, child_name))
        r = await cur.fetchone()
        if not r:
            await message.answer(f"❌ Ребенок с именем <b>{escape_html(child_name)}</b> не найден.")
            return
        await db.execute("DELETE FROM children WHERE id=?", (r["id"],))
        await db.commit()
    await message.answer(f"🗑 Ребенок <b>{escape_html(child_name)}</b> успешно удален.")

@dp.callback_query(F.data == "child:list")
async def child_list_callback(callback: CallbackQuery):
    await my_children_cmd(callback.message)
    await callback.answer()

@dp.callback_query(F.data.startswith("child:"))
async def child_action_callback(callback: CallbackQuery):
    _, action, child_id = callback.data.split(":")
    child_id = int(child_id)
    
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM children WHERE id=?", (child_id,))
        child = await cur.fetchone()
        
    if not child:
        await callback.answer("Ребенок не найден.", show_alert=True)
        return
        
    u = await get_user(callback.from_user.id)
    
    if action == "feed":
        if u["food"] <= 0:
            await callback.answer("🍲 У тебя нет еды! Купи в магазине.", show_alert=True)
            return
        await update_user(callback.from_user.id, food=u["food"] - 1)
        await db.execute("UPDATE children SET hunger=0, last_update=? WHERE id=?", (now_iso(), child_id))
        await db.commit()
        msg = f"🍲 Вы покормили {escape_html(child['name'])}. Голод утолен! (-1 еда)"
    elif action == "drink":
        if u["drinks"] <= 0:
            await callback.answer("💧 У тебя нет напитков! Купи в магазине.", show_alert=True)
            return
        await update_user(callback.from_user.id, drinks=u["drinks"] - 1)
        await db.execute("UPDATE children SET thirst=0, last_update=? WHERE id=?", (now_iso(), child_id))
        await db.commit()
        msg = f"💧 Вы напоили {escape_html(child['name'])}. Жажда утолена! (-1 напиток)"
    elif action == "attention":
        msg = f"🤗 Вы уделили внимание {escape_html(child['name'])}!"
        await update_user(callback.from_user.id, last_child_attention=now_iso())
        await update_user((await get_user(callback.from_user.id))["partner_id"], last_child_attention=now_iso())
        await callback.answer(msg, show_alert=True)
        return
        
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM children WHERE id=?", (child_id,))
        updated_child = await cur.fetchone()
        
    p1 = await get_user(updated_child["user_id"])
    p2 = await get_user(updated_child["parent2_id"]) if updated_child["parent2_id"] else None
    p2_name = p2["nickname"] if p2 else "Неизвестно"
    
    new_text = build_child_full_text(updated_child, p1["nickname"], p2_name)
    
    try:
        await callback.message.edit_text(new_text, reply_markup=child_keyboard(child_id, show_back=True))
        await callback.answer(msg, show_alert=True)
    except Exception:
        await callback.answer(msg, show_alert=True)

# =========================================================
# КРАСИВЫЙ ПРОФИЛЬ
# =========================================================

async def build_profile_text(user_id: int) -> str:
    u = await get_user(user_id)
    rank_name, to_next = get_rank(u["rating"])
    
    role = "Пользователь"
    if is_admin(user_id):
        role = "Разработчик"
    elif u["vip"]:
        role = "VIP"
        
    status_text = "Пользователь"
    if u["salary_blocked"]:
        status_text = "Должник"
    
    nick = escape_html(u['nickname'])
    
    p_start = pe("start_profile", "🎛️")
    p_nick = pe("nick_tag", "🏷")
    p_statuses = pe("statuses", "📊")
    p_status_item = pe("status_item", "🏷")
    p_social = pe("social_rating", "⭐")
    p_finance = pe("finance", "💰")
    p_money = pe("money", "🪙")
    p_crystal = pe("crystal", "💎")
    p_snow = pe("snow", "❄️")
    p_toys = pe("toys", "🎁")
    
    text = (
        f"{p_start}{p_start}{p_start}\n\n"
        f"<b>Полный профиль</b>\n\n"
        f"{p_nick} <b>{nick}</b>\n\n"
        f"<blockquote>"
        f"🆔 <b>ID:</b> <code>{u['user_id']}</code> | 👤 <b>Юзер:</b> @{u['username'] or 'нет'}\n\n"
        f"{p_statuses} <b>Статусы</b>\n"
        f"👤 <b>Роль:</b> {role} | {p_status_item} <b>Статус:</b> {status_text}\n"
        f"{p_social} <b>Соц. рейтинг:</b> {u['rating']}\n\n"
        f"{p_finance} <b>Финансы</b>\n"
        f"{p_money} <b>Монеты:</b> {fmt(u['balance'])} | {p_crystal} <b>Аурокристы:</b> {fmt(u['ncoins'])}\n"
        f"{p_snow} <b>Снежинки:</b> {u['snowflakes']} | {p_toys} <b>Игрушки:</b> {u['toys']}\n"
        f"</blockquote>"
    )
    return text

def profile_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 Описание", callback_data="profile:bio")],
        [InlineKeyboardButton(text="⚙️ Дополнительное управление", callback_data="profile:settings")]
    ])

@dp.message(F.text.lower().in_({"профиль", "я", "мой профиль"}))
async def profile_cmd(message: Message):
    await check_child_attention(message.from_user.id)
    
    text = await build_profile_text(message.from_user.id)
    kb = profile_keyboard(message.from_user.id)
    
    u = await get_user(message.from_user.id)
    
    if u["avatar_id"]:
        try:
            await message.answer_photo(u["avatar_id"], caption=text, reply_markup=kb)
            return
        except: pass
        
    await message.answer(text, reply_markup=kb)

@dp.callback_query(F.data == "profile:bio")
async def profile_bio_cb(callback: CallbackQuery):
    u = await get_user(callback.from_user.id)
    bio_text = u["bio"] if u["bio"] else "У вас пока нет описания.\nЧтобы изменить его, используйте команду:\n<code>описание Ваш текст</code>"
    
    await callback.message.answer(
        f"📝 <b>Ваше описание:</b>\n\n"
        + quote(bio_text)
    )
    await callback.answer()

@dp.callback_query(F.data == "profile:settings")
async def profile_settings_cb(callback: CallbackQuery):
    await callback.message.answer(
        "⚙️ <b>Дополнительное управление:</b>\n\n"
        "Здесь вы можете изменить:\n"
        "🖼 <b>аватарки</b> — установить аватар\n"
        "✏️ <b>ник НовыйНик</b> — сменить ник\n"
        "📝 <b>описание Текст</b> — изменить описание\n"
        "🚻 <b>мой пол</b> — сменить пол\n\n"
        "💍 <b>брак</b> — посмотреть информацию о браке"
    )
    await callback.answer()

@dp.message(F.text.lower().startswith("описание "))
async def set_bio_cmd(message: Message):
    new_bio = message.text[len("описание "):].strip()
    if not new_bio:
        await message.answer("❌ Текст не может быть пустым.")
        return
    if len(new_bio) > 200:
        await message.answer("❌ Описание слишком длинное (макс. 200 символов).")
        return
        
    await update_user(message.from_user.id, bio=new_bio)
    await message.answer("✅ Описание профиля успешно обновлено!")

@dp.message(F.text.lower().in_({"баланс", "мой баланс", "деньги"}))
async def balance_cmd(message: Message):
    u = await get_user(message.from_user.id)
    await message.answer(
        f"💰 Баланс: <b>{fmt(u['balance'])}</b> монет\n"
        f"💎 Аурокристы: <b>{fmt(u['ncoins'])}</b>"
    )

@dp.message(F.text.lower().in_({"рейтинг", "мой рейтинг"}))
async def rating_cmd(message: Message):
    u = await get_user(message.from_user.id)
    rank_name, to_next = get_rank(u["rating"])
    await message.answer(
        f"⭐ Рейтинг: <b>{u['rating']}</b>\n"
        f"🎖 Ранг: <b>{rank_name}</b>\n"
        f"📈 До след. ранга: <b>{to_next if to_next else '—'}</b>"
    )

# =========================================================
# НАГРАДЫ
# =========================================================

@dp.message(F.text.lower().in_({"награды", "мои награды"}))
async def awards_cmd(message: Message):
    rows = await get_user_awards(message.from_user.id)
    if not rows:
        await message.answer(
            "🏅 <b>Наград пока нет</b>\n\n"
            "Любой игрок может выдать тебе награду:\n"
            "<code>выдать награду Ник | Название | Описание</code>"
        )
        return
    lines = [f"🏅 <b>ТВОИ НАГРАДЫ</b> ({len(rows)})", ""]
    for a in rows:
        lines.append(f"#{a['id']} " + award_display(a["title"], a["description"], a["granted_by_name"]))
    await message.answer("\n".join(lines))

@dp.message(F.text.lower().startswith("награды "))
async def awards_of_user_cmd(message: Message):
    ident = message.text[len("награды "):].strip()
    if not ident: return
    target = await get_user_by_identifier(ident)
    if not target:
        await message.answer("❌ Пользователь не найден.")
        return
    rows = await get_user_awards(target["user_id"])
    if not rows:
        await message.answer(f"🏅 У <b>{escape_html(target['nickname'])}</b> наград пока нет.")
        return
    lines = [f"🏅 <b>НАГРАДЫ {escape_html(target['nickname'])}</b> ({len(rows)})", ""]
    for a in rows:
        lines.append(f"#{a['id']} " + award_display(a["title"], a["description"], a["granted_by_name"]))
    await message.answer("\n".join(lines))

@dp.message(F.text.lower().startswith("выдать награду "))
async def grant_award_cmd(message: Message):
    raw = message.text[len("выдать награду "):].strip()
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) < 2:
        await message.answer("❌ Формат: <code>выдать награду Ник | Название | Описание</code>")
        return
    target_ident = parts[0]
    title = parts[1]
    description = parts[2] if len(parts) >= 3 else ""
    if not title or len(title) > AWARD_TITLE_MAX or len(description) > AWARD_DESC_MAX:
        await message.answer("❌ Проверьте длину названия и описания.")
        return
    target = await get_user_by_identifier(target_ident)
    if not target:
        await message.answer("❌ Пользователь не найден.")
        return
    if target["user_id"] == message.from_user.id:
        await message.answer("❌ Нельзя выдать награду самому себе.")
        return
    award_id = await grant_award(message.from_user.id, target["user_id"], title, description)
    try:
        giver = await get_user(message.from_user.id)
        await bot.send_message(target["user_id"], f"🏅 Тебе выдана награда <b>{escape_html(title)}</b> от {escape_html(giver['nickname'])}")
    except: pass
    await message.answer(f"✅ Награда выдана!\nID награды: <b>#{award_id}</b>")

@dp.message(F.text.lower().startswith("снять награду "))
async def revoke_award_cmd(message: Message):
    raw = message.text[len("снять награду "):].strip()
    if not raw.isdigit(): return
    award_id = int(raw)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM awards WHERE id=?", (award_id,))
        a = await cur.fetchone()
    if not a: return
    if a["granted_by"] != message.from_user.id and not is_admin(message.from_user.id): return
    await delete_award(award_id)
    await message.answer(f"✅ Награда #{award_id} снята.")

# =========================================================
# ЭКОНОМИКА
# =========================================================

@dp.message(F.text.lower().in_({"бонус", "ежедневный бонус"}))
async def bonus_cmd(message: Message):
    u = await get_user(message.from_user.id)
    now = datetime.now()
    if u["last_bonus"]:
        last = parse_dt(u["last_bonus"])
        if last and now - last < timedelta(days=1):
            await message.answer("⏳ Бонус уже забран.")
            return
    reward = random.randint(50, 200)
    await update_user(message.from_user.id, balance=cap_balance(u["balance"] + reward), total_earned=u["total_earned"] + reward, last_bonus=now_iso(), streak=u["streak"] + 1)
    await message.answer(f"🎁 Ежедневный бонус: <b>+{fmt(reward)} монет</b>!")

@dp.message(F.text.lower().in_({"работа", "поработать"}))
async def work_cmd(message: Message):
    u = await get_user(message.from_user.id)
    job = random.choice(["программист", "пекарь", "курьер", "дизайнер", "тестировщик", "сторож"])
    reward = random.randint(20, 120)
    await update_user(message.from_user.id, balance=cap_balance(u["balance"] + reward), rating=u["rating"] + random.randint(1, 3), total_earned=u["total_earned"] + reward)
    await message.answer(f"⚒ Ты поработал <b>{job}</b> и получил <b>{fmt(reward)} монет</b>!")

@dp.message(F.text.lower().in_({"фарм", "фармить"}))
async def farm_cmd(message: Message):
    u = await get_user(message.from_user.id)
    now = datetime.now()
    if u["last_farm"]:
        last = parse_dt(u["last_farm"])
        if last and now - last < timedelta(hours=1):
            await message.answer("⏳ Фарм еще не готов.")
            return
    reward = random.randint(100, 400)
    await update_user(message.from_user.id, ncoins=u["ncoins"] + reward, total_earned=u["total_earned"] + reward, last_farm=now_iso())
    await message.answer(f"💎 Ты нафармил <b>{fmt(reward)} Аурокристов</b>!")

@dp.message(F.text.lower().in_({"зарплата", "забрать зарплату"}))
async def salary_cmd(message: Message):
    u = await get_user(message.from_user.id)
    now = datetime.now()
    if u["salary_blocked"]:
        await message.answer("🚫 Зарплата заблокирована (оплати штраф).")
        return
    due = parse_dt(u["salary_due"])
    if due is None or now < due:
        await message.answer("⏳ Зарплата еще не наступила.")
        return
    amount = u["salary_amount"] or random.randint(100, 300)
    await update_user(message.from_user.id, balance=cap_balance(u["balance"] + amount), total_earned=u["total_earned"] + amount, salary_due=(now + timedelta(days=1)).isoformat(), salary_amount=random.randint(100, 300))
    await message.answer(f"💼 Ты забрал зарплату: <b>+{fmt(amount)} монет</b>!")

@dp.message(F.text.lower().in_({"оплатить штраф", "штраф"}))
async def pay_fine_cmd(message: Message):
    u = await get_user(message.from_user.id)
    if not u["salary_blocked"]: return
    fine = 300
    if u["balance"] < fine:
        await message.answer(f"❌ Недостаточно монет для штрафа ({fmt(fine)}).")
        return
    await update_user(message.from_user.id, balance=u["balance"] - fine, salary_blocked=0, salary_due=(datetime.now() + timedelta(days=1)).isoformat())
    await message.answer(f"✅ Штраф оплачен ({fmt(fine)} монет).")

# =========================================================
# БИЗНЕСЫ
# =========================================================

@dp.message(F.text.lower().in_({"бизнесы", "магазин бизнесов"}))
async def biz_shop_cmd(message: Message):
    u = await get_user(message.from_user.id)
    lines = ["🏢 <b>МАГАЗИН БИЗНЕСОВ</b>", ""]
    for num, (name, price_ncoins, income) in BIZ_SHOP.items():
        lines.append(f"<b>#{num}</b> {name}\n   💎 {fmt(price_ncoins)} Аурокристов\n   📈 Доход: {fmt(income)} монет/час")
    lines.append("")
    lines.append("🛒 <b>Купить:</b> <code>купить бизнес НОМЕР</code>")
    lines.append(f"\n💎 У тебя Аурокристов: <b>{fmt(u['ncoins'])}</b>")
    await message.answer(quote("\n".join(lines)))

@dp.message(F.text.lower().startswith("купить бизнес"))
async def biz_buy_cmd(message: Message):
    parts = message.text.split()
    if len(parts) < 3 or not parts[2].isdigit(): return
    num = int(parts[2])
    if num not in BIZ_SHOP:
        await message.answer("❌ Такого бизнеса нет. Смотри: <b>бизнесы</b>")
        return
    name, price_ncoins, income = BIZ_SHOP[num]
    u = await get_user(message.from_user.id)

    if u["ncoins"] < price_ncoins:
        await message.answer(f"❌ Не хватает Аурокристов. Нужно <b>{fmt(price_ncoins)}</b>, у тебя <b>{fmt(u['ncoins'])}</b>.")
        return
    
    await update_user(message.from_user.id, ncoins=u["ncoins"] - price_ncoins, biz_last_salary=now_iso(), biz_tax_paid=1, biz_last_tax=now_iso())
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO businesses (user_id, name, income) VALUES (?, ?, ?)", (message.from_user.id, name, income))
        await db.commit()
    await message.answer(quote(f"✅ Ты купил <b>{name}</b>!\n💳 Оплачено: 💎 {fmt(price_ncoins)} Аурокристов\n📈 Доход: {fmt(income)} монет/час"))

@dp.message(F.text.lower().in_({"мои бизнесы", "список бизнесов"}))
async def my_biz_cmd(message: Message):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM businesses WHERE user_id=? ORDER BY id", (message.from_user.id,))
        rows = await cur.fetchall()
    if not rows:
        await message.answer("🏢 У тебя пока нет бизнесов.\nСмотри: <b>бизнесы</b>")
        return
    
    kb_buttons = []
    for r in rows:
        kb_buttons.append([InlineKeyboardButton(text=f"📈 {r['name']} ({fmt(r['income'])}/ч)", callback_data=f"biz:view:{r['id']}")])
    
    kb = InlineKeyboardMarkup(inline_keyboard=kb_buttons)
    await message.answer("🏢 <b>МОИ БИЗНЕСЫ</b>\n\nВыбери бизнес, чтобы посмотреть карточку:", reply_markup=kb)

@dp.callback_query(F.data.startswith("biz:view:"))
async def biz_view_callback(callback: CallbackQuery):
    try:
        await callback.message.edit_text(await build_biz_card(callback.from_user.id), reply_markup=biz_card_keyboard(show_back=True))
    except:
        await callback.message.answer(await build_biz_card(callback.from_user.id), reply_markup=biz_card_keyboard(show_back=True))
    await callback.answer()

def biz_card_keyboard(show_back: bool = False) -> InlineKeyboardMarkup:
    kb = [
        [InlineKeyboardButton(text="💸 Оплатить налог", callback_data="biz:tax")],
        [InlineKeyboardButton(text="🏗 Прокачать", callback_data="biz:upgrade"), InlineKeyboardButton(text="🔄 Обновить", callback_data="biz:refresh")]
    ]
    if show_back:
        kb.append([InlineKeyboardButton(text="⬅️ К списку бизнесов", callback_data="biz:list")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

@dp.callback_query(F.data == "biz:list")
async def biz_list_callback(callback: CallbackQuery):
    await my_biz_cmd(callback.message)
    await callback.answer()

async def build_biz_card(user_id: int) -> str:
    u = await get_user(user_id)
    level = u["biz_level"] or 1
    salary = biz_salary_per_hour(level)
    tax = biz_tax_amount(level)
    upgrade_cost = biz_next_level_cost(level)
    
    tax_status = "✅ оплачен" if u["biz_tax_paid"] else "⚠️ <b>не оплачен (доход остановлен)</b>"
    
    return (
        "🏢 <b>КАРТОЧКА БИЗНЕСА</b>\n\n"
        + quote(
            f"🏗 Уровень: <b>{level}</b>\n"
            f"📈 Доход: <b>{fmt(salary)}</b> монет/час\n"
            f"💸 Налог: <b>{fmt(tax)}</b> монет (раз в 2ч)\n"
            f"🍃 Для прокачки: <b>💎 {fmt(upgrade_cost)}</b> Аурокристов (у тебя {fmt(u['ncoins'])})\n\n"
            f"💰 Доход начисляется автоматически каждую минуту!\n"
            f"🧾 Статус налога: {tax_status}"
        )
    )

@dp.message(F.text.lower() == "бизнес")
async def biz_card_cmd(message: Message):
    await message.answer(await build_biz_card(message.from_user.id), reply_markup=biz_card_keyboard(show_back=True))

@dp.callback_query(F.data == "biz:refresh")
async def biz_refresh_callback(callback: CallbackQuery):
    try:
        await callback.message.edit_text(await build_biz_card(callback.from_user.id), reply_markup=biz_card_keyboard(show_back=True))
    except Exception:
        pass
    await callback.answer("🔄 Обновлено")

@dp.callback_query(F.data == "biz:tax")
async def biz_tax_callback(callback: CallbackQuery):
    u = await get_user(callback.from_user.id)
    if u["biz_tax_paid"]:
        await callback.answer("✅ Налог уже оплачен.", show_alert=True)
        return
    level = u["biz_level"] or 1
    tax = biz_tax_amount(level)
    if u["balance"] < tax:
        await callback.answer(f"❌ Не хватает монет.", show_alert=True)
        return
    await update_user(callback.from_user.id, balance=u["balance"] - tax, biz_tax_paid=1, biz_last_tax=now_iso(), biz_last_salary=now_iso())
    await callback.answer(f"🧾 Налог оплачен: -{fmt(tax)}!", show_alert=True)
    try:
        await callback.message.edit_text(await build_biz_card(callback.from_user.id), reply_markup=biz_card_keyboard(show_back=True))
    except Exception:
        pass

@dp.callback_query(F.data == "biz:upgrade")
async def biz_upgrade_callback(callback: CallbackQuery):
    u = await get_user(callback.from_user.id)
    level = u["biz_level"] or 1
    cost = biz_next_level_cost(level)
    if u["ncoins"] < cost:
        await callback.answer(f"❌ Не хватает Аурокристов. Нужно 💎 {fmt(cost)}.", show_alert=True)
        return
    await update_user(callback.from_user.id, ncoins=u["ncoins"] - cost, biz_level=level + 1)
    await callback.answer(f"🏗 Уровень {level + 1}! Доход: {fmt(biz_salary_per_hour(level + 1))}/час", show_alert=True)
    try:
        await callback.message.edit_text(await build_biz_card(callback.from_user.id), reply_markup=biz_card_keyboard(show_back=True))
    except Exception:
        pass

# =========================================================
# ПИТОМЦЫ
# =========================================================

@dp.message(F.text.lower().in_({"питомцы", "приют", "магазин питомцев"}))
async def pets_shop_cmd(message: Message):
    lines = ["🐾 <b>ПРИЮТ ПИТОМЦЕВ</b>", ""]
    for kind, (emoji, name) in PET_KINDS.items():
        lines.append(f"{emoji} <b>{name}</b> — <code>купить питомца {kind}</code>")
    lines.append("")
    lines.append("🛒 Цена: <b>1000 монет</b> за питомца")
    await message.answer(quote("\n".join(lines)))

@dp.message(F.text.lower().startswith("купить питомца"))
async def pet_buy_cmd(message: Message):
    parts = message.text.split()
    if len(parts) < 3:
        await message.answer("❌ Формат: <code>купить питомца лиса</code>")
        return
    kind = parts[2].lower()
    if kind not in PET_KINDS:
        await message.answer("❌ Такого питомца нет. Смотри: <b>питомцы</b>")
        return
    u = await get_user(message.from_user.id)
    price = 1000
    if u["balance"] < price:
        await message.answer(f"❌ Не хватает монет. Нужно <b>{fmt(price)}</b>.")
        return
    emoji, name = PET_KINDS[kind]
    await update_user(message.from_user.id, balance=u["balance"] - price)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO pets (user_id, name, kind, born_at) VALUES (?, ?, ?, ?)", (message.from_user.id, name, kind, now_iso()))
        await db.commit()
    await message.answer(f"✅ Ты купил питомца {emoji} <b>{name}</b>!\n✏️ Переименуй: <code>назвать питомца НовоеИмя</code>")

@dp.message(F.text.lower().in_({"мои питомцы", "список питомцев"}))
async def my_pets_cmd(message: Message):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM pets WHERE user_id=? ORDER BY id", (message.from_user.id,))
        rows = await cur.fetchall()
    if not rows:
        await message.answer("🐾 У тебя пока нет питомцев.\nСмотри: <b>питомцы</b>")
        return
    lines = ["🐾 <b>МОИ ПИТОМЦЫ</b>", ""]
    for r in rows:
        e = pet_emoji(r["kind"])
        lines.append(f"{e} <b>{escape_html(r['name'])}</b> ({pet_kind_name(r['kind'])})\n   ❤️ {love_state(r['love'])} | 🍽 {hunger_state(r['hunger'])}")
    lines.append("")
    lines.append("🔍 Посмотреть: <code>питомец Имя</code>")
    await message.answer("\n".join(lines))

@dp.message(F.text.lower().startswith("питомец ") & ~F.text.lower().startswith("питомцы"))
async def pet_view_cmd(message: Message):
    name = message.text[len("питомец "):].strip()
    if not name: return
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM pets WHERE user_id=? AND name=?", (message.from_user.id, name))
        r = await cur.fetchone()
    if not r:
        await message.answer(f"❌ Питомец <b>{escape_html(name)}</b> не найден.")
        return
    e = pet_emoji(r["kind"])
    born = parse_dt(r["born_at"])
    born_text = fmt_date_ru(born) if born else "—"
    await message.answer(
        f"{e} <b>{escape_html(r['name'])}</b>\n\n"
        f"🐾 Вид: <b>{pet_kind_name(r['kind'])}</b>\n"
        f"❤️ Любовь: {love_state(r['love'])} ({r['love']})\n"
        f"🤝 Доверие: <b>{r['trust']}</b>\n"
        f"🍽 Голод: {hunger_state(r['hunger'])} ({r['hunger']})\n"
        f"🎂 День рождения: <b>{born_text}</b>\n\n"
        "🔧 <b>Действия:</b>\n🍖 <b>покормить</b>\n🤚 <b>погладить</b>\n🎾 <b>поиграть</b>\n✏️ <b>назвать питомца НовоеИмя</b>"
    )

async def _pet_interact(message: Message, action: str):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM pets WHERE user_id=? ORDER BY id LIMIT 1", (message.from_user.id,))
        r = await cur.fetchone()
    if not r:
        await message.answer("🐾 У тебя нет питомцев.")
        return
    now = datetime.now()
    last = parse_dt(r["last_interact"])
    if last and now - last < PET_COOLDOWN:
        left = PET_COOLDOWN - (now - last)
        await message.answer(f"⏳ Питомец отдыхает. Через {fmt_duration(left)}.")
        return

    love, trust, hunger = r["love"], r["trust"], r["hunger"]
    msg = ""
    if action == "feed":
        hunger = min(100, hunger + 25)
        love = min(100, love + 5)
        msg = "🍖 Ты покормил питомца! Голод снижен."
    elif action == "pet":
        love = min(100, love + 10)
        trust = min(100, trust + 5)
        msg = "🤚 Ты погладил питомца! Он доволен."
    elif action == "play":
        love = min(100, love + 8)
        hunger = max(0, hunger - 10)
        msg = "🎾 Ты поиграл с питомцем! Весело!"

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE pets SET love=?, trust=?, hunger=?, last_interact=? WHERE id=?", (love, trust, hunger, now_iso(), r["id"]))
        await db.commit()
    await message.answer(f"{msg}\n❤️ Любовь: <b>{love}</b> | 🍽 Голод: <b>{hunger}</b>")

@dp.message(F.text.lower() == "покормить")
async def pet_feed_cmd(message: Message):
    await _pet_interact(message, "feed")

@dp.message(F.text.lower() == "погладить")
async def pet_pet_cmd(message: Message):
    await _pet_interact(message, "pet")

@dp.message(F.text.lower() == "поиграть")
async def pet_play_cmd(message: Message):
    await _pet_interact(message, "play")

@dp.message(F.text.lower().startswith("назвать питомца "))
async def pet_rename_cmd(message: Message):
    new_name = message.text[len("назвать питомца "):].strip()
    if not new_name:
        await message.answer("❌ Формат: <code>назвать питомца НовоеИмя</code>")
        return
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT id FROM pets WHERE user_id=? ORDER BY id LIMIT 1", (message.from_user.id,))
        r = await cur.fetchone()
        if not r:
            await message.answer("🐾 У тебя нет питомцев.")
            return
        await db.execute("UPDATE pets SET name=? WHERE id=?", (new_name, r["id"]))
        await db.commit()
    await message.answer(f"✅ Питомец переименован в <b>{escape_html(new_name)}</b>!")

# =========================================================
# ПОДАРКИ
# =========================================================

@dp.message(F.text.lower().in_({"подарки", "магазин подарков"}))
async def gifts_shop_cmd(message: Message):
    lines = ["🎁 <b>МАГАЗИН ПОДАРКОВ</b>", ""]
    for name, (emoji, price) in GIFTS.items():
        lines.append(f"{emoji} <b>{name}</b> — {fmt(price)} монет")
    lines.append("")
    lines.append("🎁 <b>Подарить:</b> <code>подарить @ник роза Подпись</code>")
    lines.append("🎁 <b>Себе:</b> <code>подарить себе роза Подпись</code>")
    lines.append("🎁 <b>Реплаем:</b> ответь на сообщение: <code>подарить роза Подпись</code>")
    lines.append("💸 <b>Продать:</b> <code>продать подарок роза</code> (за 50%)")
    await message.answer("\n".join(lines))

@dp.message(F.text.lower().startswith("подарить "))
async def gift_send_cmd(message: Message):
    parts = message.text.split(maxsplit=2)
    
    if message.reply_to_message:
        target_id = message.reply_to_message.from_user.id
        target_user = await get_user(target_id)
        
        if len(parts) == 2:
            gift_name = parts[1].lower()
            caption = ""
        elif len(parts) >= 3:
            gift_name = parts[1].lower()
            caption = parts[2]
        else:
            await message.answer("❌ Формат: <code>подарить кольцо Подпись</code> (в ответ на сообщение)")
            return
            
        target_name = target_user['nickname']
    else:
        if len(parts) < 3:
            await message.answer("❌ Формат: <code>подарить @ник роза Подпись</code>\nИли ответь на сообщение и напиши: <code>подарить роза Подпись</code>")
            return
            
        target_ident = parts[1]
        gift_name = parts[2].lower()
        
        split_all = message.text.split(maxsplit=3)
        caption = split_all[3] if len(split_all) >= 4 else ""
        
        if target_ident.lower() == "себе":
            target_id = message.from_user.id
            target_user = await get_user(target_id)
        else:
            target_user = await get_user_by_identifier(target_ident)
            if not target_user:
                await message.answer(f"❌ Пользователь <b>{escape_html(target_ident)}</b> не найден в базе бота.")
                return
            target_id = target_user["user_id"]
            
        target_name = target_user['nickname']

    if gift_name not in GIFTS:
        await message.answer(f"❌ Такого подарка нет. Доступные: {', '.join(GIFTS.keys())}")
        return
        
    err = check_caption(caption)
    if err:
        await message.answer(err)
        return

    emoji, price = GIFTS[gift_name]
    u = await get_user(message.from_user.id)
    if u["balance"] < price:
        await message.answer(f"❌ Не хватает монет. Нужно <b>{fmt(price)}</b>.")
        return

    await update_user(message.from_user.id, balance=u["balance"] - price)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("INSERT INTO gifts (user_id, sender_id, name, caption, created_at) VALUES (?, ?, ?, ?, ?)", (target_id, message.from_user.id, gift_name, caption, now_iso()))
        await db.commit()

    await message.answer(f"✅ Подарок {emoji} <b>{gift_name}</b> отправлен игроку <b>{escape_html(target_name)}</b>!\n💳 Стоимость: {fmt(price)} монет")

@dp.message(F.text.lower().startswith("продать подарок "))
async def gift_sell_cmd(message: Message):
    gift_name = message.text[len("продать подарок "):].strip().lower()
    if gift_name not in GIFTS:
        await message.answer("❌ Такого подарка нет.")
        return
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT id FROM gifts WHERE user_id=? AND name=? ORDER BY id LIMIT 1", (message.from_user.id, gift_name))
        r = await cur.fetchone()
        if not r:
            await message.answer("❌ У тебя нет такого подарка.")
            return
        await db.execute("DELETE FROM gifts WHERE id=?", (r["id"],))
        await db.commit()

    refund = GIFTS[gift_name][1] // 2
    u = await get_user(message.from_user.id)
    await update_user(message.from_user.id, balance=cap_balance(u["balance"] + refund))
    await message.answer(f"💸 Подарок продан за <b>{fmt(refund)} монет</b> (50%).")

@dp.message(F.text.lower().in_({"мои подарки", "полученные подарки"}))
async def my_gifts_cmd(message: Message):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "SELECT g.name, g.caption, g.created_at, COALESCE(s.nickname, s.username, 'неизвестно') AS sender "
            "FROM gifts g LEFT JOIN users s ON s.user_id = g.sender_id "
            "WHERE g.user_id=? ORDER BY g.id DESC",
            (message.from_user.id,),
        )
        rows = await cur.fetchall()
    if not rows:
        await message.answer("🎁 У тебя пока нет подарков.")
        return
    lines = ["🎁 <b>МОИ ПОДАРКИ</b>", ""]
    for g in rows:
        e = gift_emoji(g["name"])
        line = f"{e} <b>{g['name']}</b> — от <b>{escape_html(g['sender'])}</b>"
        if g["created_at"]:
            dt = parse_dt(g["created_at"])
            if dt: line += f" ({dt.strftime('%d.%m.%Y')})"
        lines.append(line)
        if g["caption"]:
            lines.append(f"   💌 <i>{escape_html(g['caption'])}</i>")
    await message.answer("\n".join(lines))

# =========================================================
# НИК / АВАТАРКА / ПЕРЕВОД / ВЫДАЧА
# =========================================================

@dp.message(F.text.lower().startswith("ник "))
async def nick_cmd(message: Message):
    new_nick = message.text[4:].strip()
    if not new_nick or len(new_nick) > 32:
        await message.answer("❌ Ник должен быть от 1 до 32 символов.")
        return
    await update_user(message.from_user.id, nickname=new_nick)
    await message.answer(f"✅ Ник изменён на <b>{escape_html(new_nick)}</b>!")

@dp.message(F.text.lower() == "аватарки")
async def avatar_cmd(message: Message):
    if message.chat.type != ChatType.PRIVATE:
        await message.answer("🖼 Аватарку можно ставить только в личке с ботом.")
        return
    await message.answer("🖼 Отправь фото с подписью <code>аватар</code>, чтобы установить аватарку.")

@dp.message(F.photo & F.caption & F.caption.lower().startswith("аватар"))
async def avatar_set_cmd(message: Message):
    if message.chat.type != ChatType.PRIVATE: return
    file_id = message.photo[-1].file_id
    await update_user(message.from_user.id, avatar_id=file_id)
    await message.answer("✅ Аватарка установлена!")

@dp.message(F.text.lower().startswith("перевод "))
async def transfer_cmd(message: Message):
    parts = message.text.split()
    if len(parts) < 3:
        await message.answer("❌ Формат: <code>перевод Ник Сумма</code>")
        return
    target, amount_str = parts[1], parts[2]
    if not amount_str.isdigit():
        await message.answer("❌ Сумма должна быть числом.")
        return
    amount = int(amount_str)
    if amount <= 0:
        await message.answer("❌ Сумма должна быть больше нуля.")
        return

    target_user = await get_user_by_identifier(target)
    if not target_user:
        await message.answer("❌ Пользователь не найден.")
        return
    if target_user["user_id"] == message.from_user.id:
        await message.answer("❌ Нельзя перевести самому себе.")
        return

    u = await get_user(message.from_user.id)
    if u["balance"] < amount:
        await message.answer(f"❌ Недостаточно монет. У тебя <b>{fmt(u['balance'])}</b>.")
        return

    await update_user(message.from_user.id, balance=u["balance"] - amount)
    await update_user(target_user["user_id"], balance=cap_balance(target_user["balance"] + amount))
    await message.answer(f"💸 Ты перевёл <b>{fmt(amount)}</b> монет игроку <b>{escape_html(target_user['nickname'])}</b>!")

@dp.message(F.text.lower().startswith("выдать всем "))
async def give_all_cmd(message: Message):
    parts = message.text.split()
    if len(parts) < 3 or not parts[2].isdigit():
        await message.answer("❌ Формат: <code>выдать всем Сумма</code>")
        return
    amount = int(parts[2])
    if amount <= 0:
        await message.answer("❌ Сумма должна быть больше нуля.")
        return

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT COUNT(*) FROM users")
        total_users = (await cur.fetchone())[0]
        await db.execute("UPDATE users SET balance = MIN(balance + ?, ?)", (amount, MAX_BALANCE))
        await db.commit()

    await message.answer(f"🎉 Ты выдал по <b>{fmt(amount)}</b> монет всем <b>{total_users}</b> игрокам!\n💸 Потрачено: <b>0</b> (начислено из воздуха).")

@dp.message(F.text.lower().startswith("выдать ") & ~F.text.lower().startswith("выдать всем") & ~F.text.lower().startswith("выдать награду"))
async def give_cmd(message: Message):
    parts = message.text.split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("❌ Формат: <code>выдать Сумма</code> (себе или в ответ на сообщение)")
        return
    amount = int(parts[1])
    if amount <= 0:
        await message.answer("❌ Сумма должна быть больше нуля.")
        return

    if message.reply_to_message:
        target_id = message.reply_to_message.from_user.id
        if target_id == message.from_user.id:
            await message.answer("❌ Нельзя выдать монеты самому себе.")
            return
        target_user = await get_user(target_id)
        
        await update_user(target_id, balance=cap_balance(target_user["balance"] + amount))
        
        await message.answer(f"💸 Ты выдал <b>{fmt(amount)}</b> монет игроку <b>{escape_html(target_user['nickname'])}</b>!")
    else:
        u = await get_user(message.from_user.id)
        await update_user(message.from_user.id, balance=cap_balance(u["balance"] + amount), total_earned=u["total_earned"] + amount)
        await message.answer(f"💸 Ты выдал себе <b>{fmt(amount)}</b> монет!")

# =========================================================
# КАЗИНО / РУЛЕТКА
# =========================================================

@dp.message(F.text.lower().startswith("казино"))
async def casino_cmd(message: Message):
    parts = message.text.split()
    u = await get_user(message.from_user.id)
    if len(parts) < 2:
        await message.answer("❌ Формат: <code>казино Сумма</code> или <code>казино все</code>")
        return
    arg = parts[1].lower()
    if arg == "все":
        bet = u["balance"]
    elif arg.isdigit():
        bet = int(arg)
    else:
        await message.answer("❌ Некорректная сумма.")
        return

    if bet <= 0 or bet > u["balance"]:
        await message.answer("❌ Недостаточно монет для ставки.")
        return

    msg = await message.answer("🎰 Крутим слоты...")
    for _ in range(3):
        await asyncio.sleep(0.6)
        await msg.edit_text(f"🎰 {random.choice(['🍒', '🍋', '💎', '7️⃣'])} {random.choice(['🍒', '🍋', '💎', '7️⃣'])} {random.choice(['🍒', '🍋', '💎', '7️⃣'])}")

    win = random.random() < 0.45
    if win:
        reward = bet
        await update_user(message.from_user.id, balance=cap_balance(u["balance"] + reward), total_earned=u["total_earned"] + reward, casino_wins=u["casino_wins"] + 1)
        await msg.edit_text(f"🎰 <b>Джекпот!</b>\n\nТы выиграл <b>+{fmt(reward)}</b> монет!")
    else:
        await update_user(message.from_user.id, balance=u["balance"] - bet, casino_losses=u["casino_losses"] + 1)
        await msg.edit_text(f"🎰 <b>Проигрыш.</b>\n\nТы потерял <b>-{fmt(bet)}</b> монет.")

@dp.message(F.text.lower().startswith("рулетка"))
async def roulette_cmd(message: Message):
    parts = message.text.split()
    if len(parts) < 3:
        await message.answer("❌ Формат: <code>рулетка Сумма чёт</code> или <code>рулетка Сумма нечет</code>")
        return
    amount_str, choice = parts[1], parts[2].lower()
    if not amount_str.isdigit():
        await message.answer("❌ Сумма должна быть числом.")
        return
    bet = int(amount_str)
    if choice not in ("чёт", "чет", "нечет", "нечёт"):
        await message.answer("❌ Выбери <b>чёт</b> или <b>нечет</b>.")
        return
    u = await get_user(message.from_user.id)
    if bet <= 0 or bet > u["balance"]:
        await message.answer("❌ Недостаточно монет для ставки.")
        return

    number = random.randint(0, 36)
    is_even = number % 2 == 0 and number != 0
    user_even = choice in ("чёт", "чет")

    if (user_even and is_even) or (not user_even and not is_even and number != 0):
        reward = bet
        await update_user(message.from_user.id, balance=cap_balance(u["balance"] + reward), total_earned=u["total_earned"] + reward)
        await message.answer(f"🎲 Выпало <b>{number}</b>.\n🎉 Ты выиграл <b>+{fmt(reward)}</b> монет!")
    else:
        await update_user(message.from_user.id, balance=u["balance"] - bet)
        await message.answer(f"🎲 Выпало <b>{number}</b>.\n😢 Ты проиграл <b>-{fmt(bet)}</b> монет.")

# =========================================================
# ТОП / ВОЗРАСТ / ВИП / ОТКЛИК
# =========================================================

@dp.message(F.text.lower() == "топ")
async def top_cmd(message: Message):
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT nickname, balance, rating FROM users ORDER BY balance DESC LIMIT 10")
        rows = await cur.fetchall()
    if not rows:
        await message.answer("🏆 Топ пока пуст.")
        return
    lines = ["🏆 <b>ТОП ИГРОКОВ</b>", ""]
    for i, r in enumerate(rows, 1):
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, f"{i}.")
        lines.append(f"{medal} <b>{escape_html(r['nickname'])}</b> — {fmt(r['balance'])} монет (⭐ {r['rating']})")
    await message.answer("\n".join(lines))

@dp.message(F.text.lower() == "возраст")
async def age_cmd(message: Message):
    delta = datetime.now() - BIRTH_DATE
    if delta.total_seconds() < 0:
        text = f"🎂 Аурорикс родился {fmt_date_ru(BIRTH_DATE)} и ещё не отметил день рождения."
    else:
        days = delta.days
        text = f"🎂 Аурорикс родился {fmt_date_ru(BIRTH_DATE)}.\n📅 Прожито: <b>{days}</b> дней."
    await message.answer(text)

@dp.message(F.text.lower() == "вип")
async def vip_cmd(message: Message):
    u = await get_user(message.from_user.id)
    if u["vip"]:
        await message.answer("👑 У тебя уже есть <b>VIP</b>!")
        return
    price = 10000
    if u["balance"] < price:
        await message.answer(f"❌ VIP стоит <b>{fmt(price)}</b> монет.")
        return
    await update_user(message.from_user.id, balance=u["balance"] - price, vip=1)
    await message.answer("👑 Поздравляем! Теперь у тебя есть <b>VIP</b>!")

@dp.message(F.text.lower().in_({"ауро", "ауро!"}))
async def auro_call_cmd(message: Message):
    await message.answer(
        random.choice([
            "🌀 Ауро тут! Чем помочь?",
            "💡 Я слушаю! Напиши <b>аурорикс</b> для меню.",
            "✨ Аурорикс на связи!",
        ])
    )
# =========================================================
# ЗАПУСК
# =========================================================

@dp.startup()
async def on_startup():
    # Эта функция сработает ТОЛЬКО когда бот уже подключился к Telegram
    asyncio.create_task(background_tasks())
    print("⚙️ Фоновые задачи (доход, налоги, дети) успешно запущены!")

async def main():
    await migrate_db()
    await start_web_server()
    print("✅ Бот Аурорикс запущен (менеджер + игры)")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
# 
