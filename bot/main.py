
import asyncio
import logging

from aiogram import Bot, Dispatcher

from config import settings
from database.documents import initialize_documents, client

from bot.handlers import start, menu, quiz, rsot, catalog, flashcards


async def main():
    logging.basicConfig(level=logging.INFO)

    await initialize_documents()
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
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
