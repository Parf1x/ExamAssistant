"""Хранилище ExamAssistant. Синхронные запросы выполняются вне цикла бота."""
import asyncio
import logging
from types import SimpleNamespace
import secrets
from datetime import datetime, timezone

from pymongo import MongoClient

from config import settings

client = MongoClient(settings.mongodb_url, serverSelectionTimeoutMS=8000, connect=False)
db = client.get_default_database()


async def save_quiz(subject_id, title, description, questions):
    # Диапазон новых ключей не пересекается с прежними 32-битными номерами.
    quiz_id = (1 << 62) + secrets.randbits(62)
    document = {
        "_id": quiz_id,
        "subject_id": subject_id,
        "title": title.strip(),
        "description": description.strip(),
        "created_at": datetime.now(timezone.utc),
        "questions": [
            {"text": q["text"].strip(), "answers": q["answers"], "correct": q["correct"]}
            for q in questions
        ],
    }
    await asyncio.to_thread(db.quizzes.insert_one, document)
    return quiz_id


async def list_quizzes(subject_id):
    def fetch():
        cursor = db.quizzes.find({"subject_id": subject_id}, {"title": 1})
        return list(cursor.sort("_id", 1))
    return await asyncio.to_thread(fetch)


async def get_quiz(quiz_id):
    return await asyncio.to_thread(db.quizzes.find_one, {"_id": quiz_id})


defaults = [
    ("РСиОТ", "Распределённые системы и облачные технологии."),
    (
        "Управление IT-проектами",
        "Планирование, управление командой, сроками и рисками IT-проектов."
    ),
    (
        "Информационный менеджмент",
        "Управление информационными ресурсами и информационными системами."
    ),
    (
        "Теория вероятностей и математическая статистика",
        "Вероятностные модели, случайные величины и статистические методы."
    ),
]


def key():
    return (1 << 62) + secrets.randbits(62)


def view(doc):
    if doc is None:
        return None
    return SimpleNamespace(id=doc["_id"], **doc)


async def create_indexes():
    for name, fields, unique in [
        ("users", "telegram_id", True),
        ("subjects", "title_key", True),
        ("topics", "subject_id", False),
        ("quizzes", [("subject_id", 1), ("_id", 1)], False),
        ("flashcards", "subject_id", False),
        ("flashcard_progress", [("telegram_id", 1), ("flashcard_id", 1)], True),
        ("attempts", "telegram_id", False),
    ]:
        await asyncio.to_thread(db[name].create_index, fields, unique=unique)


async def initialize_documents():
    await create_indexes()
    for title, description in defaults:
        await add_subject(title, description)
    logging.info("MongoDB подключена. Каталог готов.")


async def register(uid, username=None):
    changes = {"$setOnInsert": {"created_at": datetime.now(timezone.utc)}}
    if username is not None:
        changes["$set"] = {"username": username}
    await asyncio.to_thread(db.users.update_one, {"telegram_id": uid}, changes, upsert=True)


async def add_subject(title, description="Добавлено администратором."):
    result = await asyncio.to_thread(
        db.subjects.update_one, {"title_key": title.strip().casefold()},
        {"$setOnInsert": {"_id": key(), "title": title.strip(), "description": description,
                          "is_active": True, "created_at": datetime.now(timezone.utc)}},
        upsert=True)
    return result.upserted_id is not None


async def subjects():
    return await asyncio.to_thread(
        lambda: [view(x) for x in db.subjects.find({"is_active": True}).sort("title", 1)])


async def subject(sid):
    return view(await asyncio.to_thread(db.subjects.find_one, {"_id": sid, "is_active": True}))


async def add_topic(sid, title, content):
    await asyncio.to_thread(db.topics.insert_one, {
        "_id": key(), "subject_id": sid, "title": title, "content": content})


async def topics(sid):
    return await asyncio.to_thread(
        lambda: [view(x) for x in db.topics.find({"subject_id": sid}, {"title": 1}).sort("_id", 1)])


async def topic(tid):
    return view(await asyncio.to_thread(db.topics.find_one, {"_id": tid}))


async def add_cards(sid, cards):
    documents = [{"_id": key(), "subject_id": sid, "question": c["question"].strip(),
                  "answer": c["answer"].strip()} for c in cards]
    await asyncio.to_thread(db.flashcards.insert_many, documents)



async def cards_for(sid, uid):
    def fetch():
        # Получаем ID карточек, которые пользователь уже знает
        known_ids = db.flashcard_progress.distinct(
            "flashcard_id",
            {
                "telegram_id": uid,
                "known": True
            }
        )

        # Исключаем изученные карточки
        cards = [
            view(c)
            for c in db.flashcards.find({
                "subject_id": sid,
                "_id": {"$nin": known_ids}
            })
        ]

        # Карточки, которые пользователь хочет повторить
        repeats = db.flashcard_progress.distinct(
            "flashcard_id",
            {
                "telegram_id": uid,
                "known": False
            }
        )

        return cards, set(repeats)

    return await asyncio.to_thread(fetch)



async def set_progress(uid, cid, known):
    await asyncio.to_thread(db.flashcard_progress.update_one,
                            {"telegram_id": uid, "flashcard_id": cid},
                            {"$set": {"known": known}}, upsert=True)


async def record(payload, message_id):
    await register(payload["telegram_id"])
    attempt = {k: payload[k] for k in ("telegram_id", "subject", "score", "total", "percentage")}
    attempt["created_at"] = datetime.now(timezone.utc)
    if message_id:
        await asyncio.to_thread(db.attempts.update_one, {"_id": message_id},
                                {"$setOnInsert": attempt}, upsert=True)
    else:
        await asyncio.to_thread(db.attempts.insert_one, attempt)


async def stats(uid):
    pipeline = [
        {"$match": {"telegram_id": uid}},
        {"$group": {"_id": None, "count": {"$sum": 1}, "avg": {"$avg": "$percentage"}}},
    ]
    rows = await asyncio.to_thread(lambda: list(db.attempts.aggregate(pipeline)))
    return (rows[0]["count"], rows[0]["avg"] or 0) if rows else (0, 0)
