import asyncio
from datetime import datetime, timezone
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from src.services.admin_service import AdminService
from src.services.learning_service import LearningService

logger = logging.getLogger(__name__)


async def send_hourly_reminders(bot: Bot, hour: int | None = None) -> tuple[int, int]:
    """Envía recordatorio diario a usuarios cuya hora local coincide con su reminder_hour."""
    target_utc_hour = hour if hour is not None else datetime.now(timezone.utc).hour
    try:
        user_ids = await asyncio.to_thread(LearningService.get_users_for_reminder, target_utc_hour)
    except Exception:
        logger.exception("Error consultando usuarios para recordatorio UTC %s:00", target_utc_hour)
        return 0, 0

    sent = 0
    blocked = 0
    for user_id in user_ids:
        try:
            await bot.send_message(
                user_id,
                "⏰ <b>¡Hora de tu práctica diaria de español!</b>\n\n"
                "Completa al menos un ejercicio hoy con /ejercicio para mantener viva tu racha 🔥.\n"
                "<i>Puedes cambiar tu hora o zona horaria en /recordatorio.</i>",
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
        logger.info("Recordatorios UTC %02d:00 -> enviados=%s bloqueados=%s", target_utc_hour, sent, blocked)
    return sent, blocked


def start_reminder_scheduler(bot: Bot) -> AsyncIOScheduler:
    """Inicia el planificador horario de recordatorios en UTC."""
    scheduler = AsyncIOScheduler(timezone=timezone.utc)
    scheduler.add_job(
        send_hourly_reminders,
        trigger="cron",
        minute=0,
        kwargs={"bot": bot},
        id="hourly_practice_reminders",
        replace_existing=True,
        misfire_grace_time=300,
        coalesce=True,
    )
    scheduler.start()
    logger.info("Scheduler de recordatorios diarios iniciado (UTC)")
    return scheduler
