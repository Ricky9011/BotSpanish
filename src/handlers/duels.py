import asyncio
import html
import json
import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.services.duel_service import DuelService
from src.services.learning_service import LearningService

logger = logging.getLogger(__name__)
router = Router(name="duels")

DUEL_QUESTIONS = 5


class DuelStates(StatesGroup):
    playing = State()
    waiting_code = State()


def _parse_options(raw_options) -> list[str]:
    if isinstance(raw_options, list):
        return [str(o) for o in raw_options]
    if isinstance(raw_options, str):
        try:
            parsed = json.loads(raw_options)
            if isinstance(parsed, list):
                return [str(o) for o in parsed]
        except json.JSONDecodeError:
            pass
        return [o.strip() for o in raw_options.split(",")]
    return []


def _duel_home_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="🌱 Duelo Principiante", callback_data="duel:new:principiante")
    builder.button(text="🌿 Duelo Intermedio", callback_data="duel:new:intermedio")
    builder.button(text="🌳 Duelo Avanzado", callback_data="duel:new:avanzado")
    builder.button(text="🔑 Unirme con código", callback_data="duel:join_prompt")
    builder.button(text="📜 Mis duelos recientes", callback_data="duel:history")
    builder.adjust(1, 1, 1, 2)
    return builder.as_markup()


async def _send_duel_question(target_message: Message, state: FSMContext, edit: bool = False):
    data = await state.get_data()
    exercises = data["exercises"]
    idx = data["index"]
    total = len(exercises)
    ex = exercises[idx]
    options = _parse_options(ex["opciones"])

    builder = InlineKeyboardBuilder()
    for opt_idx, opt_text in enumerate(options):
        builder.button(text=opt_text[:60], callback_data=f"duel:ans:{opt_idx}")
    builder.button(text="❌ Abandonar duelo", callback_data="duel:cancel")
    builder.adjust(1)

    text = (
        f"⚔️ <b>Duelo ({idx + 1}/{total})</b> — <i>{html.escape(ex['categoria'])}</i>\n\n"
        f"{html.escape(ex['pregunta'])}"
    )

    if edit:
        try:
            await target_message.edit_text(text, parse_mode="HTML", reply_markup=builder.as_markup())
            return
        except Exception:
            pass
    await target_message.answer(text, parse_mode="HTML", reply_markup=builder.as_markup())


async def start_duel_by_code(message: Message, state: FSMContext, code: str):
    """Permite unirse a un duelo desde deep-link /start duel_<CODE> o escribiendo el código."""
    user_id = message.from_user.id
    duel = await asyncio.to_thread(DuelService.get_duel_by_code, code)
    if not duel:
        await message.answer("❌ No se encontró ningún duelo con ese código.")
        return
    if duel["status"] == "completed":
        await message.answer(
            f"ℹ️ El duelo <code>{html.escape(duel['code'])}</code> ya finalizó "
            f"({duel['creator_score']} vs {duel['opponent_score']}).",
            parse_mode="HTML",
        )
        return
    if duel["creator_id"] == user_id:
        await message.answer(
            f"⚠️ Tú creaste el duelo <code>{html.escape(duel['code'])}</code>. "
            "Compártelo con un amigo para que compita contigo.",
            parse_mode="HTML",
        )
        return
    if duel["creator_score"] is None:
        await message.answer("⏳ El creador aún está terminando su ronda. Inténtalo en un minuto.")
        return

    exercises = await asyncio.to_thread(LearningService.get_exercises_by_ids, duel["exercise_ids"])
    if not exercises:
        await message.answer("❌ No se pudieron cargar las preguntas del duelo.")
        return

    await state.set_state(DuelStates.playing)
    await state.update_data(
        duel_id=duel["id"],
        duel_code=duel["code"],
        role="opponent",
        creator_id=duel["creator_id"],
        exercises=[ex.to_dict() for ex in exercises],
        index=0,
        score=0,
    )
    await message.answer(
        f"⚔️ <b>¡Aceptaste el duelo <code>{html.escape(duel['code'])}</code>!</b>\n"
        f"Nivel: <b>{html.escape(duel['nivel'].capitalize())}</b> · {len(exercises)} preguntas.\n"
        "¡Responde lo mejor que puedas!",
        parse_mode="HTML",
    )
    await _send_duel_question(message, state, edit=False)


@router.message(Command("duelo"))
@router.message(F.text == "⚔️ Duelo con Amigo")
async def cmd_duel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "⚔️ <b>Duelos 1v1 con Amigos</b>\n\n"
        "Crea un reto de <b>5 preguntas</b>, juega tu ronda y comparte el enlace con un amigo.\n"
        "Tu amigo responderá exactamente las mismas preguntas y ambos verán quién ganó (+5 pts al ganador).",
        parse_mode="HTML",
        reply_markup=_duel_home_keyboard(),
    )


@router.callback_query(F.data.startswith("duel:new:"))
async def cb_new_duel(callback: CallbackQuery, state: FSMContext):
    nivel = callback.data.split(":")[2]
    user_id = callback.from_user.id

    duel = await asyncio.to_thread(DuelService.create_duel, user_id, nivel, DUEL_QUESTIONS)
    if not duel:
        await callback.answer("❌ No hay suficientes ejercicios disponibles.", show_alert=True)
        return

    exercises = await asyncio.to_thread(LearningService.get_exercises_by_ids, duel["exercise_ids"])
    await state.set_state(DuelStates.playing)
    await state.update_data(
        duel_id=duel["id"],
        duel_code=duel["code"],
        role="creator",
        creator_id=user_id,
        exercises=[ex.to_dict() for ex in exercises],
        index=0,
        score=0,
    )
    await callback.answer("¡Duelo creado!")
    await _send_duel_question(callback.message, state, edit=True)


@router.callback_query(F.data == "duel:join_prompt")
async def cb_join_prompt(callback: CallbackQuery, state: FSMContext):
    await state.set_state(DuelStates.waiting_code)
    await callback.message.answer(
        "🔑 Escribe el <b>código del duelo</b> que te compartió tu amigo (o /cancelar):",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(Command("cancelar"), DuelStates.waiting_code)
async def cancel_duel_code(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("✅ Cancelado.")


@router.message(DuelStates.waiting_code)
async def process_duel_code(message: Message, state: FSMContext):
    code = (message.text or "").strip()
    await state.clear()
    await start_duel_by_code(message, state, code)


@router.callback_query(F.data == "duel:history")
async def cb_duel_history(callback: CallbackQuery):
    duels = await asyncio.to_thread(DuelService.list_user_duels, callback.from_user.id, 6)
    if not duels:
        await callback.answer("Aún no has jugado ningún duelo.", show_alert=True)
        return

    lines = ["📜 <b>Tus últimos duelos</b>", ""]
    for d in duels:
        if d["status"] == "waiting":
            lines.append(
                f"⏳ <code>{d['code']}</code> ({d['nivel']}) — Tu puntaje: {d['creator_score']}/{d['total']} (esperando rival)"
            )
        else:
            lines.append(
                f"🏁 <code>{d['code']}</code> ({d['nivel']}) — Marcador: <b>{d['creator_score']}</b> vs <b>{d['opponent_score']}</b> (de {d['total']})"
            )
    await callback.message.answer("\n".join(lines), parse_mode="HTML")
    await callback.answer()


@router.callback_query(F.data == "duel:cancel")
async def cb_duel_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Has abandonado el duelo.")
    await callback.answer()


@router.callback_query(F.data.startswith("duel:ans:"), DuelStates.playing)
async def cb_duel_answer(callback: CallbackQuery, state: FSMContext, bot: Bot):
    selected = int(callback.data.split(":")[2])
    data = await state.get_data()
    exercises = data["exercises"]
    idx = data["index"]
    score = data["score"]
    ex = exercises[idx]

    is_correct = selected == ex["respuesta_correcta"]
    if is_correct:
        score += 1
        await callback.answer("✅ ¡Correcto!")
    else:
        await callback.answer("❌ Incorrecto")

    next_idx = idx + 1
    if next_idx < len(exercises):
        await state.update_data(index=next_idx, score=score)
        await _send_duel_question(callback.message, state, edit=True)
        return

    # Fin del duelo
    duel_id = data["duel_id"]
    duel_code = data["duel_code"]
    role = data["role"]
    total = len(exercises)
    await state.clear()

    if role == "creator":
        await asyncio.to_thread(DuelService.record_creator_score, duel_id, score)
        bot_info = await bot.get_me()
        share_link = f"https://t.me/{bot_info.username}?start=duel_{duel_code}"
        await callback.message.edit_text(
            f"🏁 <b>¡Ronda completada!</b>\n\n"
            f"Tu puntuación: <b>{score}/{total}</b>\n\n"
            f"🔗 <b>Comparte este enlace con tu amigo para retarlo:</b>\n"
            f"{share_link}\n\n"
            f"🔑 O dale el código: <code>{duel_code}</code>\n"
            "<i>Te avisaremos automáticamente cuando termine su ronda.</i>",
            parse_mode="HTML",
        )
    else:
        result = await asyncio.to_thread(
            DuelService.complete_duel, duel_id, callback.from_user.id, score
        )
        if not result:
            await callback.message.edit_text("ℹ️ Este duelo ya había sido completado por otra persona.")
            return

        c_score = result["creator_score"]
        o_score = result["opponent_score"]
        if result["winner"] == "opponent":
            opp_msg = "🏆 <b>¡Ganaste el duelo!</b> (+5 pts)"
            cre_msg = "😅 <b>Tu amigo ganó el duelo</b> (+1 pt por participar)"
        elif result["winner"] == "creator":
            opp_msg = "😅 <b>Ganó tu amigo esta vez</b> (+1 pt por participar)"
            cre_msg = "🏆 <b>¡Ganaste el duelo!</b> (+5 pts)"
        else:
            opp_msg = "🤝 <b>¡Empate!</b> (+2 pts cada uno)"
            cre_msg = "🤝 <b>¡Empate!</b> (+2 pts cada uno)"

        await callback.message.edit_text(
            f"⚔️ <b>Resultado del Duelo <code>{duel_code}</code></b>\n\n"
            f"• Tu puntuación: <b>{o_score}/{total}</b>\n"
            f"• Puntuación de tu amigo: <b>{c_score}/{total}</b>\n\n"
            f"{opp_msg}",
            parse_mode="HTML",
        )

        # Notificar al creador
        opp_name = html.escape(callback.from_user.first_name or callback.from_user.username or "Tu amigo")
        try:
            await bot.send_message(
                result["creator_id"],
                f"⚔️ <b>¡{opp_name} completó tu duelo <code>{duel_code}</code>!</b>\n\n"
                f"• Tu puntuación: <b>{c_score}/{total}</b>\n"
                f"• Puntuación de {opp_name}: <b>{o_score}/{total}</b>\n\n"
                f"{cre_msg}",
                parse_mode="HTML",
            )
        except Exception:
            logger.debug("No se pudo notificar resultado de duelo al creador %s", result["creator_id"])
