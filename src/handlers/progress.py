import asyncio
import html
import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.services.learning_service import LearningService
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
    challenge_score = stats.get("challenge_score", 0)
    referrals = stats.get("referrals", 0)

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
        f"🏆 Puntos en retos/duelos: <b>{challenge_score}</b>",
        f"👥 Amigos invitados: <b>{referrals}</b>",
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


def _format_achievements(data: dict) -> str:
    unlocked = data["unlocked"]
    locked = data["locked"]
    total = len(unlocked) + len(locked)
    lines = [f"🎖️ <b>Tus Logros ({len(unlocked)}/{total})</b>", ""]

    if unlocked:
        lines.append("✅ <b>Desbloqueados:</b>")
        for item in unlocked:
            lines.append(f"  • <b>{item['title']}</b> — {item['description']}")
    else:
        lines.append("<i>Aún no has desbloqueado logros. ¡Completa tu primer ejercicio!</i>")

    if locked:
        lines.append("")
        lines.append("🔒 <b>Por desbloquear:</b>")
        for item in locked[:6]:
            lines.append(f"  • {item['title']} — <i>{item['description']}</i>")

    return "\n".join(lines)


def _format_leaderboard(rows: list[dict], period: str) -> str:
    title = "🏆 <b>Ranking Semanal (últimos 7 días)</b>" if period == "weekly" else "👑 <b>Ranking Global</b>"
    unit = "aciertos" if period == "weekly" else "pts"
    lines = [title, ""]
    medals = ["🥇", "🥈", "🥉"]

    if not rows:
        lines.append("<i>Aún no hay actividad registrada en este periodo. ¡Sé el primero!</i>")
    else:
        for idx, r in enumerate(rows, start=1):
            prefix = medals[idx - 1] if idx <= 3 else f"{idx}."
            name = html.escape(r["first_name"] or (f"@{r['username']}" if r["username"] else f"Estudiante {r['user_id'] % 1000}"))
            lines.append(f"{prefix} <b>{name}</b> ({r['level']}) — <b>{r['score']}</b> {unit}")
    return "\n".join(lines)


def _ranking_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="🔥 Top Semanal", callback_data="rank:weekly")
    builder.button(text="👑 Top Global", callback_data="rank:global")
    builder.button(text="🎖️ Ver Mis Logros", callback_data="rank:achievements")
    builder.adjust(2, 1)
    return builder.as_markup()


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
    data = await asyncio.to_thread(LearningService.get_user_achievements, message.from_user.id)
    if not data:
        await message.answer("❌ Envía /start para activar tu perfil y ver tus logros.")
        return
    await message.answer(_format_achievements(data), parse_mode="HTML", reply_markup=_ranking_keyboard())


@router.message(Command("ranking"))
@router.message(F.text == "🏅 Ranking y Logros")
async def cmd_ranking(message: Message, state: FSMContext):
    await state.clear()
    rows = await asyncio.to_thread(LearningService.get_leaderboard, "weekly", 10)
    await message.answer(
        _format_leaderboard(rows, "weekly"),
        parse_mode="HTML",
        reply_markup=_ranking_keyboard(),
    )


@router.callback_query(F.data.in_({"rank:weekly", "rank:global", "rank:achievements"}))
async def cb_ranking_switch(callback: CallbackQuery):
    action = callback.data.split(":")[1]
    if action == "achievements":
        data = await asyncio.to_thread(LearningService.get_user_achievements, callback.from_user.id)
        text = _format_achievements(data) if data else "❌ Envía /start para ver tus logros."
    else:
        rows = await asyncio.to_thread(LearningService.get_leaderboard, action, 10)
        text = _format_leaderboard(rows, action)

    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=_ranking_keyboard())
    except Exception:
        await callback.message.answer(text, parse_mode="HTML", reply_markup=_ranking_keyboard())
    await callback.answer()


# =========================
# RECORDATORIO DIARIO
# =========================

def _reminder_keyboard(current_hour: int | None):
    builder = InlineKeyboardBuilder()
    for h, label in [(8, "🌅 08:00"), (12, "☀️ 12:00"), (18, "🌇 18:00"), (20, "🌙 20:00"), (21, "✨ 21:00")]:
        mark = " ✅" if current_hour == h else ""
        builder.button(text=f"{label}{mark}", callback_data=f"rem:set:{h}")
    builder.button(text="🔕 Desactivar recordatorio", callback_data="rem:off")
    builder.adjust(2, 2, 1, 1)
    return builder.as_markup()


@router.message(Command("recordatorio"))
@router.message(F.text == "⏰ Recordatorio")
async def cmd_reminder(message: Message, state: FSMContext):
    await state.clear()
    current = await asyncio.to_thread(LearningService.get_reminder_hour, message.from_user.id)
    status = f"<b>Activado a las {current:02d}:00</b>" if current is not None else "<b>Desactivado</b>"
    await message.answer(
        f"⏰ <b>Recordatorio Diario</b>\n\n"
        f"Estado actual: {status}\n\n"
        "Si lo activas, solo te avisaremos si ese día aún no has practicado (para proteger tu racha 🔥).",
        parse_mode="HTML",
        reply_markup=_reminder_keyboard(current),
    )


@router.callback_query(F.data.startswith("rem:"))
async def cb_reminder(callback: CallbackQuery):
    parts = callback.data.split(":")
    if parts[1] == "off":
        new_hour = None
        msg = "🔕 Recordatorio diario desactivado."
    else:
        new_hour = int(parts[2])
        msg = f"⏰ Recordatorio activado para las <b>{new_hour:02d}:00</b> (hora del servidor)."

    await asyncio.to_thread(LearningService.set_reminder_hour, callback.from_user.id, new_hour)
    try:
        await callback.message.edit_text(
            f"{msg}\n\nPuedes cambiarlo cuando quieras desde /recordatorio.",
            parse_mode="HTML",
            reply_markup=_reminder_keyboard(new_hour),
        )
    except Exception:
        pass
    await callback.answer("Preferencia guardada")
