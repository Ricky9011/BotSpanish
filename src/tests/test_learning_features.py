from unittest.mock import AsyncMock, MagicMock, patch

from src.handlers.admin import process_new_curiosity, process_new_exercise
from src.handlers.classroom import join_classroom_by_code_flow
from src.handlers.duels import start_duel_by_code
from src.middlewares.activity import ActivityMiddleware
from src.services.learning_service import compute_achievements
from src.services.reminder_scheduler import send_hourly_reminders


def test_compute_achievements_unlocks_matching_badges():
    stats = {
        "exercises": 55,
        "total_exercises": 60,
        "accuracy": 91.7,
        "streak_days": 8,
        "categories_count": 4,
        "challenge_score": 12,
        "referrals": 2,
    }
    res = compute_achievements(stats)
    unlocked_codes = {a["code"] for a in res["unlocked"]}
    assert "first_step" in unlocked_codes
    assert "scholar_50" in unlocked_codes
    assert "streak_7" in unlocked_codes
    assert "sharp_85" in unlocked_codes
    assert "challenger" in unlocked_codes
    assert "ambassador" in unlocked_codes
    assert "master_150" not in unlocked_codes


@patch("src.middlewares.activity.UserService.touch_user")
async def test_activity_middleware_throttles_touches(mock_touch):
    from aiogram.types import Message

    mw = ActivityMiddleware(interval_seconds=300)
    handler = AsyncMock(return_value="ok")

    event = MagicMock(spec=Message)
    event.from_user = MagicMock(id=777, username="luis", first_name="Luis", is_bot=False)

    await mw(handler, event, {})
    await mw(handler, event, {})

    assert handler.call_count == 2
    mock_touch.assert_called_once_with(777, "luis", "Luis")


@patch("src.services.reminder_scheduler.LearningService.get_users_for_reminder", return_value=[111, 222])
async def test_send_hourly_reminders_delivers_messages(mock_users):
    bot = AsyncMock()
    sent, blocked = await send_hourly_reminders(bot, hour=20)
    assert (sent, blocked) == (2, 0)
    assert bot.send_message.call_count == 2


@patch("src.handlers.duels.DuelService.get_duel_by_code", return_value=None)
async def test_start_duel_by_code_not_found(mock_get_duel):
    message = MagicMock()
    message.from_user = MagicMock(id=10)
    message.answer = AsyncMock()
    state = AsyncMock()

    await start_duel_by_code(message, state, "NOEXISTE")

    assert "no se encontró" in message.answer.call_args[0][0].lower()


@patch("src.handlers.classroom.ClassroomService.join_classroom_by_code")
async def test_join_classroom_by_code_success(mock_join):
    mock_join.return_value = ("joined", {"id": 1, "code": "ABC123", "name": "Español A2"})
    message = MagicMock()
    message.from_user = MagicMock(id=20)
    message.answer = AsyncMock()

    await join_classroom_by_code_flow(message, "ABC123")

    assert "Español A2" in message.answer.call_args[0][0]
    assert "te has unido" in message.answer.call_args[0][0].lower()


@patch("src.handlers.admin.DatabaseService.add_curiosity", return_value=99)
@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_admin_add_curiosity_from_telegram(mock_getenv, mock_add):
    message = MagicMock()
    message.from_user = MagicMock(id=12345)
    message.text = "Historia | El español tiene más de 4000 palabras de origen árabe."
    message.answer = AsyncMock()
    state = AsyncMock()

    await process_new_curiosity(message, state)

    mock_add.assert_called_once_with("Historia", "El español tiene más de 4000 palabras de origen árabe.")
    state.clear.assert_called_once()
    assert "#99" in message.answer.call_args[0][0]


@patch("src.handlers.admin.DatabaseService.add_exercise", return_value=150)
@patch("os.getenv", side_effect=lambda key: "12345" if key == "ADMIN_USER_ID" else None)
async def test_admin_add_exercise_from_telegram(mock_getenv, mock_add):
    message = MagicMock()
    message.from_user = MagicMock(id=12345)
    message.text = "principiante | Gramática | Yo ___ café. | bebo;bebes;bebe | 1 | Primera persona."
    message.answer = AsyncMock()
    state = AsyncMock()

    await process_new_exercise(message, state)

    mock_add.assert_called_once_with(
        "Gramática",
        "principiante",
        "Yo ___ café.",
        ["bebo", "bebes", "bebe"],
        0,
        "Primera persona.",
    )
    state.clear.assert_called_once()
    assert "#150" in message.answer.call_args[0][0]
