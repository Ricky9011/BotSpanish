import logging
import os
from datetime import datetime
from typing import Any, Dict, Tuple

from src.services.database import DatabaseService

logger = logging.getLogger(__name__)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("Variable %s inválida (%r), usando default %s", name, raw, default)
        return default


def get_free_daily_limit() -> int:
    """Límite diario de ejercicios para usuarios gratuitos (0 = sin límite)."""
    return max(0, _env_int("FREE_DAILY_EXERCISE_LIMIT", 10))


def get_products() -> Dict[str, Dict[str, Any]]:
    """Catálogo de productos disponibles con Telegram Stars (XTR)."""
    return {
        "premium_30d": {
            "code": "premium_30d",
            "title": "🌟 EspañolDiario Premium (30 días)",
            "description": (
                "Práctica ilimitada sin tope diario, 2 protectores de racha incluidos, "
                "insignia Premium y apoyo directo al desarrollo del bot."
            ),
            "label": "Premium 30 días",
            "stars": max(1, _env_int("PREMIUM_PRICE_STARS", 50)),
            "days": 30,
            "freezes": 2,
        },
        "streak_freeze": {
            "code": "streak_freeze",
            "title": "❄️ Protector de Racha (x1)",
            "description": "Salva tu racha automáticamente si un día olvidas practicar.",
            "label": "Protector de racha",
            "stars": max(1, _env_int("FREEZE_PRICE_STARS", 15)),
            "days": 0,
            "freezes": 1,
        },
        "support_tip": {
            "code": "support_tip",
            "title": "☕ Apoyar EspañolDiarioBot",
            "description": "Aporte voluntario para mantener el servidor activo y añadir nuevos ejercicios.",
            "label": "Apoyo al proyecto",
            "stars": max(1, _env_int("DONATE_PRICE_STARS", 25)),
            "days": 0,
            "freezes": 0,
        },
    }


class PremiumService:
    @staticmethod
    def get_premium_status(user_id: int) -> Dict[str, Any]:
        """Devuelve si el usuario tiene Premium activo, fecha de expiración y protectores."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                """
                SELECT premium_until, COALESCE(streak_freezes, 0)
                FROM users
                WHERE user_id = %s
                """,
                (user_id,),
            )
            row = cursor.fetchone()

        if not row:
            return {"is_premium": False, "premium_until": None, "streak_freezes": 0}

        premium_until, freezes = row[0], int(row[1] or 0)
        is_premium = bool(premium_until and premium_until > datetime.now())
        return {
            "is_premium": is_premium,
            "premium_until": premium_until,
            "streak_freezes": freezes,
        }

    @staticmethod
    def count_exercises_today(user_id: int) -> int:
        """Cuenta cuántos ejercicios practicó el usuario en su día local."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM user_ejercicios ue
                JOIN users u ON u.user_id = ue.user_id
                WHERE ue.user_id = %s
                  AND (ue.completed_at + make_interval(hours => COALESCE(u.timezone_offset, 0)))::date
                      = (CURRENT_TIMESTAMP + make_interval(hours => COALESCE(u.timezone_offset, 0)))::date
                """,
                (user_id,),
            )
            row = cursor.fetchone()
            return int(row[0] or 0) if row else 0

    @staticmethod
    def can_practice_today(user_id: int) -> Tuple[bool, int, int, bool]:
        """Evalúa si el usuario puede hacer otro ejercicio hoy.

        Retorna (allowed, used_today, daily_limit, is_premium).
        """
        status = PremiumService.get_premium_status(user_id)
        limit = get_free_daily_limit()
        if status["is_premium"] or limit == 0:
            return True, 0, limit, status["is_premium"]

        used_today = PremiumService.count_exercises_today(user_id)
        return used_today < limit, used_today, limit, False

    @staticmethod
    def record_and_apply_payment(
        user_id: int,
        product_code: str,
        stars_amount: int,
        telegram_charge_id: str,
    ) -> Dict[str, Any]:
        """Registra un pago de Telegram Stars de forma idempotente y aplica el beneficio."""
        products = get_products()
        product = products.get(product_code)
        if not product:
            raise ValueError(f"Producto desconocido: {product_code}")

        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO payments (user_id, product_code, stars_amount, telegram_charge_id)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (telegram_charge_id) DO NOTHING
                RETURNING id
                """,
                (user_id, product_code, stars_amount, telegram_charge_id),
            )
            inserted = cursor.fetchone()
            if not inserted:
                status = PremiumService.get_premium_status(user_id)
                return {"applied": False, "product_code": product_code, **status}

            days = product["days"]
            freezes = product["freezes"]

            if days > 0:
                cursor.execute(
                    """
                    UPDATE users
                    SET premium_until = GREATEST(COALESCE(premium_until, CURRENT_TIMESTAMP), CURRENT_TIMESTAMP)
                                        + make_interval(days => %s),
                        streak_freezes = COALESCE(streak_freezes, 0) + %s,
                        last_seen = CURRENT_TIMESTAMP
                    WHERE user_id = %s
                    RETURNING premium_until, COALESCE(streak_freezes, 0)
                    """,
                    (days, freezes, user_id),
                )
            elif freezes > 0:
                cursor.execute(
                    """
                    UPDATE users
                    SET streak_freezes = COALESCE(streak_freezes, 0) + %s,
                        last_seen = CURRENT_TIMESTAMP
                    WHERE user_id = %s
                    RETURNING premium_until, COALESCE(streak_freezes, 0)
                    """,
                    (freezes, user_id),
                )
            else:
                cursor.execute(
                    """
                    SELECT premium_until, COALESCE(streak_freezes, 0)
                    FROM users
                    WHERE user_id = %s
                    """,
                    (user_id,),
                )

            row = cursor.fetchone()
            premium_until = row[0] if row else None
            total_freezes = int(row[1] or 0) if row else 0

        logger.info(
            "Pago Stars aplicado: user_id=%s product=%s stars=%s charge_id=%s",
            user_id,
            product_code,
            stars_amount,
            telegram_charge_id,
        )
        return {
            "applied": True,
            "product_code": product_code,
            "is_premium": bool(premium_until and premium_until > datetime.now()),
            "premium_until": premium_until,
            "streak_freezes": total_freezes,
        }

    @staticmethod
    def get_revenue_summary() -> Dict[str, int]:
        """Resumen de ingresos en Stars y suscriptores activos para el panel admin."""
        with DatabaseService.get_cursor() as cursor:
            cursor.execute(
                """
                SELECT COALESCE(SUM(stars_amount), 0), COUNT(*)
                FROM payments
                """
            )
            pay_row = cursor.fetchone()
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM users
                WHERE premium_until IS NOT NULL AND premium_until > CURRENT_TIMESTAMP
                """
            )
            active_row = cursor.fetchone()

        return {
            "total_stars": int(pay_row[0] or 0) if pay_row else 0,
            "total_payments": int(pay_row[1] or 0) if pay_row else 0,
            "active_premium_users": int(active_row[0] or 0) if active_row else 0,
        }
