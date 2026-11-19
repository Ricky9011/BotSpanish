import asyncio
import html
import logging
import os

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.services.admin_service import AdminService
from src.services.database import DatabaseService
from src.utils.exercise_utils import load_exercises_from_json, validate_exercises_json

logger = logging.getLogger(__name__)

router = Router(name="admin")
REVIEWS_PAGE_SIZE = 5
USERS_PAGE_SIZE = 8
MAX_BROADCAST_LENGTH = 4000


class BroadcastStates(StatesGroup):
    waiting_message = State()
    waiting_confirmation = State()


class AdminStates(StatesGroup):
    waiting_user_search = State()
    waiting_user_reply = State()
    waiting_new_curiosity = State()
    waiting_new_exercise = State()


AUDIENCE_LABELS = {
    "active": "Todos los usuarios activos",
    "all": "Todos los usuarios registrados",
    "principiante": "Nivel Principiante (activos)",
    "intermedio": "Nivel Intermedio (activos)",
    "avanzado": "Nivel Avanzado (activos)",
}


def is_admin(user_id: int) -> bool:
    """Verifica si un usuario tiene permisos de administrador."""
    raw = os.getenv("ADMIN_USER_ID")
    if not raw or not raw.strip():
        raise ValueError("ADMIN_USER_ID no configurado")
    return user_id == int(raw.strip())


async def _ensure_admin_message(message: Message) -> bool:
    try:
        if not is_admin(message.from_user.id):
            await message.answer("❌ No tienes permisos de administrador.")
            return False
    except ValueError:
        await message.answer("❌ Error de configuración del administrador.")
        return False
    return True


async def _ensure_admin_callback(callback: CallbackQuery) -> bool:
    try:
        if not is_admin(callback.from_user.id):
            await callback.answer("❌ No tienes permisos de administrador.", show_alert=True)
            return False
    except ValueError:
        await callback.answer("❌ Error de configuración del administrador.", show_alert=True)
        return False
    return True


def _format_user_label(user_id: int, username: str | None, first_name: str | None) -> str:
    if username and first_name:
        return f"{html.escape(first_name)} (@{html.escape(username)})"
    if username:
        return f"@{html.escape(username)}"
    if first_name:
        return f"{html.escape(first_name)} (ID {user_id})"
    return f"ID {user_id}"


def _admin_menu_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="📊 Estadísticas", callback_data="admin:stats")
    builder.button(text="👥 Usuarios", callback_data="admin:users:all:1")
    builder.button(text="🔍 Buscar usuario", callback_data="admin:search_user")
    builder.button(text="📝 Opiniones", callback_data="admin:reviews:all:1")
    builder.button(text="📢 Mensaje global", callback_data="admin:broadcast")
    builder.button(text="➕ Añadir curiosidad", callback_data="admin:add_curiosity")
    builder.button(text="➕ Añadir ejercicio", callback_data="admin:add_exercise")
    builder.adjust(2, 2, 1, 2)
    return builder.as_markup()


def _admin_menu_text() -> str:
    return (
        "🛠️ <b>Panel de Administración</b>\n\n"
        "Selecciona una opción o usa los comandos:\n"
        "• /stats — Estadísticas reales del bot\n"
        "• /users — Gestión de usuarios reales\n"
        "• /reviews — Opiniones de usuarios\n"
        "• /broadcast — Mensaje global\n"
        "• /load_exercises — Cargar nuevos ejercicios desde JSON"
    )


async def _safe_edit_or_send(callback: CallbackQuery, text: str, reply_markup=None):
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=reply_markup)
    except TelegramAPIError:
        await callback.message.answer(text, parse_mode="HTML", reply_markup=reply_markup)


# =========================
# PANEL PRINCIPAL /admin
# =========================

@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext | None = None):
    if not await _ensure_admin_message(message):
        return
    if state is not None:
        await state.clear()
    await message.answer(
        _admin_menu_text(),
        parse_mode="HTML",
        reply_markup=_admin_menu_keyboard(),
    )


@router.callback_query(F.data == "admin:home")
async def cb_admin_home(callback: CallbackQuery, state: FSMContext):
    if not await _ensure_admin_callback(callback):
        return
    await state.clear()
    await _safe_edit_or_send(callback, _admin_menu_text(), _admin_menu_keyboard())
    await callback.answer()


# =========================
# ESTADÍSTICAS /stats
# =========================

def _render_stats_text(stats: dict) -> str:
    levels_lines = "\n".join(
        f"  • {html.escape(str(level).capitalize())}: <b>{count}</b>"
        for level, count in stats["users_by_level"]
    ) or "  • Sin datos"

    categories_lines = "\n".join(
        f"  • {html.escape(str(cat))}: <b>{count}</b>"
        for cat, count in stats["top_categories"]
    ) or "  • Sin ejercicios registrados"

    return (
        "📊 <b>Estadísticas Reales del Bot</b>\n\n"
        "👥 <b>Usuarios</b>\n"
        f"  • Totales: <b>{stats['total_users']}</b>\n"
        f"  • Activos: <b>{stats['active_users']}</b> | Bloqueados: <b>{stats['blocked_users']}</b>\n"
        f"  • Nuevos (7 días): <b>{stats['new_users_7d']}</b>\n\n"
        "🔥 <b>Actividad real</b>\n"
        f"  • Hoy (DAU): <b>{stats['active_today']}</b>\n"
        f"  • Últimos 7 días (WAU): <b>{stats['active_7d']}</b>\n"
        f"  • Últimos 30 días (MAU): <b>{stats['active_30d']}</b>\n\n"
        "📝 <b>Ejercicios (historial real)</b>\n"
        f"  • Resueltos: <b>{stats['total_attempts']}</b>\n"
        f"  • Aciertos: <b>{stats['correct_exercises']}</b> ({stats['accuracy']}%)\n\n"
        f"📈 <b>Distribución por nivel</b>\n{levels_lines}\n\n"
        f"📚 <b>Top categorías</b>\n{categories_lines}\n\n"
        f"💬 <b>Opiniones:</b> {stats['total_feedback']} total "
        f"(<b>{stats['unread_feedback']}</b> sin leer)"
    )


def _stats_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Actualizar", callback_data="admin:stats")
    builder.button(text="⬅️ Panel Admin", callback_data="admin:home")
    builder.adjust(2)
    return builder.as_markup()


@router.message(Command("stats"))
async def cmd_stats(message: Message):
    if not await _ensure_admin_message(message):
        return
    try:
        stats = await asyncio.to_thread(AdminService.get_bot_stats)
    except Exception:
        logger.exception("Error obteniendo estadísticas de admin")
        await message.answer("❌ No se pudieron consultar las estadísticas.")
        return

    await message.answer(
        _render_stats_text(stats),
        parse_mode="HTML",
        reply_markup=_stats_keyboard(),
    )


@router.callback_query(F.data == "admin:stats")
async def cb_admin_stats(callback: CallbackQuery):
    if not await _ensure_admin_callback(callback):
        return
    try:
        stats = await asyncio.to_thread(AdminService.get_bot_stats)
    except Exception:
        logger.exception("Error obteniendo estadísticas de admin")
        await callback.answer("❌ Error al cargar estadísticas.", show_alert=True)
        return

    await _safe_edit_or_send(callback, _render_stats_text(stats), _stats_keyboard())
    await callback.answer()


# =========================
# GESTIÓN DE USUARIOS /users
# =========================

def _render_users_page(data: dict) -> tuple[str, object]:
    users = data["users"]
    page = data["page"]
    total_pages = data["total_pages"]
    total = data["total"]
    status_filter = data["status_filter"]

    filter_label = {"all": "Todos", "active": "Activos", "blocked": "Bloqueados"}.get(
        status_filter, "Todos"
    )
    lines = [
        f"👥 <b>Usuarios ({filter_label})</b> — Total: <b>{total}</b> (pág. {page}/{total_pages})",
        "",
    ]

    if not users:
        lines.append("ℹ️ No hay usuarios para este filtro.")
    else:
        for u in users:
            status_icon = "🟢" if u["is_active"] else "🚫"
            label = _format_user_label(u["user_id"], u["username"], u["first_name"])
            last_act = u["last_activity"].strftime("%Y-%m-%d") if u["last_activity"] else "sin actividad"
            lines.append(
                f"{status_icon} {label} | <code>{u['user_id']}</code>\n"
                f"   Nivel: {html.escape(u['level'])} · ✅ {u['correct_exercises']}/{u['total_attempts']} · 🕒 {last_act}"
            )

    builder = InlineKeyboardBuilder()

    # Botones para inspeccionar cada usuario
    for u in users:
        short_name = u["username"] or u["first_name"] or str(u["user_id"])
        short_name = short_name[:18]
        prefix = "🟢" if u["is_active"] else "🚫"
        builder.button(
            text=f"{prefix} {short_name}",
            callback_data=f"admin:user_detail:{u['user_id']}",
        )
    if users:
        builder.adjust(2)

    # Navegación de páginas
    nav_row = []
    if page > 1:
        nav_row.append(("⬅️ Anterior", f"admin:users:{status_filter}:{page - 1}"))
    if page < total_pages:
        nav_row.append(("Siguiente ➡️", f"admin:users:{status_filter}:{page + 1}"))
    if nav_row:
        nav_builder = InlineKeyboardBuilder()
        for text, cb in nav_row:
            nav_builder.button(text=text, callback_data=cb)
        nav_builder.adjust(len(nav_row))
        builder.attach(nav_builder)

    # Filtros y volver
    filter_builder = InlineKeyboardBuilder()
    filter_builder.button(text="Todos", callback_data="admin:users:all:1")
    filter_builder.button(text="🟢 Activos", callback_data="admin:users:active:1")
    filter_builder.button(text="🚫 Bloqueados", callback_data="admin:users:blocked:1")
    filter_builder.button(text="🔍 Buscar", callback_data="admin:search_user")
    filter_builder.button(text="⬅️ Panel Admin", callback_data="admin:home")
    filter_builder.adjust(3, 2)
    builder.attach(filter_builder)

    return "\n".join(lines), builder.as_markup()


@router.message(Command("users"))
async def cmd_users(message: Message):
    if not await _ensure_admin_message(message):
        return
    try:
        data = await asyncio.to_thread(AdminService.list_users, 1, USERS_PAGE_SIZE, "all")
    except Exception:
        logger.exception("Error listando usuarios")
        await message.answer("❌ No se pudo consultar la lista de usuarios.")
        return

    text, keyboard = _render_users_page(data)
    await message.answer(text, parse_mode="HTML", reply_markup=keyboard)


@router.callback_query(F.data.startswith("admin:users:"))
async def cb_admin_users(callback: CallbackQuery):
    if not await _ensure_admin_callback(callback):
        return
    parts = callback.data.split(":")
    status_filter = parts[2] if len(parts) > 2 else "all"
    try:
        page = max(int(parts[3]), 1) if len(parts) > 3 else 1
    except ValueError:
        page = 1

    try:
        data = await asyncio.to_thread(AdminService.list_users, page, USERS_PAGE_SIZE, status_filter)
    except Exception:
        logger.exception("Error listando usuarios")
        await callback.answer("❌ Error al cargar usuarios.", show_alert=True)
        return

    text, keyboard = _render_users_page(data)
    await _safe_edit_or_send(callback, text, keyboard)
    await callback.answer()


def _render_user_detail(detail: dict) -> tuple[str, object]:
    status_str = "🟢 Activo" if detail["is_active"] else "🚫 Bloqueado"
    label = _format_user_label(detail["user_id"], detail["username"], detail["first_name"])
    created_str = detail["created_at"].strftime("%Y-%m-%d %H:%M") if detail["created_at"] else "N/D"
    last_str = detail["last_activity"].strftime("%Y-%m-%d %H:%M") if detail["last_activity"] else "Sin actividad"

    text = (
        f"👤 <b>Detalle de Usuario</b>\n\n"
        f"• Nombre: {label}\n"
        f"• ID: <code>{detail['user_id']}</code>\n"
        f"• Estado: {status_str}\n"
        f"• Nivel: <b>{html.escape(detail['level'].capitalize())}</b>\n"
        f"• Ejercicios: <b>{detail['correct_exercises']}</b> aciertos / {detail['total_attempts']} intentos "
        f"({detail['accuracy']}%)\n"
        f"• Opiniones enviadas: <b>{detail['feedback_count']}</b>\n"
        f"• Registro: {created_str}\n"
        f"• Última actividad: {last_str}"
    )

    builder = InlineKeyboardBuilder()
    builder.button(text="💬 Enviar mensaje", callback_data=f"admin:reply_user:{detail['user_id']}:0")
    builder.button(text="🗑️ Eliminar usuario", callback_data=f"admin:delete_user_ask:{detail['user_id']}")
    builder.button(text="⬅️ Volver a usuarios", callback_data="admin:users:all:1")
    builder.adjust(2, 1)
    return text, builder.as_markup()


@router.callback_query(F.data.startswith("admin:user_detail:"))
async def cb_user_detail(callback: CallbackQuery):
    if not await _ensure_admin_callback(callback):
        return
    try:
        user_id = int(callback.data.split(":")[2])
        detail = await asyncio.to_thread(AdminService.get_user_detail, user_id)
    except Exception:
        logger.exception("Error consultando detalle de usuario")
        await callback.answer("❌ Error al consultar usuario.", show_alert=True)
        return

    if not detail:
        await callback.answer("ℹ️ Usuario no encontrado.", show_alert=True)
        return

    text, keyboard = _render_user_detail(detail)
    await _safe_edit_or_send(callback, text, keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:delete_user_ask:"))
async def cb_delete_user_ask(callback: CallbackQuery):
    if not await _ensure_admin_callback(callback):
        return
    user_id = int(callback.data.split(":")[2])
    if user_id == callback.from_user.id:
        await callback.answer("⚠️ No puedes eliminarte a ti mismo.", show_alert=True)
        return

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Sí, eliminar", callback_data=f"admin:delete_user_confirm:{user_id}")
    builder.button(text="❌ Cancelar", callback_data=f"admin:user_detail:{user_id}")
    builder.adjust(2)

    await _safe_edit_or_send(
        callback,
        f"⚠️ <b>Confirmar eliminación</b>\n\n"
        f"¿Seguro que deseas eliminar al usuario <code>{user_id}</code>?\n"
        f"Se borrarán también su historial de ejercicios y sus opiniones. Esta acción no se puede deshacer.",
        builder.as_markup(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:delete_user_confirm:"))
async def cb_delete_user_confirm(callback: CallbackQuery):
    if not await _ensure_admin_callback(callback):
        return
    user_id = int(callback.data.split(":")[2])
    if user_id == callback.from_user.id:
        await callback.answer("⚠️ No puedes eliminarte a ti mismo.", show_alert=True)
        return

    try:
        deleted = await asyncio.to_thread(AdminService.delete_user, user_id)
    except Exception:
        logger.exception("Error eliminando usuario %s", user_id)
        await callback.answer("❌ Error al eliminar usuario.", show_alert=True)
        return

    if deleted:
        data = await asyncio.to_thread(AdminService.list_users, 1, USERS_PAGE_SIZE, "all")
        text, keyboard = _render_users_page(data)
        await _safe_edit_or_send(callback, f"✅ Usuario <code>{user_id}</code> eliminado.\n\n{text}", keyboard)
        await callback.answer("Usuario eliminado")
    else:
        await callback.answer("ℹ️ El usuario ya no existe.", show_alert=True)


# =========================
# BUSCAR USUARIO
# =========================

@router.callback_query(F.data == "admin:search_user")
async def cb_search_user(callback: CallbackQuery, state: FSMContext):
    if not await _ensure_admin_callback(callback):
        return
    await state.set_state(AdminStates.waiting_user_search)
    await callback.message.answer(
        "🔍 Escribe el <b>ID</b>, <b>@username</b> o <b>nombre</b> del usuario a buscar.\n"
        "Envía /cancelar para abortar.",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(Command("cancelar"), AdminStates.waiting_user_search)
@router.message(Command("cancelar"), AdminStates.waiting_user_reply)
@router.message(Command("cancelar"), AdminStates.waiting_new_curiosity)
@router.message(Command("cancelar"), AdminStates.waiting_new_exercise)
async def cancel_admin_state(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("✅ Acción cancelada.", reply_markup=_admin_menu_keyboard())


@router.message(AdminStates.waiting_user_search)
async def process_user_search(message: Message, state: FSMContext):
    if not await _ensure_admin_message(message):
        await state.clear()
        return

    query = (message.text or "").strip()
    if not query:
        await message.answer("⚠️ Escribe un ID, @username o nombre válido.")
        return

    await state.clear()
    try:
        results = await asyncio.to_thread(AdminService.search_users, query)
    except Exception:
        logger.exception("Error buscando usuarios")
        await message.answer("❌ Error al buscar usuarios.")
        return

    if not results:
        await message.answer(
            f"ℹ️ No se encontraron usuarios para <b>{html.escape(query)}</b>.",
            parse_mode="HTML",
            reply_markup=_admin_menu_keyboard(),
        )
        return

    builder = InlineKeyboardBuilder()
    lines = [f"🔍 <b>Resultados para «{html.escape(query)}»</b> ({len(results)}):", ""]
    for u in results:
        status_icon = "🟢" if u["is_active"] else "🚫"
        label = _format_user_label(u["user_id"], u["username"], u["first_name"])
        lines.append(f"{status_icon} {label} | <code>{u['user_id']}</code> · ✅ {u['correct_exercises']}")
        short = (u["username"] or u["first_name"] or str(u["user_id"]))[:18]
        builder.button(text=f"{status_icon} {short}", callback_data=f"admin:user_detail:{u['user_id']}")
    builder.adjust(2)

    back_builder = InlineKeyboardBuilder()
    back_builder.button(text="⬅️ Panel Admin", callback_data="admin:home")
    builder.attach(back_builder)

    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=builder.as_markup())


# =========================
# OPINIONES /reviews + RESPUESTA
# =========================

def _render_reviews_page(data: dict) -> tuple[str, object]:
    reviews = data["reviews"]
    page = data["page"]
    total_pages = data["total_pages"]
    total = data["total"]
    unread = data["unread"]
    only_unread = data["only_unread"]
    mode = "unread" if only_unread else "all"

    header = "Sin leer" if only_unread else "Todas"
    lines = [
        f"📝 <b>Opiniones ({header})</b> — Total: <b>{total}</b> | Sin leer: <b>{unread}</b> (pág. {page}/{total_pages})",
        "",
    ]

    builder = InlineKeyboardBuilder()

    if not reviews:
        lines.append("ℹ️ No hay opiniones para mostrar.")
    else:
        for r in reviews:
            badge = "✅" if r["is_read"] else "🆕"
            label = _format_user_label(r["user_id"], r["username"], r["first_name"])
            date_str = r["created_at"].strftime("%Y-%m-%d %H:%M") if r["created_at"] else ""
            lines.append(f"{badge} <b>#{r['id']}</b> [{date_str}] {label}")
            lines.append(html.escape(r["message"][:500]))
            lines.append("")

            row_builder = InlineKeyboardBuilder()
            row_builder.button(
                text=f"💬 Responder #{r['id']}",
                callback_data=f"admin:reply_user:{r['user_id']}:{r['id']}",
            )
            if not r["is_read"]:
                row_builder.button(
                    text=f"✅ Leída #{r['id']}",
                    callback_data=f"admin:review_read:{r['id']}",
                )
            row_builder.button(
                text=f"🗑️ #{r['id']}",
                callback_data=f"admin:review_delete:{r['id']}",
            )
            row_builder.adjust(3)
            builder.attach(row_builder)

    nav_builder = InlineKeyboardBuilder()
    if page > 1:
        nav_builder.button(text="⬅️ Más recientes", callback_data=f"admin:reviews:{mode}:{page - 1}")
    if page < total_pages:
        nav_builder.button(text="Anteriores ➡️", callback_data=f"admin:reviews:{mode}:{page + 1}")
    if page > 1 or page < total_pages:
        nav_builder.adjust(2)
        builder.attach(nav_builder)

    footer = InlineKeyboardBuilder()
    footer.button(text="Todas", callback_data="admin:reviews:all:1")
    footer.button(text="🆕 Sin leer", callback_data="admin:reviews:unread:1")
    footer.button(text="⬅️ Panel Admin", callback_data="admin:home")
    footer.adjust(2, 1)
    builder.attach(footer)

    return "\n".join(lines), builder.as_markup()


@router.message(Command("reviews"))
async def cmd_reviews(message: Message):
    if not await _ensure_admin_message(message):
        return
    try:
        parts = (message.text or "").split(maxsplit=1)
        page = max(int(parts[1]), 1) if len(parts) > 1 else 1
    except ValueError:
        page = 1

    try:
        data = await asyncio.to_thread(AdminService.list_reviews, page, REVIEWS_PAGE_SIZE, False)
    except Exception:
        logger.exception("Error consultando opiniones")
        await message.answer("❌ No se pudieron consultar las opiniones.")
        return

    text, keyboard = _render_reviews_page(data)
    await message.answer(text, parse_mode="HTML", reply_markup=keyboard)


@router.callback_query(F.data.startswith("admin:reviews:"))
async def cb_admin_reviews(callback: CallbackQuery):
    if not await _ensure_admin_callback(callback):
        return
    parts = callback.data.split(":")
    mode = parts[2] if len(parts) > 2 else "all"
    only_unread = mode == "unread"
    try:
        page = max(int(parts[3]), 1) if len(parts) > 3 else 1
    except ValueError:
        page = 1

    try:
        data = await asyncio.to_thread(AdminService.list_reviews, page, REVIEWS_PAGE_SIZE, only_unread)
    except Exception:
        logger.exception("Error paginando opiniones")
        await callback.answer("❌ No se pudieron cargar las opiniones.", show_alert=True)
        return

    text, keyboard = _render_reviews_page(data)
    await _safe_edit_or_send(callback, text, keyboard)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:review_read:"))
async def cb_review_read(callback: CallbackQuery):
    if not await _ensure_admin_callback(callback):
        return
    feedback_id = int(callback.data.split(":")[2])
    try:
        await asyncio.to_thread(AdminService.mark_review_read, feedback_id)
        data = await asyncio.to_thread(AdminService.list_reviews, 1, REVIEWS_PAGE_SIZE, False)
    except Exception:
        logger.exception("Error marcando opinión como leída")
        await callback.answer("❌ No se pudo marcar como leída.", show_alert=True)
        return

    text, keyboard = _render_reviews_page(data)
    await _safe_edit_or_send(callback, text, keyboard)
    await callback.answer("✅ Marcada como leída")


@router.callback_query(F.data.startswith("admin:review_delete:"))
async def cb_review_delete(callback: CallbackQuery):
    if not await _ensure_admin_callback(callback):
        return
    feedback_id = int(callback.data.split(":")[2])
    try:
        await asyncio.to_thread(AdminService.delete_review, feedback_id)
        data = await asyncio.to_thread(AdminService.list_reviews, 1, REVIEWS_PAGE_SIZE, False)
    except Exception:
        logger.exception("Error eliminando opinión")
        await callback.answer("❌ No se pudo eliminar la opinión.", show_alert=True)
        return

    text, keyboard = _render_reviews_page(data)
    await _safe_edit_or_send(callback, text, keyboard)
    await callback.answer("🗑️ Opinión eliminada")


@router.callback_query(F.data.startswith("admin:reply_user:"))
async def cb_reply_user(callback: CallbackQuery, state: FSMContext):
    if not await _ensure_admin_callback(callback):
        return
    parts = callback.data.split(":")
    target_user_id = int(parts[2])
    feedback_id = int(parts[3]) if len(parts) > 3 else 0

    await state.set_state(AdminStates.waiting_user_reply)
    await state.update_data(target_user_id=target_user_id, feedback_id=feedback_id)
    await callback.message.answer(
        f"💬 Escribe el mensaje que quieres enviar al usuario <code>{target_user_id}</code>.\n"
        "Envía /cancelar para abortar.",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AdminStates.waiting_user_reply)
async def send_reply_to_user(message: Message, state: FSMContext, bot: Bot):
    if not await _ensure_admin_message(message):
        await state.clear()
        return

    reply_text = (message.text or "").strip()
    if not reply_text:
        await message.answer("⚠️ Escribe un mensaje de texto o envía /cancelar.")
        return

    data = await state.get_data()
    target_user_id = data["target_user_id"]
    feedback_id = data.get("feedback_id", 0)
    await state.clear()

    try:
        await bot.send_message(
            target_user_id,
            f"📩 <b>Mensaje del administrador:</b>\n\n{html.escape(reply_text)}",
            parse_mode="HTML",
        )
        if feedback_id:
            await asyncio.to_thread(AdminService.mark_review_read, feedback_id)
        await message.answer(
            f"✅ Mensaje enviado correctamente al usuario <code>{target_user_id}</code>.",
            parse_mode="HTML",
            reply_markup=_admin_menu_keyboard(),
        )
    except TelegramForbiddenError:
        await asyncio.to_thread(AdminService.mark_user_blocked, target_user_id)
        await message.answer(
            f"🚫 El usuario <code>{target_user_id}</code> bloqueó el bot. Marcado como inactivo.",
            parse_mode="HTML",
        )
    except Exception:
        logger.exception("Error enviando respuesta a usuario %s", target_user_id)
        await message.answer("❌ No se pudo enviar el mensaje al usuario.")


# =========================
# MENSAJES GLOBALES /broadcast
# =========================

def _broadcast_audience_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="🟢 Todos los activos", callback_data="admin:broadcast_aud:active")
    builder.button(text="🌱 Principiante", callback_data="admin:broadcast_aud:principiante")
    builder.button(text="🌿 Intermedio", callback_data="admin:broadcast_aud:intermedio")
    builder.button(text="🌳 Avanzado", callback_data="admin:broadcast_aud:avanzado")
    builder.button(text="⬅️ Panel Admin", callback_data="admin:home")
    builder.adjust(1, 3, 1)
    return builder.as_markup()


@router.message(Command("broadcast"))
async def cmd_broadcast(message: Message, state: FSMContext):
    if not await _ensure_admin_message(message):
        return
    await state.clear()
    await message.answer(
        "📢 <b>Mensaje Global</b>\n\nElige la audiencia destinataria:",
        parse_mode="HTML",
        reply_markup=_broadcast_audience_keyboard(),
    )


@router.callback_query(F.data == "admin:broadcast")
async def cb_admin_broadcast(callback: CallbackQuery, state: FSMContext):
    if not await _ensure_admin_callback(callback):
        return
    await state.clear()
    await _safe_edit_or_send(
        callback,
        "📢 <b>Mensaje Global</b>\n\nElige la audiencia destinataria:",
        _broadcast_audience_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("admin:broadcast_aud:"))
async def cb_broadcast_audience(callback: CallbackQuery, state: FSMContext):
    if not await _ensure_admin_callback(callback):
        return
    audience = callback.data.split(":")[2]
    await state.set_state(BroadcastStates.waiting_message)
    await state.update_data(audience=audience)

    label = AUDIENCE_LABELS.get(audience, audience)
    await callback.message.answer(
        f"📢 Audiencia: <b>{html.escape(label)}</b>\n\n"
        "Escribe el mensaje de texto que deseas enviar.\n"
        "Envía /cancelar para abortar.",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(Command("cancelar"), BroadcastStates.waiting_message)
@router.message(Command("cancelar"), BroadcastStates.waiting_confirmation)
async def cancel_broadcast(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("✅ Envío masivo cancelado.", reply_markup=_admin_menu_keyboard())


@router.message(BroadcastStates.waiting_message)
async def prepare_broadcast(message: Message, state: FSMContext):
    if not await _ensure_admin_message(message):
        await state.clear()
        return

    broadcast_text = message.text.strip() if message.text else None
    if not broadcast_text:
        await message.answer("⚠️ El mensaje no puede estar vacío y debe ser texto.")
        return
    if len(broadcast_text) > MAX_BROADCAST_LENGTH:
        await message.answer(f"⚠️ El mensaje no puede superar {MAX_BROADCAST_LENGTH} caracteres.")
        return

    data = await state.get_data()
    audience = data.get("audience", "active")
    recipients = await asyncio.to_thread(AdminService.get_broadcast_recipients, audience)

    await state.update_data(broadcast_text=broadcast_text, audience=audience)
    await state.set_state(BroadcastStates.waiting_confirmation)

    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Confirmar envío", callback_data="admin:broadcast_confirm")
    builder.button(text="❌ Cancelar", callback_data="admin:broadcast_cancel")
    builder.adjust(2)

    await message.answer(
        f"⚠️ <b>Vista previa del mensaje global</b>\n"
        f"👥 Audiencia: <b>{html.escape(AUDIENCE_LABELS.get(audience, audience))}</b> "
        f"(<b>{len(recipients)}</b> destinatarios)\n\n"
        f"{html.escape(broadcast_text)}\n\n"
        "Pulsa «✅ Confirmar envío» (o escribe CONFIRMAR) para enviarlo.",
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


async def _deliver_broadcast(broadcast_text: str, bot: Bot, audience: str = "active") -> tuple[int, int, int]:
    """Envía el broadcast y devuelve (enviados, bloqueados, fallidos)."""
    user_ids = await asyncio.to_thread(AdminService.get_broadcast_recipients, audience)

    sent = 0
    blocked = 0
    failed = 0

    for user_id in user_ids:
        try:
            await bot.send_message(user_id, broadcast_text)
            sent += 1
        except TelegramRetryAfter as error:
            await asyncio.sleep(error.retry_after)
            try:
                await bot.send_message(user_id, broadcast_text)
                sent += 1
            except TelegramForbiddenError:
                blocked += 1
                await asyncio.to_thread(AdminService.mark_user_blocked, user_id)
            except TelegramAPIError:
                failed += 1
                logger.warning("No se pudo reenviar broadcast a %s", user_id, exc_info=True)
        except TelegramForbiddenError:
            blocked += 1
            await asyncio.to_thread(AdminService.mark_user_blocked, user_id)
        except TelegramAPIError:
            failed += 1
            logger.warning("No se pudo enviar broadcast a %s", user_id, exc_info=True)
        except Exception:
            failed += 1
            logger.exception("Error inesperado enviando broadcast a %s", user_id)
        await asyncio.sleep(0.05)

    return sent, blocked, failed


async def _execute_broadcast(target_message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    broadcast_text = data.get("broadcast_text")
    audience = data.get("audience", "active")
    await state.clear()

    if not broadcast_text:
        await target_message.answer("⚠️ No hay ningún mensaje pendiente para enviar.")
        return

    status_msg = await target_message.answer("⏳ Enviando mensaje global...")
    try:
        sent, blocked, failed = await _deliver_broadcast(broadcast_text, bot, audience)
    except Exception:
        logger.exception("Error al ejecutar el envío masivo")
        await status_msg.edit_text("❌ No se pudo completar el envío masivo.")
        return

    await status_msg.edit_text(
        "✅ <b>Envío global finalizado</b>\n\n"
        f"• Enviados: <b>{sent}</b>\n"
        f"• Bloqueados (marcados inactivos): <b>{blocked}</b>\n"
        f"• Otros errores: <b>{failed}</b>",
        parse_mode="HTML",
        reply_markup=_admin_menu_keyboard(),
    )


@router.callback_query(F.data == "admin:broadcast_confirm", BroadcastStates.waiting_confirmation)
async def cb_confirm_broadcast(callback: CallbackQuery, state: FSMContext, bot: Bot):
    if not await _ensure_admin_callback(callback):
        await state.clear()
        return
    await callback.answer("Iniciando envío...")
    await _execute_broadcast(callback.message, state, bot)


@router.callback_query(F.data == "admin:broadcast_cancel")
async def cb_cancel_broadcast(callback: CallbackQuery, state: FSMContext):
    if not await _ensure_admin_callback(callback):
        return
    await state.clear()
    await _safe_edit_or_send(callback, "✅ Envío masivo cancelado.", _admin_menu_keyboard())
    await callback.answer()


@router.message(BroadcastStates.waiting_confirmation)
async def confirm_broadcast(message: Message, state: FSMContext, bot: Bot):
    if not await _ensure_admin_message(message):
        await state.clear()
        return

    if (message.text or "").strip().upper() != "CONFIRMAR":
        await state.clear()
        await message.answer("✅ Envío masivo cancelado.", reply_markup=_admin_menu_keyboard())
        return

    await _execute_broadcast(message, state, bot)


# =========================
# AÑADIR CONTENIDO DESDE TELEGRAM
# =========================

@router.callback_query(F.data == "admin:add_curiosity")
async def cb_add_curiosity(callback: CallbackQuery, state: FSMContext):
    if not await _ensure_admin_callback(callback):
        return
    await state.set_state(AdminStates.waiting_new_curiosity)
    await callback.message.answer(
        "➕ <b>Nueva Curiosidad</b>\n\n"
        "Envíala con el formato:\n"
        "<code>Categoría | Texto de la curiosidad</code>\n\n"
        "Ejemplo:\n"
        "<code>Historia | La palabra 'ojalá' viene del árabe 'law šāʾ Allāh'.</code>\n\n"
        "Envía /cancelar para abortar.",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AdminStates.waiting_new_curiosity)
async def process_new_curiosity(message: Message, state: FSMContext):
    if not await _ensure_admin_message(message):
        await state.clear()
        return

    raw = (message.text or "").strip()
    if "|" not in raw:
        await message.answer("⚠️ Usa el formato: Categoría | Texto de la curiosidad (o /cancelar).")
        return

    categoria, texto = [part.strip() for part in raw.split("|", maxsplit=1)]
    if not categoria or not texto:
        await message.answer("⚠️ Categoría y texto no pueden estar vacíos.")
        return

    await state.clear()
    new_id = await asyncio.to_thread(DatabaseService.add_curiosity, categoria, texto)
    await message.answer(
        f"✅ Curiosidad <b>#{new_id}</b> guardada en <b>{html.escape(categoria)}</b>.",
        parse_mode="HTML",
        reply_markup=_admin_menu_keyboard(),
    )


@router.callback_query(F.data == "admin:add_exercise")
async def cb_add_exercise(callback: CallbackQuery, state: FSMContext):
    if not await _ensure_admin_callback(callback):
        return
    await state.set_state(AdminStates.waiting_new_exercise)
    await callback.message.answer(
        "➕ <b>Nuevo Ejercicio</b>\n\n"
        "Envíalo con el formato (separado por <code>|</code>):\n"
        "<code>nivel | categoria | pregunta | op1;op2;op3;op4 | indice_correcto(1-4) | explicacion</code>\n\n"
        "Ejemplo:\n"
        "<code>principiante | Gramática | Yo ___ español. | hablo;hablas;habla;hablan | 1 | Primera persona singular de hablar.</code>\n\n"
        "Envía /cancelar para abortar.",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(AdminStates.waiting_new_exercise)
async def process_new_exercise(message: Message, state: FSMContext):
    if not await _ensure_admin_message(message):
        await state.clear()
        return

    parts = [p.strip() for p in (message.text or "").split("|")]
    if len(parts) < 5:
        await message.answer(
            "⚠️ Formato incompleto. Necesito al menos 5 campos separados por | (o /cancelar)."
        )
        return

    nivel = parts[0].lower()
    if nivel not in ("principiante", "intermedio", "avanzado"):
        await message.answer("⚠️ El nivel debe ser: principiante, intermedio o avanzado.")
        return

    categoria = parts[1]
    pregunta = parts[2]
    opciones = [o.strip() for o in parts[3].split(";") if o.strip()]
    if len(opciones) < 2:
        await message.answer("⚠️ Incluye al menos 2 opciones separadas por punto y coma (;).")
        return

    try:
        idx_1based = int(parts[4])
        if idx_1based < 1 or idx_1based > len(opciones):
            raise ValueError()
    except ValueError:
        await message.answer(f"⚠️ El índice correcto debe estar entre 1 y {len(opciones)}.")
        return

    explicacion = parts[5] if len(parts) >= 6 and parts[5] else None
    await state.clear()

    new_id = await asyncio.to_thread(
        DatabaseService.add_exercise,
        categoria,
        nivel,
        pregunta,
        opciones,
        idx_1based - 1,
        explicacion,
    )
    await message.answer(
        f"✅ Ejercicio <b>#{new_id}</b> añadido a <b>{html.escape(nivel)} / {html.escape(categoria)}</b>.",
        parse_mode="HTML",
        reply_markup=_admin_menu_keyboard(),
    )


# =========================
# CARGA SEGURA DE EJERCICIOS /load_exercises
# =========================

@router.message(Command("load_exercises"))
async def cmd_load_exercises(message: Message):
    """Inserta nuevos ejercicios desde JSON sin borrar el historial de los usuarios."""
    if not await _ensure_admin_message(message):
        return

    try:
        json_path = "data/ejercicios.json" if os.path.exists("data/ejercicios.json") else "ejercicios.json"
        errors = validate_exercises_json(json_path)
        if errors:
            error_msg = "❌ Errores en el JSON:\n" + "\n".join(errors[:5])
            if len(errors) > 5:
                error_msg += f"\n... y {len(errors) - 5} errores más"
            await message.answer(error_msg)
            return

        exercises_data = load_exercises_from_json(json_path)

        def sync_insert() -> tuple[int, int]:
            inserted = 0
            skipped = 0
            with DatabaseService.get_cursor() as cursor:
                for nivel, categorias in exercises_data.items():
                    for categoria, ejercicios in categorias.items():
                        for ejercicio in ejercicios:
                            cursor.execute("""
                                SELECT 1 FROM ejercicios
                                WHERE nivel = %s AND categoria = %s AND pregunta = %s
                                LIMIT 1
                            """, (nivel, categoria, ejercicio["pregunta"]))
                            if cursor.fetchone():
                                skipped += 1
                                continue

                            cursor.execute("""
                                INSERT INTO ejercicios (
                                    categoria, nivel, pregunta, opciones, respuesta_correcta, explicacion, activo
                                )
                                VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                            """, (
                                categoria,
                                nivel,
                                ejercicio["pregunta"],
                                ejercicio["opciones"],
                                ejercicio["respuesta"],
                                ejercicio.get("explicacion"),
                            ))
                            inserted += 1
            return inserted, skipped

        inserted_count, skipped_count = await asyncio.to_thread(sync_insert)
        await message.answer(
            f"✅ Carga segura completada.\n"
            f"• Nuevos insertados: {inserted_count}\n"
            f"• Ya existentes (omitidos): {skipped_count}"
        )
    except Exception as e:
        logger.exception("Error al cargar ejercicios")
        await message.answer(f"❌ Error al cargar ejercicios: {str(e)}")
