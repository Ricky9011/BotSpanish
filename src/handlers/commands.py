import asyncio
import html
import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from src.keyboards.main_menu import MainMenuKeyboard
from src.services.learning_service import LearningService
from src.services.user_service import UserService

logger = logging.getLogger(__name__)
router = Router(name="commands")


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext, command: CommandObject | None = None, bot: Bot | None = None):
    await state.clear()
    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name

    # Registrar o actualizar usuario
    await asyncio.to_thread(UserService.register_user, user_id, username, first_name)

    payload = (command.args or "").strip() if command else ""

    # Deep-link de referido: /start ref_<user_id>
    if payload.startswith("ref_"):
        ref_raw = payload[4:]
        if ref_raw.isdigit():
            referrer_id = int(ref_raw)
            linked = await asyncio.to_thread(LearningService.register_referral, user_id, referrer_id)
            if linked:
                active_bot = bot or getattr(message, "bot", None)
                if active_bot:
                    try:
                        await active_bot.send_message(
                            referrer_id,
                            f"🎉 ¡<b>{html.escape(first_name or 'Un amigo')}</b> se unió usando tu enlace de invitación!",
                            parse_mode="HTML",
                        )
                    except Exception:
                        pass

    # Mensaje de bienvenida
    welcome_text = (
        f"👋 ¡Hola <b>{html.escape(first_name or 'amigo')}</b>!\n"
        "Bienvenido a tu práctica diaria de español.\n\n"
        "Elige una opción del menú o usa /ayuda para ver todos los comandos."
    )
    await message.answer(
        welcome_text,
        parse_mode="HTML",
        reply_markup=MainMenuKeyboard.main_menu(),
    )

    # Deep-link de duelo 1v1: /start duel_<CODE>
    if payload.startswith("duel_"):
        from src.handlers.duels import start_duel_by_code
        await start_duel_by_code(message, state, payload[5:])
    # Deep-link de aula: /start class_<CODE>
    elif payload.startswith("class_"):
        from src.handlers.classroom import join_classroom_by_code_flow
        await join_classroom_by_code_flow(message, payload[6:])


@router.message(Command("ayuda"))
async def cmd_help(message: Message):
    help_text = (
        "📖 <b>Comandos Disponibles</b>\n\n"
        "<b>📝 Práctica:</b>\n"
        "• /ejercicio — Ejercicio según tu nivel\n"
        "• /repasar — Repasar ejercicios fallados\n"
        "• /categorias — Practicar por categoría\n"
        "• /reto — Reto diario de nivel superior (+puntos)\n\n"
        "<b>⚔️ Social y Aulas:</b>\n"
        "• /duelo — Competir 1v1 con un amigo\n"
        "• /aula — Aulas virtuales y tareas (profesores y alumnos)\n"
        "• /ranking — Top semanal y global\n\n"
        "<b>📊 Progreso y Ajustes:</b>\n"
        "• /progreso — Tus estadísticas y racha\n"
        "• /logros — Insignias desbloqueadas\n"
        "• /nivel — Cambiar nivel\n"
        "• /recordatorio — Configurar aviso diario\n\n"
        "<b>🎮 Extras:</b>\n"
        "• /curiosidad — Curiosidades del español\n"
        "• /invitar — Enlace de invitación\n"
        "• /opinion — Enviar sugerencias o reportar errores"
    )
    await message.answer(help_text, parse_mode="HTML")


@router.message(F.text == "Volver al menú")
async def back_to_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🏠 Volviendo al menú principal...",
        reply_markup=MainMenuKeyboard.main_menu(),
    )
