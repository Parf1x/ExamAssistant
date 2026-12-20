from aiogram import Router, F
from aiogram.types import CallbackQuery
from bot.data.rsot import TOPICS, QUESTIONS
from bot.keyboards.main import (
    main_menu, rsot_menu, rsot_topics_menu, rsot_topic_nav, rsot_answer_menu
)
from rabbitmq.client import publish_result

router = Router()
active_rsot_quizzes: dict[int, dict] = {}


@router.callback_query(F.data == "rsot:menu")
async def rsot_home(callback: CallbackQuery):
    await callback.message.edit_text(
        "☁️ РСиОТ — распределённые системы и облачные технологии.\n\n"
        "Можно изучить конспект по темам или проверить знания тестом.",
        reply_markup=rsot_menu()
    )
    await callback.answer()


@router.callback_query(F.data == "rsot:topics")
async def rsot_topics(callback: CallbackQuery):
    await callback.message.edit_text(
        "📖 Темы лекции РСиОТ. Выбери тему:",
        reply_markup=rsot_topics_menu(TOPICS)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("rsottopic:"))
async def rsot_topic(callback: CallbackQuery):
    index = int(callback.data.split(":")[1])
    if not 0 <= index < len(TOPICS):
        await callback.answer("Тема не найдена", show_alert=True)
        return
    topic = TOPICS[index]
    await callback.message.edit_text(
        f"📘 Тема {index + 1}/{len(TOPICS)}\n\n{topic['title']}\n\n{topic['theory']}",
        reply_markup=rsot_topic_nav(index, len(TOPICS))
    )
    await callback.answer()


@router.callback_query(F.data == "rsotquiz:start")
async def rsot_quiz_start(callback: CallbackQuery):
    active_rsot_quizzes[callback.from_user.id] = {"index": 0, "score": 0}
    await send_rsot_question(callback, 0)
    await callback.answer()


async def send_rsot_question(callback: CallbackQuery, index: int):
    question = QUESTIONS[index]
    topic_title = TOPICS[question["topic"]]["title"]
    await callback.message.edit_text(
        f"📝 РСиОТ — {topic_title}\n\n"
        f"Вопрос {index + 1}/{len(QUESTIONS)}\n{question['text']}",
        reply_markup=rsot_answer_menu(index, question["answers"])
    )


@router.callback_query(F.data.startswith("rsotanswer:"))
async def rsot_answer(callback: CallbackQuery):
    _, question_index, selected = callback.data.split(":")
    question_index, selected = int(question_index), int(selected)
    state = active_rsot_quizzes.get(callback.from_user.id)
    if state is None or state["index"] != question_index:
        await callback.answer("Тест не найден. Начни его заново.", show_alert=True)
        return

    question = QUESTIONS[question_index]
    if selected == question["correct"]:
        state["score"] += 1
    state["index"] += 1

    if state["index"] < len(QUESTIONS):
        await send_rsot_question(callback, state["index"])
    else:
        total = len(QUESTIONS)
        percentage = round(state["score"] / total * 100, 1)
        await publish_result({
            "telegram_id": callback.from_user.id,
            "subject": "РСиОТ",
            "score": state["score"],
            "total": total,
            "percentage": percentage,
        })
        await callback.message.edit_text(
            f"🏁 Тест по РСиОТ завершён!\n\n"
            f"Правильных ответов: {state['score']} из {total}\n"
            f"Результат: {percentage}%\n\n"
            "Результат отправлен на сохранение.",
            reply_markup=main_menu()
        )
        active_rsot_quizzes.pop(callback.from_user.id, None)
    await callback.answer()
