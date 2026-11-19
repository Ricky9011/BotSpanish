import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():
    load_dotenv()
    token = os.getenv("TOKEN")

    if not token:
        logger.error("❌ Token no encontrado")
        return

    bot = Bot(token=token)
    dp = Dispatcher(storage=MemoryStorage())

    from src.services.database import DatabaseService
    DatabaseService.initialize()

    # Middleware de actividad real (last_seen, username, first_name)
    from src.middlewares.activity import ActivityMiddleware
    activity_mw = ActivityMiddleware()
    dp.message.middleware(activity_mw)
    dp.callback_query.middleware(activity_mw)

    # Registrar routers en orden limpio (sin duplicidades)
    from src.handlers.commands import router as commands_router
    from src.handlers.curiosities import router as curiosities_router
    from src.handlers.nivel import router as nivel_router
    from src.handlers.progress import router as progress_router
    from src.handlers.invitar import router as invitar_router
    from src.handlers.duels import router as duels_router
    from src.handlers.classroom import router as classroom_router
    from src.handlers.feedback import router as feedback_router
    from src.handlers.admin import router as admin_router
    from src.handlers.exercises import router as exercises_router
    from src.handlers.callbacks import router as callbacks_router

    dp.include_router(commands_router)
    dp.include_router(curiosities_router)
    dp.include_router(nivel_router)
    dp.include_router(progress_router)
    dp.include_router(invitar_router)
    dp.include_router(duels_router)
    dp.include_router(classroom_router)
    dp.include_router(feedback_router)
    dp.include_router(admin_router)
    dp.include_router(exercises_router)
    dp.include_router(callbacks_router)

    @dp.message(F.text.regexp(r"^\d+$"))
    async def numeric_fallback(message: Message):
        logger.info("Respuesta numérica recibida: %s", message.text)

    # Iniciar scheduler de recordatorios diarios
    from src.services.reminder_scheduler import start_reminder_scheduler
    scheduler = start_reminder_scheduler(bot)

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("🚀 Bot híbrido iniciado")
        await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    finally:
        scheduler.shutdown(wait=False)


if __name__ == "__main__":
    asyncio.run(main())
