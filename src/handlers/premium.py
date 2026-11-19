import asyncio
import html
import logging
import os

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.services.premium_service import (
    PremiumService,
    get_free_daily_limit,
    get_products,
)

logger = logging.getLogger(__name__)
router = Router(name="premium")


def _premium_keyboard():
    products = get_products()
    builder = InlineKeyboardBuilder()
    p30 = products["premium_30d"]
    frz = products["streak_freeze"]
    tip = products["support_tip"]

    builder.button(
        text=f"🌟 Premium 30 días — {p30['stars']} ⭐",
        callback_data="premium:buy:premium_30d",
    )
    builder.button(
        text=f"❄️ Protector de racha — {frz['stars']} ⭐",
        callback_data="premium:buy:streak_freeze",
    )
    builder.button(
        text=f"☕ Apoyar el proyecto — {tip['stars']} ⭐",
        callback_data="premium:buy:support_tip",
    )
    builder.adjust(1)
    return builder.as_markup()


def _format_premium_menu(status: dict, used_today: int) -> str:
    limit = get_free_daily_limit()
    if status["is_premium"] and status["premium_until"]:
        plan_line = f"🌟 <b>Premium activo</b> (hasta {status['premium_until'].strftime('%Y-%m-%d')})"
    else:
        limit_info = f" ({used_today}/{limit} ejercicios hoy)" if limit > 0 else ""
        plan_line = f"🆓 <b>Plan Gratuito</b>{limit_info}"

    freezes = status.get("streak_freezes", 0)
    limit_text = (
        f"Sin límite diario de ejercicios (en el plan gratis tienes {limit}/día)"
        if limit > 0
        else "Práctica prioritaria y acceso anticipado a nuevas funciones"
    )
    return (
        "🌟 <b>EspañolDiario Premium</b>\n\n"
        f"Tu estado: {plan_line}\n"
        f"❄️ Protectores de racha: <b>{freezes}</b>\n\n"
        "<b>¿Qué incluye Premium (30 días)?</b>\n"
        f"• ✅ {limit_text}\n"
        "• ❄️ 2 protectores de racha incluidos\n"
        "• 🌟 Insignia Premium en tu /progreso\n"
        "• ❤️ Mantienes el bot activo y libre de anuncios\n\n"
        "<i>Los pagos se procesan de forma segura dentro de Telegram con Telegram Stars ⭐.</i>"
    )


async def _send_premium_menu(target_message: Message, user_id: int) -> None:
    status = await asyncio.to_thread(PremiumService.get_premium_status, user_id)
    used_today = 0
    if not status["is_premium"]:
        used_today = await asyncio.to_thread(PremiumService.count_exercises_today, user_id)
    await target_message.answer(
        _format_premium_menu(status, used_today),
        parse_mode="HTML",
        reply_markup=_premium_keyboard(),
    )


@router.message(Command("premium"))
@router.message(F.text == "🌟 Premium")
async def cmd_premium(message: Message, state: FSMContext):
    await state.clear()
    await _send_premium_menu(message, message.from_user.id)


@router.callback_query(F.data == "premium:open")
async def cb_premium_open(callback: CallbackQuery):
    await _send_premium_menu(callback.message, callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("premium:buy:"))
async def cb_premium_buy(callback: CallbackQuery):
    product_code = callback.data.split(":")[2]
    product = get_products().get(product_code)
    if not product:
        await callback.answer("❌ Producto no disponible.", show_alert=True)
        return

    payload = f"stars:{product_code}:{callback.from_user.id}"
    await callback.message.answer_invoice(
        title=product["title"],
        description=product["description"],
        payload=payload,
        provider_token="",  # Vacío para Telegram Stars (XTR)
        currency="XTR",
        prices=[LabeledPrice(label=product["label"], amount=product["stars"])],
    )
    await callback.answer()


@router.pre_checkout_query()
async def process_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    payload = pre_checkout_query.invoice_payload or ""
    parts = payload.split(":")
    if len(parts) != 3 or parts[0] != "stars" or parts[1] not in get_products():
        await pre_checkout_query.answer(
            ok=False,
            error_message="El producto seleccionado ya no está disponible.",
        )
        return
    await pre_checkout_query.answer(ok=True)


@router.message(F.successful_payment)
async def process_successful_payment(message: Message, bot: Bot | None = None):
    payment = message.successful_payment
    payload = payment.invoice_payload or ""
    parts = payload.split(":")
    if len(parts) != 3 or parts[0] != "stars":
        logger.warning("Payload de pago inesperado: %s", payload)
        return

    product_code = parts[1]
    user_id = message.from_user.id
    stars_amount = int(payment.total_amount)
    charge_id = payment.telegram_payment_charge_id

    result = await asyncio.to_thread(
        PremiumService.record_and_apply_payment,
        user_id,
        product_code,
        stars_amount,
        charge_id,
    )

    if product_code == "premium_30d" and result.get("premium_until"):
        until_str = result["premium_until"].strftime("%Y-%m-%d")
        thank_text = (
            "🎉 <b>¡Gracias por activar EspañolDiario Premium!</b>\n\n"
            f"🌟 Tu suscripción está activa hasta el <b>{until_str}</b>.\n"
            f"❄️ Protectores de racha disponibles: <b>{result.get('streak_freezes', 0)}</b>.\n\n"
            "¡Disfruta práctica ilimitada con /ejercicio!"
        )
    elif product_code == "streak_freeze":
        thank_text = (
            "❄️ <b>¡Protector de racha añadido!</b>\n\n"
            f"Ahora tienes <b>{result.get('streak_freezes', 0)}</b> protector(es) disponibles."
        )
    else:
        thank_text = (
            "☕ <b>¡Muchas gracias por apoyar EspañolDiarioBot!</b>\n\n"
            "Tu aporte ayuda a mantener el bot en línea y seguir creando ejercicios gratis."
        )

    await message.answer(thank_text, parse_mode="HTML")

    # Notificar al administrador si está configurado
    admin_id_raw = os.getenv("ADMIN_USER_ID")
    active_bot = bot or getattr(message, "bot", None)
    if admin_id_raw and admin_id_raw.isdigit() and active_bot:
        try:
            user_name = html.escape(message.from_user.first_name or str(user_id))
            await active_bot.send_message(
                int(admin_id_raw),
                f"⭐ <b>Nuevo pago recibido</b>\n"
                f"Usuario: {user_name} (ID <code>{user_id}</code>)\n"
                f"Producto: <code>{product_code}</code>\n"
                f"Importe: <b>{stars_amount} Stars</b>",
                parse_mode="HTML",
            )
        except Exception:
            logger.debug("No se pudo notificar pago al admin", exc_info=True)
