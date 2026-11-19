import asyncio
import html
import logging
import os
import time
import psycopg2

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.keyboards.main_menu import MainMenuKeyboard
from src.services.database import DatabaseService

logger = logging.getLogger(__name__)
router = Router(name="feedback")

MAX_FEEDBACK_LEN = 2000
COOLDOWN_SECONDS = 60
CANCEL_FEEDBACK_TEXT = "❌ Cancelar opinión"

MENU_BUTTON_TEXTS = {
    "📝 Ejercicio",
    "🏆 Reto Diario",
    "📊 Progreso",
    "📊 Mis estadísticas",
    "🎖️ Mis Logros",
    "⚙️ Cambiar Nivel",
    "📚 Curiosidad",
    "👥 Invitar Amigos",
    "💎 Premium",
    "💬 Enviar Opinión",
}

# Diccionario en memoria para control de spam (Rate Limiting)
_last_feedback: dict[int, float] = {}


class FeedbackStates(StatesGroup):
    waiting_feedback = State()


def _cancel_feedback_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=CANCEL_FEEDBACK_TEXT)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def _get_admin_id() -> int | None:
    raw = os.getenv("ADMIN_USER_ID")
    if not raw:
        return None
    try:
        return int(raw.strip())
    except ValueError:
        return None


def is_rate_limited(user_id: int) -> bool:
    """Verifica el cooldown del usuario y limpia entradas expiradas."""
    now = time.time()
    expired_keys = [k for k, ts in _last_feedback.items() if now - ts > COOLDOWN_SECONDS]
    for k in expired_keys:
        del _last_feedback[k]

    if user_id in _last_feedback and now - _last_feedback[user_id] < COOLDOWN_SECONDS:
        return True
    return False


async def _notify_admin_new_feedback(
    bot: Bot,
    feedback_id: int,
    user_id: int,
    username: str | None,
    first_name: str | None,
    feedback_text: str,
) -> None:
    """Envía una notificación inmediata al admin cuando llega una nueva opinión."""
    admin_id = _get_admin_id()
    if not admin_id or bot is None:
        return

    safe_name = html.escape(first_name or "Sin nombre")
    user_label = f"@{html.escape(username)}" if username else safe_name
    preview = html.escape(feedback_text[:800])

    builder = InlineKeyboardBuilder()
    builder.button(text="💬 Responder", callback_data=f"admin:reply_user:{user_id}:{feedback_id}")
    builder.button(text="✅ Marcar leída", callback_data=f"admin:review_read:{feedback_id}")
    builder.adjust(2)

    try:
        await bot.send_message(
            admin_id,
            f"📩 <b>Nueva opinión #{feedback_id}</b>\n"
            f"👤 Usuario: {user_label} (<code>{user_id}</code>)\n\n"
            f"{preview}",
            parse_mode="HTML",
            reply_markup=builder.as_markup(),
        )
    except Exception:
        logger.warning("No se pudo notificar al admin sobre el feedback #%s", feedback_id, exc_info=True)


@router.message(Command("opinion"))
@router.message(F.text == "💬 Enviar Opinión")
async def cmd_opinion(message: Message, state: FSMContext):
    await state.set_state(FeedbackStates.waiting_feedback)
    await message.answer(
        "📝 Por favor, escribe tu opinión, sugerencia o reporte de error.\n\n"
        "<i>Solo se admite texto. Pulsa «❌ Cancelar opinión» o envía /cancelar para volver al menú.</i>",
        parse_mode="HTML",
        reply_markup=_cancel_feedback_keyboard(),
    )


@router.message(Command("cancel", "cancelar"), FeedbackStates.waiting_feedback)
@router.message(F.text == CANCEL_FEEDBACK_TEXT, FeedbackStates.waiting_feedback)
async def cancel_feedback(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "❌ Envío de opinión cancelado. Volviendo al menú principal.",
        reply_markup=MainMenuKeyboard.main_menu(),
    )


@router.message(FeedbackStates.waiting_feedback)
async def receive_opinion(message: Message, state: FSMContext, bot: Bot | None = None):
    if not message.from_user:
        return

    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name

    # 1. Validación de Spam (Rate Limiting)
    if is_rate_limited(user_id):
        await message.answer(
            "⏳ Por favor, espera un minuto antes de enviar otra opinión.",
            reply_markup=_cancel_feedback_keyboard(),
        )
        return

    # 2. Validación de Entrada
    feedback_text = message.text.strip() if message.text else None

    if not feedback_text:
        await message.answer(
            "⚠️ El feedback debe contener texto. No se admiten fotos, audios ni vídeos.",
            reply_markup=_cancel_feedback_keyboard(),
        )
        return

    if feedback_text in MENU_BUTTON_TEXTS:
        await message.answer(
            "⚠️ Estás en modo opinión. Escribe tu mensaje o pulsa «❌ Cancelar opinión» para salir.",
            reply_markup=_cancel_feedback_keyboard(),
        )
        return

    if len(feedback_text) > MAX_FEEDBACK_LEN:
        await message.answer(
            f"⚠️ El texto es demasiado largo. El máximo permitido es de {MAX_FEEDBACK_LEN} caracteres.",
            reply_markup=_cancel_feedback_keyboard(),
        )
        return

    # 3. Guardar en Base de Datos
    def save_feedback_sync() -> int:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO users (user_id, username, first_name, is_active, last_seen)
                VALUES (%s, %s, %s, TRUE, CURRENT_TIMESTAMP)
                ON CONFLICT (user_id) DO UPDATE SET
                    username = COALESCE(EXCLUDED.username, users.username),
                    first_name = COALESCE(EXCLUDED.first_name, users.first_name),
                    is_active = TRUE,
                    last_seen = CURRENT_TIMESTAMP
            """, (user_id, username, first_name))

            cursor.execute("""
                INSERT INTO feedback (user_id, message)
                VALUES (%s, %s)
                RETURNING id
            """, (user_id, feedback_text))
            row = cursor.fetchone()
            return row[0] if row else 0

    try:
        feedback_id = await asyncio.to_thread(save_feedback_sync)
        _last_feedback[user_id] = time.time()
    except psycopg2.Error:
        logger.exception("Error de base de datos al guardar feedback del usuario %s", user_id)
        await message.answer(
            "⚠️ Ocurrió un error interno al guardar tu opinión. Inténtalo más tarde.",
            reply_markup=MainMenuKeyboard.main_menu(),
        )
        await state.clear()
        return
    except Exception:
        logger.exception("Error inesperado al procesar feedback del usuario %s", user_id)
        await message.answer(
            "⚠️ Ha ocurrido un error inesperado. Inténtalo más tarde.",
            reply_markup=MainMenuKeyboard.main_menu(),
        )
        await state.clear()
        return

    # 4. Finalización exitosa y notificación al admin
    await state.clear()
    await message.answer(
        "✅ ¡Gracias por tu opinión! Tu mensaje fue guardado y nos ayuda a seguir mejorando.",
        reply_markup=MainMenuKeyboard.main_menu(),
    )

    active_bot = bot or getattr(message, "bot", None)
    await _notify_admin_new_feedback(
        bot=active_bot,
        feedback_id=feedback_id,
        user_id=user_id,
        username=username,
        first_name=first_name,
        feedback_text=feedback_text,
    )


async def cmd_feedback_button(message: Message, state: FSMContext):
    """Compatibilidad con imports previos."""
    await cmd_opinion(message, state)


__all__ = [
    "router",
    "FeedbackStates",
    "cmd_opinion",
    "receive_opinion",
    "cmd_feedback_button",
    "cancel_feedback",
    "is_rate_limited",
]
