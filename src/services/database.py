import os
from contextlib import contextmanager
from typing import List, Optional
import psycopg2
from psycopg2 import pool
from src.models.curiosity import Curiosity
from src.models.exercise import Exercise
import logging

logger = logging.getLogger(__name__)

class DatabaseService:
    _connection_pool = None

    @classmethod
    def initialize(cls):
        try:
            db_params = {
                "host": os.getenv("DB_HOST"),
                "port": int(os.getenv("DB_PORT") or 5432),
                "dbname": os.getenv("DB_NAME"),
                "user": os.getenv("DB_USER"),
                "password": os.getenv("DB_PASSWORD")
            }
            safe_db_params = {
                key: value
                for key, value in db_params.items()
                if key != "password"
            }
            logger.info("Database parameters: %s", safe_db_params)
            if None in db_params.values():
                missing = [key for key, value in db_params.items() if value is None]
                raise ValueError(f"Missing database environment variables: {missing}")
            cls._connection_pool = pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=15,
                **db_params
            )
            logger.info("Threaded connection pool initialized successfully")
            cls.ensure_schema()
        except psycopg2.Error as e:
            logger.error("Failed to initialize connection pool: %s", e)
            raise

    @classmethod
    def ensure_schema(cls):
        """Asegura tablas y columnas de forma idempotente y no destructiva."""
        with cls.get_cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id BIGINT PRIMARY KEY,
                    username VARCHAR(255),
                    first_name VARCHAR(255),
                    level VARCHAR(50) DEFAULT 'principiante',
                    exercises INTEGER DEFAULT 0,
                    referrals INTEGER DEFAULT 0,
                    challenge_score INTEGER DEFAULT 0,
                    streak_days INTEGER DEFAULT 0,
                    completed_exercises TEXT DEFAULT '',
                    last_practice TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_active BOOLEAN DEFAULT TRUE,
                    last_seen TIMESTAMP
                )
            """)
            cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name VARCHAR(255)")
            cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE")
            cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS last_seen TIMESTAMP")
            cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS reminder_hour SMALLINT")
            cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS timezone_offset SMALLINT DEFAULT 0")
            cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS referred_by BIGINT")
            cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS premium_until TIMESTAMP")
            cursor.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS streak_freezes SMALLINT DEFAULT 0")
            cursor.execute("UPDATE users SET is_active = TRUE WHERE is_active IS NULL")
            cursor.execute("UPDATE users SET timezone_offset = 0 WHERE timezone_offset IS NULL")
            cursor.execute("UPDATE users SET streak_freezes = 0 WHERE streak_freezes IS NULL")

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ejercicios (
                    id SERIAL PRIMARY KEY,
                    categoria VARCHAR(100) NOT NULL,
                    nivel VARCHAR(20) NOT NULL,
                    pregunta TEXT NOT NULL,
                    opciones TEXT[] NOT NULL,
                    respuesta_correcta INTEGER NOT NULL,
                    explicacion TEXT,
                    activo BOOLEAN DEFAULT TRUE,
                    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS curiosidades (
                    id SERIAL PRIMARY KEY,
                    categoria VARCHAR(100) NOT NULL,
                    texto TEXT NOT NULL,
                    activo BOOLEAN DEFAULT TRUE,
                    fecha_creacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_ejercicios (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    exercise_id INTEGER NOT NULL REFERENCES ejercicios(id) ON DELETE CASCADE,
                    nivel VARCHAR(20) NOT NULL,
                    categoria VARCHAR(100) NOT NULL,
                    is_correct BOOLEAN NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 1,
                    completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE (user_id, exercise_id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS feedback (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    message TEXT NOT NULL,
                    is_read BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("ALTER TABLE feedback ADD COLUMN IF NOT EXISTS is_read BOOLEAN DEFAULT FALSE")

            # Duelos 1v1 entre amigos
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS duels (
                    id SERIAL PRIMARY KEY,
                    code VARCHAR(16) UNIQUE NOT NULL,
                    creator_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    opponent_id BIGINT REFERENCES users(user_id) ON DELETE SET NULL,
                    nivel VARCHAR(20) NOT NULL,
                    exercise_ids INTEGER[] NOT NULL,
                    creator_score INTEGER,
                    opponent_score INTEGER,
                    status VARCHAR(20) NOT NULL DEFAULT 'waiting',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    completed_at TIMESTAMP
                )
            """)

            # Aulas virtuales (Modo Profesor)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS classrooms (
                    id SERIAL PRIMARY KEY,
                    code VARCHAR(16) UNIQUE NOT NULL,
                    name VARCHAR(120) NOT NULL,
                    teacher_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS classroom_members (
                    classroom_id INTEGER NOT NULL REFERENCES classrooms(id) ON DELETE CASCADE,
                    student_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (classroom_id, student_id)
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS assignments (
                    id SERIAL PRIMARY KEY,
                    classroom_id INTEGER NOT NULL REFERENCES classrooms(id) ON DELETE CASCADE,
                    title VARCHAR(160) NOT NULL,
                    nivel VARCHAR(20) NOT NULL,
                    categoria VARCHAR(100),
                    exercise_ids INTEGER[] NOT NULL,
                    due_date TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS assignment_submissions (
                    id SERIAL PRIMARY KEY,
                    assignment_id INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
                    student_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    correct_count INTEGER NOT NULL DEFAULT 0,
                    total_count INTEGER NOT NULL DEFAULT 0,
                    completed BOOLEAN NOT NULL DEFAULT FALSE,
                    completed_at TIMESTAMP,
                    UNIQUE (assignment_id, student_id)
                )
            """)

            # Pagos con Telegram Stars
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS payments (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    product_code VARCHAR(40) NOT NULL,
                    stars_amount INTEGER NOT NULL,
                    telegram_charge_id VARCHAR(255) UNIQUE NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_user_ejercicios_user_id ON user_ejercicios(user_id)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_user_ejercicios_completed_at ON user_ejercicios(completed_at)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_feedback_created_at ON feedback(created_at DESC)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_duels_code ON duels(code)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_classrooms_code ON classrooms(code)"
            )
        logger.info("Database schema verified successfully")

    @classmethod
    @contextmanager
    def get_cursor(cls):
        if cls._connection_pool is None:
            raise ValueError("Connection pool not initialized")
        conn = cls._connection_pool.getconn()
        try:
            with conn.cursor() as cursor:
                yield cursor
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise
        finally:
            cls._connection_pool.putconn(conn)

    @classmethod
    def get_random_exercise(cls, nivel: str, excluded_ids: List[int] = None) -> Optional[Exercise]:
        if excluded_ids is None:
            excluded_ids = []

        with cls.get_cursor() as cursor:
            query = """
                SELECT id, categoria, nivel, pregunta, opciones, respuesta_correcta, explicacion
                FROM ejercicios 
                WHERE nivel = %s AND activo = TRUE
            """
            params = [nivel]

            if excluded_ids:
                query += " AND id NOT IN %s"
                params.append(tuple(excluded_ids))

            query += " ORDER BY RANDOM() LIMIT 1"

            cursor.execute(query, params)
            result = cursor.fetchone()

            if result:
                return Exercise(*result)
            return None

    @classmethod
    def get_random_curiosity(cls) -> Optional[Curiosity]:
        with cls.get_cursor() as cursor:
            cursor.execute("""
                SELECT id, categoria, texto 
                FROM curiosidades 
                WHERE activo = TRUE 
                ORDER BY RANDOM() 
                LIMIT 1
            """)
            result = cursor.fetchone()

            if result:
                return Curiosity(*result)
            return None

    @classmethod
    def add_exercise(cls, categoria: str, nivel: str, pregunta: str,
                    opciones: List[str], respuesta_correcta: int, explicacion: str = None) -> int:
        with cls.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO ejercicios (categoria, nivel, pregunta, opciones, respuesta_correcta, explicacion)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (categoria, nivel, pregunta, opciones, respuesta_correcta, explicacion))

            return cursor.fetchone()[0]

    @classmethod
    def add_curiosity(cls, categoria: str, texto: str) -> int:
        with cls.get_cursor() as cursor:
            cursor.execute("""
                INSERT INTO curiosidades (categoria, texto)
                VALUES (%s, %s)
                RETURNING id
            """, (categoria, texto))

            return cursor.fetchone()[0]

    @classmethod
    def clear_exercises(cls):
            """Elimina todos los ejercicios de la base de datos"""
            with cls.get_cursor() as cursor:
                cursor.execute("DELETE FROM ejercicios")

    @classmethod
    def clear_curiosities(cls):
            """Elimina todas las curiosidades de la base de datos"""
            with cls.get_cursor() as cursor:
                cursor.execute("DELETE FROM curiosidades")