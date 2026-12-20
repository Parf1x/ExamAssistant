
import asyncio
import logging

from aiogram import Bot, Dispatcher
from sqlalchemy import select

from config import settings
from database.db import engine, SessionFactory
from database.models import Base, Subject

from bot.handlers import start, menu, quiz, rsot, catalog, flashcards


async def main():
    logging.basicConfig(level=logging.INFO)

    # Создание таблиц базы данных
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    # Добавление стандартных предметов
    async with SessionFactory() as session:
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

        for title, description in defaults:
            exists = await session.scalar(
                select(Subject).where(Subject.title == title)
            )

            if exists is None:
                session.add(
                    Subject(title=title, description=description)
                )

        await session.commit()

    bot = Bot(token=settings.bot_token)
    dispatcher = Dispatcher()

    # Подключение обработчиков
    dispatcher.include_routers(
        start.router,
        catalog.router,
        menu.router,
        quiz.router,
        rsot.router,
        flashcards.router,
    )

    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
