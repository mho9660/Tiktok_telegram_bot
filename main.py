
import os
import re
import hashlib
import logging
import requests
import telebot

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from flask import Flask, request


# ==================================================
# 1. الإعدادات
# ==================================================

TOKEN = os.getenv("BOT_TOKEN")
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")
RAPIDAPI_KEY = os.getenv("RAPIDAPI_KEY")
TIKLIVE_API_KEY = os.getenv("TIKLIVE_API_KEY")

if not TOKEN or not RENDER_URL or not RAPIDAPI_KEY:
    raise RuntimeError("Missing required environment variables")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

SECRET = hashlib.sha256(TOKEN.encode()).hexdigest()[:32]

API_HOST = "scraptik.p.rapidapi.com"
API_URL = f"https://{API_HOST}/get-user"

TIKLIVE_API_URL = "https://api.tikliveapi.com/userinfo-by-username/"
TIKLIVE_POSTS_URL = "https://api.tikliveapi.com/user-posts/"

SAUDI_TZ = ZoneInfo("Asia/Riyadh")

# طلب واحد للمنشورات، دون استخدام cursor أو صفحات إضافية.
POSTS_REQUEST_COUNT = 35

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("TikTokBot")


# ==================================================
# 2. أدوات تنسيق البيانات
# ==================================================

def format_number(value):
    if value is None or value == "":
        return None

    try:
        number = float(value)

        if number.is_integer():
            return f"{int(number):,}"

        return f"{number:,.2f}"

    except (ValueError, TypeError, OverflowError):
        return str(value)


def to_number(value):
    if value is None or isinstance(value, bool):
        return None

    try:
        return float(value)

    except (ValueError, TypeError, OverflowError):
        return None


def is_empty_or_zero(value):
    if value is None or value == "":
        return True

    number = to_number(value)

    if number is not None:
        return number == 0

    return False


def format_percentage(value):
    if value is None:
        return "غير متوفر"

    return f"{value:.2f}%"


def safe_text(value, default="غير متوفر"):
    if value is None:
        return default

    value = str(value).strip()

    return value if value else default


def format_account_type(value):
    if value is None or value == "":
        return "غير محدد من المصدر"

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

    return "غير محدد من المصدر"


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

    return f"رمز المصدر: {value} (الدلالة غير مؤكدة)"


# ==================================================
# 3. البلد واللغة والتصنيف
# ==================================================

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


LANGUAGE_NAMES = {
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


def get_account_country(user):
    country = (
        user.get("country_code")
        or user.get("country")
        or user.get("region_code")
    )

    if not country:
        return "غير متوفر من المصدر"

    country = str(country).strip()

    return COUNTRY_NAMES.get(country.upper(), country)


def get_account_language(user):
    language = (
        user.get("signature_language")
        or user.get("language")
        or user.get("lang")
    )

    if not language:
        return "غير محددة من المصدر"

    language = str(language).strip().lower()

    if language in ("un", "und", "unknown", "none"):
        return "غير محددة من المصدر"

    short_language = language.split("-")[0]

    return LANGUAGE_NAMES.get(
        short_language,
        "غير محددة من المصدر"
    )


def get_account_category(user):
    category = user.get("category")

    if category is None or str(category).strip() == "":
        return "غير محدد من المصدر"

    category = str(category).strip()

    if category.isdigit():
        return f"رمز المصدر: {category} (غير مفسر)"

    return category


# ==================================================
# 4. التاريخ وعمر الحساب
# ==================================================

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
        return ["⚠️ تاريخ الإنشاء: غير متوفر من المصدر"]

    days = [
        "الاثنين", "الثلاثاء", "الأربعاء",
        "الخميس", "الجمعة", "السبت", "الأحد"
    ]

    months = [
        "يناير", "فبراير", "مارس", "أبريل",
        "مايو", "يونيو", "يوليو", "أغسطس",
        "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"
    ]

    hour = dt.hour % 12 or 12
    period = "صباحاً" if dt.hour < 12 else "مساءً"

    return [
        f"📅 يوم الإنشاء: {days[dt.weekday()]}",
        f"🗓️ تاريخ الإنشاء: {dt.day:02d} {months[dt.month - 1]} {dt.year}",
        f"🕒 ساعة الإنشاء: {hour:02d}:{dt.minute:02d}:{dt.second:02d} {period}",
        "🇸🇦 التوقيت: السعودية"
    ]


def format_account_age(timestamp):
    created = timestamp_to_datetime(timestamp)

    if created is None:
        return ["⏳ عمر الحساب: غير متوفر"]

    now = datetime.now(SAUDI_TZ)

    if created > now:
        return ["⚠️ تاريخ إنشاء الحساب غير صالح"]

    age_days = (now.date() - created.date()).days
    age_years = age_days / 365.2425

    return [
        f"⏳ عمر الحساب: {age_days:,} يوم",
        f"📆 عمر الحساب بالسنوات: {age_years:.2f} سنة"
    ]


# ==================================================
# 5. طلبات TikLiveAPI
# ==================================================

def get_tiklive_profile(username):
    if not TIKLIVE_API_KEY:
        logger.warning("TikLive API key is not configured")
        return None

    headers = {
        "X-Api-Key": TIKLIVE_API_KEY
    }

    params = {
        "username": username
    }

    try:
        logger.info("Starting TikLive profile request")

        response = requests.get(
            TIKLIVE_API_URL,
            headers=headers,
            params=params,
            timeout=25
        )

        logger.info("TikLive profile HTTP: %s", response.status_code)
        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict) or data.get("message"):
            logger.warning("TikLive profile returned no usable data")
            return None

        user = data.get("user") or {}
        stats = data.get("stats") or {}

        if not isinstance(user, dict):
            user = {}

        if not isinstance(stats, dict):
            stats = {}

        logger.info(
            "TikLive profile received; user fields=%s, stats fields=%s",
            list(user.keys()),
            list(stats.keys())
        )

        return {
            "user": user,
            "stats": stats,
            "creation_timestamp": user.get("createTime")
        }

    except (requests.RequestException, ValueError) as error:
        logger.exception("TikLive profile error: %s", error)
        return None


# ==================================================
# 6. جلب المنشورات - طلب واحد فقط
# ==================================================

def get_tiklive_posts(userid):
    if not TIKLIVE_API_KEY or not userid:
        return None

    headers = {
        "X-Api-Key": TIKLIVE_API_KEY
    }

    params = {
        "userid": str(userid),
        "count": POSTS_REQUEST_COUNT
    }

    try:
        logger.info("Starting TikLive posts request")

        response = requests.get(
            TIKLIVE_POSTS_URL,
            headers=headers,
            params=params,
            timeout=30
        )

        logger.info("TikLive posts HTTP: %s", response.status_code)
        response.raise_for_status()

        data = response.json()

        if not isinstance(data, dict) or data.get("message"):
            logger.warning("TikLive posts returned no usable data")
            return None

        videos = data.get("videos") or []

        if not isinstance(videos, list):
            videos = []

        # لا نستخدم cursor ولا نطلب صفحات أخرى.
        logger.info("TikLive posts received: %s", len(videos))

        return {
            "videos": videos
        }

    except (requests.RequestException, ValueError) as error:
        logger.exception("TikLive posts error: %s", error)
        return None


# ==================================================
# 7. تحليل المنشورات
# ==================================================

def analyze_posts(posts_data):
    if not posts_data:
        return None

    videos = posts_data.get("videos") or []

    valid_videos = [
        video for video in videos
        if isinstance(video, dict)
    ]

    if not valid_videos:
        return None

    views_values = []
    likes_values = []

    total_views = 0
    total_likes = 0
    total_comments = 0
    total_shares = 0

    # نحتفظ بالمنشورات التي تتوفر لها بيانات التفاعل كاملة
    complete_interaction_posts = []

    post_dates = []
    post_details = []

    for video in valid_videos:
        views = to_number(video.get("play_count"))
        likes = to_number(video.get("digg_count"))
        comments = to_number(video.get("comment_count"))
        shares = to_number(video.get("share_count"))

        if views is not None and views >= 0:
            views_values.append(views)
            total_views += views

        if likes is not None and likes >= 0:
            likes_values.append(likes)
            total_likes += likes

        if comments is not None and comments >= 0:
            total_comments += comments

        if shares is not None and shares >= 0:
            total_shares += shares

        # لا نحسب التفاعل للمنشور إلا إذا توفرت بياناته كاملة
        if all(
            value is not None and value >= 0
            for value in (views, likes, comments, shares)
        ):
            complete_interaction_posts.append({
                "views": views,
                "likes": likes,
                "comments": comments,
                "shares": shares
            })

        created = timestamp_to_datetime(
            video.get("create_time")
        )

        if created:
            post_dates.append(created)

        post_details.append({
            "title": safe_text(
                video.get("title") or video.get("content_desc"),
                "منشور بدون عنوان"
            ),
            "views": views,
            "likes": likes,
            "comments": comments,
            "shares": shares,
            "created": created
        })

    average_views = (
        sum(views_values) / len(views_values)
        if views_values else None
    )

    average_likes = (
        sum(likes_values) / len(likes_values)
        if likes_values else None
    )

    # معدل التفاعل من مجموع بيانات المنشورات المكتملة فقط
    engagement_rate = None

    complete_views = sum(
        post["views"]
        for post in complete_interaction_posts
    )

    complete_interactions = sum(
        post["likes"] + post["comments"] + post["shares"]
        for post in complete_interaction_posts
    )

    if complete_views > 0:
        engagement_rate = (
            complete_interactions / complete_views
        ) * 100

    now = datetime.now(SAUDI_TZ)
    last_30_days = now - timedelta(days=30)

    recent_posts = [
        date for date in post_dates
        if last_30_days <= date <= now
    ]

    sorted_dates = sorted(post_dates, reverse=True)

    latest_post = sorted_dates[0] if sorted_dates else None

    average_interval = None

    if len(sorted_dates) >= 2:
        total_span = (
            sorted_dates[0] - sorted_dates[-1]
        ).total_seconds() / 86400

        average_interval = total_span / (len(sorted_dates) - 1)

    # أعلى منشور من حيث المشاهدات
    posts_with_views = [
        post for post in post_details
        if post["views"] is not None
    ]

    top_views_post = (
        max(posts_with_views, key=lambda item: item["views"])
        if posts_with_views else None
    )

    # أعلى منشور من حيث الإعجابات
    posts_with_likes = [
        post for post in post_details
        if post["likes"] is not None
    ]

    top_likes_post = (
        max(posts_with_likes, key=lambda item: item["likes"])
        if posts_with_likes else None
    )

    # أكثر أيام الأسبوع نشاطاً
    weekday_names = [
        "الاثنين", "الثلاثاء", "الأربعاء",
        "الخميس", "الجمعة", "السبت", "الأحد"
    ]

    weekday_counts = {}

    for date in post_dates:
        day = weekday_names[date.weekday()]
        weekday_counts[day] = weekday_counts.get(day, 0) + 1

    most_active_day = None

    if weekday_counts:
        most_active_day = max(
            weekday_counts,
            key=weekday_counts.get
        )

    return {
        "sample_count": len(valid_videos),
        "views_count": len(views_values),
        "likes_count": len(likes_values),
        "total_views": total_views,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "total_shares": total_shares,
        "average_views": average_views,
        "average_likes": average_likes,
        "engagement_rate": engagement_rate,
        "engagement_sample": len(complete_interaction_posts),
        "recent_posts": len(recent_posts),
        "latest_post": latest_post,
        "oldest_post": sorted_dates[-1] if sorted_dates else None,
        "average_interval": average_interval,
        "top_views_post": top_views_post,
        "top_likes_post": top_likes_post,
        "most_active_day": most_active_day
    }


# ==================================================
# 8. تنسيق تحليل المنشورات
# ==================================================

def format_post_analysis(profile):
    analysis = profile.get("post_analysis")

    lines = [
        "━━━━━━━━━━━━━━━━━━",
        "📊 تحليل أداء المحتوى"
    ]

    if not analysis:
        lines.append("⚠️ لا تتوفر منشورات كافية للتحليل.")
        return lines

    lines.append(
        f"📦 عدد المنشورات المستلمة: {analysis['sample_count']}"
    )

    lines.append(
        f"👁️ متوسط المشاهدات: "
        f"{format_number(round(analysis['average_views'])) if analysis['average_views'] is not None else 'غير متوفر'}"
    )

    lines.append(
        f"❤️ متوسط الإعجابات: "
        f"{format_number(round(analysis['average_likes'])) if analysis['average_likes'] is not None else 'غير متوفر'}"
    )

    if analysis["engagement_rate"] is not None:
        lines.append(
            f"📈 معدل التفاعل حسب المشاهدات: "
            f"{format_percentage(analysis['engagement_rate'])}"
        )

        lines.append(
            f"ℹ️ عدد المنشورات المستخدمة في حساب التفاعل: "
            f"{analysis['engagement_sample']}"
        )
    else:
        lines.append("📈 معدل التفاعل: غير متوفر")

    lines.extend([
        f"👁️ إجمالي المشاهدات: {format_number(analysis['total_views'])}",
        f"❤️ إجمالي الإعجابات: {format_number(analysis['total_likes'])}",
        f"💬 إجمالي التعليقات: {format_number(analysis['total_comments'])}",
        f"🔁 إجمالي المشاركات: {format_number(analysis['total_shares'])}"
    ])

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "🏆 أفضل المنشورات"
    ])

    top_views = analysis["top_views_post"]

    if top_views:
        lines.append(
            f"👁️ الأعلى مشاهدة: {format_number(top_views['views'])} مشاهدة"
        )
    else:
        lines.append("👁️ الأعلى مشاهدة: غير متوفر")

    top_likes = analysis["top_likes_post"]

    if top_likes:
        lines.append(
            f"❤️ الأعلى إعجاباً: {format_number(top_likes['likes'])} إعجاب"
        )
    else:
        lines.append("❤️ الأعلى إعجاباً: غير متوفر")

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "📅 نشاط النشر"
    ])

    latest = analysis["latest_post"]

    lines.append(
        f"🆕 آخر منشور: {latest.strftime('%Y-%m-%d %H:%M') if latest else 'غير متوفر'}"
    )

    oldest = analysis["oldest_post"]

    lines.append(
        f"📌 أقدم منشور في العينة: {oldest.strftime('%Y-%m-%d %H:%M') if oldest else 'غير متوفر'}"
    )

    lines.append(
        f"📆 منشورات آخر 30 يوماً: {analysis['recent_posts']}"
    )

    interval = analysis["average_interval"]

    lines.append(
        f"⏱️ متوسط الفاصل بين المنشورات: "
        f"{f'{interval:.1f} يوم' if interval is not None else 'غير كافٍ للحساب'}"
    )

    if analysis["most_active_day"]:
        lines.append(
            f"📅 أكثر أيام النشر نشاطاً في العينة: {analysis['most_active_day']}"
        )

    lines.append(
        "ℹ️ النتائج مبنية على المنشورات التي أعادها المصدر في الطلب الحالي فقط."
    )

    return lines


# ==================================================
# 9. جلب بيانات الحساب من RapidAPI
# ==================================================

def get_tiktok_profile(username):
    headers = {
        "x-rapidapi-key": RAPIDAPI_KEY,
        "x-rapidapi-host": API_HOST
    }

    params = {
        "username": username,
        "compact": "0"
    }

    logger.info("Starting RapidAPI request")

    response = requests.get(
        API_URL,
        headers=headers,
        params=params,
        timeout=30
    )

    logger.info("RapidAPI HTTP: %s", response.status_code)
    response.raise_for_status()

    data = response.json()

    if not isinstance(data, dict):
        return None

    if str(data.get("status_code")) != "0":
        logger.warning("RapidAPI returned unsuccessful status")
        return None

    user = data.get("user") or {}

    if not isinstance(user, dict) or not user:
        return None

    logger.info("RapidAPI user fields: %s", list(user.keys()))

    # بيانات TikLiveAPI
    tiklive_data = get_tiklive_profile(username)

    creation_timestamp = None

    if tiklive_data:
        creation_timestamp = tiklive_data.get("creation_timestamp")

    if creation_timestamp is None:
        creation_timestamp = find_creation_timestamp(data)

    logger.info("Final creation timestamp: %s", creation_timestamp)

    # جلب المنشورات بطلب واحد فقط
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

    if not isinstance(avatar, dict):
        avatar = {}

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


# ==================================================
# 10. إحصائيات TikLiveAPI
# ==================================================

def format_tiklive_stats(profile):
    tiklive = profile.get("tiklive")

    if not tiklive:
        return [
            "━━━━━━━━━━━━━━━━━━",
            "📊 بيانات TikLiveAPI",
            "⚠️ غير متوفرة حالياً."
        ]

    stats = tiklive.get("stats") or {}
    user = tiklive.get("user") or {}

    lines = [
        "━━━━━━━━━━━━━━━━━━",
        "📊 بيانات إضافية من TikLiveAPI"
    ]

    stat_fields = [
        ("👥 المتابعون", "followerCount"),
        ("➡️ المتابَعون", "followingCount"),
        ("❤️ إجمالي الإعجابات", "heartCount"),
        ("🎬 عدد الفيديوهات", "videoCount")
    ]

    found = False

    for label, key in stat_fields:
        value = format_number(stats.get(key))

        if value is not None:
            lines.append(f"{label}: {value}")
            found = True

    if not found:
        lines.append("⚠️ الإحصائيات غير متوفرة من المصدر.")

    if user.get("verified") is not None:
        lines.append(
            "☑️ التوثيق: " + format_verification(user)
        )

    if user.get("privateAccount") is not None:
        lines.append(
            "🔒 الخصوصية: " + format_privacy(user.get("privateAccount"))
        )

    settings = [
        ("💬 إعدادات التعليقات", "commentSetting"),
        ("🎵 إعدادات الدويتو", "duetSetting"),
        ("✂️ إعدادات الستيتش", "stitchSetting")
    ]

    for label, key in settings:
        lines.append(
            f"{label}: {format_source_setting(user.get(key))}"
        )

    if user.get("UserStoryStatus") is not None:
        lines.append(
            f"📖 رمز حالة القصص: {user.get('UserStoryStatus')}"
        )

    return lines


# ==================================================
# 11. نسبة المتابعين
# ==================================================

def format_follow_ratio(profile):
    tiklive = profile.get("tiklive") or {}
    stats = tiklive.get("stats") or {}

    followers = to_number(stats.get("followerCount"))
    following = to_number(stats.get("followingCount"))

    lines = [
        "━━━━━━━━━━━━━━━━━━",
        "👥 نسبة المتابعين إلى المتابَعين"
    ]

    if followers is None or following is None:
        lines.append("⚠️ البيانات اللازمة للحساب غير متوفرة.")
        return lines

    if following == 0:
        lines.append("📊 لا يتابع الحساب أي حسابات.")
        return lines

    ratio = followers / following

    lines.extend([
        f"📊 النسبة: {ratio * 100:.2f}%",
        f"👤 لكل حساب يتابعه: {ratio:.2f} متابع"
    ])

    return lines


# ==================================================
# 12. تنسيق معلومات الحساب
# ==================================================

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

    stats_fields = [
        ("👥 المتابعون", "follower_count"),
        ("➡️ المتابَعون", "following_count"),
        ("❤️ إجمالي الإعجابات", "total_favorited"),
        ("🎬 إجمالي الفيديوهات", "aweme_count"),
        ("🎥 الفيديوهات الظاهرة", "visible_videos_count"),
        ("⭐ الحسابات المفضلة", "favoriting_count"),
        ("🔁 المشاركات", "forward_count"),
        ("👫 الأصدقاء", "friend_count")
    ]

    for label, key in stats_fields:
        value = format_number(user.get(key))

        if value is not None:
            lines.append(f"{label}: {value}")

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

    bio_link = tiklive_user.get("bioLink")

    if isinstance(bio_link, dict):
        bio_link = bio_link.get("link") or bio_link.get("url")

    if bio_link:
        lines.append(f"🔗 رابط النبذة: {bio_link}")

    # هوية الحساب
    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "🌍 هوية الحساب"
    ])

    lines.append(
        f"🌐 بلد الحساب: {get_account_country(user)}"
    )

    lines.append(
        f"🗣️ لغة النبذة: {get_account_language(user)}"
    )

    lines.append(
        "👤 نوع الحساب: "
        + format_account_type(user.get("account_type"))
    )

    lines.append(
        "🎯 تصنيف النشاط: "
        + get_account_category(user)
    )

    verification = format_verification(user)

    if verification == "غير محدد":
        verification = format_verification(tiklive_user)

    lines.append(
        f"✅ حالة التوثيق: {verification}"
    )

    # تفاصيل إضافية
    details = [
        ("🏢 توثيق المنشأة", "enterprise_verify_reason"),
        ("🎖️ التوثيق المخصص", "custom_verify"),
        ("🆔 الرقم المختصر", "short_id"),
        ("📺 رقم البث", "room_id")
    ]

    extra_details = []

    for label, key in details:
        value = user.get(key)

        if not is_empty_or_zero(value):
            extra_details.append(f"{label}: {value}")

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

    privacy_settings = user.get("privacy_setting") or {}

    if isinstance(privacy_settings, dict):
        visibility = privacy_settings.get("following_visibility")

        if visibility is not None:
            lines.append(
                "👁️ ظهور قائمة المتابعة: "
                + format_source_setting(visibility)
            )

    # النسب والإحصائيات الإضافية
    lines.extend(format_follow_ratio(profile))
    lines.extend(format_tiklive_stats(profile))
    lines.extend(format_post_analysis(profile))

    # تاريخ الإنشاء
    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "📅 معلومات إنشاء الحساب"
    ])

    lines.extend(
        format_creation_date(profile.get("creation_timestamp"))
    )

    lines.extend(
        format_account_age(profile.get("creation_timestamp"))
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
        value = user.get(key) or tiklive_user.get(key)

        if not is_empty_or_zero(value):
            social_details.append(f"{label}: {value}")

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "🌐 الحسابات المرتبطة"
    ])

    if social_details:
        lines.extend(social_details)
    else:
        lines.append(
            "لا توجد حسابات مرتبطة ظاهرة في بيانات المصدر."
        )

    lines.extend([
        "━━━━━━━━━━━━━━━━━━",
        "ℹ️ ملاحظات",
        "• التحليل مبني على المنشورات التي أعادها المصدر فعلياً.",
        "• معدل التفاعل تقديري ويُحسب من بيانات المشاهدات والتفاعلات المتاحة.",
        "• البلد واللغة والتصنيف لا تُفسر عند غياب بيانات موثوقة.",
        "• الرموز الرقمية لا تُفسر دون توثيق رسمي."
    ])

    return "\n".join(lines)


# ==================================================
# 13. تقسيم الرسائل الطويلة
# ==================================================

def split_message(text, max_length=3900):
    lines = text.split("\n")
    chunks = []
    current = ""

    for line in lines:
        candidate = current + ("\n" if current else "") + line

        if len(candidate) > max_length and current:
            chunks.append(current)
            current = line
        else:
            current = candidate

    if current:
        chunks.append(current)

    return chunks


# ==================================================
# 14. رسالة الترحيب
# ==================================================

@bot.message_handler(commands=["start"])
def start(message):
    welcome = (
        "🎉 أهلاً بك في بوت معلومات TikTok\n\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "🔍 استكشف معلومات حسابات تيك توك بسهولة وسرعة.\n\n"
        "📩 أرسل يوزر تيك توك الذي تريد عرض معلوماته.\n\n"
        "━━━━━━━━━━━━━━━━━━\n\n"
        "👨‍💻 المطور الرسمي للبوت:\n"
        "@j555i\n\n"
        "✨ نتمنى لك تجربة ممتعة!"
    )

    bot.reply_to(message, welcome)


# ==================================================
# 15. استقبال اسم المستخدم
# ==================================================

@bot.message_handler(func=lambda message: True)
def handle_username(message):
    if not message.text:
        bot.reply_to(message, "⚠️ أرسل يوزر تيك توك صحيح.")
        return

    username = message.text.strip()

    if username.startswith("@"):
        username = username[1:]

    # التحقق من صيغة اسم المستخدم
    if not re.fullmatch(r"[A-Za-z0-9._]{1,24}", username):
        bot.reply_to(
            message,
            "⚠️ اسم المستخدم غير صحيح.\n"
            "أرسل اليوزر فقط، مع أو بدون @."
        )
        return

    logger.info("Requested username: %s", username)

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

        # إرسال صورة الحساب إن توفرت
        if profile.get("image"):
            try:
                bot.send_photo(
                    message.chat.id,
                    profile["image"],
                    caption=f"🖼️ صورة الحساب: @{username}"
                )

            except Exception as image_error:
                logger.warning("Image sending failed: %s", image_error)

        # إرسال المعلومات على أجزاء مع الحفاظ على ترتيب الأسطر
        for part in split_message(caption):
            bot.send_message(
                message.chat.id,
                part
            )

        bot.delete_message(
            message.chat.id,
            status.message_id
        )

        logger.info("Profile sent successfully")

    except requests.exceptions.Timeout:
        logger.exception("API timeout")

        bot.edit_message_text(
            "⏳ استغرق الاتصال وقتاً أطول من المتوقع.\n"
            "يرجى المحاولة مرة أخرى.",
            message.chat.id,
            status.message_id
        )

    except requests.exceptions.RequestException:
        logger.exception("API connection error")

        bot.edit_message_text(
            "⚠️ تعذر الاتصال بخدمة TikTok.\n"
            "يرجى المحاولة مرة أخرى.",
            message.chat.id,
            status.message_id
        )

    except Exception:
        logger.exception("Unexpected bot error")

        bot.edit_message_text(
            "❌ حدث خطأ أثناء جلب المعلومات.\n"
            "يرجى المحاولة لاحقاً.",
            message.chat.id,
            status.message_id
        )


# ==================================================
# 16. الصفحة الرئيسية
# ==================================================

@app.route("/", methods=["GET"])
def home():
    return "TikTok Telegram Bot is running!", 200


# ==================================================
# 17. Webhook
# ==================================================

@app.route("/" + SECRET, methods=["POST"])
def webhook():
    if not request.is_json:
        return "Invalid request", 403

    try:
        update = telebot.types.Update.de_json(
            request.get_data().decode("utf-8")
        )

        logger.info(
            "Webhook update received: %s",
            update.update_id
        )

        bot.process_new_updates([update])

        return "OK", 200

    except Exception:
        logger.exception("Webhook error")
        return "Error", 500


# ==================================================
# 18. تشغيل البوت
# ==================================================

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

    logger.info("Telegram webhook set successfully")

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 10000))
    )
