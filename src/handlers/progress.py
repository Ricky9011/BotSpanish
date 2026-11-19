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

    from datetime import datetime

    premium_until = stats.get("premium_until")
    is_premium = bool(premium_until and premium_until > datetime.now())
    streak_freezes = stats.get("streak_freezes", 0)

    lines = [
        "📈 <b>Tu Progreso</b>",
        "",
        f"🏅 Nivel actual: <b>{html.escape(level.capitalize())}</b>",
    ]
    if is_premium:
        lines.append(f"🌟 Plan: <b>Premium</b> (hasta {premium_until.strftime('%Y-%m-%d')})")
    if streak_freezes:
        lines.append(f"❄️ Protectores de racha: <b>{streak_freezes}</b>")

    lines.extend([
        f"✅ Ejercicios correctos: <b>{correct}</b> / {total_attempted} intentos",
        f"🎯 Precisión: <b>{accuracy}%</b>",
        f"🔥 Racha actual: <b>{streak}</b> {'día' if streak == 1 else 'días'}",
        f"🏆 Puntos en retos/duelos: <b>{challenge_score}</b>",
        f"👥 Amigos invitados: <b>{referrals}</b>",
        f"📚 Categorías practicadas: <b>{stats.get('categories_count', 0)}</b>",
        "",
        f"📊 Progreso del nivel:\n<code>{progress_bar}</code>",
    ])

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


def format_rank_comparison(comp: dict) -> str:
    """Formatea el percentil del estudiante (Top X%) y la comparación con el promedio de su nivel."""
    rank = comp["rank"]
    total = comp["total_users"]
    top_pct = comp["top_percent"]
    better_pct = comp["better_than_percent"]
    level = html.escape(str(comp["level"]).capitalize())
    user_ex = comp["user_exercises"]
    avg_ex = comp["level_avg_exercises"]

    if top_pct <= 1:
        headline = "🔥 <b>¡Estás en el Top 1% de los mejores estudiantes!</b>"
    elif top_pct <= 10:
        headline = f"🌟 <b>¡Estás en el Top {top_pct}% de los mejores estudiantes!</b>"
    else:
        headline = f"📊 Estás en el <b>Top {top_pct}%</b> (superas al {better_pct}% de los estudiantes)."

    if user_ex > avg_ex:
        vs_avg = f"por encima del promedio ({avg_ex})"
    elif user_ex == avg_ex:
        vs_avg = f"en el promedio exacto ({avg_ex})"
    else:
        vs_avg = f"vs promedio de {avg_ex}"

    return (
        f"\n\n━━━━━━━━━━━━━━\n"
        f"{headline}\n"
        f"🏅 Tu posición global: <b>#{rank}</b> de {total}\n"
        f"📚 En nivel <b>{level}</b>: <b>{user_ex}</b> aciertos ({vs_avg})"
    )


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

    text = format_user_progress(stats)
    try:
        comp = await asyncio.to_thread(LearningService.get_user_rank_comparison, user_id)
        if comp:
            text += format_rank_comparison(comp)
    except Exception:
        logger.debug("No se pudo cargar comparación de ranking para %s", user_id, exc_info=True)

    await message.answer(text, parse_mode="HTML")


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
    text = _format_leaderboard(rows, "weekly")
    comp = await asyncio.to_thread(LearningService.get_user_rank_comparison, message.from_user.id)
    if comp:
        text += format_rank_comparison(comp)
    await message.answer(
        text,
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
        comp = await asyncio.to_thread(LearningService.get_user_rank_comparison, callback.from_user.id)
        if comp:
            text += format_rank_comparison(comp)

    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=_ranking_keyboard())
    except Exception:
        await callback.message.answer(text, parse_mode="HTML", reply_markup=_ranking_keyboard())
    await callback.answer()


# =========================
# RECORDATORIO DIARIO Y ZONA HORARIA
# =========================

TIMEZONE_OPTIONS = [
    (-6, "🇲🇽 UTC-6 (México/Centroamérica)"),
    (-5, "🇨🇴 UTC-5 (Col/Perú/Cuba/EST)"),
    (-4, "🇻🇪 UTC-4 (Ven/Chile/RD/Bolivia)"),
    (-3, "🇦🇷 UTC-3 (Argentina/Uruguay)"),
    (0, "🌍 UTC+0 (UTC / Canarias / UK)"),
    (1, "🇪🇸 UTC+1 (España / Europa)"),
    (2, "🇪🇸 UTC+2 (España verano / CEST)"),
]


def _format_utc_offset(offset: int) -> str:
    return f"UTC+{offset}" if offset >= 0 else f"UTC{offset}"


def _reminder_keyboard(current_hour: int | None, tz_offset: int):
    builder = InlineKeyboardBuilder()
    for h, label in [(8, "🌅 08:00"), (12, "☀️ 12:00"), (18, "🌇 18:00"), (20, "🌙 20:00"), (21, "✨ 21:00")]:
        mark = " ✅" if current_hour == h else ""
        builder.button(text=f"{label}{mark}", callback_data=f"rem:set:{h}")
    builder.button(
        text=f"🌍 Zona horaria ({_format_utc_offset(tz_offset)})",
        callback_data="rem:tz_menu",
    )
    builder.button(text="🔕 Desactivar recordatorio", callback_data="rem:off")
    builder.adjust(2, 2, 1, 1, 1)
    return builder.as_markup()


def _timezone_keyboard(current_offset: int):
    builder = InlineKeyboardBuilder()
    for offset, label in TIMEZONE_OPTIONS:
        mark = " ✅" if current_offset == offset else ""
        builder.button(text=f"{label}{mark}", callback_data=f"rem:tz:{offset}")
    builder.button(text="⬅️ Volver a recordatorio", callback_data="rem:back")
    builder.adjust(1)
    return builder.as_markup()


def _format_reminder_text(current_hour: int | None, tz_offset: int) -> str:
    status = f"<b>Activado a las {current_hour:02d}:00</b>" if current_hour is not None else "<b>Desactivado</b>"
    return (
        f"⏰ <b>Recordatorio Diario</b>\n\n"
        f"Estado actual: {status}\n"
        f"Zona horaria: <b>{_format_utc_offset(tz_offset)}</b>\n\n"
        "Si lo activas, solo te avisaremos si ese día aún no has practicado (para proteger tu racha 🔥)."
    )


@router.message(Command("recordatorio"))
@router.message(F.text == "⏰ Recordatorio")
async def cmd_reminder(message: Message, state: FSMContext):
    await state.clear()
    current, tz_offset = await asyncio.to_thread(LearningService.get_reminder_settings, message.from_user.id)
    await message.answer(
        _format_reminder_text(current, tz_offset),
        parse_mode="HTML",
        reply_markup=_reminder_keyboard(current, tz_offset),
    )


@router.callback_query(F.data.startswith("rem:"))
async def cb_reminder(callback: CallbackQuery):
    parts = callback.data.split(":")
    action = parts[1]
    user_id = callback.from_user.id

    if action == "tz_menu":
        _, tz_offset = await asyncio.to_thread(LearningService.get_reminder_settings, user_id)
        try:
            await callback.message.edit_text(
                "🌍 <b>Elige tu zona horaria</b>\n\n"
                f"Actual: <b>{_format_utc_offset(tz_offset)}</b>\n"
                "Usaremos esta zona horaria para enviarte el recordatorio a tu hora local.",
                parse_mode="HTML",
                reply_markup=_timezone_keyboard(tz_offset),
            )
        except Exception:
            pass
        await callback.answer()
        return

    if action == "tz":
        new_offset = int(parts[2])
        await asyncio.to_thread(LearningService.set_timezone_offset, user_id, new_offset)
        current, tz_offset = await asyncio.to_thread(LearningService.get_reminder_settings, user_id)
        try:
            await callback.message.edit_text(
                f"✅ Zona horaria actualizada a <b>{_format_utc_offset(tz_offset)}</b>.\n\n"
                + _format_reminder_text(current, tz_offset),
                parse_mode="HTML",
                reply_markup=_reminder_keyboard(current, tz_offset),
            )
        except Exception:
            pass
        await callback.answer("Zona horaria guardada")
        return

    if action == "back":
        current, tz_offset = await asyncio.to_thread(LearningService.get_reminder_settings, user_id)
        try:
            await callback.message.edit_text(
                _format_reminder_text(current, tz_offset),
                parse_mode="HTML",
                reply_markup=_reminder_keyboard(current, tz_offset),
            )
        except Exception:
            pass
        await callback.answer()
        return

    if action == "off":
        new_hour = None
        await asyncio.to_thread(LearningService.set_reminder_hour, user_id, new_hour)
        _, tz_offset = await asyncio.to_thread(LearningService.get_reminder_settings, user_id)
        msg = "🔕 Recordatorio diario desactivado."
    else:
        new_hour = int(parts[2])
        await asyncio.to_thread(LearningService.set_reminder_hour, user_id, new_hour)
        _, tz_offset = await asyncio.to_thread(LearningService.get_reminder_settings, user_id)
        msg = (
            f"⏰ Recordatorio activado para las <b>{new_hour:02d}:00</b> "
            f"(<b>{_format_utc_offset(tz_offset)}</b>)."
        )

    try:
        await callback.message.edit_text(
            f"{msg}\n\nPuedes cambiar la hora o zona horaria cuando quieras desde /recordatorio.",
            parse_mode="HTML",
            reply_markup=_reminder_keyboard(new_hour, tz_offset),
        )
    except Exception:
        pass
    await callback.answer("Preferencia guardada")
