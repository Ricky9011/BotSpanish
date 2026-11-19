import asyncio
import html
import json
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.services.classroom_service import ClassroomService
from src.services.learning_service import LearningService

logger = logging.getLogger(__name__)
router = Router(name="classroom")


class ClassroomStates(StatesGroup):
    waiting_class_name = State()
    waiting_join_code = State()
    waiting_hw_title = State()
    playing_hw = State()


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


def _classroom_home_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="👩‍🏫 Mis Aulas (Profesor)", callback_data="cls:teacher_list")
    builder.button(text="➕ Crear Nueva Aula", callback_data="cls:create")
    builder.button(text="🎒 Mis Tareas (Estudiante)", callback_data="cls:student_hw")
    builder.button(text="🔑 Unirme a un Aula", callback_data="cls:join_prompt")
    builder.adjust(1)
    return builder.as_markup()


async def join_classroom_by_code_flow(message: Message, code: str):
    """Une un estudiante a un aula (desde deep-link /start class_<CODE> o texto)."""
    status, classroom = await asyncio.to_thread(
        ClassroomService.join_classroom_by_code, message.from_user.id, code
    )
    if status == "not_found":
        await message.answer("❌ No se encontró ningún aula con ese código.")
    elif status == "is_teacher":
        await message.answer(
            f"ℹ️ Eres el profesor del aula <b>{html.escape(classroom['name'])}</b>.",
            parse_mode="HTML",
        )
    elif status == "already_member":
        await message.answer(
            f"ℹ️ Ya perteneces al aula <b>{html.escape(classroom['name'])}</b>. "
            "Revisa tus tareas con /aula.",
            parse_mode="HTML",
        )
    else:
        await message.answer(
            f"✅ ¡Te has unido al aula <b>{html.escape(classroom['name'])}</b>!\n"
            "Cuando tu profesor asigne una tarea recibirás un aviso aquí. "
            "También puedes ver tus tareas en /aula.",
            parse_mode="HTML",
        )


@router.message(Command("aula", "profesor", "tareas"))
@router.message(F.text == "👩‍🏫 Aulas y Tareas")
async def cmd_classroom_home(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "👩‍🏫 <b>Aulas Virtuales y Tareas</b>\n\n"
        "• <b>Profesores:</b> crea un aula, comparte el código con tus estudiantes, asigna tareas y revisa el progreso de cada alumno.\n"
        "• <b>Estudiantes:</b> únete a un aula con código y completa tus tareas directamente aquí.",
        parse_mode="HTML",
        reply_markup=_classroom_home_keyboard(),
    )


@router.callback_query(F.data == "cls:home")
async def cb_cls_home(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "👩‍🏫 <b>Aulas Virtuales y Tareas</b>\n\nElige una opción:",
        parse_mode="HTML",
        reply_markup=_classroom_home_keyboard(),
    )
    await callback.answer()


# =========================
# CREAR AULA (PROFESOR)
# =========================

@router.callback_query(F.data == "cls:create")
async def cb_create_classroom(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ClassroomStates.waiting_class_name)
    await callback.message.answer(
        "🏫 Escribe el <b>nombre de tu nueva aula</b> (ej. <i>Español A2 - Grupo Martes</i>).\n"
        "Envía /cancelar para abortar.",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(Command("cancelar"), ClassroomStates.waiting_class_name)
@router.message(Command("cancelar"), ClassroomStates.waiting_join_code)
@router.message(Command("cancelar"), ClassroomStates.waiting_hw_title)
async def cancel_classroom_flow(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("✅ Operación cancelada.")


@router.message(ClassroomStates.waiting_class_name)
async def process_classroom_name(message: Message, state: FSMContext, bot: Bot):
    name = (message.text or "").strip()
    if len(name) < 2:
        await message.answer("⚠️ Escribe un nombre válido (al menos 2 caracteres).")
        return

    await state.clear()
    classroom = await asyncio.to_thread(ClassroomService.create_classroom, message.from_user.id, name)
    bot_info = await bot.get_me()
    invite_link = f"https://t.me/{bot_info.username}?start=class_{classroom['code']}"

    builder = InlineKeyboardBuilder()
    builder.button(text="📝 Crear primera tarea", callback_data=f"cls:new_hw:{classroom['id']}")
    builder.button(text="👩‍🏫 Ver mis aulas", callback_data="cls:teacher_list")
    builder.adjust(1)

    await message.answer(
        f"✅ <b>¡Aula creada!</b>\n\n"
        f"🏫 Nombre: <b>{html.escape(classroom['name'])}</b>\n"
        f"🔑 Código: <code>{classroom['code']}</code>\n"
        f"🔗 Enlace para estudiantes:\n{invite_link}",
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


# =========================
# LISTAR AULAS DEL PROFESOR
# =========================

@router.callback_query(F.data == "cls:teacher_list")
async def cb_teacher_list(callback: CallbackQuery):
    classrooms = await asyncio.to_thread(ClassroomService.get_teacher_classrooms, callback.from_user.id)
    builder = InlineKeyboardBuilder()

    if not classrooms:
        builder.button(text="➕ Crear mi primera aula", callback_data="cls:create")
        builder.button(text="⬅️ Volver", callback_data="cls:home")
        builder.adjust(1)
        await callback.message.edit_text(
            "👩‍🏫 Aún no has creado ningún aula.",
            reply_markup=builder.as_markup(),
        )
        await callback.answer()
        return

    lines = ["👩‍🏫 <b>Tus Aulas (Profesor)</b>", ""]
    for c in classrooms:
        lines.append(
            f"🏫 <b>{html.escape(c['name'])}</b> · Código: <code>{c['code']}</code>\n"
            f"   👥 {c['students_count']} alumnos · 📝 {c['assignments_count']} tareas"
        )
        builder.button(text=f"🏫 {c['name'][:25]}", callback_data=f"cls:detail:{c['id']}")

    builder.button(text="➕ Nueva Aula", callback_data="cls:create")
    builder.button(text="⬅️ Volver", callback_data="cls:home")
    builder.adjust(1)

    await callback.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=builder.as_markup())
    await callback.answer()


@router.callback_query(F.data.startswith("cls:detail:"))
async def cb_classroom_detail(callback: CallbackQuery, bot: Bot):
    classroom_id = int(callback.data.split(":")[2])
    classroom = await asyncio.to_thread(ClassroomService.get_classroom, classroom_id)
    if not classroom or classroom["teacher_id"] != callback.from_user.id:
        await callback.answer("❌ Aula no encontrada.", show_alert=True)
        return

    assignments = await asyncio.to_thread(ClassroomService.get_classroom_assignments, classroom_id)
    bot_info = await bot.get_me()
    invite_link = f"https://t.me/{bot_info.username}?start=class_{classroom['code']}"

    lines = [
        f"🏫 <b>{html.escape(classroom['name'])}</b>",
        f"🔑 Código: <code>{classroom['code']}</code>",
        f"🔗 {invite_link}",
        "",
        "📝 <b>Tareas asignadas:</b>",
    ]

    builder = InlineKeyboardBuilder()
    builder.button(text="➕ Asignar Nueva Tarea", callback_data=f"cls:new_hw:{classroom_id}")

    if not assignments:
        lines.append("<i>Aún no hay tareas creadas en esta aula.</i>")
    else:
        for a in assignments:
            lines.append(
                f"• <b>{html.escape(a['title'])}</b> ({a['nivel']}, {a['num_questions']} preg.) — "
                f"✅ {a['completed_students']}/{a['total_students']} entregas"
            )
            builder.button(text=f"📊 Progreso: {a['title'][:22]}", callback_data=f"cls:hw_report:{a['id']}")

    builder.button(text="⬅️ Mis Aulas", callback_data="cls:teacher_list")
    builder.adjust(1)

    await callback.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=builder.as_markup())
    await callback.answer()


# =========================
# CREAR TAREA (PROFESOR)
# =========================

@router.callback_query(F.data.startswith("cls:new_hw:"))
async def cb_new_hw(callback: CallbackQuery, state: FSMContext):
    classroom_id = int(callback.data.split(":")[2])
    await state.set_state(ClassroomStates.waiting_hw_title)
    await state.update_data(classroom_id=classroom_id)
    await callback.message.answer(
        "📝 Escribe el <b>título de la tarea</b> (ej. <i>Repaso de verbos semana 1</i>).\n"
        "Envía /cancelar para abortar.",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(ClassroomStates.waiting_hw_title)
async def process_hw_title(message: Message, state: FSMContext):
    title = (message.text or "").strip()
    if len(title) < 2:
        await message.answer("⚠️ Escribe un título válido.")
        return

    data = await state.get_data()
    classroom_id = data["classroom_id"]
    await state.update_data(hw_title=title)

    builder = InlineKeyboardBuilder()
    for nivel, emoji in [("principiante", "🌱"), ("intermedio", "🌿"), ("avanzado", "🌳")]:
        builder.button(
            text=f"{emoji} {nivel.capitalize()} (5 preg.)",
            callback_data=f"cls:hw_create:{classroom_id}:{nivel}:5",
        )
        builder.button(
            text=f"{emoji} {nivel.capitalize()} (10 preg.)",
            callback_data=f"cls:hw_create:{classroom_id}:{nivel}:10",
        )
    builder.adjust(2)

    await message.answer(
        f"📚 Tarea: <b>{html.escape(title)}</b>\n\nElige el nivel y cantidad de ejercicios:",
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )


@router.callback_query(F.data.startswith("cls:hw_create:"))
async def cb_hw_create(callback: CallbackQuery, state: FSMContext, bot: Bot):
    parts = callback.data.split(":")
    classroom_id = int(parts[2])
    nivel = parts[3]
    num_q = int(parts[4])

    data = await state.get_data()
    title = data.get("hw_title", f"Tarea {nivel.capitalize()}")
    await state.clear()

    assignment, student_ids = await asyncio.to_thread(
        ClassroomService.create_assignment, classroom_id, title, nivel, num_q
    )
    if not assignment:
        await callback.answer("❌ No hay ejercicios disponibles para crear la tarea.", show_alert=True)
        return

    # Notificar a los alumnos del aula
    notified = 0
    student_kb = InlineKeyboardBuilder()
    student_kb.button(text="📝 Hacer tarea ahora", callback_data=f"cls:do_hw:{assignment['id']}")
    for sid in student_ids:
        try:
            await bot.send_message(
                sid,
                f"📚 <b>¡Nueva tarea asignada!</b>\n\n"
                f"📝 <b>{html.escape(assignment['title'])}</b>\n"
                f"🎯 Nivel: {nivel.capitalize()} · {len(assignment['exercise_ids'])} preguntas",
                parse_mode="HTML",
                reply_markup=student_kb.as_markup(),
            )
            notified += 1
        except TelegramAPIError:
            pass
        await asyncio.sleep(0.03)

    builder = InlineKeyboardBuilder()
    builder.button(text="📊 Ver progreso de esta tarea", callback_data=f"cls:hw_report:{assignment['id']}")
    builder.button(text="⬅️ Volver al aula", callback_data=f"cls:detail:{classroom_id}")
    builder.adjust(1)

    await callback.message.edit_text(
        f"✅ <b>¡Tarea creada y publicada!</b>\n\n"
        f"📝 {html.escape(assignment['title'])}\n"
        f"🎯 Nivel: {nivel.capitalize()} · {len(assignment['exercise_ids'])} preguntas\n"
        f"📣 Estudiantes notificados: <b>{notified}/{len(student_ids)}</b>",
        parse_mode="HTML",
        reply_markup=builder.as_markup(),
    )
    await callback.answer()


# =========================
# REPORTE DE PROGRESO (PROFESOR)
# =========================

@router.callback_query(F.data.startswith("cls:hw_report:"))
async def cb_hw_report(callback: CallbackQuery):
    assignment_id = int(callback.data.split(":")[2])
    report = await asyncio.to_thread(ClassroomService.get_assignment_report, assignment_id)
    if not report:
        await callback.answer("❌ Tarea no encontrada.", show_alert=True)
        return

    assignment = report["assignment"]
    students = report["students"]
    completed_total = sum(1 for s in students if s["completed"])

    lines = [
        f"📊 <b>Progreso: {html.escape(assignment['title'])}</b>",
        f"🏫 Aula: {html.escape(assignment['classroom_name'])} | Entregas: <b>{completed_total}/{len(students)}</b>",
        "",
    ]
    if not students:
        lines.append("<i>Aún no hay estudiantes inscritos en esta aula.</i>")
    else:
        for s in students:
            name = html.escape(s["first_name"] or (f"@{s['username']}" if s["username"] else f"ID {s['user_id']}"))
            if s["completed"]:
                lines.append(
                    f"✅ {name} — <b>{s['correct_count']}/{s['total_count']}</b> ({s['score_pct']}%)"
                )
            else:
                lines.append(f"⏳ {name} — <i>Pendiente</i>")

    builder = InlineKeyboardBuilder()
    builder.button(text="🔄 Actualizar", callback_data=f"cls:hw_report:{assignment_id}")
    builder.button(text="⬅️ Volver al aula", callback_data=f"cls:detail:{assignment['classroom_id']}")
    builder.adjust(2)

    await callback.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=builder.as_markup())
    await callback.answer()


# =========================
# VISTA ESTUDIANTE: UNIRSE Y COMPLETAR TAREAS
# =========================

@router.callback_query(F.data == "cls:join_prompt")
async def cb_join_classroom_prompt(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ClassroomStates.waiting_join_code)
    await callback.message.answer(
        "🔑 Escribe el <b>código del aula</b> que te dio tu profesor (o /cancelar):",
        parse_mode="HTML",
    )
    await callback.answer()


@router.message(ClassroomStates.waiting_join_code)
async def process_join_code(message: Message, state: FSMContext):
    code = (message.text or "").strip()
    await state.clear()
    await join_classroom_by_code_flow(message, code)


@router.callback_query(F.data == "cls:student_hw")
async def cb_student_hw(callback: CallbackQuery):
    assignments = await asyncio.to_thread(
        ClassroomService.get_student_assignments, callback.from_user.id
    )
    builder = InlineKeyboardBuilder()
    if not assignments:
        builder.button(text="🔑 Unirme a un aula", callback_data="cls:join_prompt")
        builder.button(text="⬅️ Volver", callback_data="cls:home")
        builder.adjust(1)
        await callback.message.edit_text(
            "🎒 No tienes tareas todavía. Únete a un aula con el código de tu profesor.",
            reply_markup=builder.as_markup(),
        )
        await callback.answer()
        return

    lines = ["🎒 <b>Tus Tareas</b>", ""]
    for a in assignments:
        if a["completed"]:
            lines.append(
                f"✅ <b>{html.escape(a['title'])}</b> ({html.escape(a['classroom_name'])}) — "
                f"Nota: <b>{a['correct_count']}/{a['total_questions']}</b>"
            )
        else:
            lines.append(
                f"⏳ <b>{html.escape(a['title'])}</b> ({html.escape(a['classroom_name'])}) — "
                f"{a['total_questions']} preguntas"
            )
            builder.button(text=f"📝 Hacer: {a['title'][:24]}", callback_data=f"cls:do_hw:{a['id']}")

    builder.button(text="⬅️ Volver", callback_data="cls:home")
    builder.adjust(1)
    await callback.message.edit_text("\n".join(lines), parse_mode="HTML", reply_markup=builder.as_markup())
    await callback.answer()


async def _send_hw_question(target_message: Message, state: FSMContext, edit: bool = True):
    data = await state.get_data()
    exercises = data["exercises"]
    idx = data["index"]
    ex = exercises[idx]
    options = _parse_options(ex["opciones"])

    builder = InlineKeyboardBuilder()
    for opt_idx, opt_text in enumerate(options):
        builder.button(text=opt_text[:60], callback_data=f"cls:hw_ans:{opt_idx}")
    builder.button(text="❌ Salir de la tarea", callback_data="cls:hw_cancel")
    builder.adjust(1)

    text = (
        f"📝 <b>{html.escape(data['hw_title'])}</b> ({idx + 1}/{len(exercises)})\n"
        f"<i>{html.escape(ex['categoria'])}</i>\n\n"
        f"{html.escape(ex['pregunta'])}"
    )

    if edit:
        try:
            await target_message.edit_text(text, parse_mode="HTML", reply_markup=builder.as_markup())
            return
        except Exception:
            pass
    await target_message.answer(text, parse_mode="HTML", reply_markup=builder.as_markup())


@router.callback_query(F.data.startswith("cls:do_hw:"))
async def cb_start_hw(callback: CallbackQuery, state: FSMContext):
    assignment_id = int(callback.data.split(":")[2])
    assignment = await asyncio.to_thread(ClassroomService.get_assignment, assignment_id)
    if not assignment:
        await callback.answer("❌ Tarea no encontrada.", show_alert=True)
        return

    exercises = await asyncio.to_thread(LearningService.get_exercises_by_ids, assignment["exercise_ids"])
    if not exercises:
        await callback.answer("❌ No se pudieron cargar los ejercicios.", show_alert=True)
        return

    await state.set_state(ClassroomStates.playing_hw)
    await state.update_data(
        assignment_id=assignment["id"],
        hw_title=assignment["title"],
        teacher_id=assignment["teacher_id"],
        exercises=[ex.to_dict() for ex in exercises],
        index=0,
        correct=0,
    )
    await callback.answer("¡Comenzando tarea!")
    await _send_hw_question(callback.message, state, edit=True)


@router.callback_query(F.data == "cls:hw_cancel")
async def cb_hw_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Saliste de la tarea. Puedes retomarla desde /aula.")
    await callback.answer()


@router.callback_query(F.data.startswith("cls:hw_ans:"), ClassroomStates.playing_hw)
async def cb_hw_answer(callback: CallbackQuery, state: FSMContext, bot: Bot):
    selected = int(callback.data.split(":")[2])
    data = await state.get_data()
    exercises = data["exercises"]
    idx = data["index"]
    correct = data["correct"]
    ex = exercises[idx]

    if selected == ex["respuesta_correcta"]:
        correct += 1
        await callback.answer("✅ ¡Correcto!")
    else:
        await callback.answer("❌ Incorrecto")

    next_idx = idx + 1
    if next_idx < len(exercises):
        await state.update_data(index=next_idx, correct=correct)
        await _send_hw_question(callback.message, state, edit=True)
        return

    # Entrega completada
    total = len(exercises)
    pct = round((correct / total) * 100, 1) if total else 0.0
    assignment_id = data["assignment_id"]
    hw_title = data["hw_title"]
    teacher_id = data["teacher_id"]
    await state.clear()

    await asyncio.to_thread(
        ClassroomService.submit_assignment, assignment_id, callback.from_user.id, correct, total
    )

    await callback.message.edit_text(
        f"🎉 <b>¡Tarea completada!</b>\n\n"
        f"📝 {html.escape(hw_title)}\n"
        f"✅ Resultado: <b>{correct}/{total}</b> ({pct}%)\n"
        f"🏆 +{correct} puntos añadidos a tu perfil.",
        parse_mode="HTML",
    )

    # Avisar al profesor
    student_name = html.escape(callback.from_user.first_name or callback.from_user.username or "Un estudiante")
    try:
        await bot.send_message(
            teacher_id,
            f"📬 <b>Entrega recibida</b>\n"
            f"👤 {student_name} completó <b>{html.escape(hw_title)}</b>: "
            f"<b>{correct}/{total}</b> ({pct}%).",
            parse_mode="HTML",
        )
    except Exception:
        logger.debug("No se pudo avisar al profesor %s de entrega", teacher_id)
