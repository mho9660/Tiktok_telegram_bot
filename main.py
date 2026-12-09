
import os
import hashlib
import json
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

    print("RapidAPI HTTP:", response.status_code)

    response.raise_for_status()

    data = response.json()

    print(
        "FULL RAPIDAPI RESPONSE:",
        json.dumps(data, ensure_ascii=False)
    )

    if str(data.get("status_code")) != "0":
        print("API returned an unsuccessful status:", data)
        return None

    user = data.get("user") or {}

    if not user:
        print("API response contains no user data")
        return None

    avatar = user.get("avatar_larger") or {}
    images = avatar.get("url_list") or []
    image = images[0] if images else None

    return {
        "user": user,
        "image": image
    }


def format_number(value):
    if value is None or value == "":
        return None

    try:
        return f"{int(value):,}"
    except (ValueError, TypeError):
        return str(value)


def format_profile(profile):
    user = profile["user"]

    lines = [
        "📊 معلومات حساب تيك توك",
        "━━━━━━━━━━━━━━",
        f"👤 الاسم: {user.get('nickname') or 'غير متوفر'}",
        f"🔗 اليوزر: @{user.get('unique_id') or 'غير متوفر'}",
        f"🆔 ID: {user.get('uid') or 'غير متوفر'}",
        f"🔐 Sec UID: {user.get('sec_uid') or 'غير متوفر'}",
        "━━━━━━━━━━━━━━",
        "📈 إحصائيات الحساب"
    ]

    stats = [
        ("👥 المتابعون", "follower_count"),
        ("➡️ المتابَعون", "following_count"),
        ("❤️ إجمالي الإعجابات", "total_favorited"),
        ("🎬 إجمالي الفيديوهات", "aweme_count"),
        ("🎥 الفيديوهات الظاهرة", "visible_videos_count"),
        ("⭐ الحسابات المفضلة", "favoriting_count"),
        ("🔁 المشاركات", "forward_count"),
        ("👫 الأصدقاء", "friend_count")
    ]

    for label, key in stats:
        value = format_number(user.get(key))
        if value is not None:
            lines.append(f"{label}: {value}")

    lines.extend([
        "━━━━━━━━━━━━━━",
        "📝 معلومات الملف الشخصي",
        f"📄 النبذة: {user.get('signature') or 'لا توجد نبذة'}"
    ])

    details = [
        ("🏷️ تصنيف الحساب", "category"),
        ("🔖 نوع الحساب", "account_type"),
        ("☑️ نوع التوثيق", "verification_type"),
        ("🏢 توثيق المنشأة", "enterprise_verify_reason"),
        ("🎖️ التوثيق المخصص", "custom_verify"),
        ("🆔 الرقم المختصر", "short_id"),
        ("📺 رقم البث", "room_id")
    ]

    for label, key in details:
        value = user.get(key)
        if value is not None and value != "":
            lines.append(f"{label}: {value}")

    private = user.get("private_account")

    if private is None:
        private = user.get("is_private")

    if private is not None:
        privacy = "خاص 🔒" if private else "عام 🌐"
        lines.append(f"🔒 خصوصية الحساب: {privacy}")

    visibility = (user.get("privacy_setting") or {}).get(
        "following_visibility"
    )

    if visibility is not None:
        lines.append(
            f"👁️ إعداد ظهور قائمة المتابعة: {visibility}"
        )

    verification = user.get("verification_type")

    if verification is not None:
        lines.append(
            f"✅ حالة التوثيق: {'موثق' if verification else 'غير موثق'}"
        )

    lines.extend([
        "━━━━━━━━━━━━━━",
        "ℹ️ معلومات إضافية"
    ])

    extra_fields = [
        ("📸 معرف إنستغرام", "ins_id"),
        ("🐦 معرف تويتر", "twitter_id"),
        ("▶️ معرف قناة يوتيوب", "youtube_channel_id"),
        ("▶️ اسم قناة يوتيوب", "youtube_channel_title")
    ]

    for label, key in extra_fields:
        value = user.get(key)
        if value:
            lines.append(f"{label}: {value}")

    lines.extend([
        "━━━━━━━━━━━━━━",
        "ℹ️ بعض البيانات مثل البريد والهاتف الخاص "
        "وتاريخ إنشاء الحساب والمنطقة وقائمة الأصدقاء "
        "قد لا توفرها الخدمة."
    ])

    return "\n".join(lines)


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
    if not message.text:
        bot.reply_to(
            message,
            "أرسل اسم مستخدم صحيح، مثال: @b4ug"
        )
        return

    username = message.text.strip()

    if username.startswith("@"):
        username = username[1:]

    if (
        not username
        or " " in username
        or "/" in username
        or username.startswith("@")
    ):
        bot.reply_to(
            message,
            "أرسل اسم مستخدم صحيح، مثال: @b4ug"
        )
        return

    status = bot.reply_to(
        message,
        "⏳ جاري جلب معلومات الحساب العامة..."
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

        if profile.get("image"):
            try:
                bot.send_photo(
                    message.chat.id,
                    profile["image"],
                    caption=f"🖼️ صورة الحساب: @{username}"
                )
            except Exception as image_error:
                print("Image sending error:", str(image_error))

        for start_index in range(0, len(caption), 4000):
            bot.send_message(
                message.chat.id,
                caption[start_index:start_index + 4000]
            )

        bot.delete_message(
            message.chat.id,
            status.message_id
        )

    except requests.exceptions.RequestException as error:
        print("API connection error:", str(error))

        bot.edit_message_text(
            "⚠️ تعذر الاتصال بخدمة TikTok. حاول مرة أخرى.",
            message.chat.id,
            status.message_id
        )

    except Exception as error:
        print("Bot error:", str(error))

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
    if request.is_json:
        try:
            update = telebot.types.Update.de_json(
                request.get_data().decode("utf-8")
            )
            bot.process_new_updates([update])
            return "OK", 200

        except Exception as error:
            print("Webhook error:", str(error))
            return "Error", 500

    return "Invalid request", 403


if __name__ == "__main__":
    webhook_url = RENDER_URL.rstrip("/") + "/" + SECRET

    bot.remove_webhook()
    bot.set_webhook(url=webhook_url)

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
