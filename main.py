
import os
import hashlib
import requests
import telebot

from flask import Flask, request

TOKEN = os.getenv("BOT_TOKEN")
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")

if not TOKEN or not RENDER_URL or not RAPIDAPI_KEY:
    raise RuntimeError("Missing environment variables")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

SECRET = hashlib.sha256(TOKEN.encode()).hexdigest()[:32]

API_HOST = "scraptik.p.rapidapi.com"
API_URL = f"https://{API_HOST}/get-user"


def get_tiktok_profile(username):
    headers = {
        "x-rapidapi-key": RAPIDAPI_KEY,
        "x-rapidapi-host": API_HOST
    }

    params = {
        "username": username,
        "compact": "0"
    }

    response = requests.get(
        API_URL,
        headers=headers,
        params=params,
        timeout=30
    )

    response.raise_for_status()
    data = response.json()

    if data.get("status_code") != 0:
        return None

    user = data.get("user", {})

    if not user:
        return None

    avatar = user.get("avatar_larger", {})
    images = avatar.get("url_list", [])
    image = images[0] if images else None

    return {
        "username": user.get("unique_id", username),
        "name": user.get("nickname", "غير متوفر"),
        "id": user.get("uid", "غير متوفر"),
        "sec_uid": user.get("sec_uid", "غير متوفر"),
        "bio": user.get("signature", "لا توجد نبذة"),
        "followers": user.get("follower_count", 0),
        "following": user.get("following_count", 0),
        "likes": user.get("total_favorited", 0),
        "videos": user.get(
            "visible_videos_count",
            user.get("aweme_count", 0)
        ),
        "verified": user.get("verification_type", 0) != 0,
        "image": image
    }


def format_profile(profile):
    verified = "موثّق ✅" if profile["verified"] else "غير موثّق"

    return (
        "📱 معلومات حساب TikTok\n"
        "━━━━━━━━━━━━━━\n"
        f"👤 الاسم: {profile['name']}\n"
        f"🔹 اليوزر: @{profile['username']}\n"
        f"🆔 ID: {profile['id']}\n"
        f"🔐 Sec UID: {profile['sec_uid']}\n"
        "━━━━━━━━━━━━━━\n"
        "📊 إحصائيات الحساب\n"
        f"👥 المتابعون: {profile['followers']:,}\n"
        f"➡️ يتابع: {profile['following']:,}\n"
        f"❤️ الإعجابات: {profile['likes']:,}\n"
        f"🎬 الفيديوهات: {profile['videos']:,}\n"
        "━━━━━━━━━━━━━━\n"
        f"☑️ التوثيق: {verified}\n"
        f"📝 النبذة: {profile['bio']}\n"
        "━━━━━━━━━━━━━━\n"
        "ℹ️ المنطقة وتاريخ الإنشاء وقائمة الأصدقاء "
        "غير متاحة في نتيجة الخدمة الحالية."
    )


@bot.message_handler(commands=["start"])
def start(message):
    bot.reply_to(
        message,
        "مرحباً بك في بوت معلومات TikTok 👋\n\n"
        "أرسل اسم المستخدم فقط، مثال:\n"
        "@b4ug"
    )


@bot.message_handler(func=lambda message: True)
def handle_username(message):
    username = message.text.strip().replace("@", "").strip()

    if not username or " " in username:
        bot.reply_to(
            message,
            "أرسل اسم مستخدم صحيح، مثال: @b4ug"
        )
        return

    status = bot.reply_to(
        message,
        "⏳ جاري البحث عن معلومات الحساب..."
    )

    try:
        profile = get_tiktok_profile(username)

        if not profile:
            bot.edit_message_text(
                "❌ لم يتم العثور على الحساب أو لم تتوفر بياناته.",
                message.chat.id,
                status.message_id
            )
            return

        caption = format_profile(profile)

        if profile["image"]:
            bot.send_photo(
                message.chat.id,
                profile["image"],
                caption=caption
            )
        else:
            bot.send_message(message.chat.id, caption)

        bot.delete_message(
            message.chat.id,
            status.message_id
        )

    except requests.exceptions.RequestException:
        bot.edit_message_text(
            "⚠️ تعذر الاتصال بخدمة TikTok. حاول مرة أخرى.",
            message.chat.id,
            status.message_id
        )

    except Exception:
        bot.edit_message_text(
            "❌ حدث خطأ أثناء جلب المعلومات.",
            message.chat.id,
            status.message_id
        )


@app.route("/", methods=["GET"])
def home():
    return "TikTok Telegram Bot is running!"


@app.route("/" + SECRET, methods=["POST"])
def webhook():
    if request.headers.get("content-type") == "application/json":
        update = telebot.types.Update.de_json(
            request.get_data().decode("utf-8")
        )
        bot.process_new_updates([update])
        return "OK", 200

    return "Invalid request", 403


if __name__ == "__main__":
    webhook_url = RENDER_URL.rstrip("/") + "/" + SECRET

    bot.remove_webhook()
    bot.set_webhook(url=webhook_url)

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
