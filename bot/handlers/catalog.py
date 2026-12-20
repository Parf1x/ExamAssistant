
import json
from io import BytesIO

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from sqlalchemy import select

from database.db import SessionFactory
from database.models import Subject, Topic, Quiz, QuizQuestion
from config import settings


router = Router()


class AddTopic(StatesGroup):
    subject_id = State()
    title = State()
    content = State()


class ImportQuiz(StatesGroup):
    waiting_file = State()


def is_admin(user_id: int) -> bool:
    return user_id in settings.admin_id_set


# ==============================
# КАТАЛОГ ПРЕДМЕТОВ
# ==============================

@router.callback_query(F.data == "subjects")
async def show_catalog(callback: CallbackQuery):
    async with SessionFactory() as session:
        subjects = (
            await session.scalars(
                select(Subject)
                .where(Subject.is_active.is_(True))
                .order_by(Subject.title)
            )
        ).all()

    rows = [
        [InlineKeyboardButton(
            text=f"📚 {s.title}",
            callback_data=f"catalog:{s.id}"
        )]
        for s in subjects
    ]

    rows.append([
        InlineKeyboardButton(
            text="⬅️ Главное меню",
            callback_data="home"
        )
    ])

    await callback.message.edit_text(
        "Выбери учебный предмет:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )
    await callback.answer()


# ==============================
# ИНФОРМАЦИЯ О ПРЕДМЕТЕ
# ==============================

@router.callback_query(F.data.startswith("catalog:"))
async def subject_details(callback: CallbackQuery):
    subject_id = int(callback.data.split(":", 1)[1])

    async with SessionFactory() as session:
        subject = await session.get(Subject, subject_id)

        if subject:
            topics = (
                await session.scalars(
                    select(Topic)
                    .where(Topic.subject_id == subject_id)
                    .order_by(Topic.id)
                )
            ).all()

            quizzes = (
                await session.scalars(
                    select(Quiz)
                    .where(Quiz.subject_id == subject_id)
                    .order_by(Quiz.id)
                )
            ).all()
        else:
            topics = []
            quizzes = []

    if not subject or not subject.is_active:
        await callback.answer("Предмет не найден", show_alert=True)
        return

    text = (
        f"📘 {subject.title}\n\n"
        f"{subject.description or 'Описание пока не добавлено.'}\n\n"
        f"📚 Учебных материалов: {len(topics)}\n"
        f"📝 Доступных тестов: {len(quizzes)}"
    )

    rows = [
        [InlineKeyboardButton(
            text=f"📖 {topic.title[:55]}",
            callback_data=f"topic:{topic.id}"
        )]
        for topic in topics
    ]

    for quiz in quizzes:
        rows.append([
            InlineKeyboardButton(
                text=f"📝 {quiz.title[:55]}",
                callback_data=f"quizdb:{quiz.id}"
            )
        ])

    if is_admin(callback.from_user.id):
        rows.append([
            InlineKeyboardButton(
                text="➕ Добавить лекцию",
                callback_data=f"admin:addtopic:{subject.id}"
            )
        ])

    rows.extend([
        [InlineKeyboardButton(
            text="⬅️ К предметам",
            callback_data="subjects"
        )],
        [InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="home"
        )],
    ])

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )
    await callback.answer()


# ==============================
# ПРОСМОТР ЛЕКЦИИ
# ==============================

@router.callback_query(F.data.startswith("topic:"))
async def show_topic(callback: CallbackQuery):
    topic_id = int(callback.data.split(":", 1)[1])

    async with SessionFactory() as session:
        topic = await session.get(Topic, topic_id)
        subject = await session.get(Subject, topic.subject_id) if topic else None

    if not topic or not subject:
        await callback.answer("Материал не найден", show_alert=True)
        return

    body = f"📖 {topic.title}\n\n{topic.content}"

    await callback.message.edit_text(
        body[:4000],
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(
                text="⬅️ К материалам предмета",
                callback_data=f"catalog:{subject.id}"
            )]
        ])
    )
    await callback.answer()


# ==============================
# ДОБАВЛЕНИЕ ПРЕДМЕТА
# ==============================

@router.message(Command("add_subject"))
async def add_subject(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer("Эта команда доступна только администратору.")
        return

    title = message.text.partition(" ")[2].strip()

    if not title:
        await message.answer(
            "Формат команды: /add_subject Название предмета"
        )
        return

    async with SessionFactory() as session:
        existing = await session.scalar(
            select(Subject).where(Subject.title.ilike(title))
        )

        if existing:
            await message.answer("Такой предмет уже существует.")
            return

        session.add(
            Subject(
                title=title,
                description="Добавлено администратором."
            )
        )
        await session.commit()

    await message.answer(
        f"✅ Предмет «{title}» добавлен в каталог."
    )


# ==============================
# ДОБАВЛЕНИЕ ЛЕКЦИЙ
# ==============================

@router.message(Command("add_topic"))
async def add_topic_command(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("Эта команда доступна только администратору.")
        return

    async with SessionFactory() as session:
        subjects = (
            await session.scalars(
                select(Subject)
                .where(Subject.is_active.is_(True))
                .order_by(Subject.title)
            )
        ).all()

    if not subjects:
        await message.answer(
            "Сначала добавь предмет командой /add_subject."
        )
        return

    rows = [
        [InlineKeyboardButton(
            text=s.title[:60],
            callback_data=f"admin:addtopic:{s.id}"
        )]
        for s in subjects
    ]

    await message.answer(
        "Выбери предмет, в который добавить лекцию:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )


@router.callback_query(F.data.startswith("admin:addtopic:"))
async def begin_add_topic(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    subject_id = int(callback.data.rsplit(":", 1)[1])

    async with SessionFactory() as session:
        subject = await session.get(Subject, subject_id)

    if not subject:
        await callback.answer("Предмет не найден", show_alert=True)
        return

    await state.clear()
    await state.update_data(
        subject_id=subject_id,
        subject_title=subject.title
    )
    await state.set_state(AddTopic.title)

    await callback.message.answer(
        f"Добавляем лекцию в предмет «{subject.title}».\n\n"
        "Отправь название лекции:"
    )
    await callback.answer()


@router.message(AddTopic.title)
async def receive_topic_title(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return

    title = (message.text or "").strip()

    if not title:
        await message.answer("Название не должно быть пустым.")
        return

    await state.update_data(topic_title=title)
    await state.set_state(AddTopic.content)

    await message.answer(
        "Теперь отправь текст лекции. Максимум 12000 символов:"
    )


@router.message(AddTopic.content)
async def receive_topic_content(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return

    content = (message.text or "").strip()

    if not content:
        await message.answer("Текст лекции не должен быть пустым.")
        return

    if len(content) > 12000:
        await message.answer("Слишком длинный текст. Максимум 12000 символов.")
        return

    data = await state.get_data()

    async with SessionFactory() as session:
        session.add(
            Topic(
                subject_id=data["subject_id"],
                title=data["topic_title"],
                content=content
            )
        )
        await session.commit()

    await state.clear()

    await message.answer(
        f"✅ Лекция «{data['topic_title']}» добавлена "
        f"в предмет «{data['subject_title']}»."
    )


# ==============================
# ИМПОРТ ТЕСТОВ ИЗ JSON
# ==============================

@router.message(Command("import_quiz"))
async def import_quiz_command(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("Эта команда доступна только администратору.")
        return

    await state.clear()

    async with SessionFactory() as session:
        subjects = (
            await session.scalars(
                select(Subject)
                .where(Subject.is_active.is_(True))
                .order_by(Subject.title)
            )
        ).all()

    if not subjects:
        await message.answer("В каталоге пока нет предметов.")
        return

    rows = [
        [InlineKeyboardButton(
            text=subject.title[:60],
            callback_data=f"admin:importquiz:{subject.id}"
        )]
        for subject in subjects
    ]

    await message.answer(
        "📥 Выбери предмет для импорта теста:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )


@router.callback_query(F.data.startswith("admin:importquiz:"))
async def select_quiz_subject(
    callback: CallbackQuery,
    state: FSMContext
):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа", show_alert=True)
        return

    subject_id = int(callback.data.rsplit(":", 1)[1])

    async with SessionFactory() as session:
        subject = await session.get(Subject, subject_id)

    if not subject or not subject.is_active:
        await callback.answer("Предмет не найден.", show_alert=True)
        return

    await state.clear()
    await state.update_data(subject_id=subject_id)
    await state.set_state(ImportQuiz.waiting_file)

    await callback.message.answer(
        f"📘 Выбран предмет: {subject.title}\n\n"
        "Теперь отправь JSON-файл с тестом."
    )
    await callback.answer()


@router.message(ImportQuiz.waiting_file)
async def receive_quiz_file(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return

    document = message.document

    if not document or not (document.file_name or "").lower().endswith(".json"):
        await message.answer("Пожалуйста, отправь JSON-файл.")
        return

    if document.file_size and document.file_size > 1024 * 1024:
        await message.answer("Размер файла не должен превышать 1 МБ.")
        return

    buffer = BytesIO()

    try:
        await message.bot.download(document, destination=buffer)

        data = json.loads(
            buffer.getvalue().decode("utf-8-sig")
        )

        if not isinstance(data, dict):
            raise ValueError("Корень JSON должен быть объектом.")

        title = data.get("title")
        description = data.get("description", "")
        questions = data.get("questions")

        if not isinstance(title, str) or not title.strip():
            raise ValueError("Не указано название теста.")

        if not isinstance(description, str):
            raise ValueError("Описание должно быть текстом.")

        if not isinstance(questions, list) or not 1 <= len(questions) <= 100:
            raise ValueError("В тесте должно быть от 1 до 100 вопросов.")

        for number, question in enumerate(questions, start=1):
            if not isinstance(question, dict):
                raise ValueError(f"Вопрос {number} имеет неправильный формат.")

            question_text = question.get("text")
            answers = question.get("answers")
            correct = question.get("correct")

            if not isinstance(question_text, str) or not question_text.strip():
                raise ValueError(f"Вопрос {number} не содержит текста.")

            if not isinstance(answers, list) or not 2 <= len(answers) <= 6:
                raise ValueError(f"В вопросе {number} должно быть от 2 до 6 ответов.")

            if not all(isinstance(a, str) and a.strip() for a in answers):
                raise ValueError(f"Варианты ответа в вопросе {number} некорректны.")

            if type(correct) is not int or not 0 <= correct < len(answers):
                raise ValueError(f"Неправильный индекс ответа в вопросе {number}.")

    except (ValueError, TypeError, KeyError, UnicodeDecodeError) as error:
        await message.answer(f"❌ Ошибка формата теста: {error}")
        return
    except Exception:
        await message.answer(
            "❌ Не удалось прочитать файл. Попробуй отправить его ещё раз."
        )
        return

    state_data = await state.get_data()

    try:
        async with SessionFactory() as session:
            subject = await session.get(Subject, state_data["subject_id"])

            if not subject or not subject.is_active:
                await message.answer("Предмет больше недоступен.")
                await state.clear()
                return

            quiz = Quiz(
                subject_id=subject.id,
                title=title.strip(),
                description=description.strip()
            )

            session.add(quiz)
            await session.flush()

            for question in questions:
                session.add(
                    QuizQuestion(
                        quiz_id=quiz.id,
                        text=question["text"].strip(),
                        answers=question["answers"],
                        correct=question["correct"]
                    )
                )

            await session.commit()

    except Exception:
        await message.answer(
            "❌ Ошибка сохранения теста в базе данных."
        )
        return

    await state.clear()

    await message.answer(
        f"✅ Тест «{title}» успешно импортирован!\n\n"
        f"📚 Предмет: {subject.title}\n"
        f"📝 Вопросов: {len(questions)}"
    )


# ==============================
# ОТМЕНА ДЕЙСТВИЙ
# ==============================

@router.message(Command("cancel"))
async def cancel_admin_action(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Действие отменено.")
