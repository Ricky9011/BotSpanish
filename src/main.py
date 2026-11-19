import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, F
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, Message
from dotenv import load_dotenv

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_COMMANDS = [
    BotCommand(command="start", description="Iniciar el bot y ver el menú"),
    BotCommand(command="ejercicio", description="Practicar un ejercicio de tu nivel"),
    BotCommand(command="repasar", description="Repasar ejercicios fallados"),
    BotCommand(command="categorias", description="Practicar por categoría"),
    BotCommand(command="reto", description="Reto diario de nivel superior"),
    BotCommand(command="duelo", description="Competir 1v1 con un amigo"),
    BotCommand(command="aula", description="Aulas virtuales y tareas"),
    BotCommand(command="ranking", description="Top semanal y global"),
    BotCommand(command="progreso", description="Tus estadísticas y racha"),
    BotCommand(command="logros", description="Insignias desbloqueadas"),
    BotCommand(command="nivel", description="Cambiar tu nivel"),
    BotCommand(command="test_nivel", description="Test rápido de nivel (3 preguntas)"),
    BotCommand(command="recordatorio", description="Configurar aviso diario y zona horaria"),
    BotCommand(command="curiosidad", description="Curiosidad del idioma español"),
    BotCommand(command="premium", description="Plan Premium, protectores de racha y apoyo"),
    BotCommand(command="invitar", description="Enlace de invitación"),
    BotCommand(command="opinion", description="Enviar sugerencias o reportar errores"),
    BotCommand(command="ayuda", description="Ver todos los comandos"),
]


async def register_bot_commands(bot: Bot) -> None:
    """Registra la lista de comandos en el menú nativo de Telegram."""
    try:
        await bot.set_my_commands(BOT_COMMANDS)
        logger.info("Comandos de Telegram registrados (%s comandos)", len(BOT_COMMANDS))
    except Exception:
        logger.warning("No se pudieron registrar los comandos en Telegram", exc_info=True)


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
    from src.handlers.premium import router as premium_router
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
    dp.include_router(premium_router)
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
        await register_bot_commands(bot)
        logger.info("🚀 Bot híbrido iniciado")
        await dp.start_polling(
            bot,
            allowed_updates=["message", "callback_query", "pre_checkout_query"],
        )
    finally:
        scheduler.shutdown(wait=False)


if __name__ == "__main__":
    asyncio.run(main())
