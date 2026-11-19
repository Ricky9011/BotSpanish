import logging
import secrets
from typing import Any, Dict, List, Optional, Tuple

from src.services.database import DatabaseService
from src.services.learning_service import LearningService

logger = logging.getLogger(__name__)


class ClassroomService:
    @staticmethod
    def create_classroom(teacher_id: int, name: str) -> Dict[str, Any]:
        """Crea un aula virtual y devuelve su código de invitación."""
        code = secrets.token_hex(3).upper()
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO classrooms (code, name, teacher_id)
                VALUES (%s, %s, %s)
                RETURNING id, code, name
            """, (code, name.strip()[:120], teacher_id))
            row = cursor.fetchone()
        return {"id": row[0], "code": row[1], "name": row[2], "teacher_id": teacher_id}

    @staticmethod
    def get_teacher_classrooms(teacher_id: int) -> List[Dict[str, Any]]:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT
                    c.id, c.code, c.name,
                    COUNT(DISTINCT cm.student_id) AS students_count,
                    COUNT(DISTINCT a.id) AS assignments_count
                FROM classrooms c
                LEFT JOIN classroom_members cm ON cm.classroom_id = c.id
                LEFT JOIN assignments a ON a.classroom_id = c.id
                WHERE c.teacher_id = %s
                GROUP BY c.id, c.code, c.name
                ORDER BY c.created_at DESC
            """, (teacher_id,))
            rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "code": r[1],
                "name": r[2],
                "students_count": r[3] or 0,
                "assignments_count": r[4] or 0,
            }
            for r in rows
        ]

    @staticmethod
    def get_classroom(classroom_id: int) -> Optional[Dict[str, Any]]:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT id, code, name, teacher_id
                FROM classrooms
                WHERE id = %s
            """, (classroom_id,))
            row = cursor.fetchone()
        if not row:
            return None
        return {"id": row[0], "code": row[1], "name": row[2], "teacher_id": row[3]}

    @staticmethod
    def join_classroom_by_code(student_id: int, code: str) -> Tuple[str, Optional[Dict[str, Any]]]:
        """Une un estudiante a un aula mediante su código."""
        cleaned = code.strip().upper()
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                "SELECT id, code, name, teacher_id FROM classrooms WHERE code = %s",
                (cleaned,),
            )
            row = cursor.fetchone()
            if not row:
                return "not_found", None

            classroom = {"id": row[0], "code": row[1], "name": row[2], "teacher_id": row[3]}
            if classroom["teacher_id"] == student_id:
                return "is_teacher", classroom

            cursor.execute("""
                INSERT INTO classroom_members (classroom_id, student_id)
                VALUES (%s, %s)
                ON CONFLICT (classroom_id, student_id) DO NOTHING
            """, (classroom["id"], student_id))
            if cursor.rowcount == 0:
                return "already_member", classroom
            return "joined", classroom

    @staticmethod
    def get_student_classrooms(student_id: int) -> List[Dict[str, Any]]:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT c.id, c.code, c.name, u.first_name, u.username
                FROM classroom_members cm
                JOIN classrooms c ON c.id = cm.classroom_id
                LEFT JOIN users u ON u.user_id = c.teacher_id
                WHERE cm.student_id = %s
                ORDER BY cm.joined_at DESC
            """, (student_id,))
            rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "code": r[1],
                "name": r[2],
                "teacher_name": r[3] or r[4] or "Profesor",
            }
            for r in rows
        ]

    @staticmethod
    def create_assignment(
        classroom_id: int,
        title: str,
        nivel: str,
        num_questions: int = 5,
        categoria: Optional[str] = None,
    ) -> Tuple[Optional[Dict[str, Any]], List[int]]:
        """Crea una tarea con N ejercicios y devuelve (tarea, lista de student_ids)."""
        exercise_ids = LearningService.get_random_exercise_ids(
            nivel=nivel, count=num_questions, categoria=categoria
        )
        if not exercise_ids:
            return None, []

        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO assignments (classroom_id, title, nivel, categoria, exercise_ids)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, classroom_id, title, nivel, categoria, exercise_ids
            """, (classroom_id, title.strip()[:160], nivel, categoria, exercise_ids))
            row = cursor.fetchone()

            cursor.execute(
                "SELECT student_id FROM classroom_members WHERE classroom_id = %s",
                (classroom_id,),
            )
            student_ids = [r[0] for r in cursor.fetchall()]

        assignment = {
            "id": row[0],
            "classroom_id": row[1],
            "title": row[2],
            "nivel": row[3],
            "categoria": row[4],
            "exercise_ids": list(row[5]),
        }
        return assignment, student_ids

    @staticmethod
    def get_classroom_assignments(classroom_id: int) -> List[Dict[str, Any]]:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT
                    a.id, a.title, a.nivel, array_length(a.exercise_ids, 1),
                    COUNT(DISTINCT cm.student_id) AS total_students,
                    COUNT(DISTINCT s.student_id) FILTER (WHERE s.completed = TRUE) AS completed_students
                FROM assignments a
                LEFT JOIN classroom_members cm ON cm.classroom_id = a.classroom_id
                LEFT JOIN assignment_submissions s ON s.assignment_id = a.id
                WHERE a.classroom_id = %s
                GROUP BY a.id, a.title, a.nivel, a.exercise_ids, a.created_at
                ORDER BY a.created_at DESC
                LIMIT 15
            """, (classroom_id,))
            rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "title": r[1],
                "nivel": r[2],
                "num_questions": r[3] or 0,
                "total_students": r[4] or 0,
                "completed_students": r[5] or 0,
            }
            for r in rows
        ]

    @staticmethod
    def get_assignment(assignment_id: int) -> Optional[Dict[str, Any]]:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT a.id, a.classroom_id, c.name, c.teacher_id, a.title, a.nivel, a.exercise_ids
                FROM assignments a
                JOIN classrooms c ON c.id = a.classroom_id
                WHERE a.id = %s
            """, (assignment_id,))
            row = cursor.fetchone()
        if not row:
            return None
        return {
            "id": row[0],
            "classroom_id": row[1],
            "classroom_name": row[2],
            "teacher_id": row[3],
            "title": row[4],
            "nivel": row[5],
            "exercise_ids": list(row[6]),
        }

    @staticmethod
    def get_student_assignments(student_id: int) -> List[Dict[str, Any]]:
        """Lista las tareas de todas las aulas a las que pertenece el estudiante."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT
                    a.id, c.name, a.title, a.nivel,
                    array_length(a.exercise_ids, 1) AS total_q,
                    COALESCE(s.completed, FALSE) AS completed,
                    COALESCE(s.correct_count, 0) AS correct_count
                FROM classroom_members cm
                JOIN classrooms c ON c.id = cm.classroom_id
                JOIN assignments a ON a.classroom_id = c.id
                LEFT JOIN assignment_submissions s
                    ON s.assignment_id = a.id AND s.student_id = cm.student_id
                WHERE cm.student_id = %s
                ORDER BY COALESCE(s.completed, FALSE) ASC, a.created_at DESC
                LIMIT 20
            """, (student_id,))
            rows = cursor.fetchall()
        return [
            {
                "id": r[0],
                "classroom_name": r[1],
                "title": r[2],
                "nivel": r[3],
                "total_questions": r[4] or 0,
                "completed": r[5],
                "correct_count": r[6],
            }
            for r in rows
        ]

    @staticmethod
    def submit_assignment(assignment_id: int, student_id: int, correct_count: int, total_count: int) -> None:
        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO assignment_submissions (
                    assignment_id, student_id, correct_count, total_count, completed, completed_at
                )
                VALUES (%s, %s, %s, %s, TRUE, CURRENT_TIMESTAMP)
                ON CONFLICT (assignment_id, student_id) DO UPDATE SET
                    correct_count = EXCLUDED.correct_count,
                    total_count = EXCLUDED.total_count,
                    completed = TRUE,
                    completed_at = CURRENT_TIMESTAMP
            """, (assignment_id, student_id, correct_count, total_count))
        if correct_count > 0:
            LearningService.add_challenge_points(student_id, correct_count)

    @staticmethod
    def get_assignment_report(assignment_id: int) -> Optional[Dict[str, Any]]:
        """Genera el reporte de progreso de todos los alumnos en una tarea."""
        assignment = ClassroomService.get_assignment(assignment_id)
        if not assignment:
            return None

        with DatabaseService.get_cursor() as cursor:
            cursor.execute("""
                SELECT
                    u.user_id, u.username, u.first_name,
                    COALESCE(s.completed, FALSE) AS completed,
                    COALESCE(s.correct_count, 0) AS correct_count,
                    COALESCE(s.total_count, array_length(a.exercise_ids, 1)) AS total_count,
                    s.completed_at
                FROM classroom_members cm
                JOIN users u ON u.user_id = cm.student_id
                JOIN assignments a ON a.id = %s
                LEFT JOIN assignment_submissions s
                    ON s.assignment_id = a.id AND s.student_id = cm.student_id
                WHERE cm.classroom_id = a.classroom_id
                ORDER BY COALESCE(s.completed, FALSE) DESC, s.correct_count DESC NULLS LAST, u.first_name ASC
            """, (assignment_id,))
            rows = cursor.fetchall()

        students = []
        for r in rows:
            total = r[5] or len(assignment["exercise_ids"]) or 1
            pct = round((r[4] / total) * 100, 1) if r[3] else 0.0
            students.append({
                "user_id": r[0],
                "username": r[1],
                "first_name": r[2],
                "completed": r[3],
                "correct_count": r[4],
                "total_count": total,
                "score_pct": pct,
                "completed_at": r[6],
            })

        return {"assignment": assignment, "students": students}
