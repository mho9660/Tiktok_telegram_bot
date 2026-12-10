
import os
import hashlib
import requests
import telebot

from datetime import datetime, timedelta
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

TIKLIVE_POSTS_URL = (
    "https://api.tikliveapi.com/user-posts/"
)

SAUDI_TZ = ZoneInfo("Asia/Riyadh")


# ==============================
# أدوات مساعدة
# ==============================

def format_number(value):

    if value is None or value == "":
        return None

    try:
        return f"{int(value):,}"

    except (ValueError, TypeError, OverflowError):
        return str(value)


def is_empty_or_zero(value):

    if value is None or value == "":
        return True

    if isinstance(value, (int, float)) and value == 0:
        return True

    if isinstance(value, str) and value.strip() == "0":
        return True

    return False


def to_number(value):

    if value is None or isinstance(value, bool):
        return None

    try:
        return float(value)

    except (ValueError, TypeError, OverflowError):
        return None


def format_percentage(value):

    if value is None:
        return "غير متوفر"

    return f"{value:.2f}%"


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
        return f"رمز المصدر: {value} (غير مفسر)"

    return translations.get(value.lower(), value)


def format_verification(user):

    verified = user.get("verified")

    if verified is None:
        verified = user.get("is_verified")

    if verified is True or str(verified).lower() in ("true", "1"):
        return "موثق ☑️"

    if verified is False or str(verified).lower() in ("false", "0"):
        return "غير موثق"

    return "غير محدد"


def format_privacy(value):

    if value is True or str(value).lower() in ("true", "1"):
        return "خاص 🔒"

    if value is False or str(value).lower() in ("false", "0"):
        return "عام 🌐"

    return "غير محدد"


def format_source_setting(value):

    if value is None or value == "":
        return "غير محدد من المصدر"

    if isinstance(value, bool):
        return "مفعل" if value else "غير مفعل"

    if isinstance(value, str):

        normalized = value.strip().lower()

        if normalized in ("true", "yes", "enabled", "on"):
            return "مفعل"

        if normalized in ("false", "no", "disabled", "off"):
            return "غير مفعل"

    # لا نفسر الرموز الرقمية دون توثيق
    return f"رمز المصدر: {value} (الدلالة غير مؤكدة)"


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

    country = (
        user.get("country_code")
        or user.get("country")
        or user.get("region_code")
    )

    if not country:
        return "غير متوفر من المصدر"

    country = str(country).strip()

    if not country:
        return "غير متوفر من المصدر"

    return COUNTRY_NAMES.get(country.upper(), country)


# ==============================
# تحديد لغة النبذة
# ==============================

def get_account_language(user):

    # signature_language يخص لغة النبذة بحسب اسم الحقل
    language = (
        user.get("signature_language")
        or user.get("language")
        or user.get("lang")
    )

    if not language:
        return "غير متوفرة من المصدر"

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

    return languages.get(short_language, language)


# ==============================
# تصنيف الحساب
# ==============================

def get_account_category(user):

    category = user.get("category")

    if category is None or str(category).strip() == "":
        return "غير محدد من المصدر"

    category = str(category).strip()

    if category.isdigit():
        return f"رمز المصدر: {category} (غير مفسر)"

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
# تحويل التاريخ
# ==============================

def timestamp_to_datetime(timestamp):

    if timestamp is None or timestamp == "":
        return None

    try:

        timestamp = float(timestamp)

        if timestamp > 100000000000:
            timestamp /= 1000

        return datetime.fromtimestamp(
            timestamp,
            tz=SAUDI_TZ
        )

    except (ValueError, TypeError, OSError, OverflowError):
        return None


def format_creation_date(timestamp):

    dt = timestamp_to_datetime(timestamp)

    if dt is None:
        return [
            "⚠️ تاريخ الإنشاء: غير متوفر من مصدر البيانات."
        ]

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


# ==============================
# عمر الحساب
# ==============================

def format_account_age(timestamp):

    created = timestamp_to_datetime(timestamp)

    if created is None:
        return ["⏳ عمر الحساب: غير متوفر"]

    now = datetime.now(SAUDI_TZ)

    if created > now:
        return ["⚠️ تاريخ إنشاء الحساب غير صالح."]

    age_days = (now.date() - created.date()).days

    age_years = age_days / 365.2425

    return [
        f"⏳ عمر الحساب: {age_days:,} يوم",
        f"📆 عمر الحساب بالسنوات: {age_years:.2f} سنة"
    ]


# ==============================
# جلب معلومات TikLiveAPI
# ==============================

def get_tiklive_profile(username):

    if not TIKLIVE_API_KEY:

        print(
            "TIKLIVE API KEY NOT CONFIGURED",
            flush=True
        )

        return None

    headers = {
        "X-Api-Key": TIKLIVE_API_KEY
    }

    params = {
        "username": username
    }

    try:

        print(
            "STARTING TIKLIVE PROFILE REQUEST",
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
        stats = data.get("stats") or {}

        if not isinstance(user, dict):
            user = {}

        if not isinstance(stats, dict):
            stats = {}

        timestamp = user.get("createTime")

        print(
            "TIKLIVE USER KEYS:",
            list(user.keys()),
            flush=True
        )

        print(
            "TIKLIVE STATS KEYS:",
            list(stats.keys()),
            flush=True
        )

        print(
            "TIKLIVE DATA RECEIVED:",
            {
                "createTime": timestamp,
                "verified": user.get("verified"),
                "privateAccount": user.get("privateAccount"),
                "stats_available": bool(stats)
            },
            flush=True
        )

        return {
            "user": user,
            "stats": stats,
            "creation_timestamp": timestamp
        }

    except Exception as error:

        print(
            "TIKLIVE API ERROR:",
            str(error),
            flush=True
        )

        return None


# ==============================
# جلب منشورات الحساب
# ==============================

def get_tiklive_posts(userid):

    if not TIKLIVE_API_KEY:
        return None

    if not userid:
        return None

    headers = {
        "X-Api-Key": TIKLIVE_API_KEY
    }

    params = {
        "userid": str(userid),
        "count": 35
    }

    try:

        print(
            "STARTING TIKLIVE POSTS REQUEST",
            flush=True
        )

        response = requests.get(
            TIKLIVE_POSTS_URL,
            headers=headers,
            params=params,
            timeout=30
        )

        print(
            "TIKLIVE POSTS HTTP:",
            response.status_code,
            flush=True
        )

        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict):
            return None

        if data.get("message"):

            print(
                "TIKLIVE POSTS MESSAGE:",
                data.get("message"),
                flush=True
            )

            return None

        videos = data.get("videos") or []

        if not isinstance(videos, list):
            videos = []

        print(
            "TIKLIVE POSTS RECEIVED:",
            len(videos),
            flush=True
        )

        if videos:
            print(
                "TIKLIVE FIRST POST KEYS:",
                list(videos[0].keys()),
                flush=True
            )

        return {
            "videos": videos,
            "hasMore": data.get("hasMore"),
            "cursor": data.get("cursor")
        }

    except Exception as error:

        print(
            "TIKLIVE POSTS ERROR:",
            str(error),
            flush=True
        )

        return None


# ==============================
# تحليل إحصائيات المنشورات
# ==============================

def analyze_posts(posts_data):

    if not posts_data:
        return None

    videos = posts_data.get("videos") or []

    if not videos:
        return None

    valid_views = []
    valid_likes = []
    valid_interactions = []
    post_dates = []

    total_views = 0
    total_likes = 0
    total_comments = 0
    total_shares = 0

    for video in videos:

        if not isinstance(video, dict):
            continue

        views = to_number(video.get("play_count"))
        likes = to_number(video.get("digg_count"))
        comments = to_number(video.get("comment_count"))
        shares = to_number(video.get("share_count"))

        if views is not None and views >= 0:

            valid_views.append(views)
            total_views += views

        if likes is not None and likes >= 0:

            valid_likes.append(likes)
            total_likes += likes

        if comments is not None and comments >= 0:
            total_comments += comments

        if shares is not None and shares >= 0:
            total_shares += shares

        if (
            views is not None
            and views > 0
            and likes is not None
            and comments is not None
            and shares is not None
        ):

            valid_interactions.append(
                likes + comments + shares
            )

        created = timestamp_to_datetime(
            video.get("create_time")
        )

        if created:
            post_dates.append(created)

    if not videos:
        return None

    average_views = (
        sum(valid_views) / len(valid_views)
        if valid_views else None
    )

    average_likes = (
        sum(valid_likes) / len(valid_likes)
        if valid_likes else None
    )

    engagement_rate = None

    if total_views > 0:

        engagement_rate = (
            (
                total_likes
                + total_comments
                + total_shares
            ) / total_views
        ) * 100

    now = datetime.now(SAUDI_TZ)

    last_30_days = now - timedelta(days=30)

    recent_posts = [
        date for date in post_dates
        if last_30_days <= date <= now
    ]

    post_dates.sort(reverse=True)

    latest_post = post_dates[0] if post_dates else None

    average_interval = None

    if len(post_dates) >= 2:

        newest = post_dates[0]
        oldest = post_dates[-1]

        total_span = (
            newest - oldest
        ).total_seconds() / 86400

        average_interval = (
            total_span / (len(post_dates) - 1)
        )

    return {
        "sample_count": len(videos),
        "views_count": len(valid_views),
        "likes_count": len(valid_likes),
        "total_views": total_views,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "total_shares": total_shares,
        "average_views": average_views,
        "average_likes": average_likes,
        "engagement_rate": engagement_rate,
        "recent_posts": len(recent_posts),
        "latest_post": latest_post,
        "average_interval": average_interval
    }


# ==============================
# تنسيق تحليل المنشورات
# ==============================

def format_post_analysis(profile):

    analysis = profile.get("post_analysis")

    lines = [
        "━━━━━━━━━━━━━━━━━━",
        "📊 تحليل أداء المنشورات"
    ]

    if not analysis:

        lines.append(
            "⚠️ لم تتوفر بيانات منشورات كافية للتحليل."
        )

        return lines

    lines.append(
        f"📦 حجم العينة: {analysis['sample_count']} منشور"
    )

    if analysis["average_views"] is not None:

        lines.append(
            "👁️ متوسط المشاهدات: "
            + format_number(round(analysis["average_views"]))
        )

    else:
        lines.append("👁️ متوسط المشاهدات: غير متوفر")

    if analysis["average_likes"] is not None:

        lines.append(
            "❤️ متوسط الإعجابات: "
            + format_number(round(analysis["average_likes"]))
        )

    else:
        lines.append("❤️ متوسط الإعجابات: غير متوفر")

    if analysis["engagement_rate"] is not None:

        lines.append(
            "📈 معدل التفاعل التقريبي: "
            + format_percentage(analysis["engagement_rate"])
        )

    else:
        lines.append(
            "📈 معدل التفاعل: غير متوفر"
        )

    lines.extend([
        "💬 إجمالي التعليقات في العينة: "
        + format_number(analysis["total_comments"]),

        "🔁 إجمالي المشاركات في العينة: "
        + format_number(analysis["total_shares"]),

        "👁️ إجمالي المشاهدات في العينة: "
        + format_number(analysis["total_views"]),

        "❤️ إجمالي الإعجابات في العينة: "
        + format_number(analysis["total_likes"])
    ])

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "📅 نشاط النشر"
    ])

    if analysis["latest_post"]:

        latest = analysis["latest_post"]

        lines.append(
            "🆕 آخر منشور: "
            + latest.strftime("%Y-%m-%d %H:%M")
        )

    else:
        lines.append("🆕 آخر منشور: غير متوفر")

    lines.append(
        "📆 منشورات آخر 30 يومًا ضمن العينة: "
        + str(analysis["recent_posts"])
    )

    if analysis["average_interval"] is not None:

        lines.append(
            "⏱️ متوسط الفاصل بين المنشورات: "
            + f"{analysis['average_interval']:.1f} يوم"
        )

    else:
        lines.append(
            "⏱️ متوسط الفاصل بين المنشورات: غير كافٍ للحساب"
        )

    lines.append(
        "ℹ️ التحليل مبني على أحدث المنشورات المتاحة فقط."
    )

    return lines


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

    print(
        "STARTING RAPIDAPI REQUEST",
        flush=True
    )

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

        print(
            "API UNSUCCESSFUL",
            flush=True
        )

        return None

    user = data.get("user") or {}

    if not user:
        return None

    print(
        "USER DATA KEYS:",
        list(user.keys()),
        flush=True
    )

    print(
        "LOCATION AND IDENTITY FIELDS:",
        {
            key: user.get(key)
            for key in (
                "region",
                "country",
                "country_code",
                "region_code",
                "signature_language",
                "account_type",
                "category"
            )
            if user.get(key) is not None
        },
        flush=True
    )

    # جلب بيانات TikLiveAPI
    tiklive_data = get_tiklive_profile(username)

    creation_timestamp = None

    if tiklive_data:
        creation_timestamp = tiklive_data.get(
            "creation_timestamp"
        )

    # مصدر احتياطي لتاريخ الإنشاء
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

    # جلب منشورات الحساب بطلب واحد
    posts_data = None

    if tiklive_data:

        tiklive_user = tiklive_data.get("user") or {}

        userid = (
            tiklive_user.get("id")
            or user.get("uid")
        )

        posts_data = get_tiklive_posts(userid)

    post_analysis = analyze_posts(posts_data)

    avatar = user.get("avatar_larger") or {}

    images = avatar.get("url_list") or []

    image = images[0] if images else None

    return {
        "user": user,
        "image": image,
        "creation_timestamp": creation_timestamp,
        "tiklive": tiklive_data,
        "posts": posts_data,
        "post_analysis": post_analysis
    }


# ==============================
# إحصائيات TikLiveAPI
# ==============================

def format_tiklive_stats(profile):

    tiklive = profile.get("tiklive")

    if not tiklive:
        return [
            "⚠️ إحصائيات TikLiveAPI: غير متوفرة حالياً."
        ]

    stats = tiklive.get("stats") or {}
    user = tiklive.get("user") or {}

    lines = [
        "━━━━━━━━━━━━━━━━━━",
        "📊 إحصائيات إضافية من TikLiveAPI"
    ]

    stat_fields = [
        ("👥 المتابعون", "followerCount"),
        ("➡️ المتابَعون", "followingCount"),
        ("❤️ إجمالي الإعجابات", "heartCount"),
        ("🎬 عدد الفيديوهات", "videoCount")
    ]

    found_stats = False

    for label, key in stat_fields:

        value = format_number(stats.get(key))

        if value is not None:

            lines.append(
                f"{label}: {value}"
            )

            found_stats = True

    if not found_stats:

        lines.append(
            "⚠️ الإحصائيات غير متوفرة من المصدر."
        )

    verified = user.get("verified")

    if verified is not None:

        lines.append(
            "☑️ التوثيق حسب TikLiveAPI: "
            + format_verification({"verified": verified})
        )

    private = user.get("privateAccount")

    if private is not None:

        lines.append(
            "🔒 الخصوصية حسب TikLiveAPI: "
            + format_privacy(private)
        )

    # إعدادات التعليقات والدويتو والستيتش
    settings = [
        ("💬 إعدادات التعليقات", "commentSetting"),
        ("🎵 إعدادات الدويتو", "duetSetting"),
        ("✂️ إعدادات الستيتش", "stitchSetting")
    ]

    for label, key in settings:

        lines.append(
            f"{label}: "
            + format_source_setting(user.get(key))
        )

    story_status = user.get("UserStoryStatus")

    if story_status is not None:

        lines.append(
            f"📖 رمز حالة القصص: {story_status}"
        )

    return lines


# ==============================
# نسبة المتابعين إلى المتابَعين
# ==============================

def format_follow_ratio(profile):

    tiklive = profile.get("tiklive") or {}
    stats = tiklive.get("stats") or {}

    followers = to_number(
        stats.get("followerCount")
    )

    following = to_number(
        stats.get("followingCount")
    )

    lines = [
        "━━━━━━━━━━━━━━━━━━",
        "👥 نسبة المتابعين"
    ]

    if followers is None or following is None:

        lines.append(
            "⚠️ لا تتوفر الأرقام اللازمة للحساب."
        )

        return lines

    if following == 0:

        lines.append(
            "📊 عدد المتابعين أكبر من صفر، ولا يوجد متابَعون."
        )

        return lines

    ratio = followers / following

    percentage = ratio * 100

    lines.extend([
        f"📊 النسبة: {percentage:.2f}%",
        f"👤 لكل حساب يتابعه: {ratio:.2f} متابع"
    ])

    return lines


# ==============================
# تنسيق معلومات الحساب
# ==============================

def format_profile(profile):

    user = profile["user"]

    tiklive = profile.get("tiklive") or {}

    tiklive_user = tiklive.get("user") or {}

    nickname = (
        user.get("nickname")
        or tiklive_user.get("nickname")
        or "غير متوفر"
    )

    unique_id = (
        user.get("unique_id")
        or tiklive_user.get("uniqueId")
        or "غير متوفر"
    )

    uid = (
        user.get("uid")
        or tiklive_user.get("id")
        or "غير متوفر"
    )

    sec_uid = (
        user.get("sec_uid")
        or tiklive_user.get("secUid")
        or "غير متوفر"
    )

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

    # إحصائيات RapidAPI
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

            lines.append(
                f"{label}: {value}"
            )

    # الملف الشخصي
    signature = (
        user.get("signature")
        or tiklive_user.get("signature")
        or "لا توجد نبذة"
    )

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "📝 معلومات الملف الشخصي",
        f"📄 النبذة: {signature}"
    ])

    # رابط السيرة الذاتية إن وجد
    bio_link = tiklive_user.get("bioLink")

    if isinstance(bio_link, dict):
        bio_link = bio_link.get("link") or bio_link.get("url")

    if bio_link:
        lines.append(f"🔗 رابط النبذة: {bio_link}")

    # معلومات البلد واللغة
    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "🌍 هوية الحساب ومعلومات الموقع"
    ])

    country = get_account_country(user)

    lines.append(
        f"🌐 بلد الحساب: {country}"
    )

    language = get_account_language(user)

    lines.append(
        f"🗣️ لغة النبذة حسب المصدر: {language}"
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

    if verification == "غير محدد":

        verification = format_verification(
            tiklive_user
        )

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

    if private is None:
        private = tiklive_user.get("privateAccount")

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "🔒 إعدادات الخصوصية",
        f"🔐 خصوصية الحساب: {format_privacy(private)}"
    ])

    # ظهور قائمة المتابعة
    privacy_settings = user.get("privacy_setting") or {}

    if isinstance(privacy_settings, dict):

        visibility = privacy_settings.get(
            "following_visibility"
        )

        if visibility is not None:

            lines.append(
                "👁️ ظهور قائمة المتابعة: "
                + format_source_setting(visibility)
            )

    # نسبة المتابعين
    lines.extend(
        format_follow_ratio(profile)
    )

    # إحصائيات TikLiveAPI
    lines.extend(
        format_tiklive_stats(profile)
    )

    # تحليل المنشورات
    lines.extend(
        format_post_analysis(profile)
    )

    # تاريخ إنشاء الحساب وعمره
    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "📅 معلومات إنشاء الحساب"
    ])

    lines.extend(
        format_creation_date(
            profile.get("creation_timestamp")
        )
    )

    lines.extend(
        format_account_age(
            profile.get("creation_timestamp")
        )
    )

    # الحسابات المرتبطة
    extra_fields = [
        ("📸 معرف إنستغرام", "ins_id"),
        ("🐦 معرف تويتر/X", "twitter_id"),
        ("▶️ معرف قناة يوتيوب", "youtube_channel_id"),
        ("▶️ اسم قناة يوتيوب", "youtube_channel_title")
    ]

    social_details = []

    for label, key in extra_fields:

        value = (
            user.get(key)
            or tiklive_user.get(key)
        )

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

    else:

        lines.extend([
            "━━━━━━━━━━━━━━━━━━",
            "🌐 الحسابات المرتبطة",
            "لا توجد حسابات مرتبطة ظاهرة في بيانات المصدر."
        ])

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "ℹ️ ملاحظات:",
        "• التحليل مبني على أحدث 35 منشوراً متاحاً كحد أقصى.",
        "• معدل التفاعل تقديري وليس نسبة رسمية من TikTok.",
        "• البلد ونوع الحساب والتصنيف لا تُفسر عند غياب بيانات موثوقة.",
        "• رموز إعدادات الخصوصية الرقمية لا تعني حالة محددة دون توثيق."
    ])

    return "\n".join(lines)


# ==============================
# رسالة الترحيب
# ==============================

@bot.message_handler(commands=["start"])
def start(message):

    print(
        "START COMMAND RECEIVED",
        flush=True
    )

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

    bot.reply_to(
        message,
        welcome
    )


# ==============================
# استقبال اسم المستخدم
# ==============================

@bot.message_handler(func=lambda message: True)
def handle_username(message):

    print(
        "MESSAGE HANDLER STARTED",
        flush=True
    )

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
        "قد يستغرق الأمر بعض الوقت."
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

        # إرسال المعلومات على أجزاء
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

    webhook_url = (
        RENDER_URL.rstrip("/")
        + "/"
        + SECRET
    )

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
