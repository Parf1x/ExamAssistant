"""Отдельный импорт прежней учебной базы. Не вызывается при запуске бота."""
import asyncio
import json
import os
from collections import defaultdict
from database import documents as store


def convert(rows):
    questions = defaultdict(list)
    for q in rows["quiz_questions"]:
        answers = q["answers"]
        questions[q["quiz_id"]].append({
            "text": q["text"], "correct": q["correct"],
            "answers": json.loads(answers) if isinstance(answers, str) else answers,
        })
    for name in ("subjects", "users", "topics", "quizzes", "flashcards", "flashcard_progress", "attempts"):
        for item in rows[name]:
            doc = dict(item)
            old_id = doc.pop("id")
            match = {"_id": old_id}
            if name == "subjects":
                doc["title_key"] = doc["title"].strip().casefold()
            if name == "users":
                match = {"telegram_id": doc["telegram_id"]}
            if name == "quizzes":
                doc["questions"] = questions[old_id]
            if name == "flashcard_progress":
                match = {k: doc[k] for k in ("telegram_id", "flashcard_id")}
            yield name, match, doc


def transfer(rows):
    db = store.db
    source = {s["id"]: s["title"].strip().casefold() for s in rows["subjects"]}
    for sid, title_key in source.items():
        clash = db.subjects.find_one({"title_key": title_key})
        old = db.subjects.find_one({"_id": sid})
        if (clash and clash["_id"] != sid) or (old and old["title_key"] != title_key):
            raise ValueError("Конфликт предметов. Выполните перенос в чистую базу до запуска бота.")
    for q in db.quizzes.find({}, {"subject_id": 1}):
        if q["subject_id"] not in source and not db.subjects.find_one({"_id": q["subject_id"]}):
            raise ValueError("В MongoDB есть тесты другого каталога. Проверьте исходную базу.")
    added = defaultdict(int)
    for name, match, doc in convert(rows):
        result = db[name].update_one(match, {"$setOnInsert": doc}, upsert=True)
        added[name] += int(result.upserted_id is not None)
    for name, match, doc in convert(rows):
        if not db[name].find_one(match, {"_id": 1}):
            raise RuntimeError("Не найден документ " + name)
    return dict(added)


async def main():
    import asyncpg
    url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://", 1)
    conn = await asyncpg.connect(url)
    try:
        rows = {}
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            for name in ("subjects", "users", "topics", "quizzes", "quiz_questions",
                         "flashcards", "flashcard_progress", "attempts"):
                table = "flashcards.py" if name == "flashcards" else name
                result = await conn.fetch(f'SELECT * FROM "{table}" ORDER BY id')
                rows[name] = [dict(r) for r in result]
                print(name, len(result))
    finally:
        await conn.close()
    if not rows["subjects"]:
        raise ValueError("Пустой каталог. Проверьте DATABASE_URL и старый том.")
    await store.create_indexes()
    print("Добавлено:", await asyncio.to_thread(transfer, rows))


if __name__ == "__main__":
    asyncio.run(main())
