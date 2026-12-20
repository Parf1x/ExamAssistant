from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message
from sqlalchemy import select
from database.db import SessionFactory
from database.models import User
from bot.keyboards.main import main_menu

router = Router()


@router.message(CommandStart())
async def start_handler(message: Message):
    async with SessionFactory() as session:
        user = await session.scalar(select(User).where(User.telegram_id == message.from_user.id))
        if user is None:
            session.add(User(telegram_id=message.from_user.id, username=message.from_user.username))
            await session.commit()
    await message.answer(
        "Привет! Я ExamAssistant — помогу подготовиться к экзаменам.\n\nВыбери нужный раздел:",
        reply_markup=main_menu(),
    )
