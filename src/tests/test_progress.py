from datetime import date, datetime

from src.handlers.progress import format_user_progress
from src.services.user_service import calculate_consecutive_streak


def test_streak_consecutive_including_today():
    today = date(2026, 11, 19)
    dates = [
        date(2026, 11, 19),
        date(2026, 11, 18),
        date(2026, 11, 17),
        date(2026, 11, 15),
    ]
    assert calculate_consecutive_streak(dates, today=today) == 3


def test_streak_alive_when_practiced_yesterday():
    today = date(2026, 11, 19)
    dates = [date(2026, 11, 18), date(2026, 11, 17)]
    assert calculate_consecutive_streak(dates, today=today) == 2


def test_streak_broken_when_gap_over_one_day():
    today = date(2026, 11, 19)
    dates = [date(2026, 11, 17), date(2026, 11, 16)]
    assert calculate_consecutive_streak(dates, today=today) == 0


def test_streak_exceeds_seven_days():
    today = date(2026, 11, 19)
    dates = [date(2026, 11, d) for d in range(10, 20)]
    assert calculate_consecutive_streak(dates, today=today) == 10


def test_format_user_progress_renders_html_safely():
    stats = {
        "level": "intermedio",
        "exercises": 25,
        "total_exercises": 30,
        "accuracy": 83.3,
        "streak_days": 4,
        "categories_count": 3,
        "exercises_by_level": {"principiante": 15, "intermedio": 10},
        "exercises_by_category": {"Gramática": 15, "Vocabulario": 10},
        "last_practice": datetime(2026, 11, 18, 21, 30),
    }
    text = format_user_progress(stats)
    assert "<b>Intermedio</b>" in text
    assert "<b>25</b> / 30 intentos" in text
    assert "<b>83.3%</b>" in text
    assert "<b>4</b> días" in text
    assert "Gramática" in text
