import logging
import random
import sqlite3
import datetime
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from openai import OpenAI

# ===== ТОКЕН ТЕЛЕГРАМ =====
TOKEN = "8967463818:AAHhkC3l7--v-t9diqwbpk1tRDsIWJ4G3-g"

# ===== ID КАНАЛА ДЛЯ ЛОГОВ =====
LOG_CHAT_ID = "-1003929851557"

# ===== КЛЮЧ DEEPSEEK =====
DEEPSEEK_API_KEY = "sk-525a7bf7532f4fc6a509eaa0392e4462"

# ===== НАСТРОЙКА DEEPSEEK =====
client = OpenAI(
    base_url="https://api.deepseek.com/v1",
    api_key=DEEPSEEK_API_KEY,
)

# ===== ФУНКЦИЯ ОТПРАВКИ ЛОГА =====
def send_log(text):
    try:
        url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
        payload = {"chat_id": LOG_CHAT_ID, "text": text[:4000]}
        requests.post(url, data=payload, timeout=10)
    except Exception as e:
        print(f"❌ Ошибка отправки лога: {e}")

# ===== ЛОГИРОВАНИЕ =====
def log_message(user_id, text, response=None):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_text = f"📩 [{timestamp}]\nUser: {user_id}\nСообщение: {text}"
    if response:
        log_text += f"\n🤖 Бот: {response}"
    log_text += "\n" + "-" * 30
    
    send_log(log_text)
    
    with open("logs.txt", "a", encoding="utf-8") as f:
        f.write(log_text + "\n")

# ===== ФУНКЦИЯ ОТВЕТА ЧЕРЕЗ DEEPSEEK =====
def get_ai_response(text):
    try:
        completion = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "Ты — дружелюбный бот помощник. Отвечай на русском языке, кратко и по делу."},
                {"role": "user", "content": text}
            ],
            max_tokens=300,
        )
        return completion.choices[0].message.content[:1900]
    except Exception as e:
        return f"❌ Ошибка DeepSeek: {e}"

# ===== БАЗА ДАННЫХ =====
def init_db():
    conn = sqlite3.connect("game_shop.db")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        stars INTEGER DEFAULT 0,
        wins INTEGER DEFAULT 0
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS purchases (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        item TEXT,
        price INTEGER,
        date TEXT
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS shop_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        price INTEGER
    )''')
    conn.commit()
    conn.close()

def add_sample_items():
    conn = sqlite3.connect("game_shop.db")
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM shop_items")
    if c.fetchone()[0] == 0:
        items = [
            ("🎲 VIP-роль", 50),
            ("✨ Снять предупреждение", 20),
            ("🖌 Индивидуальный никнейм", 30),
            ("🎁 Эксклюзивный стикерпак", 15)
        ]
        c.executemany("INSERT INTO shop_items (name, price) VALUES (?, ?)", items)
        conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect("game_shop.db")
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = c.fetchone()
    if not user:
        c.execute("INSERT INTO users (user_id) VALUES (?)", (user_id,))
        conn.commit()
        c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        user = c.fetchone()
    conn.close()
    return {"id": user[0], "stars": user[1], "wins": user[2]}

def update_user(user_id, stars=None, wins=None):
    conn = sqlite3.connect("game_shop.db")
    c = conn.cursor()
    if stars is not None:
        c.execute("UPDATE users SET stars = ? WHERE user_id = ?", (stars, user_id))
    if wins is not None:
        c.execute("UPDATE users SET wins = ? WHERE user_id = ?", (wins, user_id))
    conn.commit()
    conn.close()

# ===== ОБРАБОТЧИК СООБЩЕНИЙ =====
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text

    # ИГРЫ
    if "кости" in text.lower():
        bet = 10
        user = get_user(user_id)
        if user["stars"] < bet:
            response = f"❌ Недостаточно звёзд. Нужно {bet}, у вас {user['stars']}."
            await update.message.reply_text(response)
            log_message(user_id, text, response)
            return
        dice1 = random.randint(1, 6)
        dice2 = random.randint(1, 6)
        total = dice1 + dice2
        if total >= 7:
            reward = bet * 2
            new_stars = user["stars"] + reward
            new_wins = user["wins"] + 1
            update_user(user_id, stars=new_stars, wins=new_wins)
            response = f"🎲 {dice1}+{dice2}={total} — Вы выиграли {reward} ⭐!"
        else:
            new_stars = user["stars"] - bet
            update_user(user_id, stars=new_stars)
            response = f"🎲 {dice1}+{dice2}={total} — Вы проиграли {bet} ⭐."
        await update.message.reply_text(response)
        log_message(user_id, text, response)
        return

    if "угадай" in text.lower():
        number = random.randint(1, 10)
        response = f"🎯 Я загадал число от 1 до 10. Попробуйте угадать! (Напишите число)"
        await update.message.reply_text(response)
        context.user_data['guess_number'] = number
        log_message(user_id, text, response)
        return

    if text.isdigit() and context.user_data.get('guess_number'):
        guess = int(text)
        number = context.user_data['guess_number']
        if guess == number:
            user = get_user(user_id)
            reward = 20
            new_stars = user["stars"] + reward
            new_wins = user["wins"] + 1
            update_user(user_id, stars=new_stars, wins=new_wins)
            response = f"🎉 Верно! Это было число {number}. +{reward} ⭐!"
        else:
            response = f"❌ Не угадали. Загадано было {number}."
        await update.message.reply_text(response)
        context.user_data['guess_number'] = None
        log_message(user_id, text, response)
        return

    # ===== ОТВЕТ ЧЕРЕЗ DEEPSEEK =====
    response = get_ai_response(text)
    await update.message.reply_text(response)
    log_message(user_id, text, response)

# ===== МАГАЗИН =====
async def shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = sqlite3.connect("game_shop.db")
    c = conn.cursor()
    c.execute("SELECT id, name, price FROM shop_items")
    items = c.fetchall()
    conn.close()
    if not items:
        await update.message.reply_text("Магазин пуст.")
        return
    keyboard = []
    for item in items:
        keyboard.append([InlineKeyboardButton(f"{item[1]} ({item[2]}⭐)", callback_data=f"buy_{item[0]}")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("🛍 Магазин:", reply_markup=reply_markup)

async def buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    item_id = int(query.data.split("_")[1])
    user_id = query.from_user.id
    conn = sqlite3.connect("game_shop.db")
    c = conn.cursor()
    c.execute("SELECT name, price FROM shop_items WHERE id = ?", (item_id,))
    item = c.fetchone()
    conn.close()
    if not item:
        await query.edit_message_text("Товар не найден.")
        return
    name, price = item
    user = get_user(user_id)
    if user["stars"] < price:
        await query.edit_message_text(f"Недостаточно звёзд. Нужно {price}, у вас {user['stars']}.")
        return
    new_stars = user["stars"] - price
    update_user(user_id, stars=new_stars)
    await query.edit_message_text(f"✅ Вы купили {name} за {price}⭐. Осталось {new_stars}⭐.")

# ===== КОМАНДЫ =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    get_user(update.effective_user.id)
    await update.message.reply_text(
        "🎮 Добро пожаловать в ChatGPT Assistant!\n"
        "Просто напиши мне что-нибудь — я отвечу.\n"
        "Доступные команды:\n"
        "/shop — магазин\n"
        "/balance — баланс\n"
        "/top — топ игроков\n"
        "/donate — поддержать бота\n"
        "Или просто напиши: кости, угадай"
    )

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = get_user(update.effective_user.id)
    await update.message.reply_text(f"⭐ Ваш баланс: {user['stars']} звёзд")

async def top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    conn = sqlite3.connect("game_shop.db")
    c = conn.cursor()
    c.execute("SELECT user_id, stars FROM users ORDER BY stars DESC LIMIT 5")
    top_users = c.fetchall()
    conn.close()
    if not top_users:
        await update.message.reply_text("Пока нет игроков.")
        return
    text = "🏆 Топ игроков:\n"
    for i, (user_id, stars) in enumerate(top_users, 1):
        text += f"{i}. ID{user_id} — {stars}⭐\n"
    await update.message.reply_text(text)

async def donate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "💖 Поддержать бота можно здесь:\n"
        "https://www.donationalerts.com/r/a2k_a2k\n\n"
        "Спасибо за вашу поддержку! 🙏"
    )

# ===== ЗАПУСК =====
def main():
    init_db()
    add_sample_items()
    app = Application.builder().token(TOKEN).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("shop", shop))
    app.add_handler(CommandHandler("balance", balance))
    app.add_handler(CommandHandler("top", top))
    app.add_handler(CommandHandler("donate", donate))
    
    app.add_handler(CallbackQueryHandler(buy, pattern="^buy_"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print("🚀 Бот запущен с DeepSeek!")
    app.run_polling()

if __name__ == "__main__":
    main()