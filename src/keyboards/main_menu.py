# keyboards/main_menu.py
from aiogram.types import KeyboardButton, ReplyKeyboardMarkup
from aiogram.utils.keyboard import ReplyKeyboardBuilder


MAIN_MENU_BUTTONS = [
    "📝 Ejercicio", "🔁 Repasar Errores",
    "🏆 Reto Diario", "⚔️ Duelo con Amigo",
    "👩‍🏫 Aulas y Tareas", "📚 Por Categoría",
    "📊 Progreso", "🏅 Ranking y Logros",
    "⚙️ Cambiar Nivel", "⏰ Recordatorio",
    "📚 Curiosidad", "👥 Invitar Amigos",
    "💬 Enviar Opinión",
]


def main_menu() -> ReplyKeyboardMarkup:
    """Teclado principal completo y funcional."""
    builder = ReplyKeyboardBuilder()

    for button in MAIN_MENU_BUTTONS:
        builder.add(KeyboardButton(text=button))

    builder.adjust(2, 2, 2, 2, 2, 2, 1)

    return builder.as_markup(
        resize_keyboard=True,
        one_time_keyboard=False,
    )


class MainMenuKeyboard:
    @staticmethod
    def main_menu() -> ReplyKeyboardMarkup:
        return main_menu()
