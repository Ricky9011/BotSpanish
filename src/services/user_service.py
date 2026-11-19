# services/user_service.py
from datetime import date, timedelta
import logging
from typing import Any, Dict, Iterable, Optional

from src.services.database import DatabaseService

logger = logging.getLogger(__name__)


def calculate_consecutive_streak(practice_dates: Iterable[date], today: Optional[date] = None) -> int:
    """Calcula la racha real de días consecutivos con al menos un ejercicio correcto."""
    unique_dates = sorted(set(practice_dates), reverse=True)
    if not unique_dates:
        return 0

    reference_day = today or date.today()
    latest = unique_dates[0]

    # La racha sigue viva si practicó hoy o ayer
    if latest < reference_day - timedelta(days=1):
        return 0

    streak = 0
    expected = latest
    for d in unique_dates:
        if d == expected:
            streak += 1
            expected = expected - timedelta(days=1)
        elif d < expected:
            break
    return streak


class UserService:
    @staticmethod
    def register_user(user_id: int, username: Optional[str], first_name: Optional[str] = None) -> bool:
        """Registra un nuevo usuario o actualiza sus datos básicos si ya existe.

        Devuelve True si el usuario es nuevo, False si ya existía.
        """
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO users (
                    user_id, username, first_name, level, exercises,
                    referrals, challenge_score, streak_days, last_practice,
                    is_active, last_seen
                )
                VALUES (%s, %s, %s, 'principiante', 0, 0, 0, 0, NULL, TRUE, CURRENT_TIMESTAMP)
                ON CONFLICT (user_id) DO UPDATE SET
                    username = COALESCE(EXCLUDED.username, users.username),
                    first_name = COALESCE(EXCLUDED.first_name, users.first_name),
                    is_active = TRUE,
                    last_seen = CURRENT_TIMESTAMP
                RETURNING (xmax = 0) AS is_new
            """, (user_id, username, first_name))
            row = cursor.fetchone()
            is_new = bool(row[0]) if row else False
            logger.info("Usuario registrado/actualizado: %s (nuevo=%s)", user_id, is_new)
            return is_new

    @staticmethod
    def touch_user(user_id: int, username: Optional[str] = None, first_name: Optional[str] = None):
        """Actualiza last_seen, is_active y datos básicos de un usuario existente."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                UPDATE users
                SET username = COALESCE(%s, username),
                    first_name = COALESCE(%s, first_name),
                    is_active = TRUE,
                    last_seen = CURRENT_TIMESTAMP
                WHERE user_id = %s
            """, (username, first_name, user_id))

    @staticmethod
    def get_user_stats(user_id: int) -> Optional[Dict[str, Any]]:
        """Obtiene estadísticas reales y completas del usuario."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT
                    level,
                    COALESCE(referrals, 0),
                    COALESCE(challenge_score, 0),
                    premium_until,
                    COALESCE(streak_freezes, 0)
                FROM users
                WHERE user_id = %s
            """, (user_id,))
            result = cursor.fetchone()
            if not result:
                return None

            level, referrals, challenge_score, premium_until, streak_freezes = result

            # Resumen global de ejercicios en una sola consulta
            cursor.execute("""
                SELECT
                    COUNT(*) AS total_attempted,
                    COUNT(CASE WHEN is_correct THEN 1 END) AS correct_count,
                    COUNT(DISTINCT categoria) AS categories_count,
                    COUNT(DISTINCT nivel) AS levels_count,
                    MAX(completed_at) AS last_practice
                FROM user_ejercicios
                WHERE user_id = %s
            """, (user_id,))
            summary = cursor.fetchone()
            total_attempted = summary[0] or 0
            exercises_completed = summary[1] or 0
            categories_count = summary[2] or 0
            levels_count = summary[3] or 0
            last_practice = summary[4]

            accuracy = round((exercises_completed / total_attempted) * 100, 1) if total_attempted > 0 else 0.0

            # Estadísticas por nivel (aciertos)
            cursor.execute("""
                SELECT nivel, COUNT(*)
                FROM user_ejercicios
                WHERE user_id = %s AND is_correct = true
                GROUP BY nivel
            """, (user_id,))
            exercises_by_level = {row[0]: row[1] for row in cursor.fetchall()}

            # Estadísticas por categoría (aciertos, top primero)
            cursor.execute("""
                SELECT categoria, COUNT(*)
                FROM user_ejercicios
                WHERE user_id = %s AND is_correct = true
                GROUP BY categoria
                ORDER BY COUNT(*) DESC
            """, (user_id,))
            exercises_by_category = {row[0]: row[1] for row in cursor.fetchall()}

            # Racha consecutiva real de días con al menos un acierto
            cursor.execute("""
                SELECT DISTINCT DATE(completed_at)
                FROM user_ejercicios
                WHERE user_id = %s AND is_correct = true
                ORDER BY DATE(completed_at) DESC
            """, (user_id,))
            practice_dates = [row[0] for row in cursor.fetchall() if row[0] is not None]
            streak_days = calculate_consecutive_streak(practice_dates)

            return {
                "level": level,
                "exercises": exercises_completed,
                "total_exercises": total_attempted,
                "correct_exercises": exercises_completed,
                "accuracy": accuracy,
                "streak_days": streak_days,
                "referrals": referrals,
                "challenge_score": challenge_score,
                "last_practice": last_practice,
                "categories_count": categories_count,
                "levels_count": levels_count,
                "exercises_by_level": exercises_by_level,
                "exercises_by_category": exercises_by_category,
                "premium_until": premium_until,
                "streak_freezes": int(streak_freezes or 0),
            }

    @staticmethod
    def set_user_level(user_id: int, level: str):
        """Actualiza el nivel del usuario."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                UPDATE users
                SET level = %s, last_seen = CURRENT_TIMESTAMP
                WHERE user_id = %s
            """, (level, user_id))

    @staticmethod
    def get_user_level(user_id: int) -> str:
        """Obtiene el nivel del usuario."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("SELECT level FROM users WHERE user_id = %s", (user_id,))
            result = cursor.fetchone()
            return result[0] if result else "principiante"
