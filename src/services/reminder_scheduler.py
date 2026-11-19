import asyncio
from datetime import datetime
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from src.services.admin_service import AdminService
from src.services.learning_service import LearningService

logger = logging.getLogger(__name__)


async def send_hourly_reminders(bot: Bot, hour: int | None = None) -> tuple[int, int]:
    """Envía recordatorio diario a usuarios que eligieron esta hora y aún no practicaron hoy."""
    target_hour = hour if hour is not None else datetime.now().hour
    try:
        user_ids = await asyncio.to_thread(LearningService.get_users_for_reminder, target_hour)
    except Exception:
        logger.exception("Error consultando usuarios para recordatorio de las %s:00", target_hour)
        return 0, 0

    sent = 0
    blocked = 0
    for user_id in user_ids:
        try:
            await bot.send_message(
                user_id,
                "⏰ <b>¡Hora de tu práctica diaria de español!</b>\n\n"
                "Completa al menos un ejercicio hoy con /ejercicio para mantener viva tu racha 🔥.\n"
                "<i>Puedes cambiar o desactivar este aviso en /recordatorio.</i>",
                parse_mode="HTML",
            )
            sent += 1
        except TelegramForbiddenError:
            blocked += 1
            await asyncio.to_thread(AdminService.mark_user_blocked, user_id)
        except TelegramAPIError:
            logger.warning("No se pudo enviar recordatorio a %s", user_id, exc_info=True)
        await asyncio.sleep(0.05)

    if sent or blocked:
        logger.info("Recordatorios %02d:00 -> enviados=%s bloqueados=%s", target_hour, sent, blocked)
    return sent, blocked


def start_reminder_scheduler(bot: Bot) -> AsyncIOScheduler:
    """Inicia el planificador horario de recordatorios."""
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        send_hourly_reminders,
        trigger="cron",
        minute=0,
        kwargs={"bot": bot},
        id="hourly_practice_reminders",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler de recordatorios diarios iniciado")
    return scheduler
