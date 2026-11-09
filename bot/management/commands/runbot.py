"""Telegram-бот: принимает «/start <токен>» и привязывает чат к клиенту. Long polling, python-telegram-bot."""
from asgiref.sync import sync_to_async
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from bot import services


class Command(BaseCommand):
    help = "Запускает Telegram-бота (long polling): привязка чата по одноразовой ссылке из настроек"

    def handle(self, *args, **options):
        token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")
        if not token:
            raise CommandError("Бот не настроен: заполните TELEGRAM_BOT_TOKEN (и TELEGRAM_BOT_USERNAME) в .env")

        from telegram.ext import Application, CommandHandler

        async def start(update, context):
            if update.effective_chat is None or update.message is None:
                return
            payload = context.args[0] if context.args else ""
            reply = await sync_to_async(services.consume_start)(payload, update.effective_chat.id)
            await update.message.reply_text(reply)

        application = Application.builder().token(token).build()
        application.add_handler(CommandHandler("start", start))
        self.stdout.write("Бот запущен. Остановить — Ctrl+C.")
        application.run_polling()
