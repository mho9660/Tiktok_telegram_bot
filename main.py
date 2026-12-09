
import os
import re
import json
import hashlib
import requests
import telebot
from flask import Flask, request
from bs4 import BeautifulSoup

TOKEN = os.getenv("BOT_TOKEN")
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")

if not TOKEN or not RENDER_URL:
    raise RuntimeError("Missing environment variables")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

SECRET = hashlib.sha256(TOKEN.encode()).hexdigest()[:32]


def get_tiktok_profile(username):
    url = f"https://www.tiktok.com/@{username}"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        response = requests.get(url, headers=headers, timeout=25)
        print("TikTok HTTP:", response.status_code, flush=True)

        if response.status_code != 200:
            return None

        soup = BeautifulSoup(response.text, "html.parser")

        script = soup.find("script", id="__UNIVERSAL_DATA_FOR_REHYDRATION__")

        if not script or not script.string:
            print("TikTok profile data not found in page", flush=True)
            return None

        data = json.loads(script.string)

        user_detail = (
            data.get("__DEFAULT_SCOPE__", {})
            .get("webapp.user-detail", {})
            .get("userInfo", {})
        )

        user = user_detail.get("user", {})
        stats = user_detail.get("stats", {})

        if not user:
            return None

        return {
            "username": user.get("uniqueId", username),
            "name": user.get("nickname", ""),
            "bio": user.get("signature", ""),
            "followers": stats.get("followerCount", 0),
            "following": stats.get("followingCount", 0),
            "likes": stats.get("heartCount", 0),
            "videos": stats.get("videoCount", 0),
            "image": user.get("avatarLarger", ""),
        }

    except Exception as e:
        print("TikTok ERROR:", repr(e), flush=True)
        return None


@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(
        message,
        "مرحباً بك في بوت معلومات تيك توك.\n\nأرسل اسم المستخدم مثل:\n@b4ug"
    )


@bot.message_handler(func=lambda message: True)
def search(message):
    username = message.text.strip().replace("@", "")

    if not re.fullmatch(r"[A-Za-z0-9._]+", username):
        bot.reply_to(message, "أرسل اسم مستخدم صحيح.")
        return

    bot.send_message(message.chat.id, "جاري البحث عن الحساب...")

    profile = get_tiktok_profile(username)

    if not profile:
        bot.send_message(
            message.chat.id,
            "تعذر جلب البيانات حالياً. قد لا تكون بيانات الحساب متاحة من تيك توك."
        )
        return

    text = (
        f"معلومات حساب تيك توك\n\n"
        f"اليوزر: @{profile['username']}\n"
        f"الاسم: {profile['name']}\n"
        f"النبذة: {profile['bio'] or 'غير متوفرة'}\n\n"
        f"المتابعون: {profile['followers']:,}\n"
        f"المتابَعون: {profile['following']:,}\n"
        f"الإعجابات: {profile['likes']:,}\n"
        f"الفيديوهات: {profile['videos']:,}"
    )

    if profile["image"]:
        bot.send_photo(message.chat.id, profile["image"], caption=text)
    else:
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
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
