
import json
import random
from io import BytesIO

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)
from sqlalchemy import select

from database.db import SessionFactory
from database.models import Subject, Flashcard, FlashcardProgress
from config import settings


router = Router()


class ImportFlashcards(StatesGroup):
    waiting_file = State()


def is_admin(user_id: int) -> bool:
    return user_id in settings.admin_id_set


# =====================================
# ИМПОРТ КАРТОЧЕК ИЗ JSON
# =====================================

@router.message(Command("import_cards"))
async def import_cards(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("Команда доступна только администратору.")
        return

    await state.clear()

    async with SessionFactory() as session:
        subjects = (
            await session.scalars(
                select(Subject)
                .where(Subject.is_active.is_(True))
                .order_by(Subject.title)
            )
        ).all()

    if not subjects:
        await message.answer("Предметы не найдены.")
        return

    rows = [
        [InlineKeyboardButton(
            text=subject.title[:60],
            callback_data=f"cards_subject:{subject.id}"
        )]
        for subject in subjects
    ]

    await message.answer(
        "Выбери предмет для добавления карточек:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )


@router.callback_query(F.data.startswith("cards_subject:"))
async def select_cards_subject(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return

    subject_id = int(callback.data.split(":")[1])

    async with SessionFactory() as session:
        subject = await session.get(Subject, subject_id)

    if not subject or not subject.is_active:
        await callback.answer("Предмет не найден.", show_alert=True)
        return

    await state.clear()
    await state.update_data(subject_id=subject_id)
    await state.set_state(ImportFlashcards.waiting_file)

    await callback.message.answer(
        f"Предмет: {subject.title}\n\n"
        "Теперь отправь JSON-файл с карточками."
    )
    await callback.answer()


@router.message(ImportFlashcards.waiting_file)
async def receive_cards_file(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await state.clear()
        return

    document = message.document

    if not document or not (document.file_name or "").lower().endswith(".json"):
        await message.answer("Отправь файл с расширением .json.")
        return

    if document.file_size and document.file_size > 1024 * 1024:
        await message.answer("Размер файла не должен превышать 1 МБ.")
        return

    buffer = BytesIO()

    try:
        await message.bot.download(document, destination=buffer)
        data = json.loads(buffer.getvalue().decode("utf-8-sig"))

        if not isinstance(data, dict):
            raise ValueError("Неправильный формат JSON.")

        cards = data.get("cards")

        if not isinstance(cards, list) or not 1 <= len(cards) <= 200:
            raise ValueError("Количество карточек должно быть от 1 до 200.")

        for number, card in enumerate(cards, start=1):
            if not isinstance(card, dict):
                raise ValueError(f"Карточка {number} имеет неправильный формат.")

            question = card.get("question")
            answer = card.get("answer")

            if not isinstance(question, str) or not question.strip():
                raise ValueError(f"В карточке {number} отсутствует вопрос.")

            if not isinstance(answer, str) or not answer.strip():
                raise ValueError(f"В карточке {number} отсутствует ответ.")

            if len(question) > 2000 or len(answer) > 3000:
                raise ValueError(f"Карточка {number} слишком длинная.")

    except (ValueError, TypeError, UnicodeDecodeError) as error:
        await message.answer(f"Ошибка файла: {error}")
        return

    data_state = await state.get_data()

    async with SessionFactory() as session:
        subject = await session.get(Subject, data_state["subject_id"])

        if not subject or not subject.is_active:
            await message.answer("Предмет недоступен.")
            await state.clear()
            return

        for card in cards:
            session.add(
                Flashcard(
                    subject_id=subject.id,
                    question=card["question"].strip(),
                    answer=card["answer"].strip()
                )
            )

        await session.commit()
        subject_title = subject.title

    await state.clear()

    await message.answer(
        f"Карточки успешно добавлены!\n\n"
        f"Предмет: {subject_title}\n"
        f"Количество: {len(cards)}"
    )


# =====================================
# МЕНЮ КАРТОЧЕК
# =====================================

@router.callback_query(F.data == "flashcards")
async def show_flashcard_subjects(callback: CallbackQuery):
    async with SessionFactory() as session:
        subjects = (
            await session.scalars(
                select(Subject)
                .where(Subject.is_active.is_(True))
                .order_by(Subject.title)
            )
        ).all()

    rows = [
        [InlineKeyboardButton(
            text=f"📚 {subject.title}",
            callback_data=f"cards_open:{subject.id}"
        )]
        for subject in subjects
    ]

    rows.append([
        InlineKeyboardButton(
            text="⬅️ Главное меню",
            callback_data="home"
        )
    ])

    await callback.message.edit_text(
        "Выбери предмет для повторения карточек:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("cards_open:"))
async def open_flashcards(callback: CallbackQuery):
    subject_id = int(callback.data.split(":")[1])

    async with SessionFactory() as session:
        subject = await session.get(Subject, subject_id)

        cards = (
            await session.scalars(
                select(Flashcard)
                .where(Flashcard.subject_id == subject_id)
            )
        ).all()

        progress = (
            await session.scalars(
                select(FlashcardProgress)
                .where(
                    FlashcardProgress.telegram_id == callback.from_user.id,
                    FlashcardProgress.known.is_(False)
                )
            )
        ).all()

        repeat_ids = {item.flashcard_id for item in progress}

    if not subject or not subject.is_active:
        await callback.answer("Предмет не найден.", show_alert=True)
        return

    if not cards:
        await callback.answer("В этом предмете пока нет карточек.", show_alert=True)
        return

    # Сначала карточки, которые пользователь отметил для повторения.
    repeat_cards = [c for c in cards if c.id in repeat_ids]
    other_cards = [c for c in cards if c.id not in repeat_ids]

    random.shuffle(repeat_cards)
    random.shuffle(other_cards)

    selected_cards = repeat_cards + other_cards

    active_cards[callback.from_user.id] = {
        "cards": [
            {"id": c.id, "question": c.question, "answer": c.answer}
            for c in selected_cards
        ],
        "index": 0,
        "revealed": False,
        "subject": subject.title
    }

    await send_card(callback, callback.from_user.id)
    await callback.answer()


active_cards = {}


async def send_card(callback: CallbackQuery, user_id: int):
    state = active_cards[user_id]
    card = state["cards"][state["index"]]

    text = (
        f"🗂 Карточки — {state['subject']}\n\n"
        f"Карточка {state['index'] + 1}/{len(state['cards'])}\n\n"
        f"❓ {card['question']}"
    )

    rows = []

    if not state["revealed"]:
        rows.append([
            InlineKeyboardButton(
                text="👀 Показать ответ",
                callback_data="card:reveal"
            )
        ])
    else:
        text += f"\n\n💡 {card['answer']}"

        rows.extend([
            [
                InlineKeyboardButton(
                    text="🔁 Повторить",
                    callback_data="card:repeat"
                ),
                InlineKeyboardButton(
                    text="✅ Знаю",
                    callback_data="card:known"
                )
            ]
        ])

    rows.append([
        InlineKeyboardButton(
            text="🏠 Главное меню",
            callback_data="home"
        )
    ])

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)
    )


@router.callback_query(F.data == "card:reveal")
async def reveal_card(callback: CallbackQuery):
    state = active_cards.get(callback.from_user.id)

    if not state:
        await callback.answer("Сессия не найдена.", show_alert=True)
        return

    state["revealed"] = True

    await send_card(callback, callback.from_user.id)
    await callback.answer()


async def save_card_progress(user_id: int, card_id: int, known: bool):
    async with SessionFactory() as session:
        progress = await session.scalar(
            select(FlashcardProgress).where(
                FlashcardProgress.telegram_id == user_id,
                FlashcardProgress.flashcard_id == card_id
            )
        )

        if progress is None:
            progress = FlashcardProgress(
                telegram_id=user_id,
                flashcard_id=card_id,
                known=known
            )
            session.add(progress)
        else:
            progress.known = known

        await session.commit()


async def process_card(callback: CallbackQuery, known: bool):
    state = active_cards.get(callback.from_user.id)

    if not state or not state["revealed"]:
        await callback.answer("Сначала покажи ответ.", show_alert=True)
        return

    card = state["cards"][state["index"]]

    await save_card_progress(
        callback.from_user.id,
        card["id"],
        known
    )

    state["index"] += 1
    state["revealed"] = False

    if state["index"] >= len(state["cards"]):
        active_cards.pop(callback.from_user.id, None)

        await callback.message.edit_text(
            "🎉 Повторение завершено!\n\n"
            "Все карточки просмотрены.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="🔁 Повторить ещё раз",
                    callback_data="flashcards"
                )],
                [InlineKeyboardButton(
                    text="🏠 Главное меню",
                    callback_data="home"
                )]
            ])
        )
    else:
        await send_card(callback, callback.from_user.id)

    await callback.answer()


@router.callback_query(F.data == "card:known")
async def card_known(callback: CallbackQuery):
    await process_card(callback, True)


@router.callback_query(F.data == "card:repeat")
async def card_repeat(callback: CallbackQuery):
    await process_card(callback, False)


@router.message(Command("cancel"))
async def cancel_cards(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Действие отменено.")
