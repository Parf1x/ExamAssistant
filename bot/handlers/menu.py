from database import documents as store
from aiogram import Router, F
from aiogram.types import CallbackQuery
from bot.keyboards.main import main_menu, subjects_menu

router = Router()


@router.callback_query(F.data == "home")
async def home(callback: CallbackQuery):
    await callback.message.edit_text("Главное меню:", reply_markup=main_menu())
    await callback.answer()


@router.callback_query(F.data == "subjects")
async def subjects(callback: CallbackQuery):
    await callback.message.edit_text("Выбери предмет:", reply_markup=subjects_menu())
    await callback.answer()


@router.callback_query(F.data == "about")
async def about(callback: CallbackQuery):
    await callback.message.edit_text(
        "ExamAssistant — учебный Telegram-бот. Он позволяет проходить тесты и отслеживать результаты.\n"
        "RabbitMQ используется для передачи результатов отдельному обработчику.",
        reply_markup=main_menu(),
    )
    await callback.answer()


@router.callback_query(F.data == "stats")
async def stats(callback: CallbackQuery):
    count, avg_score = await store.stats(callback.from_user.id)
    average = round(avg_score or 0)
    await callback.message.edit_text(
        f"📊 Твоя статистика\n\nПройдено тестов: {count}\nСредний результат: {average}%",
        reply_markup=main_menu(),
    )
    await callback.answer()
