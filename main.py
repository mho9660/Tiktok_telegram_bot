
import os
import hashlib
import requests
import telebot

from datetime import datetime
from zoneinfo import ZoneInfo
from flask import Flask, request

# ==============================
# إعدادات البوت
# ==============================

TOKEN = os.getenv("BOT_TOKEN")
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")
TIKLIVE_API_KEY = os.getenv("TIKLIVE_API_KEY")

if not TOKEN or not RENDER_URL or not RAPIDAPI_KEY:
    raise RuntimeError("Missing environment variables")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

SECRET = hashlib.sha256(TOKEN.encode()).hexdigest()[:32]

API_HOST = "scraptik.p.rapidapi.com"
API_URL = f"https://{API_HOST}/get-user"

TIKLIVE_API_URL = (
    "https://api.tikliveapi.com/userinfo-by-username/"
)


# ==============================
# أدوات مساعدة
# ==============================

def format_number(value):

    if value is None or value == "":
        return None

    try:
        return f"{int(value):,}"

    except (ValueError, TypeError):
        return str(value)


def is_empty_or_zero(value):

    if value is None or value == "":
        return True

    if isinstance(value, (int, float)) and value == 0:
        return True

    if isinstance(value, str) and value.strip() == "0":
        return True

    return False


def format_account_type(value):

    if value is None or value == "":
        return "غير محدد"

    translations = {
        "personal": "حساب شخصي",
        "business": "حساب أعمال",
        "creator": "حساب منشئ محتوى",
        "public": "حساب عام",
        "private": "حساب خاص"
    }

    value = str(value).strip()

    if value.isdigit():
        return "غير محدد"

    return translations.get(
        value.lower(),
        value
    )


def format_verification(user):

    verified = user.get("verified")

    if verified is None:
        verified = user.get("is_verified")

    if verified is True or str(verified).lower() in ("true", "1"):
        return "موثق ☑️"

    if verified is False or str(verified).lower() in ("false", "0"):
        return "غير موثق"

    return "غير محدد"


# ==============================
# تحديد بلد الحساب
# ==============================

COUNTRY_NAMES = {
    "SA": "🇸🇦 السعودية",
    "AE": "🇦🇪 الإمارات",
    "KW": "🇰🇼 الكويت",
    "QA": "🇶🇦 قطر",
    "BH": "🇧🇭 البحرين",
    "OM": "🇴🇲 عُمان",
    "YE": "🇾🇪 اليمن",
    "IQ": "🇮🇶 العراق",
    "JO": "🇯🇴 الأردن",
    "LB": "🇱🇧 لبنان",
    "SY": "🇸🇾 سوريا",
    "EG": "🇪🇬 مصر",
    "MA": "🇲🇦 المغرب",
    "DZ": "🇩🇿 الجزائر",
    "TN": "🇹🇳 تونس",
    "LY": "🇱🇾 ليبيا",
    "SD": "🇸🇩 السودان",
    "PS": "🇵🇸 فلسطين",
    "TR": "🇹🇷 تركيا",
    "US": "🇺🇸 الولايات المتحدة",
    "GB": "🇬🇧 المملكة المتحدة",
    "FR": "🇫🇷 فرنسا",
    "DE": "🇩🇪 ألمانيا",
    "IT": "🇮🇹 إيطاليا",
    "ES": "🇪🇸 إسبانيا",
    "RU": "🇷🇺 روسيا",
    "IN": "🇮🇳 الهند",
    "PK": "🇵🇰 باكستان",
    "BD": "🇧🇩 بنغلاديش",
    "ID": "🇮🇩 إندونيسيا",
    "MY": "🇲🇾 ماليزيا",
    "PH": "🇵🇭 الفلبين",
    "TH": "🇹🇭 تايلاند",
    "JP": "🇯🇵 اليابان",
    "KR": "🇰🇷 كوريا الجنوبية",
    "CN": "🇨🇳 الصين",
    "BR": "🇧🇷 البرازيل",
    "CA": "🇨🇦 كندا",
    "AU": "🇦🇺 أستراليا"
}


def get_account_country(user):

    # نعتمد على حقول البلد والمنطقة المعروفة فقط
    country = (
        user.get("region")
        or user.get("country")
        or user.get("country_code")
        or user.get("region_code")
    )

    if not country:
        return "غير محدد", "غير متوفر"

    country = str(country).strip()

    if not country:
        return "غير محدد", "غير متوفر"

    country_upper = country.upper()

    country_name = COUNTRY_NAMES.get(
        country_upper,
        country
    )

    return country_name, "موجود في بيانات المصدر"


# ==============================
# تحديد لغة الحساب
# ==============================

def get_account_language(user):

    language = (
        user.get("language")
        or user.get("lang")
        or user.get("preferred_language")
    )

    if not language:
        return "غير محددة"

    language = str(language).strip().lower()

    languages = {
        "ar": "العربية",
        "en": "الإنجليزية",
        "fr": "الفرنسية",
        "tr": "التركية",
        "ur": "الأردية",
        "hi": "الهندية",
        "id": "الإندونيسية",
        "ms": "الملايوية",
        "es": "الإسبانية",
        "de": "الألمانية",
        "ru": "الروسية",
        "ja": "اليابانية",
        "ko": "الكورية",
        "th": "التايلاندية",
        "zh": "الصينية"
    }

    short_language = language.split("-")[0]

    return languages.get(
        short_language,
        language
    )


# ==============================
# تحديد تصنيف نشاط الحساب
# ==============================

def get_account_category(user):

    category = user.get("category")

    if category is None or str(category).strip() == "":
        return "غير محدد"

    category = str(category).strip()

    if category.isdigit() or category == "0":
        return "غير محدد"

    return category


# ==============================
# البحث عن تاريخ الإنشاء
# ==============================

def find_creation_timestamp(data):

    keys = [
        "createTime",
        "create_time",
        "create_time_utc",
        "user_create_time",
        "created_at",
        "creation_time"
    ]

    if isinstance(data, dict):

        for key in keys:

            value = data.get(key)

            if value is not None and value != "":
                return value

        for value in data.values():

            result = find_creation_timestamp(value)

            if result is not None:
                return result

    elif isinstance(data, list):

        for item in data:

            result = find_creation_timestamp(item)

            if result is not None:
                return result

    return None


# ==============================
# جلب تاريخ الإنشاء من TikLiveAPI
# ==============================

def get_tiklive_creation_timestamp(username):

    if not TIKLIVE_API_KEY:

        print("TIKLIVE API KEY NOT CONFIGURED", flush=True)

        return None

    headers = {
        "X-Api-Key": TIKLIVE_API_KEY
    }

    params = {
        "username": username
    }

    try:

        print(
            "STARTING TIKLIVE CREATION DATE REQUEST",
            flush=True
        )

        response = requests.get(
            TIKLIVE_API_URL,
            headers=headers,
            params=params,
            timeout=25
        )

        print(
            "TIKLIVE HTTP:",
            response.status_code,
            flush=True
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            return None

        if data.get("message"):

            print(
                "TIKLIVE API MESSAGE:",
                data.get("message"),
                flush=True
            )

            return None

        user = data.get("user") or {}

        timestamp = user.get("createTime")

        if timestamp is None:

            print(
                "TIKLIVE CREATION TIME NOT FOUND",
                flush=True
            )

            return None

        print(
            "TIKLIVE CREATION TIMESTAMP FOUND:",
            timestamp,
            flush=True
        )

        return timestamp

    except Exception as error:

        print(
            "TIKLIVE API ERROR:",
            str(error),
            flush=True
        )

        return None


# ==============================
# جلب معلومات حساب TikTok
# ==============================

def get_tiktok_profile(username):

    headers = {
        "x-rapidapi-key": RAPIDAPI_KEY,
        "x-rapidapi-host": API_HOST
    }

    params = {
        "username": username,
        "compact": "0"
    }

    print("STARTING RAPIDAPI REQUEST", flush=True)

    response = requests.get(
        API_URL,
        headers=headers,
        params=params,
        timeout=30
    )

    print(
        "RapidAPI HTTP:",
        response.status_code,
        flush=True
    )

    response.raise_for_status()

    data = response.json()

    if not isinstance(data, dict):
        return None

    print(
        "API RESPONSE TOP KEYS:",
        list(data.keys()),
        flush=True
    )

    if str(data.get("status_code")) != "0":
        print("API UNSUCCESSFUL", flush=True)
        return None

    user = data.get("user") or {}

    if not user:
        return None

    print(
        "USER DATA KEYS:",
        list(user.keys()),
        flush=True
    )

    # عرض أسماء الحقول المتعلقة بالهوية والموقع في السجلات
    print(
        "LOCATION AND IDENTITY FIELDS:",
        {
            key: user.get(key)
            for key in (
                "region",
                "country",
                "country_code",
                "region_code",
                "language",
                "lang",
                "account_type",
                "category"
            )
            if user.get(key) is not None
        },
        flush=True
    )

    # المصدر الأساسي لتاريخ الإنشاء
    creation_timestamp = get_tiklive_creation_timestamp(
        username
    )

    # المصدر الاحتياطي
    if creation_timestamp is None:

        print(
            "TRYING OLD SOURCE FOR CREATION DATE",
            flush=True
        )

        creation_timestamp = find_creation_timestamp(data)

    print(
        "FINAL CREATION TIMESTAMP:",
        creation_timestamp,
        flush=True
    )

    avatar = user.get("avatar_larger") or {}

    images = avatar.get("url_list") or []

    image = images[0] if images else None

    return {
        "user": user,
        "image": image,
        "creation_timestamp": creation_timestamp
    }


# ==============================
# تحويل تاريخ الإنشاء
# ==============================

def format_creation_date(timestamp):

    if timestamp is None or timestamp == "":

        return [
            "⚠️ تاريخ الإنشاء: غير متوفر من مصدر البيانات."
        ]

    try:

        timestamp = float(timestamp)

        if timestamp > 100000000000:
            timestamp /= 1000

        dt = datetime.fromtimestamp(
            timestamp,
            tz=ZoneInfo("Asia/Riyadh")
        )

        days = [
            "الاثنين",
            "الثلاثاء",
            "الأربعاء",
            "الخميس",
            "الجمعة",
            "السبت",
            "الأحد"
        ]

        months = [
            "يناير",
            "فبراير",
            "مارس",
            "أبريل",
            "مايو",
            "يونيو",
            "يوليو",
            "أغسطس",
            "سبتمبر",
            "أكتوبر",
            "نوفمبر",
            "ديسمبر"
        ]

        hour = dt.hour % 12

        if hour == 0:
            hour = 12

        period = "صباحاً" if dt.hour < 12 else "مساءً"

        return [
            f"📅 يوم الإنشاء: {days[dt.weekday()]}",
            f"🗓️ تاريخ الإنشاء: {dt.day:02d} {months[dt.month - 1]} {dt.year}",
            f"🕒 ساعة الإنشاء: {hour:02d}:{dt.minute:02d}:{dt.second:02d} {period}",
            "🇸🇦 التوقيت: السعودية"
        ]

    except (ValueError, TypeError, OSError, OverflowError) as error:

        print(
            "DATE CONVERSION ERROR:",
            str(error),
            flush=True
        )

        return [
            "⚠️ تعذر قراءة تاريخ الإنشاء."
        ]


# ==============================
# تنسيق معلومات الحساب
# ==============================

def format_profile(profile):

    user = profile["user"]

    nickname = user.get("nickname") or "غير متوفر"

    unique_id = user.get("unique_id") or "غير متوفر"

    uid = user.get("uid") or "غير متوفر"

    sec_uid = user.get("sec_uid") or "غير متوفر"

    lines = [
        "📊 معلومات حساب تيك توك",
        "━━━━━━━━━━━━━━━━━━",
        f"👤 الاسم: {nickname}",
        f"🔗 اليوزر: @{unique_id}",
        f"🆔 ID: {uid}",
        f"🔐 Sec UID: {sec_uid}",
        "━━━━━━━━━━━━━━━━━━",
        "📈 إحصائيات الحساب"
    ]

    # الإحصائيات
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

    # الملف الشخصي
    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "📝 معلومات الملف الشخصي",
        f"📄 النبذة: {user.get('signature') or 'لا توجد نبذة'}"
    ])

    # ==============================
    # الهوية والموقع
    # ==============================

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "🌍 هوية الحساب ومعلومات الموقع"
    ])

    country, country_source = get_account_country(user)

    lines.append(
        f"🌐 بلد/منطقة الحساب: {country}"
    )

    lines.append(
        f"🔎 مصدر تحديد البلد: {country_source}"
    )

    language = get_account_language(user)

    lines.append(
        f"🗣️ لغة الحساب: {language}"
    )

    account_type = format_account_type(
        user.get("account_type")
    )

    lines.append(
        f"👤 نوع الحساب: {account_type}"
    )

    category = get_account_category(user)

    lines.append(
        f"🎯 تصنيف النشاط: {category}"
    )

    # التوثيق
    verification = format_verification(user)

    lines.append(
        f"✅ حالة التوثيق: {verification}"
    )

    # معلومات إضافية
    details = [
        ("🏢 توثيق المنشأة", "enterprise_verify_reason"),
        ("🎖️ التوثيق المخصص", "custom_verify"),
        ("🆔 الرقم المختصر", "short_id"),
        ("📺 رقم البث", "room_id")
    ]

    extra_details = []

    for label, key in details:

        value = user.get(key)

        if is_empty_or_zero(value):
            continue

        extra_details.append(
            f"{label}: {value}"
        )

    if extra_details:

        lines.extend([
            "━━━━━━━━━━━━━━━━━━",
            "ℹ️ تفاصيل إضافية"
        ])

        lines.extend(extra_details)

    # الخصوصية
    private = user.get("private_account")

    if private is None:
        private = user.get("is_private")

    if private is not None:

        if private is True or str(private).lower() in ("true", "1"):
            privacy = "خاص 🔒"

        elif private is False or str(private).lower() in ("false", "0"):
            privacy = "عام 🌐"

        else:
            privacy = "غير محدد"

        lines.append(
            f"🔒 خصوصية الحساب: {privacy}"
        )

    # ظهور قائمة المتابعة
    visibility = (
        user.get("privacy_setting") or {}
    ).get("following_visibility")

    if visibility is not None and not str(visibility).isdigit():

        lines.append(
            f"👁️ ظهور قائمة المتابعة: {visibility}"
        )

    # تاريخ إنشاء الحساب
    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "📅 معلومات إنشاء الحساب"
    ])

    lines.extend(
        format_creation_date(
            profile.get("creation_timestamp")
        )
    )

    # الحسابات المرتبطة
    extra_fields = [
        ("📸 معرف إنستغرام", "ins_id"),
        ("🐦 معرف تويتر", "twitter_id"),
        ("▶️ معرف قناة يوتيوب", "youtube_channel_id"),
        ("▶️ اسم قناة يوتيوب", "youtube_channel_title")
    ]

    social_details = []

    for label, key in extra_fields:

        value = user.get(key)

        if not is_empty_or_zero(value):

            social_details.append(
                f"{label}: {value}"
            )

    if social_details:

        lines.extend([
            "━━━━━━━━━━━━━━━━━━",
            "🌐 الحسابات المرتبطة"
        ])

        lines.extend(social_details)

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "ℹ️ بعض البيانات الخاصة قد لا توفرها الخدمة."
    ])

    return "\n".join(lines)


# ==============================
# رسالة الترحيب
# ==============================

@bot.message_handler(commands=["start"])
def start(message):

    print("START COMMAND RECEIVED", flush=True)

    welcome = (
        "🎉 أهلاً بك في بوت معلومات TikTok\n\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "🔍 استكشف معلومات حسابات تيك توك بسهولة وسرعة.\n\n"
        "📩 أرسل يوزر التيك توك الذي تريد عرض معلوماته.\n\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "👨‍💻 المطور الرسمي للبوت:\n"
        "@j555i\n\n"
        "✨ نتمنى لك تجربة ممتعة!"
    )

    bot.reply_to(message, welcome)


# ==============================
# استقبال اسم المستخدم
# ==============================

@bot.message_handler(func=lambda message: True)
def handle_username(message):

    print("MESSAGE HANDLER STARTED", flush=True)

    if not message.text:

        bot.reply_to(
            message,
            "⚠️ أرسل يوزر تيك توك صحيح."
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
            "⚠️ اسم المستخدم غير صحيح."
        )

        return

    print(
        "REQUESTED USERNAME:",
        username,
        flush=True
    )

    status = bot.reply_to(
        message,
        "⏳ جاري البحث عن الحساب وجلب المعلومات...\n\n"
        "يرجى الانتظار قليلاً."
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

        # إرسال صورة الحساب
        if profile.get("image"):

            try:

                bot.send_photo(
                    message.chat.id,
                    profile["image"],
                    caption=f"🖼️ صورة الحساب: @{username}"
                )

            except Exception as image_error:

                print(
                    "IMAGE ERROR:",
                    str(image_error),
                    flush=True
                )

        # إرسال المعلومات
        for start_index in range(0, len(caption), 4000):

            bot.send_message(
                message.chat.id,
                caption[start_index:start_index + 4000]
            )

        bot.delete_message(
            message.chat.id,
            status.message_id
        )

        print(
            "PROFILE SENT SUCCESSFULLY",
            flush=True
        )

    except requests.exceptions.RequestException as error:

        print(
            "API CONNECTION ERROR:",
            str(error),
            flush=True
        )

        bot.edit_message_text(
            "⚠️ تعذر الاتصال بخدمة TikTok.\n"
            "يرجى المحاولة مرة أخرى.",
            message.chat.id,
            status.message_id
        )

    except Exception as error:

        print(
            "BOT ERROR:",
            str(error),
            flush=True
        )

        bot.edit_message_text(
            "❌ حدث خطأ أثناء جلب المعلومات.",
            message.chat.id,
            status.message_id
        )


# ==============================
# الصفحة الرئيسية
# ==============================

@app.route("/", methods=["GET"])
def home():

    return "TikTok Telegram Bot is running!"


# ==============================
# Webhook
# ==============================

@app.route("/" + SECRET, methods=["POST"])
def webhook():

    if request.is_json:

        try:

            update = telebot.types.Update.de_json(
                request.get_data().decode("utf-8")
            )

            print(
                "WEBHOOK UPDATE RECEIVED:",
                update.update_id,
                flush=True
            )

            bot.process_new_updates([update])

            return "OK", 200

        except Exception as error:

            print(
                "WEBHOOK ERROR:",
                str(error),
                flush=True
            )

            return "Error", 500

    return "Invalid request", 403


# ==============================
# تشغيل البوت
# ==============================

if __name__ == "__main__":

    webhook_url = RENDER_URL.rstrip("/") + "/" + SECRET

    bot.remove_webhook()

    bot.set_webhook(
        url=webhook_url
    )

    print(
        "TELEGRAM WEBHOOK SET SUCCESSFULLY",
        flush=True
    )

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
