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


def test_evaluate_placement_level():
    from src.handlers.commands import evaluate_placement_level

    assert evaluate_placement_level(0) == "principiante"
    assert evaluate_placement_level(1) == "principiante"
    assert evaluate_placement_level(2) == "intermedio"
    assert evaluate_placement_level(3) == "avanzado"


@patch("src.handlers.commands.UserService.register_user", return_value=True)
async def test_cmd_start_invites_new_user_to_placement_test(mock_register):
    from src.handlers.commands import cmd_start

    message = MagicMock()
    message.from_user = MagicMock(id=501, username="ana", first_name="Ana")
    message.answer = AsyncMock()
    state = AsyncMock()

    await cmd_start(message, state)

    assert message.answer.call_count == 2
    assert "nivel inicial" in message.answer.call_args_list[1][0][0].lower()


@patch("src.handlers.commands.UserService.set_user_level")
async def test_placement_final_answer_sets_user_level(mock_set_level):
    from src.handlers.commands import cb_placement_answer

    callback = MagicMock()
    callback.from_user = MagicMock(id=501)
    callback.data = "placement:ans:2:2:2"  # paso 2 (último), ya tenía 2 aciertos, elige opción 2 (correcta)
    callback.message = MagicMock()
    callback.message.edit_text = AsyncMock()
    callback.answer = AsyncMock()

    await cb_placement_answer(callback)

    mock_set_level.assert_called_once_with(501, "avanzado")
    assert "Avanzado" in callback.message.edit_text.call_args[0][0]


@patch("src.handlers.progress.LearningService.get_reminder_settings", return_value=(20, -5))
@patch("src.handlers.progress.LearningService.set_timezone_offset")
async def test_cb_reminder_saves_timezone_offset(mock_set_tz, mock_get_settings):
    from src.handlers.progress import cb_reminder

    callback = MagicMock()
    callback.from_user = MagicMock(id=700)
    callback.data = "rem:tz:-5"
    callback.message = MagicMock()
    callback.message.edit_text = AsyncMock()
    callback.answer = AsyncMock()

    await cb_reminder(callback)

    mock_set_tz.assert_called_once_with(700, -5)
    assert "UTC-5" in callback.message.edit_text.call_args[0][0]


async def test_register_bot_commands_registers_all_commands():
    from src.main import BOT_COMMANDS, register_bot_commands

    bot = AsyncMock()
    await register_bot_commands(bot)

    bot.set_my_commands.assert_called_once_with(BOT_COMMANDS)
    command_names = {c.command for c in BOT_COMMANDS}
    assert {"start", "ejercicio", "recordatorio", "test_nivel", "premium", "ayuda"}.issubset(command_names)


async def test_cb_premium_buy_sends_stars_invoice():
    from src.handlers.premium import cb_premium_buy

    callback = MagicMock()
    callback.from_user = MagicMock(id=808)
    callback.data = "premium:buy:premium_30d"
    callback.message = MagicMock()
    callback.message.answer_invoice = AsyncMock()
    callback.answer = AsyncMock()

    await cb_premium_buy(callback)

    callback.message.answer_invoice.assert_called_once()
    kwargs = callback.message.answer_invoice.call_args.kwargs
    assert kwargs["currency"] == "XTR"
    assert kwargs["provider_token"] == ""
    assert kwargs["payload"] == "stars:premium_30d:808"


async def test_pre_checkout_validates_payload():
    from src.handlers.premium import process_pre_checkout

    ok_query = MagicMock()
    ok_query.invoice_payload = "stars:streak_freeze:808"
    ok_query.answer = AsyncMock()
    await process_pre_checkout(ok_query)
    ok_query.answer.assert_called_once_with(ok=True)

    bad_query = MagicMock()
    bad_query.invoice_payload = "invalid:payload"
    bad_query.answer = AsyncMock()
    await process_pre_checkout(bad_query)
    assert bad_query.answer.call_args.kwargs["ok"] is False


@patch("src.handlers.premium.PremiumService.record_and_apply_payment")
async def test_successful_payment_applies_premium_and_notifies_user(mock_apply):
    from datetime import datetime, timedelta
    from src.handlers.premium import process_successful_payment

    until = datetime.now() + timedelta(days=30)
    mock_apply.return_value = {
        "applied": True,
        "product_code": "premium_30d",
        "is_premium": True,
        "premium_until": until,
        "streak_freezes": 2,
    }

    message = MagicMock()
    message.from_user = MagicMock(id=808, first_name="Carlos")
    message.successful_payment = MagicMock(
        invoice_payload="stars:premium_30d:808",
        total_amount=50,
        telegram_payment_charge_id="chg_abc123",
    )
    message.answer = AsyncMock()

    await process_successful_payment(message, bot=None)

    mock_apply.assert_called_once_with(808, "premium_30d", 50, "chg_abc123")
    assert "Premium" in message.answer.call_args[0][0]


@patch("src.handlers.exercises.PremiumService.can_practice_today", return_value=(False, 10, 10, False))
async def test_cmd_exercise_blocks_when_free_daily_limit_reached(mock_can_practice):
    from src.handlers.exercises import cmd_exercise

    message = MagicMock()
    message.from_user = MagicMock(id=909)
    message.answer = AsyncMock()
    state = AsyncMock()

    await cmd_exercise(message, state)

    assert "meta diaria" in message.answer.call_args[0][0].lower()


def test_compute_rank_percentile_and_format():
    from src.handlers.progress import format_rank_comparison
    from src.services.learning_service import compute_rank_percentile

    assert compute_rank_percentile(1, 200) == (1, 99)
    assert compute_rank_percentile(10, 200) == (5, 95)
    assert compute_rank_percentile(50, 100) == (50, 50)

    rendered = format_rank_comparison({
        "rank": 1,
        "total_users": 250,
        "top_percent": 1,
        "better_than_percent": 99,
        "user_score": 180,
        "user_exercises": 120,
        "level": "intermedio",
        "level_avg_exercises": 34.5,
    })
    assert "Top 1%" in rendered
    assert "#1" in rendered
    assert "por encima del promedio" in rendered


async def test_send_celebration_answer_uses_telegram_effect():
    from src.handlers.exercises import EFFECT_FIRE, send_celebration_answer

    message = MagicMock()
    message.answer = AsyncMock()

    await send_celebration_answer(message, "🎉 *¡Correcto\\!*", reply_markup=None, is_challenge=True)

    message.answer.assert_called_once()
    assert message.answer.call_args.kwargs["message_effect_id"] == EFFECT_FIRE


def test_ejercicios_json_has_valid_expanded_catalog():
    import json
    from pathlib import Path

    data = json.loads(Path("ejercicios.json").read_text(encoding="utf-8"))
    total = 0
    for nivel, cats in data.items():
        for categoria, items in cats.items():
            for item in items:
                total += 1
                assert item["pregunta"]
                assert isinstance(item["opciones"], list) and len(item["opciones"]) >= 2
                assert 0 <= item["respuesta"] < len(item["opciones"])
    assert total >= 400


@patch("src.handlers.exercises.cmd_exercise", new_callable=AsyncMock)
async def test_next_exercise_keeps_previous_answer_message(mock_cmd_exercise):
    from src.handlers.exercises import next_exercise

    callback = MagicMock()
    callback.from_user = MagicMock(id=4242)
    callback.answer = AsyncMock()
    callback.message = MagicMock()
    callback.message.delete = AsyncMock()
    callback.message.edit_reply_markup = AsyncMock()
    state = AsyncMock()

    await next_exercise(callback, state)

    callback.message.delete.assert_not_called()
    callback.message.edit_reply_markup.assert_called_once_with(reply_markup=None)
    mock_cmd_exercise.assert_called_once_with(callback.message, state, user_id_override=4242)
