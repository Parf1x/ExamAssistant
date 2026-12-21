"""Изолированная проверка. Запуск из корня: python test_documents.py"""
import asyncio
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import mongomock

os.environ.update(BOT_TOKEN="test", 
                  RABBITMQ_URL="amqp://localhost/", ADMIN_IDS="7",
                  MONGODB_URL="mongodb://localhost/test")
from database import documents as store
from bot.handlers import catalog, quiz, flashcards, start, menu
from worker.main import handle_message
from migrate_once import transfer
import json


async def run():
    store.db = mongomock.MongoClient().test
    await store.create_indexes()
    rows = dict(subjects=[dict(id=1, title="РСиОТ", is_active=True, description="")],
                quizzes=[dict(id=1, subject_id=1, title="Тест")],
                quiz_questions=[dict(quiz_id=1, text="2+2", answers='["4","6"]', correct=0)],
                users=[dict(id=1, telegram_id=7)], topics=[dict(id=5, subject_id=1, title="Тема", content="Текст")],
                flashcards=[dict(id=1, subject_id=1, question="?", answer="!")],
                flashcard_progress=[dict(id=5, telegram_id=7, flashcard_id=1, known=False)],
                attempts=[dict(id=1, telegram_id=7, score=1, total=2, subject="РСиОТ", percentage=50)])
    assert sum(transfer(rows).values()) == 7
    assert sum(transfer(rows).values()) == 0
    await store.initialize_documents()
    await store.initialize_documents()
    assert len(await store.subjects()) == 4
    assert not await store.add_subject("рсиот")
    assert (await store.topic(5)).content == "Текст"
    assert (await store.cards_for(1, 7))[1] == {1}
    await store.set_progress(7, 1, True)
    assert not (await store.cards_for(1, 7))[1]
    assert len(await store.list_quizzes(1)) == 1
    assert (await store.get_quiz(1))["questions"][0]["text"] == "2+2"
    data = Path("examples/cloud_technologies.json").read_bytes()
    msg = MagicMock()
    msg.from_user.id = 7
    msg.document.file_name = "quiz.json"
    msg.document.file_size = len(data)
    msg.answer = AsyncMock()
    msg.bot.download = AsyncMock(side_effect=lambda doc, destination: destination.write(data))
    state = AsyncMock()
    state.get_data.return_value = {"subject_id": 1}
    await catalog.receive_quiz_file(msg, state)
    items = await store.list_quizzes(1)
    assert len(items) == 2, msg.answer.await_args
    qid = items[-1]["_id"]
    original = await store.get_quiz(qid)
    assert len(original["questions"]) == 10
    assert await store.list_quizzes(2) == []
    cb = MagicMock()
    cb.from_user.id = 7
    cb.message.edit_text = AsyncMock()
    cb.bot.edit_message_text = AsyncMock()
    cb.answer = AsyncMock()
    cb.data = "catalog:1"
    await catalog.subject_details(cb)
    assert f"quizdb:{qid}" in str(cb.message.edit_text.await_args)
    cb.data = f"quizdb:{qid}"
    await quiz.open_exam_settings(cb)
    cb.data = f"examstart:{qid}:5"
    await quiz.start_database_exam(cb)
    quiz.publish_result = AsyncMock()
    for i in range(5):
        choice = quiz.active_db_quizzes[7]["questions"][i]["correct"]
        cb.data = f"quizdb_answer:{qid}:{i}:{choice}"
        await quiz.process_database_answer(cb)
    quiz.publish_result.assert_awaited_once()
    assert quiz.publish_result.await_args.args[0]["percentage"] == 100
    assert original == await store.get_quiz(qid)
    msg.from_user.username = "student"
    await start.start_handler(msg)
    assert store.db.users.count_documents({}) == 1
    payload = quiz.publish_result.await_args.args[0]
    event = MagicMock()
    event.body = json.dumps(payload).encode()
    event.message_id = "one"
    event.process.return_value = AsyncMock()
    await handle_message(event)
    await handle_message(event)
    assert await store.stats(7) == (2, 75.0)
    assert await store.stats(8) == (0, 0)
    await menu.stats(cb)
    assert "75%" in cb.message.edit_text.await_args.args[0]
    state.get_data.return_value = {"subject_id": 1, "topic_title": "Лекция", "subject_title": "РСиОТ"}
    msg.text = "Пример"
    await catalog.receive_topic_content(msg, state)
    assert len(await store.topics(1)) == 2
    data = Path("examples/rsot_flashcards.json").read_bytes()
    msg.document.file_size = len(data)
    await flashcards.receive_cards_file(msg, state)
    assert len((await store.cards_for(1, 7))[0]) == 13
    await store.set_progress(7, 1, False)
    cb.data = "cards_open:1"
    await flashcards.open_flashcards(cb)
    assert flashcards.active_cards[7]["cards"][0]["id"] == 1
    print("OK: перенос всех коллекций, каталог, лекции, тесты, карточки, worker, статистика")


if __name__ == "__main__":
    asyncio.run(run())
