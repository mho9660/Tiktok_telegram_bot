
import os
import hashlib
from flask import Flask, request
import telebot

TOKEN = os.getenv("BOT_TOKEN")
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")

if not TOKEN or not RENDER_URL:
    raise RuntimeError("Missing BOT_TOKEN or RENDER_EXTERNAL_URL")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

SECRET = hashlib.sha256(TOKEN.encode()).hexdigest()[:32]

@app.route("/", methods=["GET"])
def home():
    return "TikTok Telegram Bot is running!"

@app.route("/webhook", methods=["POST"])
def webhook():
    secret = request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token"
    )

    if secret != SECRET:
        return "Unauthorized", 403

    update = telebot.types.Update.de_json(
        request.get_data().decode("utf-8")
    )
    bot.process_new_updates([update])
    return "OK", 200

@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(
        message,
        "مرحباً بك في بوت معلومات TikTok 👋\n\n"
        "أرسل اسم المستخدم لمعرفة المعلومات العامة المتاحة."
    )

@bot.message_handler(func=lambda message: True)
def get_info(message):
    username = message.text.strip().lstrip("@")

    bot.reply_to(
        message,
        f"تم استلام اسم المستخدم: @{username}\n"
        "سيتم تطوير خدمة عرض المعلومات العامة للحساب."
    )

bot.remove_webhook()
bot.set_webhook(
    url=RENDER_URL.rstrip("/") + "/webhook",
    secret_token=SECRET
)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
