from unittest.mock import AsyncMock, MagicMock, patch

from src.handlers import feedback as feedback_module
from src.handlers.feedback import (
    CANCEL_FEEDBACK_TEXT,
    FeedbackStates,
    cancel_feedback,
    cmd_opinion,
    receive_opinion,
)


def _make_message(user_id=501, username="juan", first_name="Juan", text=""):
    message = MagicMock()
    message.from_user = MagicMock(id=user_id, username=username, first_name=first_name)
    message.text = text
    message.answer = AsyncMock()
    message.bot = AsyncMock()
    return message


async def test_cmd_opinion_sets_state():
    message = _make_message()
    state = AsyncMock()

    await cmd_opinion(message, state)

    state.set_state.assert_called_once_with(FeedbackStates.waiting_feedback)
    message.answer.assert_called_once()


async def test_cancel_feedback_clears_state():
    message = _make_message(text=CANCEL_FEEDBACK_TEXT)
    state = AsyncMock()

    await cancel_feedback(message, state)

    state.clear.assert_called_once()
    assert "cancelado" in message.answer.call_args[0][0].lower()


async def test_receive_opinion_rejects_menu_button():
    feedback_module._last_feedback.clear()
    message = _make_message(user_id=501, text="📝 Ejercicio")
    state = AsyncMock()

    await receive_opinion(message, state)

    state.clear.assert_not_called()
    assert "modo opinión" in message.answer.call_args[0][0].lower()


@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
@patch("src.handlers.feedback.DatabaseService.get_cursor")
async def test_receive_opinion_saves_and_notifies_admin(mock_get_cursor, mock_getenv):
    feedback_module._last_feedback.clear()
    mock_cursor = MagicMock()
    mock_cursor.__enter__.return_value = mock_cursor
    mock_cursor.fetchone.return_value = (42,)
    mock_get_cursor.return_value = mock_cursor

    message = _make_message(
        user_id=502,
        username="maria",
        first_name="María",
        text="Me encanta el bot, añadan más verbos.",
    )
    state = AsyncMock()
    bot = AsyncMock()

    await receive_opinion(message, state, bot=bot)

    state.clear.assert_called_once()
    assert "gracias por tu opinión" in message.answer.call_args[0][0].lower()
    bot.send_message.assert_called_once()
    admin_call_args = bot.send_message.call_args[0]
    assert admin_call_args[0] == 12345
    assert "Nueva opinión #42" in admin_call_args[1]
    assert "@maria" in admin_call_args[1]
