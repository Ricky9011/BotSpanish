import logging
from typing import Any, Dict, List, Optional

from src.services.database import DatabaseService

logger = logging.getLogger(__name__)

VALID_LEVELS = ("principiante", "intermedio", "avanzado")


class AdminService:
    @staticmethod
    def get_bot_stats() -> Dict[str, Any]:
        """Obtiene estadísticas reales y completas del bot desde PostgreSQL."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT
                    COUNT(*) AS total_users,
                    COUNT(*) FILTER (WHERE COALESCE(is_active, TRUE) = TRUE) AS active_users,
                    COUNT(*) FILTER (WHERE is_active = FALSE) AS blocked_users,
                    COUNT(*) FILTER (WHERE created_at >= CURRENT_TIMESTAMP - INTERVAL '7 days') AS new_users_7d
                FROM users
            """)
            total_users, active_users, blocked_users, new_users_7d = cursor.fetchone()

            # Actividad real combinando last_seen y user_ejercicios
            cursor.execute("""
                WITH activity AS (
                    SELECT user_id, last_seen AS ts FROM users WHERE last_seen IS NOT NULL
                    UNION ALL
                    SELECT user_id, completed_at AS ts FROM user_ejercicios WHERE completed_at IS NOT NULL
                )
                SELECT
                    COUNT(DISTINCT user_id) FILTER (WHERE ts >= CURRENT_DATE) AS dau,
                    COUNT(DISTINCT user_id) FILTER (WHERE ts >= CURRENT_TIMESTAMP - INTERVAL '7 days') AS wau,
                    COUNT(DISTINCT user_id) FILTER (WHERE ts >= CURRENT_TIMESTAMP - INTERVAL '30 days') AS mau
                FROM activity
            """)
            active_today, active_7d, active_30d = cursor.fetchone()

            # Ejercicios reales desde user_ejercicios
            cursor.execute("""
                SELECT
                    COUNT(*) AS total_attempts,
                    COUNT(*) FILTER (WHERE is_correct = TRUE) AS correct_exercises
                FROM user_ejercicios
            """)
            total_attempts, correct_exercises = cursor.fetchone()
            accuracy = round((correct_exercises / total_attempts) * 100, 1) if total_attempts else 0.0

            # Distribución por nivel
            cursor.execute("""
                SELECT COALESCE(level, 'principiante'), COUNT(*)
                FROM users
                GROUP BY COALESCE(level, 'principiante')
                ORDER BY COUNT(*) DESC
            """)
            users_by_level = cursor.fetchall()

            # Top categorías practicadas
            cursor.execute("""
                SELECT categoria, COUNT(*)
                FROM user_ejercicios
                GROUP BY categoria
                ORDER BY COUNT(*) DESC
                LIMIT 5
            """)
            top_categories = cursor.fetchall()

            # Feedback
            cursor.execute("""
                SELECT
                    COUNT(*) AS total_feedback,
                    COUNT(*) FILTER (WHERE COALESCE(is_read, FALSE) = FALSE) AS unread_feedback
                FROM feedback
            """)
            total_feedback, unread_feedback = cursor.fetchone()

        return {
            "total_users": total_users or 0,
            "active_users": active_users or 0,
            "blocked_users": blocked_users or 0,
            "new_users_7d": new_users_7d or 0,
            "active_today": active_today or 0,
            "active_7d": active_7d or 0,
            "active_30d": active_30d or 0,
            "total_attempts": total_attempts or 0,
            "correct_exercises": correct_exercises or 0,
            "accuracy": accuracy,
            "users_by_level": users_by_level,
            "top_categories": top_categories,
            "total_feedback": total_feedback or 0,
            "unread_feedback": unread_feedback or 0,
        }

    @staticmethod
    def list_users(page: int = 1, page_size: int = 8, status_filter: str = "all") -> Dict[str, Any]:
        """Lista usuarios reales con paginación y métricas de actividad."""
        where_clause = ""
        if status_filter == "active":
            where_clause = "WHERE COALESCE(u.is_active, TRUE) = TRUE"
        elif status_filter == "blocked":
            where_clause = "WHERE u.is_active = FALSE"

        with DatabaseService.get_cursor() as cursor:
            cursor.execute(f"SELECT COUNT(*) FROM users u {where_clause}")
            total = cursor.fetchone()[0] or 0
            total_pages = max((total + page_size - 1) // page_size, 1)
            page = max(1, min(page, total_pages))
            offset = (page - 1) * page_size

            cursor.execute(f"""
                SELECT
                    u.user_id,
                    u.username,
                    u.first_name,
                    COALESCE(u.level, 'principiante') AS level,
                    COALESCE(u.is_active, TRUE) AS is_active,
                    COUNT(ue.id) AS total_attempts,
                    COUNT(ue.id) FILTER (WHERE ue.is_correct = TRUE) AS correct_exercises,
                    GREATEST(u.last_seen, u.last_practice, MAX(ue.completed_at)) AS last_activity,
                    u.created_at
                FROM users u
                LEFT JOIN user_ejercicios ue ON ue.user_id = u.user_id
                {where_clause}
                GROUP BY u.user_id, u.username, u.first_name, u.level, u.is_active, u.last_seen, u.last_practice, u.created_at
                ORDER BY last_activity DESC NULLS LAST, u.user_id DESC
                LIMIT %s OFFSET %s
            """, (page_size, offset))
            rows = cursor.fetchall()

        users = [
            {
                "user_id": row[0],
                "username": row[1],
                "first_name": row[2],
                "level": row[3],
                "is_active": row[4],
                "total_attempts": row[5] or 0,
                "correct_exercises": row[6] or 0,
                "last_activity": row[7],
                "created_at": row[8],
            }
            for row in rows
        ]

        return {
            "users": users,
            "total": total,
            "page": page,
            "total_pages": total_pages,
            "status_filter": status_filter,
        }

    @staticmethod
    def search_users(query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Busca usuarios por ID, @username o nombre."""
        cleaned = query.strip().lstrip("@")
        if not cleaned:
            return []

        with DatabaseService.get_cursor() as cursor:
            if cleaned.isdigit():
                cursor.execute("""
                    SELECT
                        u.user_id, u.username, u.first_name,
                        COALESCE(u.level, 'principiante'),
                        COALESCE(u.is_active, TRUE),
                        COUNT(ue.id) FILTER (WHERE ue.is_correct = TRUE)
                    FROM users u
                    LEFT JOIN user_ejercicios ue ON ue.user_id = u.user_id
                    WHERE u.user_id = %s
                    GROUP BY u.user_id, u.username, u.first_name, u.level, u.is_active
                    LIMIT %s
                """, (int(cleaned), limit))
            else:
                pattern = f"%{cleaned}%"
                cursor.execute("""
                    SELECT
                        u.user_id, u.username, u.first_name,
                        COALESCE(u.level, 'principiante'),
                        COALESCE(u.is_active, TRUE),
                        COUNT(ue.id) FILTER (WHERE ue.is_correct = TRUE)
                    FROM users u
                    LEFT JOIN user_ejercicios ue ON ue.user_id = u.user_id
                    WHERE u.username ILIKE %s OR u.first_name ILIKE %s
                    GROUP BY u.user_id, u.username, u.first_name, u.level, u.is_active
                    ORDER BY u.user_id DESC
                    LIMIT %s
                """, (pattern, pattern, limit))
            rows = cursor.fetchall()

        return [
            {
                "user_id": row[0],
                "username": row[1],
                "first_name": row[2],
                "level": row[3],
                "is_active": row[4],
                "correct_exercises": row[5] or 0,
            }
            for row in rows
        ]

    @staticmethod
    def get_user_detail(user_id: int) -> Optional[Dict[str, Any]]:
        """Obtiene el detalle completo de un usuario para el panel admin."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT
                    u.user_id, u.username, u.first_name,
                    COALESCE(u.level, 'principiante'),
                    COALESCE(u.is_active, TRUE),
                    u.created_at, u.last_seen, u.last_practice
                FROM users u
                WHERE u.user_id = %s
            """, (user_id,))
            row = cursor.fetchone()
            if not row:
                return None

            cursor.execute("""
                SELECT
                    COUNT(*) AS total_attempts,
                    COUNT(*) FILTER (WHERE is_correct = TRUE) AS correct_exercises,
                    MAX(completed_at) AS last_ex_at
                FROM user_ejercicios
                WHERE user_id = %s
            """, (user_id,))
            total_attempts, correct_exercises, last_ex_at = cursor.fetchone()

            cursor.execute("SELECT COUNT(*) FROM feedback WHERE user_id = %s", (user_id,))
            feedback_count = cursor.fetchone()[0] or 0

        total_attempts = total_attempts or 0
        correct_exercises = correct_exercises or 0
        accuracy = round((correct_exercises / total_attempts) * 100, 1) if total_attempts else 0.0
        last_activity = max(
            [dt for dt in (row[6], row[7], last_ex_at) if dt is not None],
            default=None,
        )

        return {
            "user_id": row[0],
            "username": row[1],
            "first_name": row[2],
            "level": row[3],
            "is_active": row[4],
            "created_at": row[5],
            "last_activity": last_activity,
            "total_attempts": total_attempts,
            "correct_exercises": correct_exercises,
            "accuracy": accuracy,
            "feedback_count": feedback_count,
        }

    @staticmethod
    def delete_user(user_id: int) -> bool:
        """Elimina un usuario y sus registros asociados en una sola transacción."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("DELETE FROM user_ejercicios WHERE user_id = %s", (user_id,))
            cursor.execute("DELETE FROM feedback WHERE user_id = %s", (user_id,))
            cursor.execute("DELETE FROM users WHERE user_id = %s", (user_id,))
            deleted = cursor.rowcount > 0
        if deleted:
            logger.info("Usuario %s eliminado por el administrador", user_id)
        return deleted

    @staticmethod
    def mark_user_blocked(user_id: int) -> None:
        """Marca un usuario como inactivo/bloqueado cuando Telegram devuelve Forbidden."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                "UPDATE users SET is_active = FALSE WHERE user_id = %s",
                (user_id,),
            )

    @staticmethod
    def get_broadcast_recipients(audience: str = "active") -> List[int]:
        """Devuelve la lista de user_ids destinatarios según la audiencia seleccionada."""
        with DatabaseService.get_cursor() as cursor:
            if audience == "all":
                cursor.execute("SELECT user_id FROM users ORDER BY user_id")
            elif audience in VALID_LEVELS:
                cursor.execute(
                    "SELECT user_id FROM users WHERE COALESCE(is_active, TRUE) = TRUE AND level = %s ORDER BY user_id",
                    (audience,),
                )
            else:
                cursor.execute(
                    "SELECT user_id FROM users WHERE COALESCE(is_active, TRUE) = TRUE ORDER BY user_id"
                )
            return [row[0] for row in cursor.fetchall()]

    @staticmethod
    def list_reviews(page: int = 1, page_size: int = 5, only_unread: bool = False) -> Dict[str, Any]:
        """Lista opiniones de usuarios paginadas, más recientes primero."""
        where_clause = "WHERE COALESCE(f.is_read, FALSE) = FALSE" if only_unread else ""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(f"SELECT COUNT(*) FROM feedback f {where_clause}")
            total = cursor.fetchone()[0] or 0

            cursor.execute("SELECT COUNT(*) FROM feedback WHERE COALESCE(is_read, FALSE) = FALSE")
            unread = cursor.fetchone()[0] or 0

            total_pages = max((total + page_size - 1) // page_size, 1)
            page = max(1, min(page, total_pages))
            offset = (page - 1) * page_size

            cursor.execute(f"""
                SELECT
                    f.id, f.created_at, f.user_id,
                    u.username, u.first_name, f.message,
                    COALESCE(f.is_read, FALSE) AS is_read
                FROM feedback f
                LEFT JOIN users u ON u.user_id = f.user_id
                {where_clause}
                ORDER BY f.created_at DESC, f.id DESC
                LIMIT %s OFFSET %s
            """, (page_size, offset))
            rows = cursor.fetchall()

        reviews = [
            {
                "id": row[0],
                "created_at": row[1],
                "user_id": row[2],
                "username": row[3],
                "first_name": row[4],
                "message": row[5],
                "is_read": row[6],
            }
            for row in rows
        ]

        return {
            "reviews": reviews,
            "total": total,
            "unread": unread,
            "page": page,
            "total_pages": total_pages,
            "only_unread": only_unread,
        }

    @staticmethod
    def mark_review_read(feedback_id: int) -> bool:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                "UPDATE feedback SET is_read = TRUE WHERE id = %s",
                (feedback_id,),
            )
            return cursor.rowcount > 0

    @staticmethod
    def delete_review(feedback_id: int) -> bool:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("DELETE FROM feedback WHERE id = %s", (feedback_id,))
            return cursor.rowcount > 0
