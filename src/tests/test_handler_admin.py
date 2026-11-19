from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage

from src.handlers.admin import (
    _deliver_broadcast,
    cb_delete_user_ask,
    cb_delete_user_confirm,
    cmd_admin,
    cmd_load_exercises,
    cmd_stats,
    cmd_users,
    is_admin,
)


def _make_message(user_id=12345, text=""):
    message = MagicMock()
    message.from_user = MagicMock(id=user_id)
    message.text = text
    message.answer = AsyncMock()
    message.edit_text = AsyncMock()
    return message


def _make_callback(user_id=12345, data=""):
    callback = MagicMock()
    callback.from_user = MagicMock(id=user_id)
    callback.data = data
    callback.answer = AsyncMock()
    callback.message = _make_message(user_id=user_id)
    return callback


@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_cmd_admin_with_admin_user(mock_getenv):
    message = _make_message(user_id=12345)

    await cmd_admin(message)

    message.answer.assert_called_once()
    args, kwargs = message.answer.call_args
    assert "Panel de Administración" in args[0]
    assert kwargs["parse_mode"] == "HTML"
    assert kwargs["reply_markup"] is not None


@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_cmd_admin_with_non_admin_user(mock_getenv):
    message = _make_message(user_id=67890)

    await cmd_admin(message)

    message.answer.assert_called_once_with("❌ No tienes permisos de administrador.")


@patch("os.getenv", side_effect=lambda key: None)
async def test_cmd_admin_with_invalid_admin_config(mock_getenv):
    message = _make_message(user_id=12345)

    await cmd_admin(message)

    message.answer.assert_called_once_with("❌ Error de configuración del administrador.")


@patch("os.getenv", side_effect=lambda key: None)
def test_is_admin_raises_value_error_when_missing(mock_getenv):
    with pytest.raises(ValueError):
        is_admin(12345)


@patch("src.handlers.admin.AdminService.get_bot_stats")
@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_cmd_stats_with_admin_user(mock_getenv, mock_get_stats):
    message = _make_message(user_id=12345)

    mock_get_stats.return_value = {
        "total_users": 52,
        "active_users": 48,
        "blocked_users": 4,
        "new_users_7d": 6,
        "active_today": 12,
        "active_7d": 30,
        "active_30d": 45,
        "total_attempts": 400,
        "correct_exercises": 320,
        "accuracy": 80.0,
        "users_by_level": [("principiante", 30), ("intermedio", 22)],
        "top_categories": [("Gramática", 150)],
        "total_feedback": 9,
        "unread_feedback": 2,
    }

    await cmd_stats(message)

    message.answer.assert_called_once()
    text = message.answer.call_args[0][0]
    assert "Totales: <b>52</b>" in text
    assert "Activos: <b>48</b> | Bloqueados: <b>4</b>" in text
    assert "Aciertos: <b>320</b> (80.0%)" in text
    assert "<b>2</b> sin leer" in text


@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_cmd_stats_with_non_admin_user(mock_getenv):
    message = _make_message(user_id=67890)

    await cmd_stats(message)

    message.answer.assert_called_once_with("❌ No tienes permisos de administrador.")


@patch("src.handlers.admin.AdminService.list_users")
@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_cmd_users_lists_real_users(mock_getenv, mock_list_users):
    message = _make_message(user_id=12345)
    mock_list_users.return_value = {
        "users": [
            {
                "user_id": 999,
                "username": "ana",
                "first_name": "Ana",
                "level": "intermedio",
                "is_active": True,
                "total_attempts": 10,
                "correct_exercises": 8,
                "last_activity": datetime(2026, 11, 18, 12, 0),
                "created_at": datetime(2026, 10, 1, 10, 0),
            }
        ],
        "total": 1,
        "page": 1,
        "total_pages": 1,
        "status_filter": "all",
    }

    await cmd_users(message)

    message.answer.assert_called_once()
    text = message.answer.call_args[0][0]
    assert "@ana" in text
    assert "999" in text
    assert "8/10" in text


@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_delete_user_prevents_self_delete(mock_getenv):
    callback = _make_callback(user_id=12345, data="admin:delete_user_ask:12345")

    await cb_delete_user_ask(callback)

    callback.answer.assert_called_once_with("⚠️ No puedes eliminarte a ti mismo.", show_alert=True)


@patch("src.handlers.admin.AdminService.list_users")
@patch("src.handlers.admin.AdminService.delete_user", return_value=True)
@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_delete_user_confirm_deletes_user(mock_getenv, mock_delete, mock_list_users):
    callback = _make_callback(user_id=12345, data="admin:delete_user_confirm:777")
    mock_list_users.return_value = {
        "users": [],
        "total": 0,
        "page": 1,
        "total_pages": 1,
        "status_filter": "all",
    }

    await cb_delete_user_confirm(callback)

    mock_delete.assert_called_once_with(777)
    callback.answer.assert_called_once_with("Usuario eliminado")


@patch("src.handlers.admin.AdminService.mark_user_blocked")
@patch("src.handlers.admin.AdminService.get_broadcast_recipients", return_value=[101, 102])
async def test_deliver_broadcast_marks_blocked_users(mock_recipients, mock_mark_blocked):
    bot = AsyncMock()
    forbidden = TelegramForbiddenError(
        method=SendMessage(chat_id=102, text="Hola"),
        message="Forbidden: bot was blocked by the user",
    )
    bot.send_message.side_effect = [None, forbidden]

    sent, blocked, failed = await _deliver_broadcast("Hola", bot, "active")

    assert (sent, blocked, failed) == (1, 1, 0)
    mock_mark_blocked.assert_called_once_with(102)


@patch("src.handlers.admin.validate_exercises_json", return_value=[])
@patch("src.handlers.admin.load_exercises_from_json")
@patch("src.handlers.admin.DatabaseService.get_cursor")
@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_cmd_load_exercises_safe_insert_only(
    mock_getenv, mock_get_cursor, mock_load_exercises, mock_validate_json
):
    message = _make_message(user_id=12345)

    mock_cursor = MagicMock()
    mock_cursor.__enter__.return_value = mock_cursor
    mock_cursor.fetchone.side_effect = [None, (1,)]
    mock_get_cursor.return_value = mock_cursor

    mock_load_exercises.return_value = {
        "principiante": {
            "Gramática": [
                {"pregunta": "Nueva pregunta", "opciones": ["A", "B"], "respuesta": 0},
                {"pregunta": "Pregunta existente", "opciones": ["A", "B"], "respuesta": 1},
            ]
        }
    }

    await cmd_load_exercises(message)

    # Asegura que NUNCA borra la tabla ejercicios
    for call in mock_cursor.execute.call_args_list:
        assert "DELETE FROM ejercicios" not in call[0][0]

    reply_text = message.answer.call_args[0][0]
    assert "Nuevos insertados: 1" in reply_text
    assert "Ya existentes (omitidos): 1" in reply_text
