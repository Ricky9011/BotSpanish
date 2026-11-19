import logging
import secrets
from typing import Any, Dict, List, Optional

from src.services.database import DatabaseService
from src.services.learning_service import LearningService

logger = logging.getLogger(__name__)


class DuelService:
    @staticmethod
    def create_duel(creator_id: int, nivel: str, num_questions: int = 5) -> Optional[Dict[str, Any]]:
        """Crea un nuevo duelo 1v1 con N ejercicios aleatorios."""
        exercise_ids = LearningService.get_random_exercise_ids(nivel=nivel, count=num_questions)
        if not exercise_ids:
            return None

        code = secrets.token_hex(4).upper()
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO duels (code, creator_id, nivel, exercise_ids, status)
                VALUES (%s, %s, %s, %s, 'waiting')
                RETURNING id, code, nivel, exercise_ids
            """, (code, creator_id, nivel, exercise_ids))
            row = cursor.fetchone()

        return {
            "id": row[0],
            "code": row[1],
            "nivel": row[2],
            "exercise_ids": list(row[3]),
        }

    @staticmethod
    def get_duel_by_code(code: str) -> Optional[Dict[str, Any]]:
        cleaned = code.strip().upper()
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT
                    d.id, d.code, d.creator_id, d.opponent_id, d.nivel,
                    d.exercise_ids, d.creator_score, d.opponent_score, d.status,
                    c.username, c.first_name, o.username, o.first_name
                FROM duels d
                LEFT JOIN users c ON c.user_id = d.creator_id
                LEFT JOIN users o ON o.user_id = d.opponent_id
                WHERE d.code = %s
            """, (cleaned,))
            row = cursor.fetchone()

        if not row:
            return None

        return {
            "id": row[0],
            "code": row[1],
            "creator_id": row[2],
            "opponent_id": row[3],
            "nivel": row[4],
            "exercise_ids": list(row[5]),
            "creator_score": row[6],
            "opponent_score": row[7],
            "status": row[8],
            "creator_username": row[9],
            "creator_first_name": row[10],
            "opponent_username": row[11],
            "opponent_first_name": row[12],
        }

    @staticmethod
    def record_creator_score(duel_id: int, score: int) -> None:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                "UPDATE duels SET creator_score = %s WHERE id = %s",
                (score, duel_id),
            )

    @staticmethod
    def complete_duel(duel_id: int, opponent_id: int, opponent_score: int) -> Optional[Dict[str, Any]]:
        """Registra la puntuación del rival, cierra el duelo y reparte puntos."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                UPDATE duels
                SET opponent_id = %s,
                    opponent_score = %s,
                    status = 'completed',
                    completed_at = CURRENT_TIMESTAMP
                WHERE id = %s AND status = 'waiting'
                RETURNING code, creator_id, creator_score, opponent_score, exercise_ids
            """, (opponent_id, opponent_score, duel_id))
            row = cursor.fetchone()

        if not row:
            return None

        code, creator_id, creator_score, opp_score, exercise_ids = row
        c_score = creator_score or 0

        if opp_score > c_score:
            LearningService.add_challenge_points(opponent_id, 5)
            LearningService.add_challenge_points(creator_id, 1)
            winner = "opponent"
        elif c_score > opp_score:
            LearningService.add_challenge_points(creator_id, 5)
            LearningService.add_challenge_points(opponent_id, 1)
            winner = "creator"
        else:
            LearningService.add_challenge_points(creator_id, 2)
            LearningService.add_challenge_points(opponent_id, 2)
            winner = "tie"

        return {
            "id": duel_id,
            "code": code,
            "creator_id": creator_id,
            "opponent_id": opponent_id,
            "creator_score": c_score,
            "opponent_score": opp_score,
            "total": len(exercise_ids),
            "winner": winner,
        }

    @staticmethod
    def list_user_duels(user_id: int, limit: int = 5) -> List[Dict[str, Any]]:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT
                    d.code, d.nivel, d.creator_id, d.opponent_id,
                    d.creator_score, d.opponent_score, d.status,
                    array_length(d.exercise_ids, 1)
                FROM duels d
                WHERE d.creator_id = %s OR d.opponent_id = %s
                ORDER BY d.created_at DESC
                LIMIT %s
            """, (user_id, user_id, limit))
            rows = cursor.fetchall()

        return [
            {
                "code": r[0],
                "nivel": r[1],
                "creator_id": r[2],
                "opponent_id": r[3],
                "creator_score": r[4],
                "opponent_score": r[5],
                "status": r[6],
                "total": r[7] or 0,
            }
            for r in rows
        ]
