
import os
import hashlib
import requests
import telebot
from bs4 import BeautifulSoup
from flask import Flask, request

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
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 "
            "like Mac OS X) AppleWebKit/605.1.15 "
            "Version/17.0 Mobile/15E148 Safari/604.1"
        )
    }

    try:
        response = requests.get(
            url, headers=headers, timeout=20
        )
        response.raise_for_status()

        print("TikTok HTTP:", response.status_code, flush=True)
        print("TikTok HTML length:", len(response.text), flush=True)
        print("TikTok final URL:", response.url, flush=True)

        soup = BeautifulSoup(response.text, "html.parser")

        print(
            "PAGE TITLE:",
            soup.title.string if soup.title else "NOT FOUND",
            flush=True
        )

        for tag in soup.find_all("meta"):
            if tag.get("property") in [
                "og:title", "og:image", "og:description"
            ]:
                print(
                    "META:",
                    tag.get("property"),
                    tag.get("content"),
                    flush=True
                )

        title = soup.find("meta", property="og:title")
        image = soup.find("meta", property="og:image")
        description = soup.find(
            "meta", property="og:description"
        )

        if not title:
            return None

        return {
            "title": title.get("content", "غير متاح"),
            "image": image.get("content") if image else None,
            "description": (
                description.get("content", "غير متاح")
                if description else "غير متاح"
            ),
            "url": url
        }

    except Exception as e:
        print("TikTok error:", repr(e), flush=True)
        return None


@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(
        message,
        "مرحباً بك في بوت معلومات TikTok 👋\n\n"
        "أرسل اليوزر مثل:\n@b4ug"
    )


@bot.message_handler(func=lambda message: True)
def search(message):
    print("MESSAGE RECEIVED:", message.text, flush=True)

    username = message.text.strip().lstrip("@")

    if not username or " " in username:
        bot.reply_to(message, "أرسل يوزر صحيح مثل @b4ug")
        return

    status = bot.reply_to(
        message, "🔎 جاري البحث عن الحساب..."
    )

    print("SEARCH HANDLER:", username, flush=True)
    profile = get_tiktok_profile(username)

    if not profile:
        bot.edit_message_text(
            "تعذر جلب بيانات الحساب. قد يكون الحساب "
            "خاصاً أو أن TikTok منع الوصول للصفحة.",
            message.chat.id,
            status.message_id
        )
        return

    text = (
        f"📱 معلومات حساب TikTok\n\n"
        f"👤 الاسم: {profile['title']}\n"
        f"🔗 اليوزر: @{username}\n"
        f"📝 الوصف: {profile['description']}\n\n"
        f"🌐 رابط الحساب:\n{profile['url']}\n\n"
        f"ℹ️ الإحصائيات غير متاحة من مصدر الصفحة."
    )

    if profile["image"]:
        bot.send_photo(
            message.chat.id,
            profile["image"],
            caption=text,
            reply_to_message_id=message.message_id
        )
    else:
        bot.send_message(message.chat.id, text)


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


bot.remove_webhook()
bot.set_webhook(
    url=RENDER_URL.rstrip("/") + "/webhook",
    secret_token=SECRET
)

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
