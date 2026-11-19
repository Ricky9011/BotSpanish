import asyncio
import logging
import time
from typing import Any, Awaitable, Callable, Dict

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from src.services.user_service import UserService

logger = logging.getLogger(__name__)

TOUCH_INTERVAL_SECONDS = 300  # 5 minutos entre actualizaciones por usuario


class ActivityMiddleware(BaseMiddleware):
    """Actualiza last_seen, username y first_name en cada interacción (con throttle)."""

    def __init__(self, interval_seconds: int = TOUCH_INTERVAL_SECONDS):
        super().__init__()
        self.interval_seconds = interval_seconds
        self._last_touched: Dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = None
        if isinstance(event, (Message, CallbackQuery)):
            user = event.from_user

        if user and not user.is_bot:
            now = time.monotonic()
            last = self._last_touched.get(user.id, 0.0)
            if now - last >= self.interval_seconds:
                self._last_touched[user.id] = now
                try:
                    await asyncio.to_thread(
                        UserService.touch_user,
                        user.id,
                        user.username,
                        user.first_name,
                    )
                except Exception:
                    logger.debug("No se pudo actualizar last_seen para %s", user.id, exc_info=True)

        return await handler(event, data)
