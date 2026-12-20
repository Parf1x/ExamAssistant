
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton



def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📚 Выбрать предмет", callback_data="subjects")],
        [InlineKeyboardButton(text="🗂 Карточки", callback_data="flashcards")],
        [InlineKeyboardButton(text="📊 Моя статистика", callback_data="stats")],
        [InlineKeyboardButton(text="ℹ️ О проекте", callback_data="about")],
    ])



def subjects_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💻 Программирование", callback_data="subject:programming")],
        [InlineKeyboardButton(text="📐 Математика", callback_data="subject:math")],
        [InlineKeyboardButton(text="☁️ РСиОТ", callback_data="rsot:menu")],
        [InlineKeyboardButton(text="⬅️ Главное меню", callback_data="home")],
    ])


def answer_menu(question_id: int, answers: list[str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=answer[:100], callback_data=f"answer:{question_id}:{i}")]
        for i, answer in enumerate(answers)
    ])


def exam_settings_menu(quiz_id: int, total: int) -> InlineKeyboardMarkup:
    options = [5, 10, 15]
    rows = []

    for amount in options:
        if total >= amount:
            rows.append([
                InlineKeyboardButton(
                    text=f"{amount} вопросов",
                    callback_data=f"examstart:{quiz_id}:{amount}"
                )
            ])

    rows.append([
        InlineKeyboardButton(
            text=f"Все вопросы ({total})",
            callback_data=f"examstart:{quiz_id}:all"
        )
    ])

    rows.append([
        InlineKeyboardButton(text="⬅️ Назад", callback_data="subjects")
    ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def rsot_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📖 Изучить лекции", callback_data="rsot:topics")],
        [InlineKeyboardButton(text="📝 Пройти тест по лекции", callback_data="rsotquiz:start")],
        [InlineKeyboardButton(text="⬅️ К предметам", callback_data="subjects")],
    ])


def rsot_topics_menu(topics) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(
            text=f"{i + 1}. {topic['title']}",
            callback_data=f"rsottopic:{i}"
        )]
        for i, topic in enumerate(topics)
    ]
    rows.append([
        InlineKeyboardButton(text="⬅️ Назад", callback_data="rsot:menu")
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def rsot_topic_nav(index: int, total: int) -> InlineKeyboardMarkup:
    rows = []

    if index > 0:
        rows.append(InlineKeyboardButton(
            text="⬅️ Предыдущая",
            callback_data=f"rsottopic:{index - 1}"
        ))

    if index + 1 < total:
        rows.append(InlineKeyboardButton(
            text="Следующая ➡️",
            callback_data=f"rsottopic:{index + 1}"
        ))

    keyboard = [rows] if rows else []
    keyboard.append([
        InlineKeyboardButton(text="📚 К списку тем", callback_data="rsot:topics")
    ])
    keyboard.append([
        InlineKeyboardButton(text="⬅️ Меню РСиОТ", callback_data="rsot:menu")
    ])

    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def rsot_answer_menu(question_index: int, answers: list[str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=answer[:100],
            callback_data=f"rsotanswer:{question_index}:{i}"
        )]
        for i, answer in enumerate(answers)
    ])
