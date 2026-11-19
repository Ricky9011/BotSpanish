import logging
import math
from typing import Any, Dict, List, Optional

from src.models.exercise import Exercise
from src.services.database import DatabaseService
from src.services.user_service import UserService

logger = logging.getLogger(__name__)


ACHIEVEMENT_DEFINITIONS = [
    ("first_step", "🌱 Primer Paso", "Completa tu primer ejercicio correcto", lambda s: s["exercises"] >= 1),
    ("dedicated_10", "📘 Constante", "Alcanza 10 ejercicios correctos", lambda s: s["exercises"] >= 10),
    ("scholar_50", "🎓 Estudiante Dedicado", "Alcanza 50 ejercicios correctos", lambda s: s["exercises"] >= 50),
    ("master_150", "👑 Maestro del Español", "Alcanza 150 ejercicios correctos", lambda s: s["exercises"] >= 150),
    ("streak_3", "🔥 En Racha", "Practica 3 días seguidos", lambda s: s["streak_days"] >= 3),
    ("streak_7", "⚡ Semana Imparable", "Practica 7 días seguidos", lambda s: s["streak_days"] >= 7),
    ("streak_30", "💎 Hábito de Oro", "Practica 30 días seguidos", lambda s: s["streak_days"] >= 30),
    ("explorer", "🧭 Explorador", "Practica 3 o más categorías distintas", lambda s: s["categories_count"] >= 3),
    ("sharp_85", "🎯 Puntería Fina", "Mantén ≥85% de precisión (mín. 10 intentos)", lambda s: s["total_exercises"] >= 10 and s["accuracy"] >= 85.0),
    ("challenger", "🏆 Retador", "Consigue 10 o más puntos en retos/duelos", lambda s: s["challenge_score"] >= 10),
    ("ambassador", "🤝 Embajador", "Invita al menos a 1 amigo", lambda s: s["referrals"] >= 1),
]


def compute_rank_percentile(rank: int, total_users: int) -> tuple[int, int]:
    """Calcula (top_percent, better_than_percent) a partir del puesto y total de estudiantes."""
    if total_users <= 0 or rank <= 0:
        return 100, 0
    clamped_rank = min(rank, total_users)
    top_percent = max(1, math.ceil((clamped_rank / total_users) * 100))
    better_than_percent = max(0, min(99, round(((total_users - clamped_rank) / total_users) * 100)))
    return top_percent, better_than_percent


def compute_achievements(stats: Dict[str, Any]) -> Dict[str, List[Dict[str, str]]]:
    """Evalúa logros desbloqueados y bloqueados a partir de las estadísticas reales."""
    unlocked = []
    locked = []
    for code, title, description, predicate in ACHIEVEMENT_DEFINITIONS:
        item = {"code": code, "title": title, "description": description}
        if predicate(stats):
            unlocked.append(item)
        else:
            locked.append(item)
    return {"unlocked": unlocked, "locked": locked}


class LearningService:
    @staticmethod
    def count_failed_exercises(user_id: int) -> int:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT COUNT(*)
                FROM user_ejercicios ue
                JOIN ejercicios e ON e.id = ue.exercise_id
                WHERE ue.user_id = %s AND ue.is_correct = FALSE AND e.activo = TRUE
            """, (user_id,))
            return cursor.fetchone()[0] or 0

    @staticmethod
    def get_failed_exercise(user_id: int) -> Optional[Exercise]:
        """Obtiene un ejercicio aleatorio en el que el usuario haya fallado previamente."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT e.id, e.categoria, e.nivel, e.pregunta, e.opciones, e.respuesta_correcta, e.explicacion
                FROM user_ejercicios ue
                JOIN ejercicios e ON e.id = ue.exercise_id
                WHERE ue.user_id = %s AND ue.is_correct = FALSE AND e.activo = TRUE
                ORDER BY RANDOM()
                LIMIT 1
            """, (user_id,))
            row = cursor.fetchone()
            return Exercise(*row) if row else None

    @staticmethod
    def get_categories(nivel: Optional[str] = None) -> List[tuple[str, int]]:
        """Lista categorías disponibles con su cantidad de ejercicios activos."""
        with DatabaseService.get_cursor() as cursor:
            if nivel:
                cursor.execute("""
                    SELECT categoria, COUNT(*)
                    FROM ejercicios
                    WHERE activo = TRUE AND nivel = %s
                    GROUP BY categoria
                    ORDER BY categoria ASC
                """, (nivel,))
            else:
                cursor.execute("""
                    SELECT categoria, COUNT(*)
                    FROM ejercicios
                    WHERE activo = TRUE
                    GROUP BY categoria
                    ORDER BY categoria ASC
                """)
            return cursor.fetchall()

    @staticmethod
    def get_exercise_by_category(user_id: int, nivel: str, categoria: str) -> Optional[Exercise]:
        """Obtiene un ejercicio no completado de una categoría (o cualquiera si ya los completó)."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT e.id, e.categoria, e.nivel, e.pregunta, e.opciones, e.respuesta_correcta, e.explicacion
                FROM ejercicios e
                WHERE e.activo = TRUE
                  AND e.nivel = %s
                  AND e.categoria = %s
                  AND e.id NOT IN (
                      SELECT exercise_id FROM user_ejercicios WHERE user_id = %s AND is_correct = TRUE
                  )
                ORDER BY RANDOM()
                LIMIT 1
            """, (nivel, categoria, user_id))
            row = cursor.fetchone()
            if not row:
                cursor.execute("""
                    SELECT e.id, e.categoria, e.nivel, e.pregunta, e.opciones, e.respuesta_correcta, e.explicacion
                    FROM ejercicios e
                    WHERE e.activo = TRUE AND e.nivel = %s AND e.categoria = %s
                    ORDER BY RANDOM()
                    LIMIT 1
                """, (nivel, categoria))
                row = cursor.fetchone()
            return Exercise(*row) if row else None

    @staticmethod
    def get_random_exercise_ids(nivel: str, count: int = 5, categoria: Optional[str] = None) -> List[int]:
        """Selecciona N IDs de ejercicios aleatorios para duelos o tareas."""
        with DatabaseService.get_cursor() as cursor:
            if categoria:
                cursor.execute("""
                    SELECT id FROM ejercicios
                    WHERE activo = TRUE AND nivel = %s AND categoria = %s
                    ORDER BY RANDOM()
                    LIMIT %s
                """, (nivel, categoria, count))
            else:
                cursor.execute("""
                    SELECT id FROM ejercicios
                    WHERE activo = TRUE AND nivel = %s
                    ORDER BY RANDOM()
                    LIMIT %s
                """, (nivel, count))
            ids = [row[0] for row in cursor.fetchall()]

            # Fallback si no hubo suficientes en ese nivel/categoría
            if len(ids) < count:
                remaining = count - len(ids)
                if ids:
                    cursor.execute("""
                        SELECT id FROM ejercicios
                        WHERE activo = TRUE AND id <> ALL(%s)
                        ORDER BY RANDOM()
                        LIMIT %s
                    """, (ids, remaining))
                else:
                    cursor.execute("""
                        SELECT id FROM ejercicios
                        WHERE activo = TRUE
                        ORDER BY RANDOM()
                        LIMIT %s
                    """, (remaining,))
                ids.extend(row[0] for row in cursor.fetchall())
            return ids

    @staticmethod
    def get_exercises_by_ids(exercise_ids: List[int]) -> List[Exercise]:
        """Carga ejercicios manteniendo exactamente el orden de exercise_ids."""
        if not exercise_ids:
            return []
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT id, categoria, nivel, pregunta, opciones, respuesta_correcta, explicacion
                FROM ejercicios
                WHERE id = ANY(%s)
            """, (exercise_ids,))
            rows_by_id = {row[0]: Exercise(*row) for row in cursor.fetchall()}
        return [rows_by_id[eid] for eid in exercise_ids if eid in rows_by_id]

    @staticmethod
    def add_challenge_points(user_id: int, points: int) -> None:
        if points <= 0:
            return
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                UPDATE users
                SET challenge_score = COALESCE(challenge_score, 0) + %s,
                    last_seen = CURRENT_TIMESTAMP
                WHERE user_id = %s
            """, (points, user_id))

    @staticmethod
    def get_leaderboard(period: str = "weekly", limit: int = 10) -> List[Dict[str, Any]]:
        """Devuelve el top de usuarios (semanal por aciertos o global por puntos/aciertos)."""
        with DatabaseService.get_cursor() as cursor:
            if period == "weekly":
                cursor.execute("""
                    SELECT
                        u.user_id,
                        u.username,
                        u.first_name,
                        u.level,
                        COUNT(ue.id) AS score
                    FROM user_ejercicios ue
                    JOIN users u ON u.user_id = ue.user_id
                    WHERE ue.is_correct = TRUE
                      AND ue.completed_at >= CURRENT_TIMESTAMP - INTERVAL '7 days'
                    GROUP BY u.user_id, u.username, u.first_name, u.level
                    ORDER BY score DESC, u.user_id ASC
                    LIMIT %s
                """, (limit,))
            else:
                cursor.execute("""
                    SELECT
                        u.user_id,
                        u.username,
                        u.first_name,
                        u.level,
                        COALESCE(u.challenge_score, 0) + COUNT(ue.id) AS score
                    FROM users u
                    LEFT JOIN user_ejercicios ue ON ue.user_id = u.user_id AND ue.is_correct = TRUE
                    WHERE COALESCE(u.is_active, TRUE) = TRUE
                    GROUP BY u.user_id, u.username, u.first_name, u.level, u.challenge_score
                    HAVING COALESCE(u.challenge_score, 0) + COUNT(ue.id) > 0
                    ORDER BY score DESC, u.user_id ASC
                    LIMIT %s
                """, (limit,))
            rows = cursor.fetchall()

        return [
            {
                "user_id": r[0],
                "username": r[1],
                "first_name": r[2],
                "level": r[3] or "principiante",
                "score": r[4] or 0,
            }
            for r in rows
        ]

    @staticmethod
    def get_user_rank_comparison(user_id: int) -> Optional[Dict[str, Any]]:
        """Compara al usuario contra todos los estudiantes activos y contra el promedio de su nivel."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                WITH user_scores AS (
                    SELECT
                        u.user_id,
                        COALESCE(u.level, 'principiante') AS level,
                        COUNT(ue.id) AS correct_exercises,
                        COALESCE(u.challenge_score, 0) + COUNT(ue.id) AS total_score
                    FROM users u
                    LEFT JOIN user_ejercicios ue
                        ON ue.user_id = u.user_id AND ue.is_correct = TRUE
                    WHERE COALESCE(u.is_active, TRUE) = TRUE
                    GROUP BY u.user_id, u.level, u.challenge_score
                ),
                ranked AS (
                    SELECT
                        user_id,
                        level,
                        correct_exercises,
                        total_score,
                        RANK() OVER (ORDER BY total_score DESC, correct_exercises DESC) AS global_rank,
                        COUNT(*) OVER () AS total_users,
                        AVG(correct_exercises) OVER (PARTITION BY level) AS level_avg_exercises
                    FROM user_scores
                )
                SELECT
                    global_rank,
                    total_users,
                    total_score,
                    correct_exercises,
                    level,
                    level_avg_exercises
                FROM ranked
                WHERE user_id = %s
            """, (user_id,))
            row = cursor.fetchone()

        if not row:
            return None

        rank = int(row[0])
        total_users = int(row[1])
        top_percent, better_than_percent = compute_rank_percentile(rank, total_users)
        return {
            "rank": rank,
            "total_users": total_users,
            "top_percent": top_percent,
            "better_than_percent": better_than_percent,
            "user_score": int(row[2] or 0),
            "user_exercises": int(row[3] or 0),
            "level": row[4] or "principiante",
            "level_avg_exercises": round(float(row[5] or 0.0), 1),
        }

    @staticmethod
    def get_user_achievements(user_id: int) -> Optional[Dict[str, List[Dict[str, str]]]]:
        stats = UserService.get_user_stats(user_id)
        if not stats:
            return None
        return compute_achievements(stats)

    @staticmethod
    def register_referral(new_user_id: int, referrer_id: int) -> bool:
        """Asocia un referido si es válido (no auto-referido y aún sin referrer)."""
        if not referrer_id or new_user_id == referrer_id:
            return False
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("SELECT 1 FROM users WHERE user_id = %s", (referrer_id,))
            if not cursor.fetchone():
                return False

            cursor.execute("""
                UPDATE users
                SET referred_by = %s
                WHERE user_id = %s AND referred_by IS NULL
            """, (referrer_id, new_user_id))
            if cursor.rowcount == 0:
                return False

            cursor.execute("""
                UPDATE users
                SET referrals = COALESCE(referrals, 0) + 1
                WHERE user_id = %s
            """, (referrer_id,))
            return True

    @staticmethod
    def get_referral_count(user_id: int) -> int:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("SELECT COALESCE(referrals, 0) FROM users WHERE user_id = %s", (user_id,))
            row = cursor.fetchone()
            return row[0] if row else 0

    @staticmethod
    def set_reminder_hour(user_id: int, hour: Optional[int]) -> None:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                "UPDATE users SET reminder_hour = %s WHERE user_id = %s",
                (hour, user_id),
            )

    @staticmethod
    def get_reminder_hour(user_id: int) -> Optional[int]:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("SELECT reminder_hour FROM users WHERE user_id = %s", (user_id,))
            row = cursor.fetchone()
            return row[0] if row else None

    @staticmethod
    def set_timezone_offset(user_id: int, offset_hours: int) -> None:
        if not -12 <= offset_hours <= 14:
            raise ValueError(f"Offset de zona horaria inválido: {offset_hours}")
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                "UPDATE users SET timezone_offset = %s WHERE user_id = %s",
                (offset_hours, user_id),
            )

    @staticmethod
    def get_reminder_settings(user_id: int) -> tuple[Optional[int], int]:
        """Devuelve (reminder_hour, timezone_offset) del usuario."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                "SELECT reminder_hour, COALESCE(timezone_offset, 0) FROM users WHERE user_id = %s",
                (user_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None, 0
            return row[0], int(row[1])

    @staticmethod
    def get_users_for_reminder(utc_hour: int) -> List[int]:
        """Devuelve usuarios activos cuya hora local actual coincide con su reminder_hour
        y que aún NO practicaron en su día local."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT u.user_id
                FROM users u
                WHERE COALESCE(u.is_active, TRUE) = TRUE
                  AND u.reminder_hour IS NOT NULL
                  AND (((%s + COALESCE(u.timezone_offset, 0)) %% 24) + 24) %% 24 = u.reminder_hour
                  AND NOT EXISTS (
                      SELECT 1
                      FROM user_ejercicios ue
                      WHERE ue.user_id = u.user_id
                        AND (ue.completed_at + make_interval(hours => COALESCE(u.timezone_offset, 0)))::date
                            = (CURRENT_TIMESTAMP + make_interval(hours => COALESCE(u.timezone_offset, 0)))::date
                  )
            """, (utc_hour,))
            return [row[0] for row in cursor.fetchall()]
