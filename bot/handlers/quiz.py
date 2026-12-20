
import asyncio
import random

from aiogram import Router, F
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy import select

from database.db import SessionFactory
from database.models import Quiz, QuizQuestion, Subject
from bot.keyboards.main import (
    answer_menu,
    main_menu,
    exam_settings_menu
)
from rabbitmq.client import publish_result


router = Router()

EXAM_TIME = 600  # 10 минут

QUIZZES = {
    "programming": {
        "title": "Программирование",
        "questions": [
            {"text": "Какой тип данных хранит целые числа в Python?", "answers": ["str", "int", "list", "bool"], "correct": 1},
            {"text": "Какое ключевое слово объявляет функцию?", "answers": ["func", "define", "def", "function"], "correct": 2},
            {"text": "Какой оператор используется для проверки равенства?", "answers": ["=", "==", "!=", "is not"], "correct": 1},
        ],
    },
    "math": {
        "title": "Математика",
        "questions": [
            {"text": "Чему равен квадрат числа 7?", "answers": ["14", "42", "49", "56"], "correct": 2},
            {"text": "Сколько градусов составляет сумма углов треугольника?", "answers": ["90", "180", "270", "360"], "correct": 1},
            {"text": "Чему равен корень из 81?", "answers": ["7", "8", "9", "10"], "correct": 2},
        ],
    },
}

active_quizzes = {}
active_db_quizzes = {}


# =====================================
# СТАРЫЕ ДЕМОНСТРАЦИОННЫЕ ТЕСТЫ
# =====================================

@router.callback_query(F.data.startswith("subject:"))
async def start_quiz(callback: CallbackQuery):
    subject_key = callback.data.split(":", 1)[1]
    quiz = QUIZZES.get(subject_key)

    if not quiz:
        await callback.answer("Тест не найден.", show_alert=True)
        return

    active_quizzes[callback.from_user.id] = {
        "subject": quiz["title"],
        "key": subject_key,
        "index": 0,
        "score": 0
    }

    await send_question(callback, subject_key, 0)
    await callback.answer()


async def send_question(callback, subject_key, index):
    quiz = QUIZZES[subject_key]
    question = quiz["questions"][index]

    await callback.message.edit_text(
        f"📖 {quiz['title']}\n\n"
        f"Вопрос {index + 1}/{len(quiz['questions'])}\n"
        f"{question['text']}",
        reply_markup=answer_menu(index, question["answers"])
    )


@router.callback_query(F.data.startswith("answer:"))
async def process_answer(callback: CallbackQuery):
    _, question_index, selected = callback.data.split(":")
    question_index, selected = int(question_index), int(selected)

    state = active_quizzes.get(callback.from_user.id)

    if state is None or state["index"] != question_index:
        await callback.answer("Тест не найден.", show_alert=True)
        return

    questions = QUIZZES[state["key"]]["questions"]
    question = questions[question_index]

    if not 0 <= selected < len(question["answers"]):
        await callback.answer("Некорректный ответ.", show_alert=True)
        return

    if selected == question["correct"]:
        state["score"] += 1

    state["index"] += 1

    if state["index"] < len(questions):
        await send_question(callback, state["key"], state["index"])
    else:
        total = len(questions)
        percentage = round(state["score"] / total * 100, 1)

        await publish_result({
            "telegram_id": callback.from_user.id,
            "subject": state["subject"],
            "score": state["score"],
            "total": total,
            "percentage": percentage
        })

        await callback.message.edit_text(
            f"🏁 Тест завершён!\n\n"
            f"Правильных ответов: {state['score']} из {total}\n"
            f"Результат: {percentage}%",
            reply_markup=main_menu()
        )

        active_quizzes.pop(callback.from_user.id, None)

    await callback.answer()


# =====================================
# ИМПОРТИРОВАННЫЕ ЭКЗАМЕНЫ
# =====================================

@router.callback_query(F.data.startswith("quizdb:"))
async def open_exam_settings(callback: CallbackQuery):
    quiz_id = int(callback.data.split(":")[1])

    async with SessionFactory() as session:
        quiz = await session.get(Quiz, quiz_id)

        if not quiz:
            await callback.answer("Тест не найден.", show_alert=True)
            return

        questions = (
            await session.scalars(
                select(QuizQuestion)
                .where(QuizQuestion.quiz_id == quiz_id)
            )
        ).all()

        total = len(questions)

    if total == 0:
        await callback.answer("В тесте нет вопросов.", show_alert=True)
        return

    await callback.message.edit_text(
        f"📝 {quiz.title}\n\n"
        f"Всего вопросов: {total}\n\n"
        "Выбери количество вопросов для экзамена.\n"
        "Время прохождения: 10 минут.",
        reply_markup=exam_settings_menu(quiz_id, total)
    )

    await callback.answer()


@router.callback_query(F.data.startswith("examstart:"))
async def start_database_exam(callback: CallbackQuery):
    _, quiz_id, amount = callback.data.split(":")
    quiz_id = int(quiz_id)

    async with SessionFactory() as session:
        quiz = await session.get(Quiz, quiz_id)

        if not quiz:
            await callback.answer("Экзамен не найден.", show_alert=True)
            return

        subject = await session.get(Subject, quiz.subject_id)

        questions = (
            await session.scalars(
                select(QuizQuestion)
                .where(QuizQuestion.quiz_id == quiz_id)
            )
        ).all()

        if not subject or not subject.is_active or not questions:
            await callback.answer("Экзамен недоступен.", show_alert=True)
            return

        question_data = [
            {
                "text": q.text,
                "answers": q.answers,
                "correct": q.correct
            }
            for q in questions
        ]

        subject_title = subject.title
        quiz_title = quiz.title

    random.shuffle(question_data)

    if amount == "all":
        selected_questions = question_data
    else:
        count = int(amount)

        if count < 1:
            await callback.answer("Некорректное количество.", show_alert=True)
            return

        selected_questions = question_data[:min(count, len(question_data))]

    # Перемешиваем ответы, сохраняя правильный вариант.
    for question in selected_questions:
        answers = list(question["answers"])
        correct_answer = answers[question["correct"]]

        random.shuffle(answers)

        question["answers"] = answers
        question["correct"] = answers.index(correct_answer)

    user_id = callback.from_user.id

    old_state = active_db_quizzes.pop(user_id, None)
    if old_state and old_state.get("timer_task"):
        old_state["timer_task"].cancel()

    state = {
        "quiz_id": quiz_id,
        "subject": subject_title,
        "title": quiz_title,
        "questions": selected_questions,
        "index": 0,
        "score": 0,
        "mistakes": [],
        "chat_id": callback.message.chat.id,
        "message_id": callback.message.message_id,
        "finished": False,
        "timer_task": None
    }

    active_db_quizzes[user_id] = state

    await send_database_question(callback, 0)

    state["timer_task"] = asyncio.create_task(
        exam_timer(callback.bot, user_id, quiz_id)
    )

    await callback.answer()


async def send_database_question(callback, index):
    state = active_db_quizzes.get(callback.from_user.id)

    if not state:
        return

    question = state["questions"][index]
    total = len(state["questions"])

    await callback.message.edit_text(
        f"🎓 ЭКЗАМЕН\n"
        f"📚 {state['subject']}\n"
        f"📝 {state['title']}\n\n"
        f"Вопрос {index + 1}/{total}\n"
        f"⏱️ Время: 10 минут на весь экзамен\n\n"
        f"{question['text']}",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text=answer[:100],
                        callback_data=(
                            f"quizdb_answer:{state['quiz_id']}:"
                            f"{index}:{i}"
                        )
                    )
                ]
                for i, answer in enumerate(question["answers"])
            ]
        )
    )


@router.callback_query(F.data.startswith("quizdb_answer:"))
async def process_database_answer(callback: CallbackQuery):
    parts = callback.data.split(":")

    if len(parts) != 4:
        await callback.answer("Некорректный ответ.", show_alert=True)
        return

    quiz_id, question_index, selected = map(int, parts[1:])

    state = active_db_quizzes.get(callback.from_user.id)

    if (
        not state
        or state["finished"]
        or state["quiz_id"] != quiz_id
        or state["index"] != question_index
    ):
        await callback.answer("Экзамен не найден.", show_alert=True)
        return

    question = state["questions"][question_index]

    if not 0 <= selected < len(question["answers"]):
        await callback.answer("Некорректный ответ.", show_alert=True)
        return

    if selected == question["correct"]:
        state["score"] += 1
    else:
        state["mistakes"].append(
            f"• {question['text']}\n"
            f"Правильный ответ: {question['answers'][question['correct']]}"
        )

    state["index"] += 1

    if state["index"] < len(state["questions"]):
        await send_database_question(callback, state["index"])
    else:
        await finish_exam(callback.bot, callback.from_user.id, quiz_id)

    await callback.answer()


# =====================================
# ТАЙМЕР
# =====================================

async def exam_timer(bot, user_id, quiz_id):
    await asyncio.sleep(EXAM_TIME)

    state = active_db_quizzes.get(user_id)

    if state and state["quiz_id"] == quiz_id and not state["finished"]:
        await finish_exam(bot, user_id, quiz_id, timeout=True)


# =====================================
# ЗАВЕРШЕНИЕ ЭКЗАМЕНА
# =====================================

async def finish_exam(bot, user_id, quiz_id, timeout=False):
    state = active_db_quizzes.get(user_id)

    if not state or state["finished"] or state["quiz_id"] != quiz_id:
        return

    state["finished"] = True

    timer_task = state.get("timer_task")
    if timer_task and timer_task is not asyncio.current_task():
        timer_task.cancel()

    total = len(state["questions"])
    score = state["score"]
    percentage = round(score / total * 100, 1)

    await publish_result({
        "telegram_id": user_id,
        "subject": state["subject"],
        "score": score,
        "total": total,
        "percentage": percentage
    })

    status = "⏰ Время вышло!" if timeout else "🏁 Экзамен завершён!"

    mistakes = state["mistakes"]

    review = "\n\n".join(mistakes[:5]) if mistakes else "Ошибок нет! Отличная работа."

    text = (
        f"{status}\n\n"
        f"📚 Предмет: {state['subject']}\n"
        f"📝 Экзамен: {state['title']}\n\n"
        f"Правильных ответов: {score} из {total}\n"
        f"Результат: {percentage}%\n\n"
        f"📖 Разбор ошибок:\n{review}"
    )

    try:
        await bot.edit_message_text(
            chat_id=state["chat_id"],
            message_id=state["message_id"],
            text=text[:4000],
            reply_markup=main_menu()
        )
    except Exception:
        await bot.send_message(
            state["chat_id"],
            text[:4000],
            reply_markup=main_menu()
        )

    active_db_quizzes.pop(user_id, None)
