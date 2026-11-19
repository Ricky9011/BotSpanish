import asyncio
import html
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from src.services.user_service import UserService

logger = logging.getLogger(__name__)
router = Router(name="progress")


def format_user_progress(stats: dict) -> str:
    """Formatea las estadísticas reales del usuario en HTML seguro."""
    level = stats.get("level", "principiante")
    level_base = 50 if level == "principiante" else 100 if level == "intermedio" else 150
    correct = stats.get("exercises", 0)
    total_attempted = stats.get("total_exercises", correct)
    accuracy = stats.get("accuracy", 0.0)
    streak = stats.get("streak_days", 0)

    percentage = min(100, int((correct / level_base) * 100)) if level_base else 0
    filled = "▓" * int(percentage / 5)
    empty = "░" * (20 - len(filled))
    progress_bar = f"{filled}{empty} {percentage}%"

    lines = [
        "📈 <b>Tu Progreso</b>",
        "",
        f"🏅 Nivel actual: <b>{html.escape(level.capitalize())}</b>",
        f"✅ Ejercicios correctos: <b>{correct}</b> / {total_attempted} intentos",
        f"🎯 Precisión: <b>{accuracy}%</b>",
        f"🔥 Racha actual: <b>{streak}</b> {'día' if streak == 1 else 'días'}",
        f"📚 Categorías practicadas: <b>{stats.get('categories_count', 0)}</b>",
        "",
        f"📊 Progreso del nivel:\n<code>{progress_bar}</code>",
    ]

    exercises_by_level = stats.get("exercises_by_level") or {}
    if exercises_by_level:
        lines.append("")
        lines.append("📈 <b>Aciertos por nivel:</b>")
        for lvl, count in exercises_by_level.items():
            lines.append(f"  • {html.escape(str(lvl).capitalize())}: <b>{count}</b>")

    exercises_by_category = stats.get("exercises_by_category") or {}
    if exercises_by_category:
        lines.append("")
        lines.append("📚 <b>Top categorías:</b>")
        for cat, count in list(exercises_by_category.items())[:5]:
            lines.append(f"  • {html.escape(str(cat))}: <b>{count}</b>")

    last_practice = stats.get("last_practice")
    if last_practice:
        lines.append("")
        lines.append(f"⏰ Última práctica: {last_practice.strftime('%Y-%m-%d %H:%M')}")

    return "\n".join(lines)


@router.message(Command("progreso"))
@router.message(F.text == "📊 Progreso")
@router.message(F.text == "📊 Mis estadísticas")
async def cmd_progress(message: Message, state: FSMContext):
    await state.clear()

    user_id = message.from_user.id
    try:
        stats = await asyncio.to_thread(UserService.get_user_stats, user_id)
    except Exception:
        logger.exception("Error obteniendo progreso para usuario %s", user_id)
        await message.answer("❌ Error al cargar tus estadísticas. Inténtalo más tarde.")
        return

    if not stats:
        await message.answer("❌ No se encontraron datos de progreso. Envía /start para comenzar.")
        return

    await message.answer(format_user_progress(stats), parse_mode="HTML")


@router.message(Command("logros"))
@router.message(F.text == "🎖️ Mis Logros")
async def cmd_achievements(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🎖️ <b>Tus Logros</b>\n\nPróximamente...", parse_mode="HTML")
