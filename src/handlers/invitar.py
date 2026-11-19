import asyncio
import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from src.services.learning_service import LearningService

logger = logging.getLogger(__name__)
router = Router(name="invitar")


@router.message(Command("invitar"))
@router.message(F.text == "👥 Invitar Amigos")
async def cmd_invitar(message: Message, state: FSMContext, bot: Bot):
    await state.clear()
    user_id = message.from_user.id
    bot_info = await bot.get_me()
    referrals = await asyncio.to_thread(LearningService.get_referral_count, user_id)

    invite_link = f"https://t.me/{bot_info.username}?start=ref_{user_id}"
    await message.answer(
        "👥 <b>Invita a tus amigos a practicar español</b>\n\n"
        f"🔗 Tu enlace personal:\n{invite_link}\n\n"
        f"🤝 Amigos invitados hasta ahora: <b>{referrals}</b>\n"
        "<i>También puedes retarlos directamente con ⚔️ Duelo con Amigo.</i>",
        parse_mode="HTML",
    )
