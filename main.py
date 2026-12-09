
import os
import re
import requests
import telebot
from flask import Flask, request
import hashlib

TOKEN = os.getenv("BOT_TOKEN")
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")

if not TOKEN or not RENDER_URL or not RAPIDAPI_KEY:
    raise RuntimeError("Missing environment variables")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

SECRET = hashlib.sha256(TOKEN.encode()).hexdigest()[:32]


def get_tiktok_profile(username):
    url = "https://tiktok-api23.p.rapidapi.com/api/user/info"

    headers = {
        "x-rapidapi-key": RAPIDAPI_KEY,
        "x-rapidapi-host": "tiktok-api23.p.rapidapi.com"
    }

    try:
        response = requests.get(
            url,
            headers=headers,
            params={"uniqueId": username},
            timeout=30
        )

        print("RapidAPI HTTP:", response.status_code, flush=True)

        if response.status_code != 200:
            print("RapidAPI ERROR:", response.text[:1000], flush=True)
            return None

        data = response.json()

        if data.get("statusCode") != 0:
            print("API STATUS:", data, flush=True)
            return None

        info = data.get("userInfo", {})
        user = info.get("user", {})
        stats = info.get("stats", {})

        if not user:
            return None

        return {
            "username": user.get("uniqueId", username),
            "name": user.get("nickname", ""),
            "bio": user.get("signature", ""),
            "followers": int(stats.get("followerCount", 0)),
            "following": int(stats.get("followingCount", 0)),
            "likes": int(stats.get("heartCount", stats.get("heart", 0))),
            "videos": int(stats.get("videoCount", 0)),
            "image": user.get("avatarLarger", "")
        }

    except Exception as e:
        print("PROFILE ERROR:", repr(e), flush=True)
        return None


@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(
        message,
        "مرحباً بك في بوت معلومات تيك توك.\n\n"
        "أرسل اسم المستخدم مثل:\n@b4ug"
    )


@bot.message_handler(func=lambda message: True)
def search(message):
    username = message.text.strip().lstrip("@")

    if not re.fullmatch(r"[A-Za-z0-9._]+", username):
        bot.reply_to(message, "أرسل اسم مستخدم صحيح.")
        return

    bot.send_message(message.chat.id, "🔎 جاري البحث عن الحساب...")

    profile = get_tiktok_profile(username)

    if not profile:
        bot.send_message(
            message.chat.id,
            "تعذر جلب البيانات. حاول مرة أخرى لاحقاً."
        )
        return

    text = (
        "📊 معلومات حساب تيك توك\n\n"
        f"👤 الاسم: {profile['name']}\n"
        f"🔗 اليوزر: @{profile['username']}\n"
        f"📝 النبذة: {profile['bio'] or 'غير متوفرة'}\n\n"
        f"👥 المتابعون: {profile['followers']:,}\n"
        f"➡️ المتابَعون: {profile['following']:,}\n"
        f"❤️ الإعجابات: {profile['likes']:,}\n"
        f"🎬 الفيديوهات: {profile['videos']:,}"
    )

    image = profile["image"]

    try:
        if image:
            bot.send_photo(message.chat.id, image, caption=text)
        else:
            bot.send_message(message.chat.id, text)
    except Exception as e:
        print("PHOTO ERROR:", repr(e), flush=True)
        bot.send_message(message.chat.id, text)


@app.route("/", methods=["GET"])
def home():
    return "Bot is running", 200


@app.route(f"/{SECRET}", methods=["POST"])
def webhook():
    update = telebot.types.Update.de_json(
        request.get_data().decode("utf-8")
    )
    bot.process_new_updates([update])
    return "OK", 200


if __name__ == "__main__":
    bot.remove_webhook()
    bot.set_webhook(url=f"{RENDER_URL}/{SECRET}")
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
