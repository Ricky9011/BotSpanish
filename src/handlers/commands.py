import asyncio
import html
import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.keyboards.main_menu import MainMenuKeyboard
from src.services.learning_service import LearningService
from src.services.user_service import UserService

logger = logging.getLogger(__name__)
router = Router(name="commands")

PLACEMENT_QUESTIONS = [
    {
        "level_hint": "Principiante",
        "question": "Elige la forma correcta:\n<i>«Nosotros ___ estudiantes de español.»</i>",
        "options": ["somos", "estamos", "son"],
        "correct": 0,
    },
    {
        "level_hint": "Intermedio",
        "question": "Completa la frase:\n<i>«Ayer, mientras yo ___ a casa, empezó a llover.»</i>",
        "options": ["caminé", "caminaba", "camino"],
        "correct": 1,
    },
    {
        "level_hint": "Avanzado",
        "question": "Elige la opción más natural:\n<i>«Ojalá ___ tiempo mañana para terminar el proyecto.»</i>",
        "options": ["tenemos", "tendremos", "tengamos"],
        "correct": 2,
    },
]


def evaluate_placement_level(score: int) -> str:
    """Asigna nivel inicial según aciertos en el test rápido (0-3)."""
    if score >= 3:
        return "avanzado"
    if score == 2:
        return "intermedio"
    return "principiante"


def _placement_invite_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="🎯 Hacer test de nivel (3 preguntas)", callback_data="placement:start")
    builder.button(text="⏭️ Empezar en Principiante", callback_data="placement:skip")
    builder.adjust(1)
    return builder.as_markup()


def _placement_question_keyboard(step: int, score: int):
    builder = InlineKeyboardBuilder()
    q = PLACEMENT_QUESTIONS[step]
    for idx, opt in enumerate(q["options"]):
        builder.button(text=opt, callback_data=f"placement:ans:{step}:{score}:{idx}")
    builder.adjust(1)
    return builder.as_markup()


def _format_placement_question(step: int) -> str:
    q = PLACEMENT_QUESTIONS[step]
    total = len(PLACEMENT_QUESTIONS)
    return (
        f"🎯 <b>Test rápido de nivel ({step + 1}/{total})</b>\n\n"
        f"{q['question']}"
    )


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext, command: CommandObject | None = None, bot: Bot | None = None):
    await state.clear()
    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name

    # Registrar o actualizar usuario
    is_new = await asyncio.to_thread(UserService.register_user, user_id, username, first_name)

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
    elif is_new:
        await message.answer(
            "🧭 <b>¿Quieres descubrir tu nivel inicial?</b>\n\n"
            "Responde 3 preguntas rápidas (toma menos de 30 segundos) para ajustar tus ejercicios automáticamente.",
            parse_mode="HTML",
            reply_markup=_placement_invite_keyboard(),
        )


@router.message(Command("test_nivel"))
async def cmd_placement_test(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        _format_placement_question(0),
        parse_mode="HTML",
        reply_markup=_placement_question_keyboard(step=0, score=0),
    )


@router.callback_query(F.data == "placement:start")
async def cb_placement_start(callback: CallbackQuery):
    try:
        await callback.message.edit_text(
            _format_placement_question(0),
            parse_mode="HTML",
            reply_markup=_placement_question_keyboard(step=0, score=0),
        )
    except Exception:
        await callback.message.answer(
            _format_placement_question(0),
            parse_mode="HTML",
            reply_markup=_placement_question_keyboard(step=0, score=0),
        )
    await callback.answer()


@router.callback_query(F.data == "placement:skip")
async def cb_placement_skip(callback: CallbackQuery):
    await asyncio.to_thread(UserService.set_user_level, callback.from_user.id, "principiante")
    try:
        await callback.message.edit_text(
            "✅ ¡Listo! Empezarás en nivel <b>Principiante</b>.\n"
            "Usa /ejercicio para comenzar o /test_nivel cuando quieras hacer el diagnóstico.",
            parse_mode="HTML",
        )
    except Exception:
        pass
    await callback.answer("Nivel Principiante seleccionado")


@router.callback_query(F.data.startswith("placement:ans:"))
async def cb_placement_answer(callback: CallbackQuery):
    parts = callback.data.split(":")
    step = int(parts[2])
    score = int(parts[3])
    chosen = int(parts[4])

    if step < 0 or step >= len(PLACEMENT_QUESTIONS):
        await callback.answer("Test expirado")
        return

    is_correct = chosen == PLACEMENT_QUESTIONS[step]["correct"]
    new_score = score + (1 if is_correct else 0)
    next_step = step + 1

    if next_step < len(PLACEMENT_QUESTIONS):
        feedback = "✅ ¡Correcto!" if is_correct else "ℹ️ Seguimos con la siguiente."
        try:
            await callback.message.edit_text(
                f"{feedback}\n\n" + _format_placement_question(next_step),
                parse_mode="HTML",
                reply_markup=_placement_question_keyboard(step=next_step, score=new_score),
            )
        except Exception:
            pass
        await callback.answer()
        return

    assigned_level = evaluate_placement_level(new_score)
    await asyncio.to_thread(UserService.set_user_level, callback.from_user.id, assigned_level)
    try:
        await callback.message.edit_text(
            f"🎉 <b>¡Test completado!</b>\n\n"
            f"Aciertos: <b>{new_score}/{len(PLACEMENT_QUESTIONS)}</b>\n"
            f"Tu nivel recomendado: <b>{assigned_level.capitalize()}</b>\n\n"
            "Ya actualicé tu perfil. Envía /ejercicio para empezar a practicar "
            "o /nivel si prefieres ajustarlo manualmente.",
            parse_mode="HTML",
        )
    except Exception:
        pass
    await callback.answer(f"Nivel asignado: {assigned_level.capitalize()}")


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
        "• /test_nivel — Test rápido de nivel (3 preguntas)\n"
        "• /recordatorio — Configurar aviso diario y zona horaria\n\n"
        "<b>🎮 Extras:</b>\n"
        "• /curiosidad — Curiosidades del español\n"
        "• /premium — Plan Premium, protectores de racha y apoyo\n"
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
