
import os
import telebot

TOKEN = os.getenv("BOT_TOKEN")

bot = telebot.TeleBot(TOKEN)

@bot.message_handler(commands=['start'])
def start(message):
    bot.reply_to(
        message,
        "مرحباً بك في بوت معلومات TikTok 👋\n\n"
        "أرسل اسم مستخدم TikTok لمعرفة المعلومات العامة المتاحة عن الحساب."
    )

@bot.message_handler(func=lambda message: True)
def get_info(message):
    username = message.text.strip().replace("@", "")
    bot.reply_to(
        message,
        f"تم استلام اسم المستخدم: @{username}\n\n"
        "سيتم تطوير خدمة عرض المعلومات العامة للحساب."
    )

bot.infinity_polling()
