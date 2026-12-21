from database import documents as store
from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message
from bot.keyboards.main import main_menu

router = Router()


@router.message(CommandStart())
async def start_handler(message: Message):
    await store.register(message.from_user.id, message.from_user.username)
    await message.answer(
        "Привет! Я ExamAssistant — помогу подготовиться к экзаменам.\n\nВыбери нужный раздел:",
        reply_markup=main_menu(),
    )
